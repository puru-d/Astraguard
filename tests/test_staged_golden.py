import hashlib
import json
from collections import Counter
from contextlib import closing

import pytest

from astraguard.config import ROOT
from astraguard.golden_catalog import (
    COMPARISON_STAGE, COMPARISON_STATUS, EXPANDED, EXPANDED_GROUPS, EXPANDED_VIEWS, ORIGINAL_V2, RULES_STAGE,
)
from scripts import build_500, evaluate_staged
from scripts.evaluate_golden import load_manifest

BENCHMARKS = ROOT / "benchmarks"


def read(name):
    return json.loads((BENCHMARKS / name).read_text())


def test_stratification_uniqueness_and_unchanged_references():
    combined = read(EXPANDED)
    assert len(combined["cases"]) == 582 and combined["status"] == "ready"
    by_id = {row["case_id"]: row for row in combined["cases"]}
    assert len(by_id) == 582
    old = read(ORIGINAL_V2)["cases"] + read("golden_battery_development_v1.json")["cases"]
    for case in old:
        assert by_id[case["case_id"]]["expected"] == case["expected"]
        assert by_id[case["case_id"]]["config"] == case["config"]
    first, comparison = [read(name)["cases"] for name in (RULES_STAGE, COMPARISON_STAGE)]
    assert Counter(case["scenario_class"] for case in first) == dict.fromkeys(EXPANDED_GROUPS, 50)
    assert Counter(case["scenario_class"] for case in comparison) == {
        group: 13 if i < 4 else 12 for i, group in enumerate(EXPANDED_GROUPS)
    }
    assert len({build_500.family(case["config"]) for case in first + comparison}) == 500
    assert len({case["config"]["seed"] for case in combined["cases"]}) == 582
    parent_hash = hashlib.sha256((BENCHMARKS / EXPANDED).read_bytes()).hexdigest()
    for filename in (RULES_STAGE, COMPARISON_STAGE, *EXPANDED_VIEWS):
        view = read(filename)
        assert view["parent_manifest_sha256"] == parent_hash
        assert all(by_id[case["case_id"]] == case for case in view["cases"])
    for filename, group in EXPANDED_VIEWS.items():
        assert read(filename)["cases"] == [row for row in combined["cases"] if row["scenario_class"] == group]
    counts = Counter((s["stage"], s["group"], s["tier"]) for s in read(build_500.COVERAGE)["strata"])
    assert len(counts) == 48
    for stratum in read(build_500.COVERAGE)["strata"]:
        stage, group, tier = (stratum[k] for k in ("stage", "group", "tier"))
        expected = 30 if tier == "routine" else 10
        if stage == "comparison":
            expected = (7 if EXPANDED_GROUPS.index(group) < 4 else 6) if tier == "routine" else 3
        assert stratum["count"] == expected


def test_builder_reproduces_manifests_with_existing_outputs():
    manifests, coverage = build_500.build()
    for filename, value in {**manifests, build_500.COVERAGE: coverage}.items():
        assert (BENCHMARKS / filename).read_text() == build_500.encode(value)


@pytest.fixture(scope="module")
def case():
    return load_manifest(BENCHMARKS / COMPARISON_STAGE).cases[0]


def test_paid_resume_retains_accepted_failed_and_crashed_attempts(tmp_path, monkeypatch, case):
    invoked = []
    def fake_run(case, seconds, mode):
        invoked.append(mode)
        if mode == "deepagents":
            raise RuntimeError("crash after claim")
        return {"case_id": case.case_id, "error_type": "test_provider_error", "task_success": False}

    monkeypatch.setattr(evaluate_staged, "run_case", fake_run)
    path = tmp_path / "journal.sqlite"
    with closing(evaluate_staged.open_journal(path)) as db:
        evaluate_staged.trial(db, "first", case, 180, "rag")
        with pytest.raises(RuntimeError):
            evaluate_staged.trial(db, "first", case, 180, "deepagents")
    with closing(evaluate_staged.open_journal(path)) as db:
        assert evaluate_staged.trial(db, "first", case, 180, "rag")["error_type"] == "test_provider_error"
        assert evaluate_staged.trial(db, "first", case, 180, "deepagents")["error_type"] == "InterruptedAttempt"
        evaluate_staged.trial(db, "changed_identity", case, 180, "rag")
    assert invoked == ["rag", "deepagents", "rag"]


def test_quota_blocks_unattempted_pairs_and_progress_is_scoped(tmp_path, monkeypatch, case):
    from astraguard.golden_dashboard import GoldenDashboard

    monkeypatch.setattr(evaluate_staged, "probe", lambda model: "credit_balance_exhausted")
    monkeypatch.setattr(evaluate_staged, "trial", lambda *args: pytest.fail("A blocked comparison attempted a trial"))
    modes = {"rules": {case.case_id: {"error_type": None, "task_success": True}}, "rag": {}, "deepagents": {}}
    path = BENCHMARKS / COMPARISON_STAGE
    evaluate_staged.run_paid(None, tmp_path, path, None, {}, "test", "test-model", modes)
    progress = json.loads((tmp_path / COMPARISON_STATUS).read_text())
    assert progress["paid_status"] == "blocked" and progress["matched_attempts"] == 0
    assert progress["modes"]["rag"]["attempted"] == progress["modes"]["rag"]["errors"] == 0
    assert progress["modes"]["deepagents"]["attempted"] == 0
    dashboard = GoldenDashboard(report_dir=tmp_path)
    try:
        assert dashboard.comparison_progress(EXPANDED) == progress
        assert dashboard.comparison_progress(COMPARISON_STAGE) == progress
        assert dashboard.comparison_progress(ORIGINAL_V2) is None
    finally:
        dashboard.shutdown()
