"""EPS-only report discovery, exact coverage and paid-job boundaries."""
import hashlib
import json
import pytest
from test_eps_golden import case_dict


@pytest.fixture
def dashboard(tmp_path, monkeypatch):
    from astraguard.eps_golden_dashboard import GoldenDashboard
    from astraguard.eps_golden_catalog import RULES_STAGE
    from astraguard.eps_golden_evaluation import EvaluationProfile, provenance
    (tmp_path / 'benchmarks').mkdir()
    (tmp_path / 'reports').mkdir()
    value = {'protocol':'birds-eps-golden-v1', 'name':RULES_STAGE, 'stage':'rules',
             'artifacts':{}, 'cases':[case_dict()]}
    path = tmp_path / 'benchmarks' / (RULES_STAGE + '.json')
    path.write_text(json.dumps(value))
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix('.sha256').write_text(checksum)
    d = GoldenDashboard(tmp_path, tmp_path / 'reports')
    d.fixture_checksum = checksum
    return d


def report(dashboard, **updates):
    from astraguard.eps_golden_catalog import RULES_STAGE
    from astraguard.eps_golden_evaluation import EvaluationProfile, provenance
    row = {'case_id':'EPS-GOLD-00001', 'task_success':True, 'error_type':None,
           'investigation':{'token_usage':{'input_tokens':0, 'output_tokens':0}}}
    value = {'protocol':'birds-eps-golden-v1', 'manifest':RULES_STAGE,
        'manifest_sha256':dashboard.fixture_checksum, 'run_id':'a'*24,
        'mode':'rules', 'scope':'full', 'planned_case_ids':['EPS-GOLD-00001'],
        'status':'complete', 'profile':{'retrieval_method':'lexical', 'allow_retrieval_fallback':False},
        'provenance':provenance(EvaluationProfile(), 'rules'), 'rows':[row],
        'updated_utc':'2026-11-30T12:00:00+00:00'}
    value.update(updates)
    path = dashboard.directory / ('eps_golden_run_' + value['run_id'] + '.json')
    path.write_text(json.dumps(value))
    return path.name


def test_manifest_and_report_paths_are_allowlisted(dashboard):
    for name in ('../.env', '/tmp/x', 'aurora_holdout_v1'):
        with pytest.raises(ValueError):
            dashboard.cases(name)
    for name in ('../.env', 'comparison_results.json', 'eps_golden_run_x.json'):
        with pytest.raises(ValueError):
            dashboard.report(name)


def test_single_case_report_never_becomes_full_set(dashboard):
    from astraguard.eps_golden_catalog import RULES_STAGE
    report(dashboard, scope='single')
    data = dashboard.reports(RULES_STAGE)
    assert data['modes']['rules']['attempted'] == 0
    assert len(data['single_case_reports']) == 1
    assert data['matched']['rules']['attempted'] == 0


def test_exact_coverage_and_current_fingerprint_are_required(dashboard):
    from astraguard.eps_golden_catalog import RULES_STAGE
    report(dashboard)
    assert dashboard.reports(RULES_STAGE)['modes']['rules']['attempted'] == 1
    report(dashboard, planned_case_ids=['EPS-GOLD-99999'])
    assert dashboard.reports(RULES_STAGE)['modes']['rules']['attempted'] == 0
    report(dashboard, manifest_sha256='0'*64)
    assert dashboard.reports(RULES_STAGE)['modes']['rules']['attempted'] == 0
    report(dashboard, protocol='aurora-v1')
    assert dashboard.reports(RULES_STAGE)['modes']['rules']['attempted'] == 0
    with pytest.raises(ValueError):
        dashboard.report('eps_golden_run_' + 'a'*24 + '.json')


def test_invalid_report_does_not_hide_other_sections(dashboard):
    from astraguard.eps_golden_catalog import RULES_STAGE
    path = dashboard.directory / ('eps_golden_run_' + 'b'*24 + '.json')
    path.write_text('{broken')
    data = dashboard.reports(RULES_STAGE)
    assert data['modes']['rules']['status'] == 'pending'
    assert data['ignored_reports'] == 1


