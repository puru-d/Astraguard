import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from astraguard.battery import discharge_summary
from astraguard.config import ROOT
from astraguard.detection import detect
from astraguard.golden import GoldenManifest, ScenarioConfig
from astraguard.golden_dashboard import GoldenDashboard, EvaluationRequest
from astraguard.investigation import Tools, investigate, live_plan
from astraguard.safety import validate_plan
from astraguard.simulator import Scenario, Simulator
from scripts.evaluate_golden import load_manifest, run_case, summarize, atomic_report

BATTERY = ROOT / "benchmarks/golden_battery_development_v1.json"
RESERVED = ROOT / "benchmarks/golden_battery_confirmation_candidates_v1.json"


def sample(capacity=750, fault="battery_degradation", **kwargs):
    sim = Simulator(Scenario(fault=fault, battery_capacity_wh=capacity, noise=0, **kwargs))
    sim.step(180)
    return sim


@pytest.mark.parametrize("capacity,ratio", [(1500, 1), (750, 2), (450, 1500/450)])
def test_capacity_and_observed_energy_balance(capacity, ratio):
    sim = sample(capacity)
    summary = discharge_summary(sim.history(61))
    assert summary["valid_window"] and summary["discharging"]
    assert summary["discharge_ratio"] == pytest.approx(ratio, abs=0.001)
    assert summary["status"] == ("consistent" if capacity == 1500 else "excess_discharge")
    # Capacity is pre-existing: it also affects the initial sunlight charging rate.
    healthy = sample(1500)
    assert sim.samples[0]["battery_soc_pct"] >= healthy.samples[0]["battery_soc_pct"]
    assert [r["solar_input_w"] for r in sim.history(61)] == [r["solar_input_w"] for r in healthy.history(61)]


def test_nominal_battery_during_eclipse_is_normal_and_low_soc_is_not_degradation():
    plan = investigate(sample(1500, fault="eclipse"), {}, "rules")["plan"]
    assert plan["diagnosis"] == "normal" and not plan["actions"] and not plan["escalation_required"]
    low = sample(1500, fault="eclipse", initial_soc=20)
    plan = investigate(low, {}, "rules")["plan"]
    assert plan["diagnosis"] == "unknown" and plan["escalation_required"] and not plan["actions"]


@pytest.mark.parametrize("sensor", ["battery_soc_pct", "solar_input_w", "payload_power_w"])
def test_missing_power_evidence_never_crashes_detector_or_commands(sensor):
    sim = sample(missing=(sensor,))
    assert not discharge_summary(sim.history(61))["valid_window"]
    event = detect(sim.history(120))
    result = investigate(sim, event, "rules")
    assert result["plan"]["diagnosis"] == "unknown"
    assert result["plan"]["escalation_required"] and result["plan"]["actions"] == []
    assert result["validation"]["valid"]


def test_single_historical_missing_or_invalid_sample_blocks_diagnosis():
    for missing in (True, False):
        sim = sample()
        if missing:
            sim.samples[-30]["payload_power_w"] = None
        else:
            sim.samples[-30]["sensor_validity"]["payload_power_w"] = False
        assert not discharge_summary(sim.history(61))["valid_window"]
        assert investigate(sim, {}, "rules")["plan"]["diagnosis"] == "unknown"


def test_inconsistent_clipped_short_and_gapped_windows_are_not_degradation():
    sim = sample()
    rows = sim.history(61)
    inconsistent = copy.deepcopy(rows)
    for row in inconsistent:
        row["battery_soc_pct"] = 78
    assert discharge_summary(inconsistent)["status"] == "inconsistent_evidence"
    for changed in (rows[:-1], copy.deepcopy(rows), copy.deepcopy(rows)):
        if len(changed) == 61:
            changed[20]["time_s"] += 2
        assert not discharge_summary(changed)["valid_window"]
    clipped = copy.deepcopy(rows)
    clipped[0]["battery_soc_pct"] = 100
    assert not discharge_summary(clipped)["valid_window"]


def test_battery_safety_blocks_commands_and_monitoring():
    sim = sample()
    result = investigate(sim, {}, "rules")
    from astraguard.schemas import InvestigationPlan
    plan = InvestigationPlan.model_validate(result["plan"])
    assert plan.diagnosis == "battery_degradation" and not plan.actions and plan.escalation_required
    assert "PROC-BAT-002" in plan.procedure_ids
    plan.escalation_required = False
    assert not validate_plan(plan, sim.observe(), {"PROC-BAT-002"})["valid"]
    plan.escalation_required = True
    plan.actions = ["reduce_payload"]
    assert not validate_plan(plan, sim.observe(), {"PROC-BAT-002"})["valid"]


def test_no_hidden_capacity_in_observations_or_rules_trace():
    sim = sample(450)
    result = investigate(sim, {}, "rules")
    serialized = json.dumps({"observation": sim.observe(), "trace": result["trace"]})
    for private in ('"fault"', '"seed"', '"battery_capacity_wh"', '"expected"'):
        assert private not in serialized
    assert '"nominal_capacity_wh": 1500' in serialized


