"""Retry resolutions are browsable without hiding first-pass history."""
import copy
import json

from bs4 import BeautifulSoup
import pytest

from test_golden_suite import suite_env, run_suite
from test_golden_reports import request


@pytest.fixture
def resolved(suite_env, monkeypatch):
    from astraguard import eps_golden_evaluation as evaluation
    from scripts.retry_eps_errors import resolution
    from scripts.build_eps_golden import atomic_json
    original_trial = evaluation.run_case
    def trial(case, mode, profile):
        row = original_trial(case, mode, profile)
        if mode == 'rag' and case.case_id == 'EPS-GOLD-00001':
            row.update(error_type='RateLimitError', task_success=False)
        return row
    monkeypatch.setattr(evaluation, 'run_case', trial)
    base = run_suite(suite_env, paid=True)
    retry = copy.deepcopy(base['reports']['rag'])
    retry.update(run_id='f'*24, scope='retry', retry_of=base['reports']['rag']['run_id'],
                 planned_case_ids=['EPS-GOLD-00001'])
    retry['provenance']['provider']['model'] = 'retry-model'
    retry['rows'] = [copy.deepcopy(retry['rows'][0])]
    retry['rows'][0].update(error_type=None, task_success=True, failure_reasons=[])
    retry['summary'] = evaluation.mode_status(retry['rows'], retry['planned_case_ids'])
    atomic_json(suite_env.directory / ('eps_golden_run_' + retry['run_id'] + '.json'), retry)
    value = resolution(base, {'rag':retry}, suite_env.directory)
    from astraguard.golden_resolution import read_resolution
    read_resolution(suite_env.directory, value['filename'])
    return suite_env, base, value


def test_evaluation_selects_resolution_without_changing_first_pass(resolved):
    store, base, value = resolved
    before = (store.directory / base['filename']).read_bytes()
    data = store.reports(base['manifest'])
    assert data['modes']['rag']['errors'] == 0
    assert data['modes']['rag']['passed'] == 1
    assert data['resolution_reports'][0]['filename'] == value['filename']
    assert data['result_basis'] == 'latest_attempt_resolution'
    assert data['first_pass_summary']['errors'] == 1
    assert (store.directory / base['filename']).read_bytes() == before


def test_saved_runs_include_resolved_cases_and_model_lineage(resolved):
    store, base, value = resolved
    listing = request('/api/golden/reporting/runs?manifest=' + base['manifest']).json()
    entry = next(run for run in listing['runs'] if run['filename'] == value['filename'])
    assert entry['scope'] == 'resolution' and entry['summary']['errors'] == 0
    assert entry['summary']['planned'] == 6
    root = '/api/golden/reporting/resolutions/' + value['filename']
    response = request(root)
    assert response.status_code == 200
    data = response.json()
    assert len(data['cases']) == 6
    row = next(row for row in data['cases'] if row['case_key'] == 'EPS-GOLD-00001:rag')
    assert row['status'] == 'passed' and row['source_model'] == 'retry-model'
    detail = request(root + '/cases/EPS-GOLD-00001?mode=rag')
    assert detail.status_code == 200 and 'retry-model' in detail.text
    assert request(root + '/cases/EPS-GOLD-99999?mode=rag').status_code == 404
    assert request(root + '/cases/EPS-GOLD-00001?mode=invalid').status_code == 404


def test_resolution_downloads_are_read_only_and_standalone(resolved, monkeypatch):
    store, base, value = resolved
    from astraguard import eps_golden_evaluation as evaluation
    monkeypatch.setattr(evaluation, 'run_case', lambda *args: pytest.fail('Browsing must not execute'))
    path = store.directory / value['filename']
    before = path.read_bytes()
    root = '/api/golden/reporting/resolutions/' + value['filename']
    assert request(root + '/json').content == before
    response = request(root + '/html?download=true')
    assert response.status_code == 200
    assert 'attachment' in response.headers['content-disposition']
    soup = BeautifulSoup(response.text, 'html.parser')
    assert len(soup.select('details.report-case')) == 6
    assert 'retry-model' in soup.get_text() and 'not a fresh same-model benchmark' in soup.get_text()
    assert not soup.select('script, iframe, img, link[rel=stylesheet]')
    assert path.read_bytes() == before


@pytest.mark.parametrize('mutation', ['totals', 'lineage', 'duplicate', 'passed_replacement'])
def test_forged_resolution_is_not_selected(resolved, mutation):
    store, base, value = resolved
    if mutation == 'totals':
        value['summary']['passed'] += 1
    elif mutation == 'lineage':
        value['selected_results'][0]['source_model'] = 'forged-model'
    elif mutation == 'duplicate':
        value['selected_results'].append(value['selected_results'][0])
    else:
        value['retry_reports']['rag']['rows'].append(copy.deepcopy(base['reports']['rag']['rows'][1]))
    (store.directory / value['filename']).write_text(json.dumps(value))
    root = '/api/golden/reporting/resolutions/' + value['filename']
    assert request(root).status_code == 422
    assert not store.reports(base['manifest']).get('resolution_reports')


def test_resolution_reader_rejects_symlinks_and_path_traversal(resolved):
    store, base, value = resolved
    from astraguard.golden_resolution import read_resolution
    with pytest.raises(ValueError):
        read_resolution(store.directory, '../.env')
    path = store.directory / value['filename']
    path.rename(path.with_suffix('.original'))
    path.symlink_to(path.with_suffix('.original'))
    with pytest.raises(ValueError):
        read_resolution(store.directory, value['filename'])
