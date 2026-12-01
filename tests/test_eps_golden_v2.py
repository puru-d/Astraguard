"""The active suite excludes unknown references, never inconvenient model answers."""
import json
import shutil
import pytest

from astraguard.config import ROOT
from astraguard.eps_golden import GoldenManifest, load_manifest, score_response
from test_eps_golden import event, panel_reference, panel_result


def test_default_catalog_contains_only_385_known_reference_cases():
    from astraguard.eps_golden_catalog import ALL_STAGE, RULES_STAGE, COMPARISON_STAGE
    from astraguard.eps_golden_dashboard import GoldenDashboard
    dashboard = GoldenDashboard()
    all_cases = dashboard.cases(ALL_STAGE)['cases']
    rules = dashboard.cases(RULES_STAGE)['cases']
    paired = dashboard.cases(COMPARISON_STAGE)['cases']
    assert len(all_cases) == 385
    assert len(rules) == 308 and len(paired) == 77
    assert all('unknown' not in c['expected']['diagnoses'] for c in all_cases)
    assert {c['case_id'] for c in rules}.isdisjoint(c['case_id'] for c in paired)
    assert sorted(rules + paired, key=lambda c: c['case_id']) == all_cases
    assert {m['name'] for m in dashboard.cases(ALL_STAGE)['manifests']} == {ALL_STAGE}
    with pytest.raises(ValueError, match='Unknown EPS golden manifest'):
        dashboard.cases('eps_golden_development_v1')


def test_active_manifest_validation_rejects_unknown_reference():
    from astraguard.eps_golden_catalog import ALL_STAGE
    value = load_manifest(ROOT / 'benchmarks' / (ALL_STAGE + '.json')).model_dump()
    value['cases'][0]['expected']['diagnoses'] = ['unknown']
    with pytest.raises(ValueError, match='unknown'):
        GoldenManifest.model_validate(value)


def test_active_build_needs_only_active_definitions_and_preserves_all_cases(tmp_path):
    from scripts import build_eps_golden as builder
    from astraguard.eps_golden_catalog import ALL_STAGE
    (tmp_path / 'benchmarks').mkdir()
    for filename in (ALL_STAGE + '.json', ALL_STAGE + '.sha256', 'eps_golden_coverage_v2.json'):
        shutil.copy2(ROOT / 'benchmarks' / filename, tmp_path / 'benchmarks' / filename)
    source = tmp_path / 'benchmarks' / (ALL_STAGE + '.json')
    before = source.read_bytes()
    manifest, coverage = builder.build_active(tmp_path)
    second, second_coverage = builder.build_active(tmp_path)
    assert manifest.model_dump() == second.model_dump() and coverage == second_coverage
    original = json.loads(before)['cases']
    assert [c.model_dump() for c in manifest.cases] == original
    assert manifest.version == 2 and len(manifest.cases) == 385
    assert coverage['excluded_count'] == 115
    assert coverage['stage_counts'] == {'rules': 308, 'paired': 77}
    excluded = {c['case_id'] for c in coverage['excluded_cases']}
    assert len(excluded) == 115
    assert excluded.isdisjoint(c.case_id for c in manifest.cases)
    assert source.read_bytes() == before


def test_active_build_refuses_modified_canonical_definitions(tmp_path):
    from scripts.build_eps_golden import build_active
    from astraguard.eps_golden_catalog import ALL_STAGE
    (tmp_path / 'benchmarks').mkdir()
    for suffix in ('.json', '.sha256'):
        shutil.copy2(ROOT / 'benchmarks' / (ALL_STAGE + suffix), tmp_path / 'benchmarks' / (ALL_STAGE + suffix))
    path = tmp_path / 'benchmarks' / (ALL_STAGE + '.json')
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError, match='checksum'):
        build_active(tmp_path)


def test_candidate_generation_no_longer_reintroduces_unknown_references(monkeypatch):
    from scripts.build_eps_golden import build
    from astraguard.eps_backend import EPSReplay
    monkeypatch.setattr(EPSReplay, 'detect', lambda *a: pytest.fail('Reference consulted detector'))
    manifest, coverage = build(rules_count=13, paired_count=0, max_candidates=100)
    assert coverage['complete'] and len(manifest.cases) == 13
    assert all('unknown' not in c.expected.diagnoses for c in manifest.cases)


def test_unexpected_unknown_model_answer_remains_a_scored_failure():
    result = panel_result()
    result['plan']['diagnosis'] = 'unknown'
    scored = score_response(panel_reference(), event(), result, 'mitigated')
    assert scored['task_success'] is False
    assert 'diagnosis_correct' in scored['failure_reasons']


def test_removed_suite_cannot_start_a_new_evaluation(tmp_path, monkeypatch):
    from astraguard import eps_golden_evaluation as evaluator
    from astraguard.eps_golden_dashboard import EvaluationRequest, GoldenDashboard
    monkeypatch.setattr(evaluator, 'preflight', lambda *a: pytest.fail('Contacted provider'))
    monkeypatch.setattr(evaluator, 'validate_dependencies', lambda *a: pytest.fail('Archive reached evaluation'))
    with pytest.raises(ValueError, match='Unknown EPS golden manifest'):
        evaluator.evaluate('eps_golden_paired_v1', mode='rag', paid=True, directory=tmp_path)
    with pytest.raises(ValueError, match='Unknown EPS golden manifest'):
        GoldenDashboard(ROOT, tmp_path).start(EvaluationRequest(
            manifest='eps_golden_paired_v1', case_id='EPS-GOLD-00005'))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize('has_target', [True, False])
