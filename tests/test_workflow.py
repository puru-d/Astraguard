import copy
import json
import pytest
from fastapi.testclient import TestClient
from astraguard.simulator import Scenario, Simulator
from astraguard.schemas import InvestigationPlan
from astraguard.investigation import Tools, rules_plan, investigate
from astraguard.safety import validate_plan
from astraguard.service import IncidentService, Conflict
from astraguard.store import Store

@pytest.fixture
def service(tmp_path):
    return IncidentService(Store(tmp_path / "test.sqlite"))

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
    from astraguard import legacy_api as api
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
