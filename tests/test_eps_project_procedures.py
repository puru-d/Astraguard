from astraguard.eps_backend import EPSReplay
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