@pytest.mark.parametrize('scope', ['full', 'single'])
def test_reconciliation_does_not_promote_older_evaluation_results(dashboard, scope):
    from astraguard.eps_golden_catalog import RULES_STAGE
    old = report(dashboard, run_id='b'*24, scope=scope, status='running',
                 updated_utc='2026-11-30T11:00:00+00:00')
    new = report(dashboard, run_id='c'*24, scope=scope,
                 updated_utc='2026-11-30T12:00:00+00:00')
    data = dashboard.reports(RULES_STAGE)
    key = 'full_reports' if scope == 'full' else 'single_case_reports'
    assert [item['filename'] for item in data[key]] == [new, old]
    if scope == 'full':
        assert data['modes']['rules']['report'] == new
        assert data['modes']['rules']['status'] == 'complete'
    recovered = dashboard.report(old)
    assert recovered['status'] == 'interrupted'
    assert recovered['updated_utc'] == '2026-11-30T11:00:00+00:00'
    assert recovered['reconciled_utc']
    before = (dashboard.directory / old).read_bytes()
    dashboard.reports(RULES_STAGE)
    assert (dashboard.directory / old).read_bytes() == before


def test_paid_job_requires_confirmation_before_spawning(dashboard, monkeypatch):
    from astraguard.eps_golden_dashboard import EvaluationRequest
    from astraguard.eps_golden_catalog import RULES_STAGE
    import subprocess
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: pytest.fail('unauthorized spawn'))
    request = EvaluationRequest(manifest=RULES_STAGE, case_id='EPS-GOLD-00001', mode='rag')
    with pytest.raises(ValueError, match='paid'):
        dashboard.start(request)


def test_job_conflicts_with_cli_process_lock(dashboard, monkeypatch):
    from astraguard.eps_golden_dashboard import EvaluationRequest
    from astraguard.eps_golden_catalog import RULES_STAGE
    from astraguard.eps_golden_evaluation import evaluation_lock
    request = EvaluationRequest(manifest=RULES_STAGE, case_id='EPS-GOLD-00001', mode='rules')
    with evaluation_lock(dashboard.directory):
        with pytest.raises(RuntimeError, match='already running'):
            dashboard.start(request)


def test_abandoned_worker_becomes_interrupted_without_resubmit(dashboard):
    job_id = 'c'*32
    (dashboard.directory / ('eps_golden_job_' + job_id + '.json')).write_text(json.dumps({
        'evaluation_id':job_id, 'status':'running', 'pid':99999999, 'process_start':'0'}))
    assert dashboard.job(job_id)['status'] == 'interrupted'


def test_routes_preserve_eps_health_and_apply_paid_gate(dashboard, monkeypatch):
    import asyncio
    import httpx
    import astraguard.eps_golden_dashboard as module
    from astraguard import eps_service
    monkeypatch.setattr(eps_service, 'RUNTIME_DIR', dashboard.root / 'runtime')
    from astraguard.api import app
    from astraguard.eps_golden_catalog import RULES_STAGE
    monkeypatch.setattr(module, 'dashboard', dashboard)
    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local') as client:
            assert (await client.get('/api/health')).json()['pipeline'] == 'birds-eps-v2'
            response = await client.get('/api/golden/cases', params={'manifest':RULES_STAGE})
            assert response.status_code == 200 and len(response.json()['cases']) == 1
            assert (await client.get('/api/golden/cases', params={'manifest':'../.env'})).status_code == 422
            response = await client.post('/api/golden/evaluations', json={
                'manifest':RULES_STAGE, 'case_id':'EPS-GOLD-00001', 'mode':'rag'})
            assert response.status_code == 422
            assert 'paid' in response.json()['detail']
    asyncio.run(exercise())


