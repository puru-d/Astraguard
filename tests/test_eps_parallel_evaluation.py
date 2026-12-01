"""Bounded concurrent real journal work without duplicated provider attempts."""
import json
import os
import threading

import pytest

from test_golden_suite import suite_env


def test_process_workers_execute_real_cases_in_isolated_pids(suite_env, monkeypatch):
    from astraguard import eps_golden_evaluation as evaluator
    from scripts.build_eps_golden import build, atomic_json
    manifest, _ = build(rules_count=2, paired_count=0, max_candidates=50)
    path = evaluator.manifest_path('eps_golden_development_v2')
    value = manifest.model_dump()
    value['name'] = 'eps_golden_development_v2'
    atomic_json(path, value)
    import hashlib
    path.with_suffix('.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest())
    report = evaluator.evaluate('eps_golden_development_v2', workers=2, executor='process',
                                directory=suite_env.directory)
    assert report['status'] == 'complete'
    assert report['summary']['attempted'] == 2 and report['summary']['errors'] == 0
    assert all(row['execution_pid'] != os.getpid() for row in report['rows'])
    assert len({row['execution_pid'] for row in report['rows']}) == 2


def test_parallel_cases_overlap_and_resume_without_resubmission(suite_env, monkeypatch):
    from astraguard import eps_golden_evaluation as evaluator
    original = evaluator.run_case
    barrier = threading.Barrier(2, timeout=5)
    def trial(case, mode, profile):
        barrier.wait()
        return original(case, mode, profile)
    monkeypatch.setattr(evaluator, 'run_case', trial)
    report = evaluator.evaluate('eps_golden_development_v2', workers=2,
                                directory=suite_env.directory)
    assert report['status'] == 'complete'
    assert report['summary']['attempted'] == 2 and report['summary']['errors'] == 0
    assert {row['case_id'] for row in report['rows']} == {'EPS-GOLD-00001', 'EPS-GOLD-00002'}
    monkeypatch.setattr(evaluator, 'run_case', lambda *args: pytest.fail('Repeated completed trial'))
    resumed = evaluator.evaluate('eps_golden_development_v2', workers=2,
                                 directory=suite_env.directory)
    assert resumed['run_id'] == report['run_id']
    assert resumed['rows'] == report['rows']


@pytest.mark.parametrize('workers', [0, -1, 17, True, 1.5])
def test_parallel_worker_limit_is_validated_before_work(suite_env, workers):
    from astraguard import eps_golden_evaluation as evaluator
    with pytest.raises(ValueError, match='workers'):
        evaluator.evaluate('eps_golden_development_v2', workers=workers,
                           directory=suite_env.directory)
    assert not suite_env.directory.exists()


def test_parallel_blocker_drains_claimed_work_and_keeps_saved_rows(suite_env, monkeypatch):
    from astraguard import eps_golden_evaluation as evaluator
    original = evaluator.run_case
    barrier = threading.Barrier(2, timeout=5)
    def trial(case, mode, profile):
        barrier.wait()
        if case.case_id == 'EPS-GOLD-00001':
            error = PermissionError('private-provider-detail')
            error.status_code = 403
            raise error
        return original(case, mode, profile)
    monkeypatch.setattr(evaluator, 'run_case', trial)
    report = evaluator.evaluate('eps_golden_development_v2', mode='rag', paid=True,
                                workers=2, directory=suite_env.directory)
    assert report['status'] == 'blocked'
    assert report['summary']['attempted'] == 2
    assert report['summary']['errors'] == 1
    assert report['blocker'] == 'PermissionError'
    assert 'private-provider-detail' not in json.dumps(report)
    saved = json.loads((suite_env.directory / ('eps_golden_run_' + report['run_id'] + '.json')).read_text())
    assert saved['rows'] == report['rows']
