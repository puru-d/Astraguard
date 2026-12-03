import copy
import json
import pytest
from fastapi.testclient import TestClient
from astraguard.simulator import Scenario, Simulator, outside_envelope
from astraguard.schemas import InvestigationPlan
from astraguard.investigation import Tools, rules_plan, investigate
from astraguard.safety import validate_plan
from astraguard.detection import detect, frozen_flags, STUCK_WINDOW
from astraguard.service import IncidentService, Conflict
from astraguard.store import Store
from astraguard.config import ROOT

@pytest.fixture
def service(tmp_path):
    return IncidentService(Store(tmp_path / "test.sqlite"))

def test_timeline_flags_align_with_telemetry_and_wait_for_onset(service):
    public = service.create({"fault": "thermal_overheat", "seed": 101, "severity": 0.7, "noise": 1.0})
    flags = public["event"]["point_flags"]
    assert public["onset_s"] == 90
    assert len(flags) == len(public["telemetry"])
    assert not any(f for f, r in zip(flags, public["telemetry"]) if r["time_s"] < public["onset_s"])
    assert any(f for f, r in zip(flags, public["telemetry"]) if r["time_s"] >= public["onset_s"])

def test_frozen_flags_need_an_identical_window_not_a_noisy_one():
    frozen = [{"bus_temperature_c": 30.0} for _ in range(STUCK_WINDOW + 5)]
    flags = frozen_flags(frozen)
    assert not flags[:STUCK_WINDOW - 1].any()
    assert flags[STUCK_WINDOW - 1:].all()
    noisy = [{"bus_temperature_c": 30.0 + 0.1 * (i % 2)} for i in range(STUCK_WINDOW + 5)]
    assert not frozen_flags(noisy).any()

def test_missing_channel_telemetry_is_unknown_not_nominal(service):
    public = service.create({"fault": "voltage_sensor_dropout", "seed": 42, "severity": 0.7, "noise": 1.0})
    assert public["event"]["status"] == "unknown"
    assert public["event"]["status"] != "nominal"

def pending(service, fault="array_deployment"):
    incident = service.create({"fault": fault, "seed": 42})
    return service.investigate(incident["id"], "rules")

@pytest.mark.parametrize("fault", ["array_deployment", "attitude_misalignment", "payload_overload"])
def test_real_workflow_requires_approval_and_verifies_recovery(service, fault):
    record = pending(service, fault)
    assert record["status"] == "awaiting_approval"
    assert record["time_s"] == 180
    assert record["executions"] == []
    assert record["investigation"]["validation"]["valid"]
    command = {"plan_id": record["investigation"]["plan_id"], "state_version": record["state_version"], "decision": "approve", "operator": "test operator"}
    final = service.decide(record["id"], command)
    assert final["status"] == "recovered"
    assert final["time_s"] == 360
    assert final["outcome"]["stabilized"]
    assert not final["outcome"]["fault_repair_claimed"]
    assert len(final["executions"]) == 1
    with pytest.raises(Conflict):
        service.decide(record["id"], command)

def test_rejection_cannot_execute(service):
    record = pending(service)
    final = service.decide(record["id"], {"plan_id": record["investigation"]["plan_id"], "state_version": 1, "decision": "reject", "operator": "reviewer"})
    assert final["status"] == "rejected"
    assert final["time_s"] == 180 and not final["executions"]

def test_stale_plan_and_stale_state_blocked(service):
    record = pending(service)
    command = {"plan_id": "stale", "state_version": 1, "decision": "approve", "operator": "reviewer"}
    with pytest.raises(Conflict):
        service.decide(record["id"], command)
    command["plan_id"] = record["investigation"]["plan_id"]
    command["state_version"] = 0
    with pytest.raises(Conflict):
        service.decide(record["id"], command)
    assert not service.store.get(record["id"])["executions"]

def test_reinvestigation_supersedes_old_plan(service):
    old = pending(service)
    new = service.investigate(old["id"], "rules")
    assert old["investigation"]["plan_id"] != new["investigation"]["plan_id"]
    with pytest.raises(Conflict):
        service.decide(old["id"], {"plan_id": old["investigation"]["plan_id"], "state_version": 1, "decision": "approve", "operator": "reviewer"})

@pytest.mark.parametrize("fault,status", [("normal", "monitoring"), ("eclipse", "monitoring"), ("ambiguous", "escalated")])
def test_normal_and_ambiguous_do_not_execute(service, fault, status):
    record = pending(service, fault)
    assert record["status"] == status
    assert record["investigation"]["plan"]["actions"] == []
    assert not record["executions"]

@pytest.mark.parametrize("fault", ["thermal_overheat", "thermal_cold_soak", "thermal_sensor_stuck", "voltage_sag", "voltage_overvoltage", "voltage_sensor_dropout"])
def test_thermal_and_voltage_faults_escalate_without_actions(service, fault):
    record = pending(service, fault)
    assert record["status"] == "escalated"
    assert record["investigation"]["plan"]["diagnosis"] == "unknown"
    assert record["investigation"]["plan"]["escalation_required"]
    assert record["investigation"]["plan"]["actions"] == []
    assert not record["executions"]