def test_failed_spawn_is_recorded_and_releases_lock(dashboard, monkeypatch):
    from astraguard.eps_golden_dashboard import EvaluationRequest
    from astraguard.eps_golden_catalog import RULES_STAGE
    from astraguard.eps_golden_evaluation import evaluation_lock
    import subprocess
    def fail(*a, **k):
        raise OSError('process unavailable')
    monkeypatch.setattr(subprocess, 'Popen', fail)
    with pytest.raises(OSError):
        dashboard.start(EvaluationRequest(manifest=RULES_STAGE, case_id='EPS-GOLD-00001'))
    jobs = list(dashboard.directory.glob('eps_golden_job_*.json'))
    assert len(jobs) == 1 and json.loads(jobs[0].read_text())['status'] == 'failed'
    with evaluation_lock(dashboard.directory):
        pass


def test_api_import_and_report_browsing_without_fcntl(dashboard):
    import subprocess
    import sys
    filename = report(dashboard)
    script = '''
import asyncio, json, sys
from pathlib import Path
import httpx, dotenv
dotenv.load_dotenv = lambda *a, **k: None
import astraguard.config as config
config.RUNTIME_DIR = Path(sys.argv[1]) / 'runtime'
sys.modules['fcntl'] = None
from astraguard.api import app
from astraguard.eps_golden_catalog import RULES_STAGE
import astraguard.eps_golden_dashboard as module
module.dashboard = module.GoldenDashboard(sys.argv[1], Path(sys.argv[1]) / 'reports')
async def exercise():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local') as client:
        assert (await client.get('/api/health')).status_code == 200
        response = await client.get('/api/golden/reports/' + sys.argv[2])
        assert response.status_code == 200 and len(response.json()['rows']) == 1
        response = await client.get('/api/golden/reports', params={'manifest': RULES_STAGE})
        assert response.status_code == 200
        response = await client.post('/api/golden/evaluations', json={
            'manifest':RULES_STAGE, 'case_id':'EPS-GOLD-00001'})
        assert response.status_code == 409 and 'Linux' in response.json()['detail']
asyncio.run(exercise())
'''
    result = subprocess.run([sys.executable, '-B', '-c', script, str(dashboard.root), filename],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


@pytest.fixture
def abandoned_run(dashboard):
    from astraguard.eps_golden_catalog import RULES_STAGE, STATUS_FILE
    from astraguard.eps_golden_evaluation import Journal
    path = dashboard.root / 'benchmarks' / (RULES_STAGE + '.json')
    manifest = json.loads(path.read_text())
    manifest['cases'] = [{**case_dict(), 'case_id':f'EPS-GOLD-{i:05}',
                          'input_sha256':f'{i:064x}', 'family_sha256':f'{i:064x}'}
                         for i in range(1, 262)]
    path.write_text(json.dumps(manifest))
    dashboard.fixture_checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_suffix('.sha256').write_text(dashboard.fixture_checksum)
    rows = [{'case_id':f'EPS-GOLD-{i:05}', 'mode':'rules', 'task_success':True,
             'error_type':None, 'outcome':'mitigated'} for i in range(1, 260)]
    filename = report(dashboard, status='running', rows=rows,
                      planned_case_ids=[c['case_id'] for c in manifest['cases']])
    snapshot = dashboard.report(filename)
    (dashboard.directory / STATUS_FILE).write_text(json.dumps({
        k:v for k,v in snapshot.items() if k not in ('rows', 'provenance')}))
    journal = Journal(dashboard.directory / 'eps_golden_journal.sqlite')
    with journal.connect() as db:
        db.executemany('INSERT INTO trials VALUES(?,?,?,?)', [
            ('a'*24, 'rules', row['case_id'], json.dumps(row)) for row in rows])
    journal.claim('a'*24, 'rules', 'EPS-GOLD-00260')
    return filename, journal, rows


@pytest.mark.parametrize('historical', [False, True])
@pytest.mark.parametrize('status', ['running', 'interrupted'])
def test_discovery_reconciles_abandoned_claims_even_in_historical_reports(
        dashboard, abandoned_run, monkeypatch, historical, status):
    from astraguard.eps_golden_catalog import RULES_STAGE, STATUS_FILE
    import astraguard.eps_golden_evaluation as evaluator
    filename, journal, completed = abandoned_run
    path = dashboard.directory / filename
    snapshot = dashboard.report(filename)
    snapshot['status'] = status
    if historical:
        snapshot['provenance']['source_sha256'] = {'old.py':'0'*64}
    path.write_text(json.dumps(snapshot))
    monkeypatch.setattr(evaluator, 'run_case', lambda *a: pytest.fail('recovery submitted work'))
    monkeypatch.setattr(evaluator, 'preflight', lambda *a: pytest.fail('recovery called provider'))
    data = dashboard.reports(RULES_STAGE)
    recovered = dashboard.report(filename)
    assert recovered['status'] == 'interrupted'
    assert len(recovered['rows']) == 260
    assert recovered['rows'][:259] == completed
    assert recovered['rows'][259]['error_type'] == 'InterruptedAttempt'
    assert recovered['summary']['attempted'] == 260
    assert recovered['summary']['errors'] == 1
    assert recovered['summary']['completed'] == 259
    assert recovered['summary']['unattempted'] == 1
    assert recovered['provenance'] == snapshot['provenance']
    assert recovered['manifest_sha256'] == snapshot['manifest_sha256']
    assert json.loads(journal.lookup('a'*24, 'rules', 'EPS-GOLD-00260')[0]) == recovered['rows'][259]
    progress = json.loads((dashboard.directory / STATUS_FILE).read_text())
    assert progress['status'] == 'interrupted' and progress['summary']['attempted'] == 260
    assert data['modes']['rules']['attempted'] == (0 if historical else 260)
    assert data['ignored_reports'] == int(historical)
    before = path.read_bytes()
    dashboard.reports(RULES_STAGE)
    assert path.read_bytes() == before


def test_discovery_recovers_durable_result_missing_from_snapshot(dashboard, abandoned_run):
    from astraguard.eps_golden_catalog import RULES_STAGE, STATUS_FILE
    filename, journal, completed = abandoned_run
    snapshot = dashboard.report(filename)
    snapshot['rows'] = completed[:-1]
    (dashboard.directory / filename).write_text(json.dumps(snapshot))
    progress = dashboard.directory / STATUS_FILE
    progress.write_text(json.dumps({'run_id':'b'*24, 'status':'complete'}))
    dashboard.reports(RULES_STAGE)
    recovered = dashboard.report(filename)
    assert recovered['rows'][:259] == completed
    assert recovered['summary']['attempted'] == 260
    assert json.loads(progress.read_text()) == {'run_id':'b'*24, 'status':'complete'}


def test_reconciliation_repairs_progress_after_snapshot_was_saved(dashboard, abandoned_run):
    from astraguard.eps_golden_catalog import RULES_STAGE, STATUS_FILE
    filename, _, _ = abandoned_run
    progress_path = dashboard.directory / STATUS_FILE
    stale_progress = progress_path.read_bytes()
    dashboard.reports(RULES_STAGE)
    recovered_snapshot = (dashboard.directory / filename).read_bytes()
    # Model a crash after the report replacement but before progress replacement.
    progress_path.write_bytes(stale_progress)
    dashboard.reports(RULES_STAGE)
    progress = json.loads(progress_path.read_text())
    assert progress['status'] == 'interrupted'
    assert progress['summary']['attempted'] == 260
    assert (dashboard.directory / filename).read_bytes() == recovered_snapshot


def test_discovery_never_reconciles_an_active_workers_claims(dashboard, abandoned_run):
    from astraguard.eps_golden_catalog import RULES_STAGE, STATUS_FILE
    from astraguard.eps_golden_evaluation import evaluation_lock
    filename, journal, _ = abandoned_run
    original = (dashboard.directory / filename).read_bytes()
    progress = (dashboard.directory / STATUS_FILE).read_bytes()
    with evaluation_lock(dashboard.directory):
        data = dashboard.reports(RULES_STAGE)
    assert data['modes']['rules']['status'] == 'running'
    assert data['modes']['rules']['attempted'] == 259
    assert journal.lookup('a'*24, 'rules', 'EPS-GOLD-00260') == (None,)
    assert (dashboard.directory / filename).read_bytes() == original
    assert (dashboard.directory / STATUS_FILE).read_bytes() == progress


@pytest.mark.parametrize('artifact', ['models/eps_v2/models.pkl',
    'eps_guard_v/data/processed/raw.parquet', 'knowledge/eps/chunks.jsonl'])
@pytest.mark.parametrize('change', ['modified', 'missing'])
def test_discovery_excludes_reports_when_current_artifact_bytes_change(dashboard, artifact, change):
    from astraguard.eps_golden_catalog import RULES_STAGE
    artifact_path = dashboard.root / artifact
    artifact_path.parent.mkdir(parents=True)
    artifact_path.write_bytes(b'frozen artifact')
    manifest_path = dashboard.root / 'benchmarks' / (RULES_STAGE + '.json')
    manifest = json.loads(manifest_path.read_text())
    manifest['artifacts'] = {artifact:hashlib.sha256(b'frozen artifact').hexdigest()}
    manifest_path.write_text(json.dumps(manifest))
    dashboard.fixture_checksum = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    manifest_path.with_suffix('.sha256').write_text(dashboard.fixture_checksum)
    filename = report(dashboard)
    frozen_report = (dashboard.directory / filename).read_bytes()
    frozen_manifest = manifest_path.read_bytes()
    assert dashboard.reports(RULES_STAGE)['modes']['rules']['attempted'] == 1
    if change == 'modified':
        artifact_path.write_bytes(b'replaced artifact')
    else:
        artifact_path.unlink()
    data = dashboard.reports(RULES_STAGE)
    assert data['modes']['rules']['attempted'] == 0
    assert data['full_reports'] == [] and data['single_case_reports'] == []
    assert data['ignored_reports'] == 1
    assert artifact in data['artifact_error']
    assert dashboard.report(filename)['rows'][0]['task_success'] is True
    assert (dashboard.directory / filename).read_bytes() == frozen_report
    assert manifest_path.read_bytes() == frozen_manifest
    assert manifest_path.with_suffix('.sha256').read_text() == dashboard.fixture_checksum


@pytest.mark.parametrize('restart', [False, True])
def test_child_exit_before_handoff_is_terminal_even_with_live_parent(dashboard, monkeypatch, restart):
    import os
    import subprocess
    import sys
    from astraguard.eps_golden_dashboard import EvaluationRequest, GoldenDashboard, process_start
    from astraguard.eps_golden_catalog import RULES_STAGE
    spawn = subprocess.Popen

    def exit_before_handoff(command, **options):
        return spawn([sys.executable, '-B', '-c', 'raise SystemExit(7)'], **options)

    monkeypatch.setattr(subprocess, 'Popen', exit_before_handoff)
    started = dashboard.start(EvaluationRequest(manifest=RULES_STAGE, case_id='EPS-GOLD-00001'))
    identifier = started['evaluation_id']
    assert dashboard.children[identifier].wait(timeout=10) == 7
    # Also recover files created by the old handoff, whose parent remains alive.
    started.update(pid=os.getpid(), process_start=process_start(os.getpid()))
    dashboard.job_path(identifier).write_text(json.dumps(started))
    reader = GoldenDashboard(dashboard.root, dashboard.directory) if restart else dashboard
    result = reader.job(identifier)
    assert result['status'] == 'interrupted'
    assert result['error_type'] == 'InterruptedWorker'
    assert json.loads(dashboard.job_path(identifier).read_text())['status'] == 'interrupted'


def test_discovery_reconciles_starting_job_after_restart(dashboard):
    import os
    from astraguard.eps_golden_dashboard import process_start
    from astraguard.eps_golden_catalog import RULES_STAGE
    identifier = 'd'*32
    path = dashboard.job_path(identifier)
    path.write_text(json.dumps({'evaluation_id':identifier, 'status':'starting',
        'pid':os.getpid(), 'process_start':process_start(os.getpid())}))
    dashboard.reports(RULES_STAGE)
    assert json.loads(path.read_text())['status'] == 'interrupted'


def test_parent_preserves_completion_written_before_spawn_returns(dashboard, monkeypatch):
    import subprocess
    import sys
    from astraguard.eps_golden_dashboard import EvaluationRequest
    from astraguard.eps_golden_catalog import RULES_STAGE
    spawn = subprocess.Popen
    script = '''
import json, sys
from pathlib import Path
path = Path(sys.argv[1])
job = json.loads(path.read_text())
job.update(status='complete', report='eps_golden_run_' + 'a'*24 + '.json')
path.write_text(json.dumps(job))
'''
    def complete_before_return(command, **options):
        identifier = command[command.index('--worker') + 1]
        child = spawn([sys.executable, '-B', '-c', script, str(dashboard.job_path(identifier))], **options)
        assert child.wait(timeout=10) == 0
        return child

    monkeypatch.setattr(subprocess, 'Popen', complete_before_return)
    started = dashboard.start(EvaluationRequest(manifest=RULES_STAGE, case_id='EPS-GOLD-00001'))
    result = dashboard.job(started['evaluation_id'])
    assert result['status'] == 'complete'
    assert result['report'] == 'eps_golden_run_' + 'a'*24 + '.json'


def test_initial_handoff_keeps_inherited_lock_and_private_environment(dashboard, monkeypatch):
    import os
    import select
    import subprocess
    import sys
    from astraguard.eps_golden_dashboard import EvaluationRequest, GoldenDashboard
    from astraguard.eps_golden_catalog import RULES_STAGE
    from astraguard.eps_golden_evaluation import evaluation_lock
    spawn = subprocess.Popen
    script = '''
import os, sys
os.fstat(int(sys.argv[1]))
assert os.environ['LANGSMITH_TRACING'] == 'false'
assert os.environ['LANGCHAIN_TRACING_V2'] == 'false'
assert os.environ['OMP_NUM_THREADS'] == '1'
assert os.environ['OPENBLAS_NUM_THREADS'] == '1'
print('ready', flush=True)
sys.stdin.read()
'''
    def wait_for_handoff(command, **options):
        fd = command[command.index('--lock-fd') + 1]
        options.update(stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        return spawn([sys.executable, '-B', '-c', script, fd], **options)

    monkeypatch.setattr(subprocess, 'Popen', wait_for_handoff)
    before = dict(os.environ)
    started = dashboard.start(EvaluationRequest(manifest=RULES_STAGE, case_id='EPS-GOLD-00001'))
    child = dashboard.children[started['evaluation_id']]
    try:
        assert select.select([child.stdout], [], [], 10)[0]
        assert child.stdout.readline() == b'ready\n'
        assert dict(os.environ) == before
        with pytest.raises(RuntimeError, match='already running'):
            with evaluation_lock(dashboard.directory):
                pytest.fail('parent released the inherited worker lock')
        restarted = GoldenDashboard(dashboard.root, dashboard.directory)
        assert restarted.job(started['evaluation_id'])['status'] == 'starting'
        restarted.reports(RULES_STAGE)
        assert restarted.job(started['evaluation_id'])['status'] == 'starting'
    finally:
        child.communicate(timeout=10)
    assert dashboard.job(started['evaluation_id'])['status'] == 'interrupted'
