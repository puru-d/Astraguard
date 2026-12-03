"""Allowlisted EPS golden catalog/report API and one isolated evaluation worker."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .config import ROOT, REPORT_DIR
from .eps_golden import PROTOCOL, load_manifest
from .eps_golden_catalog import NAMES, VISIBLE_NAMES, ALL_STAGE, STATUS_FILE, require_active
from .eps_golden_evaluation import (EvaluationProfile, Journal, MODES, authorize, evaluate, evaluation_lock,
                                    fcntl, matched_summary, mode_status, provenance,
                                    require_execution_platform, validate_artifacts)
from scripts.build_eps_golden import atomic_json


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    manifest: str
    case_id: str | None = Field(default=None, pattern=r'^EPS-GOLD-\d{5}$')
    mode: Literal['rules', 'rag', 'deepagents', 'all'] = 'rules'
    paid_confirmed: bool = False
    retrieval_method: Literal['lexical', 'semantic', 'hybrid'] = 'lexical'


def process_start(pid):
    if sys.platform == 'darwin':
        # This timestamp is audit metadata. Worker exclusion and recovery use flock.
        try:
            status = subprocess.run(
                ['/bin/ps', '-p', str(pid), '-o', 'stat=', '-o', 'lstart='],
                capture_output=True, text=True, timeout=2, check=False,
                env={**os.environ, 'LC_ALL':'C'},
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        fields = status.stdout.split(maxsplit=1)
        if status.returncode == 0 and len(fields) == 2 and not fields[0].startswith('Z'):
            return fields[1].strip()
        return None
    try:
        # After the command's closing parenthesis, starttime is field 20.
        fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
        return fields[19] if fields[0] != 'Z' else None
    except (FileNotFoundError, ProcessLookupError, PermissionError, IndexError):
        return None


class GoldenDashboard:
    def __init__(self, root=ROOT, directory=REPORT_DIR):
        self.root, self.directory = Path(root), Path(directory)
        self.children = {}

    def manifest(self, name):
        if name not in NAMES:
            raise ValueError('Unknown EPS golden manifest')
        path = self.root / 'benchmarks' / (name + '.json')
        manifest = load_manifest(path)
        if manifest.name != name:
            raise ValueError('Manifest identity mismatch')
        return manifest, hashlib.sha256(path.read_bytes()).hexdigest()

    def cases(self, name):
        manifest, checksum = self.manifest(name)
        return {'protocol':PROTOCOL, 'manifest':name, 'label':NAMES[name],
                'manifest_sha256':checksum, 'review_status':manifest.review_status,
                'limitations':manifest.limitations, 'stage':manifest.stage,
                'manifests':[{'name':k, 'label':v} for k,v in VISIBLE_NAMES.items()],
                'cases':[c.model_dump() for c in manifest.cases]}

    def report(self, filename):
        if not re.fullmatch(r'eps_golden_run_[a-f0-9]{24}\.json', filename):
            raise ValueError('Unknown EPS golden report')
        path = self.directory / filename
        if path.is_symlink():
            raise ValueError('Report symlinks are not allowed')
        report = json.loads(path.read_text())
        if not isinstance(report, dict) or report.get('protocol') != PROTOCOL or report.get('manifest') not in NAMES:
            raise ValueError('Incompatible report protocol')
        if filename != f"eps_golden_run_{report.get('run_id')}.json" or report.get('mode') not in MODES:
            raise ValueError('Incompatible report identity')
        if not isinstance(report.get('rows'), list) or not isinstance(report.get('planned_case_ids'), list):
            raise ValueError('Malformed report rows')
        for row in report['rows']:
            if not isinstance(row, dict) or not isinstance(row.get('case_id'), str):
                raise ValueError('Malformed case result')
        return report

    def reports(self, name):
        self.reconcile_reports()
        manifest, checksum = self.manifest(name)
        artifact_error = None
        try:
            validate_artifacts(manifest, self.root)
        except ValueError as error:
            artifact_error = str(error)
        planned = [c.case_id for c in manifest.cases]
        reports, ignored, singles = [], 0, []
        identities = {}
        for path in sorted(self.directory.glob('eps_golden_run_*.json')):
            try:
                report = self.report(path.name)
                if report['manifest'] != name:
                    continue
                if artifact_error:
                    ignored += 1; continue
                if report.get('manifest_sha256') != checksum:
                    ignored += 1; continue
                profile = EvaluationProfile.model_validate(report['profile'])
                key = (report['mode'], profile.retrieval_method)
                if key not in identities:
                    identities[key] = provenance(profile, report['mode'])
                if report.get('provenance') != identities[key]:
                    ignored += 1; continue
                ids = report['planned_case_ids']
                if len(ids) != len(set(ids)) or not set(ids) <= set(planned):
                    ignored += 1; continue
                summary = mode_status(report['rows'], ids)
                if summary['status'] == 'incompatible':
                    ignored += 1; continue
                item = {**report, 'filename':path.name, 'summary':summary}
                if report.get('scope') == 'single' and len(ids) == 1:
                    singles.append(item)
                elif report.get('scope') == 'full' and set(ids) == set(planned):
                    if report.get('status') == 'complete' and summary['status'] != 'complete':
                        ignored += 1; continue
                    reports.append(item)
                else:
                    ignored += 1
            except (ValueError, KeyError, TypeError, OSError):
                ignored += 1
        suites = []
        if name == ALL_STAGE:
            from .golden_suite import read_suite
            for path in self.directory.glob('eps_golden_suite_*.json'):
                if not re.fullmatch(r'eps_golden_suite_[a-f0-9]{24}\.json', path.name):
                    continue
                try:
                    suite = read_suite(self.directory, path.name)
                    if artifact_error or suite['manifest_sha256'] != checksum or suite['planned_case_ids'] != planned:
                        continue
                    suite_profile = EvaluationProfile.model_validate(suite['profile'])
                    if any(child['provenance'] != provenance(suite_profile, mode)
                           for mode, child in suite['reports'].items()):
                        continue
                    suites.append(suite)
                except (ValueError, KeyError, TypeError, OSError):
                    ignored += 1
            suites.sort(key=lambda value:value['updated_utc'], reverse=True)
        # One common retrieval profile; never blend lexical and semantic results.
        reports.sort(key=lambda r:r.get('updated_utc', ''), reverse=True)
        profile = reports[0]['profile'] if reports else EvaluationProfile().model_dump()
        selected = {mode:next((r for r in reports if r['mode'] == mode and r['profile'] == profile), None) for mode in MODES}
        if suites:
            suite = suites[0]
            profile = suite['profile']
            selected = {mode:{**child, 'filename':suite['report_files'][mode]}
                        for mode, child in suite['reports'].items()}
        rows = {m:r['rows'] if r else [] for m,r in selected.items()}
        modes = {}
        for mode, report in selected.items():
            modes[mode] = {**mode_status(rows[mode], planned),
                'status':report['status'] if report else 'pending',
                'blocker':report.get('blocker') if report else None,
                'report':report['filename'] if report else None}
        # Full traces remain behind report endpoints; list payloads remain bounded.
        slim = lambda r: {k:r.get(k) for k in ('filename', 'run_id', 'mode', 'status', 'scope', 'planned_case_ids', 'summary', 'updated_utc', 'profile')}
        from .golden_resolution import dashboard_result
        return dashboard_result(self, name, {'protocol':PROTOCOL, 'manifest':name, 'planned':len(planned), 'modes':modes,
                'profile':profile, 'matched':matched_summary(rows), 'review_status':manifest.review_status,
                'full_reports':[slim(r) for r in reports],
                'single_case_reports':[slim(r) for r in sorted(singles, key=lambda r:r.get('updated_utc',''), reverse=True)],
                'suite_reports':[{k:suite[k] for k in ('filename','suite_id','status','summary','updated_utc','profile')}
                                 for suite in suites],
                'ignored_reports':ignored, 'artifact_error':artifact_error})

    def reconcile_reports(self):
        """Recover historical snapshots too; acquiring the shared lock proves inactivity."""
        if not self.directory.exists():
            return
        try:
            with evaluation_lock(self.directory):
                for path in self.directory.glob('eps_golden_job_*.json'):
                    try:
                        identifier = path.stem.removeprefix('eps_golden_job_')
                        self.interrupt_job(self.job_path(identifier))
                    except (ValueError, KeyError, TypeError, OSError):
                        continue
                journal_path = self.directory / 'eps_golden_journal.sqlite'
                journal = Journal(journal_path) if journal_path.exists() else None
                for path in sorted(self.directory.glob('eps_golden_run_*.json')):
                    try:
                        report = self.report(path.name)
                        if report.get('status') not in ('running', 'interrupted'):
                            continue
                        planned = report['planned_case_ids']
                        if len(planned) != len(set(planned)) or mode_status(report['rows'], planned)['status'] == 'incompatible':
                            continue
                        rows = {row['case_id']:row for row in report['rows']}
                        if journal is not None:
                            rows.update({row['case_id']:row for row in journal.reconcile(
                                report['run_id'], report['mode'], set(planned))})
                        recovered = [rows[case_id] for case_id in planned if case_id in rows]
                        summary = mode_status(recovered, planned)
                        if report['status'] != 'interrupted' or report['rows'] != recovered or report.get('summary') != summary:
                            # Recovery is bookkeeping, not a newer evaluation result.
                            report.update(rows=recovered, summary=summary, status='interrupted',
                                          reconciled_utc=datetime.now(timezone.utc).isoformat())
                            atomic_json(path, report)
                        progress_path = self.directory / STATUS_FILE
                        if progress_path.exists():
                            progress = json.loads(progress_path.read_text())
                            recovered_progress = {k:v for k,v in report.items() if k not in ('rows', 'provenance')}
                            if progress.get('run_id') == report['run_id'] and progress != recovered_progress:
                                atomic_json(progress_path, recovered_progress)
                    except (ValueError, KeyError, TypeError, OSError):
                        continue
                from .golden_suite import read_suite, suite_counts, validate_suite, PROGRESS_FILE
                for path in sorted(self.directory.glob('eps_golden_suite_*.json')):
                    if not re.fullmatch(r'eps_golden_suite_[a-f0-9]{24}\.json', path.name):
                        continue
                    try:
                        suite = read_suite(self.directory, path.name)
                        if suite['status'] not in ('running', 'interrupted'):
                            continue
                        changed = False
                        for mode, old in suite['reports'].items():
                            child = self.directory / suite['report_files'][mode]
                            if old['status'] not in ('running', 'interrupted') or not child.exists():
                                continue
                            recovered = self.report(child.name)
                            if any(recovered.get(key) != old.get(key) for key in (
                                    'run_id','manifest_sha256','provenance','planned_case_ids','profile')):
                                continue
                            if recovered != old:
                                suite['reports'][mode] = recovered
                                changed = True
                        if changed:
                            suite.update(suite_counts(suite['reports'], suite['planned_case_ids']),
                                         reconciled_utc=datetime.now(timezone.utc).isoformat())
                            validate_suite(suite, path.name)
                            atomic_json(path, suite)
                            progress_path = self.directory / PROGRESS_FILE
                            if progress_path.exists() and json.loads(progress_path.read_text()).get('suite_id') == suite['suite_id']:
                                atomic_json(progress_path, {k:v for k,v in suite.items() if k not in ('reports','references')})
                    except (ValueError, KeyError, TypeError, OSError):
                        continue
        except RuntimeError:
            # Active workers own their snapshots; unsupported platforms are browse-only.
            return

    def job_path(self, identifier):
        if not re.fullmatch(r'[a-f0-9]{32}', identifier):
            raise ValueError('Unknown EPS evaluation identifier')
        return self.directory / f'eps_golden_job_{identifier}.json'

    def interrupt_job(self, path):
        """Caller has observed child exit or holds the shared worker lock."""
        job = json.loads(path.read_text())
        if job['status'] in ('starting', 'running'):
            job.update(status='interrupted', error_type='InterruptedWorker',
                       updated_utc=datetime.now(timezone.utc).isoformat())
            atomic_json(path, job)
        return job

    def job(self, identifier):
        path = self.job_path(identifier)
        child = self.children.get(identifier)
        exited = child is not None and child.poll() is not None
        if exited:
            self.children.pop(identifier, None)
        # Read after poll so an observed exit cannot overwrite child completion.
        job = json.loads(path.read_text())
        if job['status'] in ('starting', 'running'):
            if exited:
                return self.interrupt_job(path)
            try:
                # Covers restart and the gap before the child writes its PID.
                with evaluation_lock(self.directory):
                    return self.interrupt_job(path)
            except RuntimeError:
                pass
        return job

    def start(self, request):
        require_execution_platform()
        require_active(request.manifest)
        profile = EvaluationProfile(retrieval_method=request.retrieval_method)
        if request.case_id is not None and request.mode == 'all':
            raise ValueError('Select one mode for a single case')
        if request.case_id is None and request.manifest != ALL_STAGE:
            raise ValueError('Full-suite evaluation requires the combined EPS Golden Suite')
        for mode in MODES if request.mode == 'all' else (request.mode,):
            authorize(mode, profile, request.paid_confirmed)
        manifest, _ = self.manifest(request.manifest)
        if request.case_id is not None and request.case_id not in {c.case_id for c in manifest.cases}:
            raise ValueError('Case is not in this manifest')
        self.directory.mkdir(parents=True, exist_ok=True)
        handle = (self.directory / '.eps_golden.lock').open('a+')
        try:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RuntimeError('An EPS golden evaluation is already running') from error
            identifier = uuid4().hex
            path = self.job_path(identifier)
            job = {'evaluation_id':identifier, 'status':'starting', 'request':request.model_dump(),
                   'pid':None, 'process_start':None,
                   'created_utc':datetime.now(timezone.utc).isoformat()}
            atomic_json(path, job)
            env = {**os.environ, 'LANGSMITH_TRACING':'false', 'LANGCHAIN_TRACING_V2':'false',
                   'OMP_NUM_THREADS':'1', 'OPENBLAS_NUM_THREADS':'1'}
            # Inherited descriptor retains the CLI-shared lock after parent close.
            try:
                child = subprocess.Popen([sys.executable, '-B', '-m', 'astraguard.eps_golden_dashboard',
                    '--worker', identifier, '--lock-fd', str(handle.fileno())], cwd=self.root,
                    env=env, pass_fds=(handle.fileno(),), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError as error:
                job.update(status='failed', error_type=type(error).__name__)
                atomic_json(path, job)
                raise
            self.children[identifier] = child
            return job
        finally:
            # Do not LOCK_UN: it would release the child's inherited lock too.
            handle.close()


dashboard = GoldenDashboard()
router = APIRouter(prefix='/api/golden')


def api_call(fn, *args):
    try:
        return fn(*args)
    except FileNotFoundError as error:
        raise HTTPException(404, 'EPS golden data not available; build the manifests first') from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error
    except OSError as error:
        raise HTTPException(503, 'EPS golden worker or report storage unavailable') from error


@router.get('/cases')
def cases(manifest: str = ALL_STAGE):
    return api_call(dashboard.cases, manifest)


@router.get('/reports')
def reports(manifest: str = ALL_STAGE):
    return api_call(dashboard.reports, manifest)


@router.get('/reports/{filename}')
def report(filename: str):
    return api_call(dashboard.report, filename)


@router.post('/evaluations', status_code=202)
def start(request: EvaluationRequest):
    return api_call(dashboard.start, request)


@router.get('/evaluations/{identifier}')
def job(identifier: str):
    return api_call(dashboard.job, identifier)


def worker(identifier, lock_fd):
    # Parent passes a locked descriptor; it is released automatically on process exit.
    os.fstat(lock_fd)
    path = dashboard.job_path(identifier)
    job = json.loads(path.read_text())
    job.update(status='running', pid=os.getpid(), process_start=process_start(os.getpid()))
    atomic_json(path, job)
    try:
        request = EvaluationRequest.model_validate(job['request'])
        profile = EvaluationProfile(retrieval_method=request.retrieval_method)
        if request.case_id is None:
            from .golden_suite import evaluate_suite
            modes = MODES if request.mode == 'all' else (request.mode,)
            def progress(value):
                job.update(summary=value['summary'], modes=value['modes'], suite_report=value['filename'])
                job['updated_utc'] = datetime.now(timezone.utc).isoformat()
                atomic_json(path, job)
            result = evaluate_suite(profile, modes=modes, paid=request.paid_confirmed,
                                    directory=dashboard.directory, lock_held=True, on_progress=progress)
            state = 'complete' if all(result['modes'][mode]['status'] == 'complete' for mode in modes) else result['status']
            job.update(status=state, report=result['filename'], summary=result['summary'],
                       modes=result['modes'], blocker=result.get('blocker'))
        else:
            report = evaluate(request.manifest, request.mode, profile,
                paid=request.paid_confirmed, case_id=request.case_id, lock_held=True)
            job.update(status=report['status'], report=f"eps_golden_run_{report['run_id']}.json",
                       summary=report['summary'], blocker=report.get('blocker'))
    except Exception as error:
        job.update(status='failed', error_type=type(error).__name__)
    job['updated_utc'] = datetime.now(timezone.utc).isoformat()
    atomic_json(path, job)
    os.close(lock_fd)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker', required=True)
    parser.add_argument('--lock-fd', required=True, type=int)
    args = parser.parse_args()
    worker(args.worker, args.lock_fd)