@pytest.mark.parametrize("fault", ["thermal_overheat", "thermal_cold_soak", "voltage_sag", "voltage_overvoltage", "voltage_sensor_dropout"])
def test_thermal_and_voltage_faults_leave_envelope_or_drop_samples(fault):
    for seed in range(1, 6):
        sim = Simulator(Scenario(fault=fault, seed=seed))
        sim.step(180)
        obs = sim.observe()
        breached = obs["bus_temperature_c"] is None or obs["battery_voltage_v"] is None or outside_envelope("bus_temperature_c", obs["bus_temperature_c"]) or outside_envelope("battery_voltage_v", obs["battery_voltage_v"])
        assert breached, (fault, seed)

def test_nominal_runs_stay_inside_envelope():
    for seed in range(1, 21):
        sim = Simulator(Scenario(fault="normal", seed=seed))
        sim.step(180)
        obs = sim.observe()
        assert not outside_envelope("bus_temperature_c", obs["bus_temperature_c"]), seed
        assert not outside_envelope("battery_voltage_v", obs["battery_voltage_v"]), seed

@pytest.mark.parametrize("fault", ["thermal_overheat", "thermal_cold_soak", "voltage_sag", "voltage_overvoltage"])
def test_detector_alerts_on_envelope_breach(fault):
    sim = Simulator(Scenario(fault=fault, seed=100))
    sim.step(180)
    assert detect(sim.history(120))["status"] == "anomaly"

def test_detector_quiet_on_nominal_envelope():
    sim = Simulator(Scenario(fault="normal", seed=100))
    sim.step(180)
    assert detect(sim.history(120))["status"] == "nominal"

def test_create_incident_accepts_new_faults(service):
    for fault in ["thermal_overheat", "thermal_cold_soak", "thermal_sensor_stuck", "voltage_sag", "voltage_overvoltage", "voltage_sensor_dropout"]:
        assert service.create({"fault": fault, "seed": 42})["telemetry"] is not None

def test_preview_does_not_mutate_state_or_rng():
    sim = Simulator(Scenario())
    sim.step(180)
    before = copy.deepcopy(sim)
    sim.preview(["reduce_payload"])
    assert sim.t == before.t and sim.payload_limit is None
    sim.step(1)
    before.step(1)
    assert sim.observe() == before.observe()

def test_agent_observation_contains_no_ground_truth():
    sim = Simulator(Scenario(fault="attitude_misalignment", seed=42))
    sim.step(180)
    tools = Tools(sim)
    output = json.dumps({"current": tools.telemetry(), "trends": tools.trends()})
    assert '"fault"' not in output and '"seed"' not in output and '"truth"' not in output

def test_safety_blocks_unretrieved_citation_and_inapplicable_command():
    sim = Simulator(Scenario())
    sim.step(180)
    plan = rules_plan(Tools(sim))
    assert not validate_plan(plan, sim.observe(), set())["valid"]
    plan.actions = ["safe_sun_pointing"]
    plan.procedure_ids = ["PROC-ATT-001"]
    result = validate_plan(plan, sim.observe(), {"PROC-ATT-001"})
    assert not result["valid"] and any("S07" in v for v in result["violations"])

def test_schema_rejects_unknown_commands():
    from pydantic import ValidationError
    sim = Simulator(Scenario()); sim.step(180)
    p = rules_plan(Tools(sim)).model_dump()
    p["actions"] = ["disable_all_safety"]
    with pytest.raises(ValidationError):
        InvestigationPlan.model_validate(p)

def test_operator_name_cannot_be_blank():
    from pydantic import ValidationError
    from astraguard.schemas import DecisionRequest
    with pytest.raises(ValidationError):
        DecisionRequest(plan_id="test", state_version=1, decision="approve", operator="   ")

def test_record_persists_and_replays_identically(service):
    record = pending(service)
    second = IncidentService(Store(service.store.path))
    assert second.public(second.store.get(record["id"]))["telemetry"] == record["telemetry"]

