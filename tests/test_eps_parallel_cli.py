"""Worker selection reaches evaluation through the suite and CLI entry points."""
import hashlib
import sys

import pytest

from test_eps_golden import case_dict


@pytest.mark.parametrize('arguments, expected_workers', [([], 1), (['--workers', '7'], 7)])
def test_staged_cli_forwards_workers(monkeypatch, arguments, expected_workers):
    from scripts import evaluate_eps_staged as cli

    calls = []

    def suite(profile, **kwargs):
        calls.append(kwargs)
        return {'filename': 'stub.json', 'status': 'complete', 'summary': {},
                'matched': {}, 'modes': {'rules': {'status': 'complete'}}}

    monkeypatch.setattr(cli, 'evaluate_suite', suite)
    monkeypatch.setattr(sys, 'argv', ['evaluate_eps_staged', *arguments])

    assert cli.main() == 0
    assert len(calls) == 1
    assert calls[0]['workers'] == expected_workers
    assert calls[0]['modes'] == ('rules',)


@pytest.mark.parametrize('arguments, expected_workers', [([], 1), (['--workers', '5'], 5)])
@pytest.mark.parametrize('case_id', [None, 'EPS-GOLD-00001'])
def test_golden_cli_forwards_workers_to_selected_route(
        monkeypatch, arguments, expected_workers, case_id):
    from scripts import evaluate_eps_golden as cli

    calls = []
    report = {'run_id': 'stub', 'status': 'complete', 'summary': {}, 'blocker': None}

    def suite(profile, **kwargs):
        calls.append(('suite', kwargs))
        return {'reports': {'rules': report}}

    def evaluator(name, mode, profile, **kwargs):
        calls.append(('evaluate', kwargs))
        return report

    monkeypatch.setattr(cli, 'evaluate_suite', suite)
    monkeypatch.setattr(cli, 'evaluate', evaluator)
    case_arguments = [] if case_id is None else ['--case-id', case_id]
    monkeypatch.setattr(sys, 'argv', ['evaluate_eps_golden', *arguments, *case_arguments])

    assert cli.main() == 0
    assert len(calls) == 1
    route, kwargs = calls[0]
    assert route == ('suite' if case_id is None else 'evaluate')
    assert kwargs['workers'] == expected_workers


@pytest.mark.parametrize('worker_options, expected_workers', [({}, 1), ({'workers': 6}, 6)])
@pytest.mark.parametrize('lock_held', [False, True])
def test_suite_propagates_workers_to_each_mode(
        tmp_path, monkeypatch, worker_options, expected_workers, lock_held):
    from astraguard import eps_golden_evaluation as evaluator, golden_suite
    from astraguard.eps_golden_catalog import ALL_STAGE
    from scripts.build_eps_golden import atomic_json

    manifest_path = tmp_path / (ALL_STAGE + '.json')
    atomic_json(manifest_path, {'name': ALL_STAGE, 'version': 2, 'stage': 'all',
                               'artifacts': {}, 'cases': [case_dict()]})
    manifest_path.with_suffix('.sha256').write_text(
        hashlib.sha256(manifest_path.read_bytes()).hexdigest())
    monkeypatch.setattr(evaluator, 'manifest_path', lambda name: manifest_path)
    monkeypatch.setattr(evaluator, 'validate_dependencies', lambda manifest: None)
    monkeypatch.setattr(evaluator, 'validate_case', lambda *args: None)
    monkeypatch.setattr(golden_suite, 'save_exports', lambda *args: None)
    calls = []

    def evaluate(name, mode, profile, **kwargs):
        calls.append((name, mode, kwargs))

    monkeypatch.setattr(evaluator, 'evaluate', evaluate)

    golden_suite.evaluate_suite(directory=tmp_path / 'output', paid=True,
                                lock_held=lock_held, **worker_options)

    assert [mode for _, mode, _ in calls] == ['rules', 'rag', 'deepagents']
    assert all(name == ALL_STAGE for name, _, _ in calls)
    assert [kwargs['workers'] for _, _, kwargs in calls] == [expected_workers] * 3
    assert all(kwargs['lock_held'] is True for _, _, kwargs in calls)
    assert all(kwargs['expected_run_id'] for _, _, kwargs in calls)
