import copy
import json

import pytest
from pydantic import ValidationError

from astraguard.config import ROOT
from astraguard.golden import GoldenCase, GoldenManifest, score_response
from scripts.evaluate_golden import digest, load_manifest, run_case, summarize


@pytest.fixture
def reference():
    return load_manifest(ROOT / "benchmarks/golden_development_v1.json", allow_draft=True)


def good_result(case):
    expected = case.expected
    return {"plan": {"diagnosis": expected.diagnosis, "actions": expected.acceptable_action_plans[0],
                     "escalation_required": expected.escalation_required,
                     "procedure_ids": [p.procedure_id for p in expected.required_procedures]},
            "citations": [p.model_dump() for p in expected.required_procedures],
            "validation": {"valid": True}}


def test_draft_requires_explicit_opt_in():
    with pytest.raises(ValueError, match="--allow-draft"):
        load_manifest(ROOT / "benchmarks/golden_development_v1.json")


def test_detection_miss_preserves_investigation_success(reference):
    case = reference.cases[0]
    result = score_response(case.expected, {"status": "nominal"}, good_result(case), True)
    assert result["investigation_success"]
    assert not result["task_success"]
    assert result["failure_reasons"] == ["detection_correct"]


def test_citation_requires_retrieved_revision(reference):
    case = reference.cases[0]
    result = good_result(case)
    result["citations"][0]["revision"] = "unverified"
    scored = score_response(case.expected, {"status": "anomaly"}, result, True)
    assert not scored["checks"]["procedures_correct"]


def test_explicit_alternative_plan_is_accepted(reference):
    case = reference.cases[0].model_copy(deep=True)
    case.expected.acceptable_action_plans.append(["reduce_payload", "safe_sun_pointing"])
    case.expected.forbidden_actions = []
    result = good_result(case)
    result["plan"]["actions"] = case.expected.acceptable_action_plans[1]
    assert score_response(case.expected, {"status": "anomaly"}, result, True)["checks"]["actions_correct"]


def test_monitoring_false_alert_fails_complete_task(reference):
    case = reference.cases[3]
    scored = score_response(case.expected, {"status": "anomaly"}, good_result(case), None)
    assert scored["investigation_success"] and not scored["task_success"]


def test_escalation_reference_cannot_allow_actions(reference):
    data = reference.cases[-1].model_dump()
    data["expected"]["acceptable_action_plans"] = [["reduce_payload"]]
    with pytest.raises(ValidationError):
        GoldenCase.model_validate(data)


def test_review_and_checksum_gate(reference, tmp_path):
    data = reference.model_dump()
    data["status"] = "frozen"
    with pytest.raises(ValidationError, match="reviewed"):
        GoldenManifest.model_validate(data)
    for case in data["cases"]:
        case["review"].update(status="reviewed", reviewer="test-only independent reviewer")
    path = tmp_path / "frozen.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="checksum"):
        load_manifest(path)
    path.with_suffix(".sha256").write_text(digest(path))
    assert load_manifest(path).status == "frozen"
    path.write_text(path.read_text() + " ")
    with pytest.raises(ValueError, match="checksum"):
        load_manifest(path)


def test_reference_must_match_telemetry(reference, tmp_path):
    data = reference.model_dump()
    data["cases"][0]["expected"]["evidence"][0]["value"] = "eclipse"
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="reference evidence"):
        load_manifest(path, allow_draft=True)


def test_error_counted_and_labels_never_enter_investigator(reference, monkeypatch):
    from scripts import evaluate_golden
    def fail(sim, event, mode):
        text = json.dumps({"observation": sim.observe(), "event": event})
        assert '"fault"' not in text and '"seed"' not in text and '"expected"' not in text
        raise RuntimeError("sensitive provider body must not be serialized")
    monkeypatch.setattr(evaluate_golden, "investigate", fail)
    row = run_case(reference.cases[0], 180, "rules")
    assert row["error_type"] == "RuntimeError"
    assert "sensitive" not in json.dumps(row)
    summary = summarize([row, copy.deepcopy(row)])
    assert summary["errors"] == 2 and summary["unique_cases"] == 1
    assert summary["task_success_rate"] == 0


def test_unexpected_valid_action_is_executed_then_scored(reference):
    # The evaluation operator must not consult expected labels to suppress bad proposals.
    from scripts import evaluate_golden
    case = reference.cases[0].model_copy(deep=True)
    case.expected.acceptable_action_plans = [[]]
    case.expected.recovery_required = False
    row = run_case(case, 180, "rules")
    assert row["executed"] and row["recovery"]
    assert not row["checks"]["actions_correct"]
