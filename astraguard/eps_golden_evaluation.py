"""Isolated EPS trials, conservative resume, and provenance-bound reports."""
from __future__ import annotations
from contextlib import contextmanager
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, ThreadPoolExecutor, wait
import multiprocessing
from datetime import datetime, timezone
try:
    import fcntl
except ImportError:
    fcntl = None
import hashlib
import importlib.metadata
import json
import os
import platform
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
from typing import Literal

from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict

from .config import ROOT, REPORT_DIR
from .eps_golden import MAC_PREFIXES, PROTOCOL, ReplayPrefixMismatch, digest, load_manifest, score_response, summarize, validate_case
from .eps_golden_catalog import STATUS_FILE, manifest_path, require_active
from scripts.build_eps_golden import atomic_json

MODES = ('rules', 'rag', 'deepagents')


class EvaluationSourceChanged(RuntimeError):
    """The requested suite revision no longer matches the evaluation inputs."""


def require_execution_platform():
    if sys.platform not in ('linux', 'darwin') or fcntl is None:
        raise RuntimeError('EPS golden execution requires Linux or macOS with fcntl locks; report browsing remains available')


class EvaluationProfile(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    retrieval_method: Literal['lexical', 'semantic', 'hybrid'] = 'lexical'
    allow_retrieval_fallback: Literal[False] = False


def authorize(mode, profile, paid):
    if mode not in MODES:
        raise ValueError('Unknown evaluation mode')
    if (mode != 'rules' or profile.retrieval_method != 'lexical') and not paid:
        raise ValueError('Explicit paid confirmation is required for chat or embedding services')


def operator_decision(service, record):
    """Oracle-blind operator: only approve a real, current, production-gated plan."""
    if record['status'] != 'awaiting_approval':
        return record
    return service.decide(record['id'], {'plan_id':record['investigation']['plan_id'],
        'state_version':record['state_version'], 'decision':'approve', 'operator':'evaluation operator'})


def run_case(case, mode, profile):
    from .eps_backend import EPSReplay
    from .eps_service import EPSIncidentService
    from .store import Store
    start = time.perf_counter()
    observed_sha256 = validate_case(case, EPSReplay(case.config.model_dump()))
    with tempfile.TemporaryDirectory(prefix='astraguard-eps-eval-') as directory, tracing_context(enabled=False):
        service = EPSIncidentService(Store(Path(directory) / 'evaluation.sqlite'),
            retrieval_method=profile.retrieval_method, allow_retrieval_fallback=False)
        record = service.create(case.config.model_dump())
        event = record['event']
        record = service.investigate(record['id'], mode)
        investigation = record['investigation']
        final = operator_decision(service, record)
        scored = score_response(case.expected, event, investigation, final['status'])
        return {'case_id':case.case_id, 'mode':mode, 'input_sha256':case.input_sha256,
                'observed_input_sha256':observed_sha256,
                **scored, 'error_type':None, 'outcome':final['status'],
                'response_verification':final.get('outcome'), 'investigation':investigation,
                'detection':{k:v for k,v in event.items() if k not in ('point_flags', 'incidents')},
                'latency_ms':round((time.perf_counter() - start)*1000, 2)}


def error_row(case_id, mode, error_type, blocker=False):
    return {'case_id':case_id, 'mode':mode, 'error_type':error_type, 'provider_blocker':blocker,
            'task_success':False, 'investigation_success':False, 'checks':{},
            'failure_reasons':['execution_error'], 'outcome':None,
            'error_message':'Evaluation failed; raw provider details are not exported.'}


def provider_blocker(error):
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if _provider_blocker(error):
            return True
        error = error.__cause__
    return False


def _provider_blocker(error):
    code = getattr(error, 'code', None)
    body = getattr(error, 'body', None)
    if isinstance(body, dict):
        nested = body.get('error')
        code = code or body.get('code') or (nested.get('code') if isinstance(nested, dict) else None)
    return code in ('insufficient_quota', 'billing_hard_limit_reached', 'billing_not_active') or getattr(error, 'status_code', None) in (401, 403)


class Journal:
    """Call only under evaluation_lock. Claim survives a crash before/during submission."""
    def __init__(self, path):
        self.path = str(path)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS trials (run_id TEXT, mode TEXT, case_id TEXT, result TEXT, PRIMARY KEY(run_id,mode,case_id))')

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def claim(self, run_id, mode, case_id):
        with self.connect() as db:
            db.execute('INSERT INTO trials VALUES(?,?,?,NULL)', (run_id, mode, case_id))

    def lookup(self, run_id, mode, case_id):
        with self.connect() as db:
            found = db.execute('SELECT result FROM trials WHERE run_id=? AND mode=? AND case_id=?', (run_id, mode, case_id)).fetchone()
        return found

    def trial(self, run_id, case, mode, runner):
        found = self.lookup(run_id, mode, case.case_id)
        if found and found[0] is not None:
            return json.loads(found[0])
        if found:
            row = error_row(case.case_id, mode, 'InterruptedAttempt')
        else:
            self.claim(run_id, mode, case.case_id)
            try:
                row = runner()
            except Exception as error:
                row = error_row(case.case_id, mode, type(error).__name__, provider_blocker(error))
        with self.connect() as db:
            db.execute('UPDATE trials SET result=? WHERE run_id=? AND mode=? AND case_id=?',
                       (json.dumps(row, allow_nan=False), run_id, mode, case.case_id))
        return row

    def reconcile(self, run_id, mode, planned):
        """Recover durable results/abandoned claims while the caller holds the lock."""
        rows = []
        with self.connect() as db:
            claims = db.execute('SELECT case_id, result FROM trials WHERE run_id=? AND mode=?',
                                (run_id, mode)).fetchall()
            for case_id, result in claims:
                if case_id not in planned:
                    continue
                row = json.loads(result) if result is not None else error_row(case_id, mode, 'InterruptedAttempt')
                if row.get('case_id') != case_id:
                    raise ValueError('Journal case identity mismatch')
                if result is None:
                    db.execute('UPDATE trials SET result=? WHERE run_id=? AND mode=? AND case_id=?',
                               (json.dumps(row, allow_nan=False), run_id, mode, case_id))
                rows.append(row)
        return rows


def process_trial(path, run_id, case, mode, profile):
    """Spawn-safe entry point: independent case state, clients and native pools."""
    journal = Journal(path)
    def runner():
        return {**run_case(case, mode, profile), 'execution_pid':os.getpid()}
    return journal.trial(run_id, case, mode, runner)


@contextmanager
def evaluation_lock(directory=REPORT_DIR):
    require_execution_platform()
    directory = Path(directory); directory.mkdir(parents=True, exist_ok=True)
    with (directory / '.eps_golden.lock').open('a+') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError('An EPS golden evaluation is already running') from error
        try:
            yield handle
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def provenance(profile, mode):
    from .config import chat_metadata, chat_options
    paths = set((ROOT / 'astraguard').glob('eps_*.py'))
    paths.update((ROOT / 'eps_guard_v/src/eps_guard').rglob('*.py'))
    paths.update((ROOT / 'knowledge/procedures').glob('PROC-EPS-*.md'))
    paths.update(ROOT / p for p in ('astraguard/config.py', 'astraguard/embeddings.py',
        'astraguard/observability.py', 'astraguard/store.py', 'astraguard/schemas.py',
        'scripts/build_eps_golden.py', 'scripts/evaluate_eps_golden.py', 'scripts/evaluate_eps_staged.py',
        'astraguard/golden_suite.py',
        'requirements.lock.txt', 'knowledge/eps/retrieval_config.json'))
    if sys.platform == 'darwin' and platform.machine() == 'arm64':
        paths.add(ROOT / 'benchmarks' / MAC_PREFIXES.name)
    if profile.retrieval_method != 'lexical':
        paths.update((ROOT / 'knowledge/eps/embeddings').glob('*'))
    return {**profile.model_dump(), 'mode':mode,
        'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths) if p.is_file()},
        'dependencies':{p:importlib.metadata.version(p) for p in ('numpy', 'pandas', 'scikit-learn',
             'pydantic', 'deepagents', 'langchain-openai', 'openai')},
        'provider':{**chat_metadata(), 'endpoint_sha256':digest(chat_options()['base_url'])} if mode != 'rules' else {'model':'deterministic'},
        'embedding_endpoint_sha256':digest(os.getenv('OPENAI_BASE_URL') or 'https://api.openai.com/v1') if profile.retrieval_method != 'lexical' else None,
        'budgets':{'max_output_tokens':3000, 'timeout_s':60, 'max_retries':1,
                   'agent_model_calls':8, 'recursion_limit':24, 'policy_revisions':1},
        'tracing_enabled':False, 'replay_platform':sys.platform,
        'replay_architecture':platform.machine()}


def run_identity(manifest_sha256, mode, case_ids, provenance_data, nonce=''):
    return digest({'manifest_sha256':manifest_sha256, 'mode':mode, 'case_ids':sorted(case_ids),
                   'provenance':provenance_data, 'nonce':nonce})[:24]


def mode_status(rows, planned):
    ids = [r['case_id'] for r in rows]
    valid = len(ids) == len(set(ids)) and set(ids) <= set(planned)
    status = 'incompatible' if not valid else 'complete' if set(ids) == set(planned) else 'pending' if not ids else 'partial'
    return {**summarize(rows), 'planned':len(planned),
            'completed':sum(not r.get('error_type') for r in rows),
            'unattempted':len(set(planned) - set(ids)), 'status':status}


def matched_summary(rows_by_mode):
    common = set.intersection(*(set(r['case_id'] for r in rows_by_mode.get(mode, [])) for mode in MODES))
    return {mode: {'attempted':len(common), 'passed':sum(r.get('task_success') is True for r in rows_by_mode.get(mode, []) if r['case_id'] in common)} for mode in MODES}


def preflight(mode, profile):
    """Explicit service-use probe, separate from task attempt denominators."""
    from .config import chat_configured, chat_model, chat_options
    result = {}
    with tracing_context(enabled=False):
        if mode != 'rules':
            if not chat_configured():
                raise RuntimeError('ChatNotConfigured')
            from openai import OpenAI
            options = chat_options()
            effort = options.pop('reasoning_effort', None)
            request = {'reasoning':{'effort':effort}} if effort else {}
            with OpenAI(**options, timeout=60, max_retries=0) as client:
                response = client.responses.create(model=chat_model(), input='Reply OK.', max_output_tokens=16, **request)
            usage = response.usage
            result['chat_usage'] = {'input_tokens':usage.input_tokens, 'output_tokens':usage.output_tokens} if usage else None
        if profile.retrieval_method != 'lexical':
            from .eps_knowledge import search
            search('EPS-OPS-UNKNOWN', method=profile.retrieval_method, allow_fallback=False)
            result['embedding_probe'] = 'passed; query usage not available'
    return result


def validate_artifacts(manifest, root=ROOT):
    for path, expected in manifest.artifacts.items():
        try:
            actual = hashlib.sha256((Path(root) / path).read_bytes()).hexdigest()
        except OSError as error:
            raise ValueError('Golden artifact unavailable: ' + path) from error
        if actual != expected:
            raise ValueError('Golden artifact checksum mismatch: ' + path)


def validate_dependencies(manifest):
    validate_artifacts(manifest)
    from .eps_backend import detector
    detector()  # Validate trained-model checksum and sklearn compatibility before preflight.


def evaluate(name, mode='rules', profile=None, *, paid=False, case_id=None,
             directory=REPORT_DIR, nonce='', lock_held=False, on_progress=None,
             expected_run_id=None, workers=1, executor='thread'):
    require_execution_platform()
    if type(workers) is not int or not 1 <= workers <= 16:
        raise ValueError('workers must be an integer between 1 and 16')
    if executor not in ('thread', 'process'):
        raise ValueError('executor must be thread or process')
    require_active(name)
    profile = profile or EvaluationProfile()
    authorize(mode, profile, paid)
    if not lock_held:
        with evaluation_lock(directory):
            return evaluate(name, mode, profile, paid=paid, case_id=case_id,
                            directory=directory, nonce=nonce, lock_held=True, on_progress=on_progress,
                            expected_run_id=expected_run_id, workers=workers, executor=executor)
    path = manifest_path(name)
    manifest = load_manifest(path)
    if manifest.name != name:
        raise ValueError('Manifest name mismatch')
    validate_dependencies(manifest)
    cases = [c for c in manifest.cases if case_id is None or c.case_id == case_id]
    if not cases:
        raise ValueError('No matching EPS golden cases')
    # Validate the entire requested scope before submitting any provider work.
    from .eps_backend import EPSReplay
    for case in cases:
        try:
            validate_case(case, EPSReplay(case.config.model_dump()))
        except ReplayPrefixMismatch:
            if mode != 'rules' or profile.retrieval_method != 'lexical':
                raise
            # Offline Rules can still score the rest of the batch. The trial rechecks
            # this prefix and journals the mismatch as an error before investigation.
    inputs = provenance(profile, mode)
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    run_id = run_identity(checksum, mode, [c.case_id for c in cases], inputs, nonce)
    if expected_run_id is not None and run_id != expected_run_id:
        raise EvaluationSourceChanged('Evaluation inputs changed after the suite was initialized; start a fresh suite')
    directory = Path(directory)
    journal = Journal(directory / 'eps_golden_journal.sqlite')
    report = {'protocol':PROTOCOL, 'run_id':run_id, 'manifest':name, 'manifest_sha256':checksum,
              'mode':mode, 'provenance':inputs, 'profile':profile.model_dump(),
              'scope':'single' if case_id else 'full', 'planned_case_ids':[c.case_id for c in cases],
              'rows':[], 'review_status':manifest.review_status, 'status':'running',
              'created_utc':datetime.now(timezone.utc).isoformat(), 'blocker':None,
              'execution':{'workers':workers, 'executor':executor,
                           'scheduling':'bounded' if workers > 1 else 'sequential'}}
    output = directory / f'eps_golden_run_{run_id}.json'

    def save_progress():
        report['summary'] = mode_status(report['rows'], report['planned_case_ids'])
        report['updated_utc'] = datetime.now(timezone.utc).isoformat()
        atomic_json(output, report)
        atomic_json(directory / STATUS_FILE, {k:v for k,v in report.items() if k not in ('rows', 'provenance')})
        if on_progress is not None:
            on_progress(report)

    pending = any(journal.lookup(run_id, mode, c.case_id) is None for c in cases)
    if pending and (mode != 'rules' or profile.retrieval_method != 'lexical'):
        try:
            report['preflight'] = preflight(mode, profile)
        except Exception as error:
            # Keep previously journaled results even if new access is blocked.
            for c in cases:
                if journal.lookup(run_id, mode, c.case_id) is not None:
                    report['rows'].append(journal.trial(run_id, c, mode, lambda: None))
            report.update(status='blocked', blocker=type(error).__name__)
            save_progress(); return report
    save_progress()
    if workers > 1:
        # Only the coordinator writes reports; each isolated case owns one durable claim.
        order = {case.case_id:index for index,case in enumerate(cases)}
        remaining = iter(cases)
        blocked = False
        pool_type = ProcessPoolExecutor if executor == 'process' else ThreadPoolExecutor
        pool_options = {'mp_context':multiprocessing.get_context('spawn')} if executor == 'process' else {}
        with pool_type(max_workers=workers, **pool_options) as pool:
            active = {}
            def submit_next():
                case = next(remaining, None)
                if case is None:
                    return
                existing = journal.lookup(run_id, mode, case.case_id) is not None
                if executor == 'process':
                    future = pool.submit(process_trial, journal.path, run_id, case, mode, profile)
                else:
                    future = pool.submit(journal.trial, run_id, case, mode,
                                         lambda c=case: run_case(c, mode, profile))
                active[future] = existing
            for _ in range(min(workers, len(cases))):
                submit_next()
            while active:
                done, _ = wait(active, return_when=FIRST_COMPLETED)
                for future in done:
                    existing = active.pop(future)
                    row = future.result()
                    report['rows'].append(row)
                    if not existing and row.get('provider_blocker'):
                        blocked = True
                        report.update(status='blocked', blocker=row['error_type'])
                report['rows'].sort(key=lambda row:order[row['case_id']])
                save_progress()
                if not blocked:
                    for _ in done:
                        submit_next()
        if not blocked:
            report['status'] = 'complete'
        save_progress()
        return report
    for case in cases:
        existing_claim = journal.lookup(run_id, mode, case.case_id) is not None
        row = journal.trial(run_id, case, mode, lambda c=case: run_case(c, mode, profile))
        report['rows'].append(row)
        if not existing_claim and row.get('provider_blocker'):
            report.update(status='blocked', blocker=row['error_type'])
            save_progress(); return report
        save_progress()
    report['status'] = 'complete'
    save_progress()
    return report