def test_missing_target_label_distinguishes_required_from_inapplicable(has_target):
    from astraguard.golden_reports import case_html
    reference = {'expected': {'targets': ['px_voltage_v'] if has_target else []}}
    row = {'task_success': False, 'investigation': {'plan': {'target_channel': None, 'actions': []}}}
    html = case_html('EPS-GOLD-00001', reference, row)
    expected = 'Missing required target' if has_target else 'Not applicable — no target required'
    assert expected in html
    assert 'Cost unavailable' in html
    assert '<td>Unknown</td>' not in html


def test_missing_plan_and_unattempted_result_are_not_valid_no_target():
    from astraguard.golden_reports import case_html
    reference = {'expected': {'targets': []}}
    assert 'Not recorded' in case_html('EPS-GOLD-00001', reference, {'task_success': False})
    html = case_html('EPS-GOLD-00001', reference, None)
    assert '<td>Not attempted</td>' in html


def test_historical_unknown_diagnosis_is_not_confused_with_missing_fields():
    from astraguard.golden_reports import case_html
    reference = {'expected': {'diagnoses': ['unknown'], 'targets': []}}
    row = {'task_success': True, 'investigation': {'plan': {'diagnosis': 'unknown', 'target_channel': None}}}
    html = case_html('EPS-GOLD-00011', reference, row)
    assert 'Insufficient evidence — escalation expected' in html
    assert 'Unknown — insufficient evidence' in html


def test_new_catalog_and_view_test_do_not_reuse_archived_results(tmp_path, monkeypatch):
    from astraguard import eps_golden_dashboard as module
    from test_golden_reports import request
    monkeypatch.setattr(module, 'dashboard', module.GoldenDashboard(ROOT, tmp_path))
    default = request('/api/golden/cases').json()
    assert default['manifest'] == 'eps_golden_development_v2'
    assert len(default['cases']) == 385
    summary = request('/api/golden/reports').json()
    assert summary['planned'] == 385
    assert all(mode['attempted'] == 0 for mode in summary['modes'].values())
    assert request('/api/golden/reporting/runs?manifest=eps_golden_paired_v2').json()['runs'] == []
    assert request('/api/golden/reporting/tests/eps_golden_rules_v2/EPS-GOLD-00007').status_code == 404
    retained = request('/api/golden/reporting/tests/eps_golden_rules_v2/EPS-GOLD-00001')
    assert retained.status_code == 200 and 'Not attempted' in retained.text
    archived = request('/api/golden/reporting/tests/eps_golden_rules_v1/EPS-GOLD-00007')
    assert archived.status_code == 422


def test_removed_suite_reports_cannot_be_browsed_or_exported(tmp_path, monkeypatch):
    from test_golden_reports import request
    from test_eps_golden_dashboard import report
    from astraguard import eps_golden_dashboard as module
    store = module.GoldenDashboard(ROOT, tmp_path)
    store.fixture_checksum = '0' * 64
    name = report(store, manifest='eps_golden_paired_v1')
    path = tmp_path / name
    before = path.read_bytes()
    monkeypatch.setattr(module, 'dashboard', store)
    base = '/api/golden/reporting/runs/' + name
    for suffix in ('', '/json', '/html?download=true'):
        assert request(base + suffix).status_code == 422
    assert request('/api/golden/reporting/runs?manifest=eps_golden_paired_v1').status_code == 422
    assert path.read_bytes() == before


def test_both_ui_selectors_only_offer_supported_active_suites():
    from bs4 import BeautifulSoup
    from test_golden_reports import request
    page = request('/')
    assert page.status_code == 200
    soup = BeautifulSoup(page.text, 'html.parser')
    for selector in ('golden-manifest', 'report-manifest'):
        assert {option['value'] for option in soup.select(f'#{selector} option')} == {'eps_golden_development_v2'}


def test_new_report_exports_keep_unexpected_unknown_answers_as_failures(tmp_path, monkeypatch):
    from bs4 import BeautifulSoup
    from astraguard import eps_golden_dashboard as module
    from test_golden_reports import request
    from test_eps_golden_dashboard import report
    store = module.GoldenDashboard(ROOT, tmp_path)
    _, store.fixture_checksum = store.manifest('eps_golden_rules_v2')
    name = report(store, scope='single', rows=[{
        'case_id': 'EPS-GOLD-00001', 'task_success': False, 'error_type': None,
        'failure_reasons': ['diagnosis_correct'],
        'investigation': {'plan': {'diagnosis': 'unknown', 'target_channel': None},
                         'token_usage': {'input_tokens': 0, 'output_tokens': 0}}}])
    before = (tmp_path / name).read_bytes()
    monkeypatch.setattr(module, 'dashboard', store)
    base = '/api/golden/reporting/runs/' + name
    overview = request(base).json()
    assert overview['manifest'] == 'eps_golden_rules_v2'
    assert overview['summary']['attempted'] == 1 and overview['summary']['failed'] == 1
    assert overview['cases'][0]['diagnosis'] == 'unknown'
    assert request(base + '/json').content == before
    html = request(base + '/html?download=true')
    assert html.status_code == 200
    soup = BeautifulSoup(html.text, 'html.parser')
    assert len(soup.select('details.report-case')) == 1
    assert 'Unknown — insufficient evidence' in soup.get_text()
    assert 'Missing required target' in soup.get_text()
    assert (tmp_path / name).read_bytes() == before
