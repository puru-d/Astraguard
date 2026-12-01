"""One canonical EPS suite, three journaled modes, and durable combined results."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile

from .config import REPORT_DIR
from .eps_golden import PROTOCOL, digest, load_manifest, summarize
from .eps_golden_catalog import ALL_STAGE
from . import eps_golden_evaluation as evaluation
from scripts.build_eps_golden import atomic_json

SUITE_PROTOCOL = 'birds-eps-golden-suite-v1'
PROGRESS_FILE = 'eps_golden_suite_progress_v2.json'


def atomic_text(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as output:
            output.write(value)
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def suite_counts(reports, planned):
    modes = {}
    for mode in evaluation.MODES:
        report = reports[mode]
        summary = evaluation.mode_status(report['rows'], planned)
        if summary['status'] == 'incompatible':
            raise ValueError('Duplicate or unexpected suite case results')
        modes[mode] = {**summary, 'status':report['status'],
                       'failed':summary['attempted'] - summary['passed'] - summary['errors'],
                       'blocker':report.get('blocker')}
    rows = [row for mode in evaluation.MODES for row in reports[mode]['rows']]
    summary = summarize(rows)
    summary.update(planned=len(planned) * len(evaluation.MODES),
                   unique_cases=len(planned), unattempted=len(planned) * len(evaluation.MODES) - len(rows),
                   failed=summary['attempted'] - summary['passed'] - summary['errors'],
                   completed=summary['attempted'] - summary['errors'])
    states = {item['status'] for item in modes.values()}
    if states == {'complete'} and not summary['unattempted']:
        state = 'complete'
    else:
        state = next((s for s in ('blocked', 'failed', 'running', 'interrupted') if s in states),
                     'partial' if rows else 'pending')
    return {'summary':summary, 'modes':modes, 'status':state,
            'matched':evaluation.matched_summary({mode:reports[mode]['rows'] for mode in evaluation.MODES}),
            'blocker':next((item['blocker'] for item in modes.values() if item['blocker']), None)}


def validate_suite(value, filename):
    if value.get('protocol') != SUITE_PROTOCOL or value.get('manifest') != ALL_STAGE:
        raise ValueError('Invalid EPS suite identity')
    if filename != 'eps_golden_suite_' + str(value.get('suite_id')) + '.json':
        raise ValueError('Invalid EPS suite filename')
    planned = value['planned_case_ids']
    if not planned or any(not isinstance(case_id, str) for case_id in planned) or len(planned) != len(set(planned)):
        raise ValueError('Invalid suite case coverage')
    if set(value['reports']) != set(evaluation.MODES):
        raise ValueError('Invalid suite modes')
    for mode, report in value['reports'].items():
        if (report.get('protocol') != PROTOCOL or report.get('manifest') != ALL_STAGE
                or report.get('manifest_sha256') != value['manifest_sha256']
                or report.get('mode') != mode or report.get('scope') != 'full'
                or report.get('planned_case_ids') != planned or report.get('profile') != value['profile']):
            raise ValueError('Invalid suite child report')
        if value['report_files'][mode] != f"eps_golden_run_{report['run_id']}.json":
            raise ValueError('Invalid suite child filename')
        for row in report['rows']:
            if not isinstance(row.get('task_success'), bool) or (row.get('error_type') and row['task_success']):
                raise ValueError('Invalid suite case status')
            if row.get('mode') != mode:
                raise ValueError('Invalid suite case mode')
        summary = evaluation.mode_status(report['rows'], planned)
        if report['status'] == 'complete' and summary['status'] != 'complete':
            raise ValueError('Incomplete suite mode marked complete')
    counts = suite_counts(value['reports'], planned)
    if any(value.get(key) != counts[key] for key in counts):
        raise ValueError('Suite totals disagree with saved rows')
    return value


def read_suite(directory, filename):
    if not re.fullmatch(r'eps_golden_suite_[a-f0-9]{24}\.json', filename):
        raise ValueError('Unknown EPS suite report')
    path = Path(directory) / filename
    if path.is_symlink():
        raise ValueError('Suite report symlinks are not allowed')
    return validate_suite(json.loads(path.read_text()), filename)


def save_exports(value, directory):
    from .golden_reports import suite_document_html, document_html, ReportReader
    atomic_text(Path(directory) / value['filename'].replace('.json', '.html'), suite_document_html(value))
    reader = ReportReader()
    reader.store = type(reader.store)(root=reader.store.root, directory=directory)
    for mode, report in value['reports'].items():
        if report['status'] != 'pending' and (Path(directory) / value['report_files'][mode]).is_file():
            filename = value['report_files'][mode]
            atomic_text(Path(directory) / filename.replace('.json', '.html'), document_html(reader, filename))


def evaluate_suite(profile=None, *, modes=evaluation.MODES, paid=False, directory=REPORT_DIR,
                   nonce='', lock_held=False, on_progress=None, workers=1, executor='thread'):
    evaluation.require_execution_platform()
    profile = profile or evaluation.EvaluationProfile()
    if not modes or len(set(modes)) != len(modes):
        raise ValueError('Select distinct evaluation modes')
    for mode in modes:
        evaluation.authorize(mode, profile, paid)
    if not lock_held:
        with evaluation.evaluation_lock(directory):
            return evaluate_suite(profile, modes=modes, paid=paid, directory=directory,
                                  nonce=nonce, lock_held=True, on_progress=on_progress,
                                  workers=workers, executor=executor)
    path = evaluation.manifest_path(ALL_STAGE)
    manifest = load_manifest(path)
    if manifest.name != ALL_STAGE or manifest.stage != 'all':
        raise ValueError('The combined suite requires the canonical manifest')
    evaluation.validate_dependencies(manifest)
    from .eps_backend import EPSReplay
    for case in manifest.cases:
        evaluation.validate_case(case, EPSReplay(case.config.model_dump()))
    planned = [case.case_id for case in manifest.cases]
    import hashlib
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    reports, files = {}, {}
    now = datetime.now(timezone.utc).isoformat()
    for mode in evaluation.MODES:
        inputs = evaluation.provenance(profile, mode)
        run_id = evaluation.run_identity(checksum, mode, planned, inputs, nonce)
        files[mode] = f'eps_golden_run_{run_id}.json'
        reports[mode] = {'protocol':PROTOCOL, 'run_id':run_id, 'manifest':ALL_STAGE,
            'manifest_sha256':checksum, 'mode':mode, 'provenance':inputs, 'profile':profile.model_dump(),
            'scope':'full', 'planned_case_ids':planned, 'rows':[], 'review_status':manifest.review_status,
            'status':'pending', 'created_utc':now, 'updated_utc':now, 'blocker':None}
        saved = Path(directory) / files[mode]
        if saved.exists():
            if saved.is_symlink():
                raise ValueError('Suite child report symlinks are not allowed')
            existing = json.loads(saved.read_text())
            if any(existing.get(key) != reports[mode][key] for key in (
                    'run_id', 'manifest', 'manifest_sha256', 'mode', 'provenance', 'profile', 'scope', 'planned_case_ids')):
                raise ValueError('Incompatible saved suite child')
            reports[mode] = existing
    suite_id = digest({'manifest_sha256':checksum, 'runs':files})[:24]
    filename = f'eps_golden_suite_{suite_id}.json'
    value = {'protocol':SUITE_PROTOCOL, 'suite_id':suite_id, 'filename':filename, 'manifest':ALL_STAGE,
             'manifest_sha256':checksum, 'planned_case_ids':planned, 'profile':profile.model_dump(),
             'review_status':manifest.review_status, 'created_utc':now, 'updated_utc':now,
             'references':{case.case_id:case.model_dump() for case in manifest.cases},
             'reports':reports, 'report_files':files}
    existing_suite = Path(directory) / filename
    if existing_suite.exists():
        value['created_utc'] = read_suite(directory, filename)['created_utc']

    def save(report=None):
        if report is not None:
            reports[report['mode']] = report
        value.update(suite_counts(reports, planned), updated_utc=datetime.now(timezone.utc).isoformat())
        validate_suite(value, filename)
        atomic_json(Path(directory) / filename, value)
        atomic_json(Path(directory) / PROGRESS_FILE,
                    {key:item for key,item in value.items() if key not in ('reports', 'references')})
        if on_progress is not None:
            on_progress(value)

    save()
    for mode in modes:
        if reports[mode]['status'] == 'complete':
            continue
        try:
            evaluation.evaluate(ALL_STAGE, mode, profile, paid=paid, directory=directory,
                                nonce=nonce, lock_held=True, on_progress=save,
                                expected_run_id=reports[mode]['run_id'], workers=workers, executor=executor)
        except evaluation.EvaluationSourceChanged:
            reports[mode].update(status='blocked', blocker='EvaluationSourceChanged')
            save()
            break
        except Exception as error:
            reports[mode].update(status='failed', blocker=type(error).__name__)
            save()
            save_exports(value, directory)
            raise
        save_exports(value, directory)
        if reports[mode]['status'] == 'blocked':
            break
    save_exports(value, directory)
    return value
