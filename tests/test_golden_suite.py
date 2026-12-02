"""Combined coverage, checkpoints, conservative resume and standalone exports."""
import hashlib
import json

from bs4 import BeautifulSoup
import pytest

from test_eps_golden import case_dict, panel_result


@pytest.fixture
def suite_env(tmp_path, monkeypatch):
    from astraguard import eps_golden_evaluation as evaluator
    from astraguard import eps_golden_dashboard as dashboard
    from astraguard.eps_golden_catalog import ALL_STAGE
    from scripts.build_eps_golden import atomic_json
    cases = [case_dict(), {**case_dict(), 'case_id':'EPS-GOLD-00002',
                          'input_sha256':'c'*64, 'family_sha256':'d'*64, 'stage':'paired'}]
    path = tmp_path / 'benchmarks' / (ALL_STAGE + '.json')
    atomic_json(path, {'name':ALL_STAGE, 'version':2, 'stage':'all', 'artifacts':{}, 'cases':cases})
    path.with_suffix('.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest())
    monkeypatch.setattr(evaluator, 'manifest_path', lambda name: path)
    monkeypatch.setattr(evaluator, 'validate_dependencies', lambda manifest: None)
    monkeypatch.setattr(evaluator, 'validate_case', lambda *args: None)
    monkeypatch.setattr(evaluator, 'preflight', lambda *args: {'status':'verified'})
    def trial(case, mode, profile):
        return {'case_id':case.case_id, 'mode':mode, 'input_sha256':case.input_sha256,
                'task_success':mode == 'rules', 'error_type':None, 'outcome':'mitigated',
                'failure_reasons':[] if mode == 'rules' else ['diagnosis_correct'],
                'investigation':{**panel_result(), 'token_usage':{'input_tokens':2, 'output_tokens':1}}}
    monkeypatch.setattr(evaluator, 'run_case', trial)
    store = dashboard.GoldenDashboard(tmp_path, tmp_path / 'reports')
    monkeypatch.setattr(dashboard, 'dashboard', store)
    return store


def run_suite(store, **kwargs):
    from astraguard import golden_suite
    return golden_suite.evaluate_suite(directory=store.directory, **kwargs)


def test_suite_saves_all_modes_and_six_distinct_trials(suite_env):
    value = run_suite(suite_env, paid=True)
    assert value['status'] == 'complete'
    assert value['summary']['planned'] == 6
    assert value['summary']['attempted'] == 6
    assert value['summary']['passed'] == 2
    assert value['summary']['failed'] == 4
    assert value['matched']['rules'] == {'attempted':2, 'passed':2}
    assert value['summary']['token_usage'] == {'input_tokens':12, 'output_tokens':6}
    assert all(len(report['rows']) == 2 for report in value['reports'].values())
    path = suite_env.directory / value['filename']
    assert json.loads(path.read_text())['summary']['attempted'] == 6
    assert path.with_suffix('.html').is_file()


def test_completed_suite_resume_does_not_submit_any_trial(suite_env, monkeypatch):
    from astraguard import eps_golden_evaluation as evaluator
    original = run_suite(suite_env, paid=True)
    monkeypatch.setattr(evaluator, 'run_case', lambda *args: pytest.fail('Repeated completed trial'))
    monkeypatch.setattr(evaluator, 'preflight', lambda *args: pytest.fail('Repeated preflight'))
    resumed = run_suite(suite_env, paid=True)
    assert resumed['suite_id'] == original['suite_id']
    assert resumed['status'] == 'complete'
    assert resumed['reports'] == original['reports']


def test_single_mode_suite_has_explicit_pending_other_modes(suite_env):
    value = run_suite(suite_env, modes=('rules',))
    assert value['status'] == 'partial'
    assert value['summary']['planned'] == 6 and value['summary']['attempted'] == 2
    assert value['modes']['rag']['planned'] == 2 and value['modes']['rag']['attempted'] == 0
    assert value['matched']['rules']['attempted'] == 0


def test_all_modes_require_paid_authorization_before_saving(suite_env):
    with pytest.raises(ValueError, match='paid'):
        run_suite(suite_env)
    assert not suite_env.directory.exists()


def test_blocked_suite_keeps_completed_rules_and_missing_deep_cases(suite_env, monkeypatch):
    from astraguard import eps_golden_evaluation as evaluator
    monkeypatch.setattr(evaluator, 'preflight', lambda *args: (_ for _ in ()).throw(PermissionError('private')))
    value = run_suite(suite_env, paid=True)
    assert value['status'] == 'blocked'
    assert value['summary']['attempted'] == 2
    assert value['modes']['rag']['status'] == 'blocked'
    assert value['modes']['deepagents']['attempted'] == 0
    assert 'private' not in json.dumps(value)


def test_suite_checkpoint_contains_latest_case_before_next_submission(suite_env, monkeypatch):
    from astraguard import eps_golden_evaluation as evaluator
    original = evaluator.run_case
    def trial(case, mode, profile):
        if case.case_id == 'EPS-GOLD-00002':
            path = next(suite_env.directory.glob('eps_golden_suite_[0-9a-f]*.json'))
            saved = json.loads(path.read_text())
            assert saved['reports'][mode]['rows'][0]['case_id'] == 'EPS-GOLD-00001'
        return original(case, mode, profile)
    monkeypatch.setattr(evaluator, 'run_case', trial)
    run_suite(suite_env, paid=True)


def test_suite_downloads_and_case_details_are_read_only(suite_env, monkeypatch):
    from test_golden_reports import request
    from astraguard import eps_golden_evaluation as evaluator
    value = run_suite(suite_env, paid=True)
    monkeypatch.setattr(evaluator, 'run_case', lambda *args: pytest.fail('Browsing executed a trial'))
    path = suite_env.directory / value['filename']
    before = path.read_bytes()
    root = '/api/golden/reporting/suites/' + path.name
    assert request(root + '/json').content == before
    response = request(root + '/html?download=true')
    assert response.status_code == 200 and 'attachment' in response.headers['content-disposition']
    soup = BeautifulSoup(response.text, 'html.parser')
    assert len(soup.select('details.report-case')) == 6
    assert soup.select_one('style') and not soup.select('script, iframe, img, link[rel=stylesheet]')
    assert 'Actions' in soup.get_text() and 'Target' in soup.get_text()
    assert request(root + '/cases/EPS-GOLD-00001?mode=rag').status_code == 200
    assert request(root + '/cases/EPS-GOLD-99999?mode=rag').status_code == 404
    assert request('/api/golden/reporting/suites/.env/json').status_code == 422
    assert path.read_bytes() == before


def test_full_suite_request_validates_paid_use_and_single_case_scope(suite_env, monkeypatch):
    from astraguard.eps_golden_dashboard import EvaluationRequest
    import subprocess
    monkeypatch.setattr(subprocess, 'Popen', lambda *args, **kwargs: pytest.fail('Unauthorized spawn'))
    with pytest.raises(ValueError, match='paid'):
        suite_env.start(EvaluationRequest(manifest='eps_golden_development_v2', mode='all'))
    with pytest.raises(ValueError, match='single|case'):
        suite_env.start(EvaluationRequest(manifest='eps_golden_development_v2',
                                         case_id='EPS-GOLD-00001', mode='all', paid_confirmed=True))


def test_full_suite_worker_records_all_requested_modes(suite_env):
    import os
    from astraguard import eps_golden_dashboard as dashboard
    from scripts.build_eps_golden import atomic_json
    identifier = 'e' * 32
    atomic_json(suite_env.job_path(identifier), {'evaluation_id':identifier, 'status':'starting',
        'request':{'manifest':'eps_golden_development_v2', 'mode':'all', 'paid_confirmed':True}})
    with (suite_env.directory / '.eps_golden.lock').open('a+') as handle:
        dashboard.fcntl.flock(handle, dashboard.fcntl.LOCK_EX)
        dashboard.worker(identifier, os.dup(handle.fileno()))
    job = json.loads(suite_env.job_path(identifier).read_text())
    assert job['status'] == 'complete'
    assert job['summary']['attempted'] == 6
    assert {mode:counts['attempted'] for mode,counts in job['modes'].items()} == {
        'rules':2, 'rag':2, 'deepagents':2}
    assert job['report'].startswith('eps_golden_suite_')


def test_corrupt_complete_child_is_rejected_before_resume(suite_env):
    from astraguard import golden_suite
    value = run_suite(suite_env, paid=True)
    path = suite_env.directory / value['report_files']['rag']
    child = json.loads(path.read_text())
    child['rows'].pop()
    path.write_text(json.dumps(child))
    with pytest.raises(ValueError, match='Incomplete'):
        run_suite(suite_env, paid=True)
    assert golden_suite.read_suite(suite_env.directory,value['filename'])['summary']['attempted'] == 6


def test_interrupted_suite_recovers_journal_rows_without_provider_calls(suite_env, monkeypatch):
    from astraguard import golden_suite, eps_golden_evaluation as evaluator
    value = run_suite(suite_env, paid=True)
    child = value['reports']['deepagents']
    child['rows'].pop()
    child['status'] = 'running'
    child['summary'] = evaluator.mode_status(child['rows'], child['planned_case_ids'])
    value.update(golden_suite.suite_counts(value['reports'],value['planned_case_ids']))
    from scripts.build_eps_golden import atomic_json
    atomic_json(suite_env.directory / value['report_files']['deepagents'], child)
    atomic_json(suite_env.directory / value['filename'], value)
    monkeypatch.setattr(evaluator, 'run_case', lambda *args: pytest.fail('Recovery submitted a trial'))
    suite_env.reconcile_reports()
    saved = golden_suite.read_suite(suite_env.directory,value['filename'])
    assert saved['status'] == 'interrupted'
    assert saved['summary']['attempted'] == 6
    assert saved['modes']['deepagents']['status'] == 'interrupted'
    assert saved['updated_utc'] == value['updated_utc']


def test_single_mode_cli_saves_a_combined_suite_snapshot(suite_env, monkeypatch):
    import sys
    from scripts import evaluate_eps_golden as cli
    from astraguard import eps_golden_evaluation as evaluator
    monkeypatch.setattr(sys, 'argv', ['evaluate_eps_golden', '--mode', 'rules'])
    monkeypatch.setattr(cli, 'REPORT_DIR', suite_env.directory)
    original = evaluator.evaluate
    monkeypatch.setattr(cli, 'evaluate', lambda *args, **kwargs: original(
        *args, **{**kwargs, 'directory':suite_env.directory}))
    assert cli.main() == 0
    snapshots = list(suite_env.directory.glob('eps_golden_suite_[0-9a-f]*.json'))
    assert len(snapshots) == 1
    saved = json.loads(snapshots[0].read_text())
    assert saved['modes']['rules']['attempted'] == 2
    assert saved['modes']['rag']['attempted'] == 0


def test_source_change_between_modes_blocks_before_provider_calls(suite_env, monkeypatch):
    from astraguard import eps_golden_evaluation as evaluator
    original = evaluator.provenance
    changed = False
    def identity(profile, mode):
        value = original(profile, mode)
        value['source_sha256']['fixture-source.py'] = 'new' if changed else 'old'
        return value
    monkeypatch.setattr(evaluator, 'provenance', identity)
    monkeypatch.setattr(evaluator, 'preflight', lambda *args: pytest.fail('Provider called after source changed'))
    def progress(value):
        nonlocal changed
        if value['modes']['rules']['status'] == 'complete':
            changed = True
    value = run_suite(suite_env, paid=True, on_progress=progress)
    assert value['status'] == 'blocked'
    assert value['blocker'] == 'EvaluationSourceChanged'
    assert value['modes']['rules']['attempted'] == 2
    assert value['modes']['rag']['attempted'] == 0
