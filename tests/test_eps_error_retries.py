"""Offline checks for error-only retries and immutable first-pass lineage."""
import copy
import hashlib
import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest


def row(case_id, *, error=None, passed=False, tokens=(2, 1)):
    return {'case_id':case_id, 'mode':'rag', 'error_type':error,
            'task_success':passed, 'investigation_success':passed,
            'failure_reasons':['execution_error'] if error else [] if passed else ['diagnosis_correct'],
            'investigation':{'token_usage':{'input_tokens':tokens[0], 'output_tokens':tokens[1]}}}


def base_suite(rows):
    return {'filename':'eps_golden_suite_' + 'a'*24 + '.json', 'suite_id':'a'*24,
            'manifest':'eps_golden_development_v2', 'manifest_sha256':'b'*64,
            'status':'complete', 'review_status':'pending',
            'profile':{'retrieval_method':'lexical', 'allow_retrieval_fallback':False},
            'planned_case_ids':[r['case_id'] for r in rows], 'references':{},
            'summary':{'attempted':len(rows)},
            'reports':{'rag':{'run_id':'original', 'mode':'rag', 'rows':rows,
                'planned_case_ids':[r['case_id'] for r in rows],
                'provenance':{'provider':{'model':'original-model'}}}}}


def test_selects_only_execution_errors_skipping_passes_and_reference_failures():
    from scripts.retry_eps_errors import error_case_ids
    rows = [row('passed', passed=True), row('reference-failed'), row('errored', error='RateLimitError')]
    assert error_case_ids({'rows':rows}) == ['errored']


def test_resolution_replaces_only_errors_and_preserves_original_objects_and_bytes(tmp_path):
    from scripts.retry_eps_errors import resolve_rows, resolution
    original = [row('passed', passed=True), row('reference-failed'), row('errored', error='RateLimitError', tokens=(None, None))]
    base = base_suite(original)
    before = copy.deepcopy(base)
    original_path = tmp_path / base['filename']
    original_path.write_text(json.dumps(base))
    original_bytes = original_path.read_bytes()
    replacement = row('errored', passed=True, tokens=(7, 3))
    retry = {'run_id':'retry-model-run', 'provenance':{'provider':{'model':'retry-model'}}, 'rows':[replacement]}
    value = resolution(base, {'rag':retry}, tmp_path)
    assert [r['result']['case_id'] for r in value['selected_results']] == ['passed', 'reference-failed', 'errored']
    assert value['summary']['passed'] == 2 and value['summary']['failed'] == 1
    assert value['summary']['token_usage'] == {'input_tokens':11, 'output_tokens':5}
    assert value['all_attempts_summary']['attempted'] == 4
    assert value['all_attempts_summary']['token_usage'] == {'input_tokens':11, 'output_tokens':5}
    assert value['all_attempts_summary']['usage_unknown_trials'] == 1
    assert value['selected_results'][-1]['source_model'] == 'retry-model'
    assert value['selected_results'][0]['source_model'] == 'original-model'
    assert base == before and original_path.read_bytes() == original_bytes
    for case_id in ('passed', 'reference-failed', 'absent'):
        with pytest.raises(ValueError, match='execution error'):
            resolve_rows(original, [row(case_id, passed=True)])


def test_failed_retry_is_latest_result_but_all_attempt_usage_includes_first_error(tmp_path):
    from scripts.retry_eps_errors import resolution
    base = base_suite([row('errored', error='RateLimitError', tokens=(5, 2))])
    retry = {'run_id':'retry', 'provenance':{'provider':{'model':'retry-model'}},
             'rows':[row('errored', error='TimeoutError', tokens=(7, 3))]}
    value = resolution(base, {'rag':retry}, tmp_path)
    assert value['status'] == 'completed_with_execution_errors'
    assert value['summary']['token_usage'] == {'input_tokens':7, 'output_tokens':3}
    assert value['all_attempts_summary']['token_usage'] == {'input_tokens':12, 'output_tokens':5}
    assert value['total_actual_attempts'] == 2
    assert value['selected_results'][0]['result']['error_type'] == 'TimeoutError'


def test_no_error_cli_writes_resolution_without_submitting_retries(tmp_path, monkeypatch, capsys):
    from scripts import retry_eps_errors as retry
    base = base_suite([row('passed', passed=True), row('reference-failed')])
    monkeypatch.setattr(retry, 'ROOT', tmp_path)
    monkeypatch.setattr(retry, 'read_suite', lambda *args: base)
    monkeypatch.setattr(retry, 'load_manifest', lambda *args: SimpleNamespace(cases=[]))
    monkeypatch.setattr(retry.evaluation, 'evaluation_lock', lambda *args: nullcontext())
    monkeypatch.setattr(retry.evaluation, 'validate_dependencies', lambda *args: None)
    monkeypatch.setattr(retry, 'resolution_html', lambda value: '<html>resolution</html>')
    monkeypatch.setattr(retry, 'retry_mode', lambda *args: pytest.fail('No execution errors to retry'))
    monkeypatch.setattr(retry.evaluation, 'preflight', lambda *args: pytest.fail('No provider probe needed'))
    monkeypatch.setattr(retry.sys, 'argv', ['retry_eps_errors', base['filename'], '--paid'])
    retry.main()
    output = json.loads(capsys.readouterr().out)
    saved = tmp_path / 'reports' / output['filename']
    assert saved.is_file() and saved.with_suffix('.html').is_file()
    assert output['retry_attempted'] == 0 and output['summary']['attempted'] == 2


def test_retry_report_records_driver_hash_and_model_specific_identity(tmp_path, monkeypatch):
    from scripts import retry_eps_errors as retry
    base = base_suite([row('errored', error='RateLimitError')])
    original = base['reports']['rag']
    profile = retry.evaluation.EvaluationProfile()
    monkeypatch.setattr(retry.evaluation, 'preflight', lambda *args: (_ for _ in ()).throw(PermissionError()))
    identities = []
    for model in ('model-a', 'model-b'):
        monkeypatch.setattr(retry.evaluation, 'provenance', lambda *args, m=model: {'provider':{'model':m}})
        report = retry.retry_mode(base, original, SimpleNamespace(cases=[]), profile, tmp_path, 8)
        identities.append(report['run_id'])
        assert report['execution']['driver_sha256'] == hashlib.sha256(retry.Path(retry.__file__).read_bytes()).hexdigest()
        assert report['status'] == 'blocked'
    assert identities[0] != identities[1]
    with pytest.raises(ValueError, match='workers'):
        retry.retry_mode(base, original, SimpleNamespace(cases=[]), profile, tmp_path, 9)
