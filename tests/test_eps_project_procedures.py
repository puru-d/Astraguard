import pytest

from astraguard import eps_golden, eps_golden_evaluation
from astraguard.eps_backend import EPSReplay
from astraguard.eps_golden import load_manifest
from astraguard.eps_golden_catalog import ALL_STAGE, manifest_path
from astraguard.eps_golden_evaluation import EvaluationProfile, run_case
from astraguard.eps_investigation import investigate
from astraguard.eps_library import project_procedures
from astraguard.eps_safety import validate_plan
from astraguard.eps_schemas import EPSPlan


def test_project_procedures_are_cited_without_granting_action_authority():
    replay = EPSReplay({
        "source_id": "TSURU_2021-04-20",
        "scenario": "open_circuit",
        "seed": 42,
        "initial_time_s": 1800,
    })
    event = replay.detect()
    result = investigate(replay, event)
    plan = EPSPlan.model_validate(result["plan"])
    citations = result["citations"]
    project_ids = set(plan.procedure_ids) & project_procedures().keys()
    assert project_ids
    assert "EPS-PANEL-OPEN-CIRCUIT" in plan.procedure_ids
    assert plan.actions == ["derate_panel"]
    assert result["validation"]["valid"]
    assert result["preview"]["ready"]

    project_citations = [c for c in citations if c["procedure_id"] in project_ids]
    assert project_citations
    plan.procedure_ids = sorted(project_ids)
    plan.evidence_ids = [c["chunk_id"] for c in project_citations]
    decision = validate_plan(plan, replay.observe(), project_citations, event)
    assert not decision["valid"]
    assert any(error.startswith("E11:") for error in decision["violations"])

    plan.actions = []
    assert validate_plan(plan, replay.observe(), project_citations, event)["valid"]
    assert not validate_plan(plan, replay.observe(), [], event)["valid"]


def test_extended_eclipse_escalates_without_an_action_target():
    manifest = load_manifest(manifest_path(ALL_STAGE))
    case = next(case for case in manifest.cases if case.case_id == "EPS-GOLD-00020")
    result = run_case(case, "rules", EvaluationProfile())
    plan = result["investigation"]["plan"]
    assert plan["diagnosis"] == "extended_eclipse"
    assert plan["escalation_required"] and plan["actions"] == []
    assert plan["target_channel"] is None
    assert result["task_success"], result["failure_reasons"]


def test_rules_batch_reports_a_mismatched_prefix_and_continues(monkeypatch, tmp_path):
    manifest = load_manifest(manifest_path(ALL_STAGE))
    eclipse = [case for case in manifest.cases if case.config.scenario == "extended_eclipse"]
    invalid, valid = eclipse[:2]
    invalid = invalid.model_copy(update={"input_sha256": "0" * 64})
    subset = manifest.model_copy(update={"cases": [invalid, valid]})
    monkeypatch.setattr(eps_golden_evaluation, "load_manifest", lambda _: subset)

    report = eps_golden_evaluation.evaluate(ALL_STAGE, directory=tmp_path)
    first, second = report["rows"]
    assert report["status"] == "complete"
    assert first["error_type"] == "ReplayPrefixMismatch"
    assert first["checks"] == {}
    assert second["task_success"], second["failure_reasons"]

    with pytest.raises(eps_golden.ReplayPrefixMismatch):
        eps_golden_evaluation.evaluate(ALL_STAGE, "rag", paid=True, directory=tmp_path)


def test_macos_prefix_variant_is_bound_to_case_and_platform(monkeypatch):
    reference = load_manifest(manifest_path(ALL_STAGE))
    approved = eps_golden.mac_prefixes(
        eps_golden.MAC_PREFIXES, eps_golden.MAC_PREFIXES.stat().st_mtime_ns
    )
    case = next(case for case in reference.cases if case.case_id in approved)
    observed = approved[case.case_id]["mac_sha256"]
    monkeypatch.setattr(eps_golden.sys, "platform", "linux")
    assert not eps_golden.matches_macos_prefix(case, observed)
    monkeypatch.setattr(eps_golden.sys, "platform", "darwin")
    monkeypatch.setattr(eps_golden.platform, "machine", lambda: "arm64")
    assert eps_golden.matches_macos_prefix(case, observed)
    assert not eps_golden.matches_macos_prefix(case, "0" * 64)
    assert not eps_golden.matches_macos_prefix(
        case.model_copy(update={"input_sha256": "0" * 64}), observed
    )