def test_live_mode_without_key_fails_explicitly(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    sim = Simulator(Scenario()); sim.step(180)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        investigate(sim, {}, "deepagents")

def test_api_routes_and_validation(tmp_path, monkeypatch):
    from astraguard import api
    monkeypatch.setattr(api, "service", IncidentService(Store(tmp_path / "api.sqlite")))
    client = TestClient(api.app)
    assert client.get("/").status_code == 200
    assert client.get("/api/health").json()["simulation_only"]
    assert client.post("/api/incidents", json={"fault": "invalid"}).status_code == 422
    created = client.post("/api/incidents", json={"fault": "payload_overload"}).json()
    result = client.post(f"/api/incidents/{created['id']}/investigate", json={"mode": "rules"}).json()
    assert result["status"] == "awaiting_approval"
    assert client.get("/api/incidents/not-found").status_code == 404
    assert len(client.get("/api/procedures").json()) == 8

def test_corpus_action_coverage_and_actual_retrieval():
    from astraguard.knowledge import search
    for query, pid in [("Solar array deployment low generation reduce payload", "PROC-SA-001"), ("Safe sun pointing correction high angle", "PROC-ATT-001"), ("Payload overload load shedding", "PROC-LOAD-001")]:
        assert pid in {d["procedure_id"] for d in search(query, 8)}

@pytest.fixture
def esa(tmp_path):
    from astraguard.esa_replay import EsaReplayService
    return EsaReplayService(Store(tmp_path / "esa.sqlite"))

def test_esa_anomaly_replay_flags_and_waits_for_review(esa):
    record = esa.create("anomaly_anomaly")
    assert record["detection"]["flagged_minutes"] > 0
    assert record["detection"]["matches_published_predicted"]
    assert record["review"]["citations"], "review must cite retrieved references"
    assert all(c["use"] for c in record["review"]["citations"])
    assert any("minutes before the labelled event start" in s for s in record["review"]["review_steps"])
    known = {r["id"] for r in json.loads((ROOT / "knowledge/esa_references.json").read_text())}
    assert {c["id"] for c in record["review"]["citations"]} <= known

def test_esa_nominal_replay_is_not_flagged_and_has_no_review(esa):
    record = esa.create("nominal_1")
    assert record["status"] == "nominal"
    assert record["detection"]["flagged_minutes"] == 0
    assert record["review"] is None
    with pytest.raises(Conflict):
        esa.decide(record["id"], {"plan_id": "x", "state_version": 1, "decision": "approve", "operator": "panel"})

def test_esa_review_needs_matching_plan_and_is_single_use(esa):
    record = esa.create("anomaly_anomaly")
    plan_id = record["review"]["plan_id"]
    with pytest.raises(Conflict):
        esa.decide(record["id"], {"plan_id": "stale", "state_version": 1, "decision": "approve", "operator": "panel"})
    done = esa.decide(record["id"], {"plan_id": plan_id, "state_version": 1, "decision": "reject", "operator": "panel"})
    assert done["status"] == "review_rejected" and done["state_version"] == 2
    with pytest.raises(Conflict):
        esa.decide(record["id"], {"plan_id": plan_id, "state_version": 2, "decision": "approve", "operator": "panel"})

def test_esa_unknown_scenario_is_rejected(esa):
    with pytest.raises(KeyError):
        esa.create("../secrets")

def test_esa_api_routes(tmp_path, monkeypatch):
    from astraguard import api
    from astraguard.esa_replay import EsaReplayService
    monkeypatch.setattr(api, "esa_service", EsaReplayService(Store(tmp_path / "esa_api.sqlite")))
    client = TestClient(api.app)
    assert client.post("/api/esa/replays", json={"scenario_id": "../secrets"}).status_code == 404
    created = client.post("/api/esa/replays", json={"scenario_id": "anomaly_anomaly"}).json()
    assert client.get(f"/api/esa/replays/{created['id']}").json()["status"] == "awaiting_review"
    decided = client.post(f"/api/esa/replays/{created['id']}/decision", json={"plan_id": created["review"]["plan_id"], "state_version": 1, "decision": "approve", "operator": "panel"}).json()
    assert decided["status"] == "review_approved"
    assert client.get("/api/esa/replays/missing").status_code == 404

def test_esa_holdout_manifest_is_frozen_and_metrics_route_serves_it(monkeypatch, tmp_path):
    import hashlib
    from astraguard import api
    manifest = ROOT / "benchmarks/esa_mission1_holdout_v2.json"
    assert hashlib.sha256(manifest.read_bytes()).hexdigest() == manifest.with_suffix(".sha256").read_text().strip()
    results = tmp_path / "esa_results.json"
    results.write_text(json.dumps({"model": {"thresholds": {"0.40": {"f1": 0.9}}}}))
    monkeypatch.setattr(api, "REPORT_DIR", tmp_path)
    assert TestClient(api.app).get("/api/esa/metrics").json()["model"]["thresholds"]["0.40"]["f1"] == 0.9
    (tmp_path / "esa_unshuffled_run.json").write_text(json.dumps({"champion": {"name": "Random Forest"}}))
    assert TestClient(api.app).get("/api/esa/metrics").json()["unshuffled_colab_run"]["champion"]["name"] == "Random Forest"
    (tmp_path / "esa_strategy_comparison.json").write_text(json.dumps({"fixed_threshold": 0.4}))
    assert TestClient(api.app).get("/api/esa/metrics").json()["strategy_comparison"]["fixed_threshold"] == 0.4
    results.unlink()
    assert TestClient(api.app).get("/api/esa/metrics").status_code == 404