def test_rag_gets_same_observed_summary_without_provider_call(monkeypatch):
    import sys
    from astraguard.schemas import InvestigationPlan
    sim = sample()
    rules = investigate(sim, {}, "rules")
    capture = {}
    class FakeModel:
        def __init__(self, **kwargs):
            pass
        def with_structured_output(self, *args, **kwargs):
            return self
        def invoke(self, messages):
            capture.update(json.loads(messages[1][1]))
            return {"parsed": InvestigationPlan.model_validate(rules["plan"]), "raw": SimpleNamespace(usage_metadata={})}
    monkeypatch.setitem(sys.modules, "langchain_openai", SimpleNamespace(ChatOpenAI=FakeModel))
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    live_plan(Tools(sim), {}, "rag")
    assert capture["trends"]["battery_discharge"] == Tools(sim).trends()["battery_discharge"]
    assert '"battery_capacity_wh"' not in json.dumps(capture)


def test_deepagents_trend_tool_uses_same_evidence(monkeypatch):
    import sys
    import deepagents
    from astraguard.schemas import InvestigationPlan
    sim = sample()
    capture = {}
    plan = InvestigationPlan.model_validate(investigate(sim, {}, "rules")["plan"])
    def fake_agent(**kwargs):
        tool = next(t for t in kwargs["tools"] if t.name == "get_telemetry_trends")
        capture.update(tool.invoke({"window_s": 120}))
        return SimpleNamespace(invoke=lambda *a, **k: {"structured_response": plan, "messages": []})
    monkeypatch.setattr(deepagents, "create_deep_agent", fake_agent)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    live_plan(Tools(sim), {}, "deepagents")
    assert capture["battery_discharge"] == Tools(sim).trends()["battery_discharge"]


def test_reserved_cases_are_never_run_and_seeds_are_disjoint(monkeypatch):
    dev = load_manifest(BATTERY, allow_draft=True)
    # Parse labels only; never simulate or score these reserved configurations.
    reserved = GoldenManifest.model_validate_json(RESERVED.read_text())
    assert len(dev.cases) == len(reserved.cases) == 12
    assert reserved.partition == "confirmation_candidate" and reserved.status == "draft"
    assert {c.config.seed for c in dev.cases}.isdisjoint(c.config.seed for c in reserved.cases)
    def family(case):
        config = case.config.model_dump(exclude={"seed", "noise"})
        return json.dumps(config, sort_keys=True)
    assert {family(c) for c in dev.cases}.isdisjoint(family(c) for c in reserved.cases)
    assert {c.config.seed for c in dev.cases}.isdisjoint(range(50))
    from scripts import evaluate_golden
    monkeypatch.setattr(evaluate_golden, "Simulator", lambda *a: pytest.fail("Reserved cases must not be simulated"))
    with pytest.raises(ValueError, match="reserved"):
        load_manifest(RESERVED, allow_draft=True)


def test_trend_evidence_gate_and_no_recovery_denominator(tmp_path):
    manifest = load_manifest(BATTERY, allow_draft=True)
    case = manifest.cases[0]
    row = run_case(case, 180, "rules")
    assert row["battery_discharge"]["discharge_ratio"] >= 1.5
    assert all(c["passed"] for c in row["evidence_checks"])
    assert row["checks"]["diagnosis_correct"] and not row["executed"]
    assert summarize([row])["recovery_success_rate"] is None
    data = manifest.model_dump()
    data["cases"][0]["expected"]["evidence"][2]["value"] = 99
    path = tmp_path / "contradictory.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="reference evidence"):
        load_manifest(path, allow_draft=True)


def test_manifest_selection_cannot_mix_aggregates_or_open_reserved_cases(tmp_path):
    manager = GoldenDashboard(report_dir=tmp_path)
    try:
        catalog = manager.catalog(BATTERY.name)
        assert len(catalog["cases"]) == 12
        assert len(manager.catalog("golden_development_v2.json")["cases"]) == 70
        assert {BATTERY.name, "golden_development_v1.json", "golden_development_v2.json"}.issubset(m["id"] for m in catalog["manifests"])
        for invalid in (RESERVED.name, "../.env", "unknown.json"):
            with pytest.raises(ValueError, match="reserved"):
                manager.catalog(invalid)
        with pytest.raises(KeyError):
            manager.start(EvaluationRequest(manifest=BATTERY.name, case_id="golden-demo-001", allow_draft=True))
        original = json.loads((ROOT / "reports/golden_development_rules_v1.json").read_text())
        atomic_report(tmp_path / "golden_original.json", original)
        assert all(g["latest_full_set"] is None for g in manager.reports(BATTERY.name)["groups"])
    finally:
        manager.shutdown()


def test_capacity_and_missing_sensor_config_validation():
    for payload in ({"battery_capacity_wh": 0}, {"missing": ["secret_sensor"]}):
        with pytest.raises(ValidationError):
            ScenarioConfig.model_validate(payload)
