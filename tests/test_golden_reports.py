"""Saved reports stay accurate, safe to render, and downloadable without evaluation."""
import asyncio
import copy
import json

from bs4 import BeautifulSoup
import httpx
import pytest

from test_eps_golden_dashboard import dashboard, report
from astraguard.eps_golden_catalog import RULES_STAGE


@pytest.fixture
def saved(dashboard, monkeypatch):
    from astraguard import eps_golden_dashboard
    monkeypatch.setattr(eps_golden_dashboard, 'dashboard', dashboard)
    filename = report(dashboard)
    return dashboard, filename


def request(path):
    from astraguard.api import app
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://local') as client:
            return await client.get(path)
    return asyncio.run(run())


def route(filename, suffix=''):
    return '/api/golden/reporting/runs/' + filename + suffix


def test_download_json_preserves_original_file_bytes(saved):
    d, name = saved
    before = (d.directory / name).read_bytes()
    response = request(route(name, '/json'))
    assert response.status_code == 200
    assert response.content == before
    assert response.headers['content-type'].startswith('application/json')
    assert 'attachment' in response.headers['content-disposition']
    assert name in response.headers['content-disposition']


def test_html_is_standalone_readable_and_escapes_result_text(saved):
    d, name = saved
    value = json.loads((d.directory / name).read_text())
    value['rows'][0]['investigation']['plan'] = {'summary':'<img src=x onerror=alert(1)>', 'diagnosis':'panel_open_circuit'}
    (d.directory / name).write_text(json.dumps(value))
    response = request(route(name, '/html?download=true'))
    assert response.status_code == 200
    assert 'attachment' in response.headers['content-disposition']
    soup = BeautifulSoup(response.text, 'html.parser')
    assert soup.select_one('style')
    assert not soup.select('script, img, link[rel=stylesheet], iframe')
    text = soup.get_text(' ', strip=True)
    assert 'Expected' in text and 'Observed' in text
    assert 'panel_open_circuit' in text and 'EPS-GOLD-00001' in text
    assert '<img src=x onerror=alert(1)>' in text
    assert 'Human' in text and 'Cost unavailable' in text


def test_overview_distinguishes_failed_checks_errors_and_unattempted(saved):
    d, name = saved
    value = json.loads((d.directory / name).read_text())
    value['planned_case_ids'] = ['EPS-GOLD-00001','EPS-GOLD-00002','EPS-GOLD-00003','EPS-GOLD-00004']
    failed = copy.deepcopy(value['rows'][0])
    failed.update(case_id='EPS-GOLD-00002', task_success=False, failure_reasons=['diagnosis_correct'])
    error = {'case_id':'EPS-GOLD-00003','task_success':False,'error_type':'TimeoutError'}
    value['rows'].extend([failed,error])
    value['status'] = 'partial'
    (d.directory / name).write_text(json.dumps(value))
    response = request(route(name))
    assert response.status_code == 200
    data = response.json()
    assert {k:data['summary'][k] for k in ['planned','attempted','passed','failed','errors','unattempted']} == {
        'planned':4,'attempted':3,'passed':1,'failed':1,'errors':1,'unattempted':1}
    assert [row['status'] for row in data['cases']] == ['passed','failed','error','unattempted']
    assert data['summary']['task_success_rate'] == pytest.approx(1/3)
    assert data['summary']['usage_unknown_trials'] == 1
    assert all('trace' not in row and 'investigation' not in row for row in data['cases'])


def test_historical_runs_are_browsable_without_promoting_them(saved):
    d, name = saved
    report(d, run_id='b'*24, provenance={}, status='blocked', rows=[])
    before = {p.name:p.read_bytes() for p in d.directory.iterdir()}
    response = request('/api/golden/reporting/runs?manifest=' + RULES_STAGE)
    assert response.status_code == 200
    runs = {r['filename']:r for r in response.json()['runs']}
    assert runs[name]['compatibility'] == 'current'
    assert runs['eps_golden_run_'+'b'*24+'.json']['compatibility'] == 'historical'
    assert runs['eps_golden_run_'+'b'*24+'.json']['status'] == 'blocked'
    assert before == {p.name:p.read_bytes() for p in d.directory.iterdir()}


def test_mismatched_manifest_never_supplies_current_expected_labels(saved):
    d, name = saved
    report(d, manifest_sha256='0'*64)
    response = request(route(name, '/cases/EPS-GOLD-00001'))
    assert response.status_code == 200
    text = BeautifulSoup(response.text, 'html.parser').get_text(' ', strip=True)
    assert 'Reference unavailable' in text
    assert 'panel_open_circuit' not in text


def test_test_view_can_show_reference_before_any_run(saved):
    response = request('/api/golden/reporting/tests/' + RULES_STAGE + '/EPS-GOLD-00001')
    assert response.status_code == 200
    text = BeautifulSoup(response.text, 'html.parser').get_text(' ', strip=True)
    assert 'Not attempted' in text and 'panel_open_circuit' in text


def test_missing_case_and_report_fail_clearly(saved):
    _, name = saved
    assert request(route(name, '/cases/EPS-GOLD-99999')).status_code == 404
    assert request(route('eps_golden_run_'+'c'*24+'.json', '/json')).status_code == 404
    assert request(route('.env', '/json')).status_code == 422


def test_symlink_report_is_not_downloadable(saved):
    d, name = saved
    alias = 'eps_golden_run_'+'c'*24+'.json'
    (d.directory / alias).symlink_to(d.directory / name)
    assert request(route(alias, '/json')).status_code == 422


def test_duplicate_rows_are_rejected_instead_of_inflating_totals(saved):
    d, name = saved
    value = json.loads((d.directory / name).read_text())
    value['rows'] *= 2
    (d.directory / name).write_text(json.dumps(value))
    assert request(route(name)).status_code == 422


def test_one_broken_report_does_not_hide_valid_runs(saved):
    d, name = saved
    (d.directory / ('eps_golden_run_'+'c'*24+'.json')).write_text('{bad')
    response = request('/api/golden/reporting/runs?manifest=' + RULES_STAGE)
    assert response.status_code == 200
    assert response.json()['ignored_reports'] == 1
    assert [r['filename'] for r in response.json()['runs']] == [name]


def test_duplicate_planned_ids_cannot_inflate_unattempted_count(saved):
    d, name = saved
    value = json.loads((d.directory / name).read_text())
    value['planned_case_ids'] *= 2
    (d.directory / name).write_text(json.dumps(value))
    assert request(route(name)).status_code == 422
