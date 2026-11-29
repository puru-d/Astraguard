import copy
import json
from collections import Counter

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from astraguard.config import ROOT
from astraguard.golden import GoldenManifest
from astraguard.golden_catalog import EXPANDED, ORIGINAL_V2, HISTORICAL_V1, FOCUSED_SETS, SCENARIO_GROUPS
from astraguard.golden_dashboard import GoldenDashboard
from scripts.evaluate_golden import load_manifest, atomic_report, summarize, summarize_by_class


@pytest.fixture(scope="module")
def expanded():
    return load_manifest(ROOT / "benchmarks" / ORIGINAL_V2)


def test_counts_original_examples_and_unreviewed_labels(expanded):
    assert expanded.status == "ready" and expanded.label_review_status == "draft"
    assert len(expanded.cases) == 70
    assert Counter(c.scenario_class for c in expanded.cases) == Counter({g: 10 for g in SCENARIO_GROUPS})
    original = load_manifest(ROOT / "benchmarks" / HISTORICAL_V1, allow_draft=True)
    by_id = {c.case_id: c for c in expanded.cases}
    for case in original.cases:
        assert by_id[case.case_id].model_dump(exclude={"scenario_class"}) == case.model_dump(exclude={"scenario_class"})
    assert all(c.review.status == "draft" and c.review.reviewer is None for c in expanded.cases)
    assert len({c.config.seed for c in expanded.cases}) == 70
    new = [c for c in expanded.cases if c.case_id not in {x.case_id for x in original.cases}]
    assert len(new) == 63
    assert all(70000 < c.config.seed < 70100 for c in new)


def test_focused_sets_share_reference_labels_and_case_ids(expanded):
    parent = {c.case_id: c for c in expanded.cases}
    union = set()
    for filename, (_, groups) in FOCUSED_SETS.items():
        focused = load_manifest(ROOT / "benchmarks" / filename)
        assert focused.status == "ready"
        assert len(focused.cases) == 10 * len(groups)
        assert all(c.scenario_class in groups for c in focused.cases)
        for case in focused.cases:
            assert case.model_dump() == parent[case.case_id].model_dump()
            assert case.case_id not in union
            union.add(case.case_id)
    assert union == set(parent)


def test_ready_is_not_frozen_or_human_review(expanded):
    data = expanded.model_dump()
    for partition in ("confirmation", "confirmation_candidate"):
        with pytest.raises(ValidationError, match="Ready is restricted"):
            GoldenManifest.model_validate({**data, "partition": partition})
    with pytest.raises(ValidationError, match="reviewed"):
        GoldenManifest.model_validate({**data, "status": "frozen"})


def test_ready_requires_valid_policy_and_stabilizing_reference(expanded, tmp_path):
    data = expanded.model_dump()
    case = copy.deepcopy(data["cases"][0])
    data["cases"] = [case]
    case["config"]["severity"] = 0.95
    path = tmp_path / "bad-ready.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="cannot stabilize"):
        load_manifest(path)
    case["config"]["severity"] = 0.7
    case["expected"].update(acceptable_action_plans=[["safe_sun_pointing"]], forbidden_actions=[],
                            required_procedures=[{"procedure_id":"PROC-ATT-001", "revision":"1"}])
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="violates declared policy"):
        load_manifest(path)


def test_subset_reference_tampering_and_parent_edits_rejected(tmp_path):
    parent_path = ROOT / "benchmarks" / ORIGINAL_V2
    filename = next(iter(FOCUSED_SETS))
    data = json.loads((ROOT / "benchmarks" / filename).read_text())
    (tmp_path / ORIGINAL_V2).write_bytes(parent_path.read_bytes())
    focused = tmp_path / filename
    data["cases"][0]["review"]["notes"] = "untracked edit"
    focused.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="match parent"):
        load_manifest(focused)
    (tmp_path / ORIGINAL_V2).write_text(parent_path.read_text() + " ")
    with pytest.raises(ValueError, match="parent checksum"):
        load_manifest(focused)


def test_builder_is_deterministic_and_never_invokes_investigator(monkeypatch):
    from scripts import evaluate_golden
    from scripts.build_ready_golden import build
    monkeypatch.setattr(evaluate_golden, "investigate", lambda *a: pytest.fail("Builder must never use model predictions"))
    built = build()
    for filename, manifest in built.items():
        assert json.dumps(manifest.model_dump(), indent=2) + "\n" == (ROOT / "benchmarks" / filename).read_text()


def test_ready_api_default_and_live_run_without_draft_opt_in(tmp_path, monkeypatch):
    from astraguard import api
    manager = GoldenDashboard(report_dir=tmp_path)
    monkeypatch.setattr(api, "golden", manager)
    with TestClient(api.app) as client:
        catalog = client.get("/api/golden/cases").json()
        assert catalog["manifest"] == EXPANDED
        assert catalog["dataset_status"] == "ready" and catalog["label_status"] == "draft"
        assert len(catalog["cases"]) == 582
        assert all("confirmation" not in m["id"] for m in catalog["manifests"])
        original = client.get("/api/golden/cases", params={"manifest":HISTORICAL_V1}).json()
        assert original["dataset_status"] == "draft" and len(original["cases"]) == 7
        assert client.post("/api/golden/evaluations", json={"manifest":HISTORICAL_V1,"case_id":"golden-demo-001"}).status_code == 422
        job = client.post("/api/golden/evaluations", json={"case_id":"golden-demo-001"})
        assert job.status_code == 202
        manager.pool.shutdown(wait=True)
        report = client.get("/api/golden/evaluations/" + job.json()["evaluation_id"]).json()
        assert report["dataset_status"] == "ready" and report["label_status"] == "draft"
        assert report["cases"][0]["review_status"] == "draft"
        assert report["cases"][0]["semantic_evidence_review"] == "pending_human_review"
        assert report["by_class"]["array_deployment"]["trials"] == 1
        assert all(g["latest_full_set"] is None for g in client.get("/api/golden/reports").json()["groups"])


def test_class_summaries_keep_errors_and_repeats_in_denominators():
    base = {"case_id":"a", "scenario_class":"array_deployment", "expected":{"recovery_required":True},
            "recovery":True, "error_type":None, "investigation_success":True, "task_success":True,
            "checks":{"diagnosis_correct":True}}
    failed = {**base, "error_type":"ProviderError", "recovery":None,
              "investigation_success":False,"task_success":False,"checks":{}}
    rows = [base, failed, {**base,"case_id":"b","scenario_class":"normal_sunlight"}]
    classes = summarize_by_class(rows)
    assert classes["array_deployment"]["trials"] == 2
    assert classes["array_deployment"]["unique_cases"] == 1
    assert classes["array_deployment"]["task_success_rate"] == 0.5
    assert classes["array_deployment"]["errors"] == 1
    assert sum(s["trials"] for s in classes.values()) == summarize(rows)["trials"]
