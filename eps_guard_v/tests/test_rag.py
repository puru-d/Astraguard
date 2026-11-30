import json
from types import SimpleNamespace

import pandas as pd
import pytest

from eps_guard.advisor import SOLUTION_SCHEMA, advise, generate_offline, validate_citations
from eps_guard.config import load_config
from eps_guard.context import orbit_context
from eps_guard.faults import load_catalogue
from eps_guard.kb import Retriever, _split, load_passages


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def retriever(cfg):
    return Retriever(load_passages(cfg))


def _incident(fault_type="panel_open_circuit", channel="py_voltage_v"):
    return {
        "incident_id": "INC9999", "orbit_id": "SAT_2021-06-11", "satellite": "SAT", "capture_status": "normal",
        "severity": "critical", "fault_type": fault_type, "fault_title": "Solar panel produces no power",
        "subsystem": "Solar array", "channel": channel, "channels": [channel], "fault_types": [fault_type],
        "start_t_min": 5.0, "end_t_min": 90.0, "confidence": 0.9, "confidence_label": "high",
        "likely_cause": "electrical fault in the panel string or its harness",
        "evidence": [{"check": "Face still illuminated", "verdict": "supports", "detail": "temperature swings",
                      "cause_hint": "electrical fault in the panel string or its harness"}],
        "recurrence": {"captures_with_same_fault": 2, "captures_of_satellite": 2},
        "summary": "Dead +Y panel.", "rag_query": "solar panel open circuit zero voltage while lit",
    }


ORBITS = pd.DataFrame([{"orbit_id": "SAT_2021-06-11", "is_ground_test": False, "suspect_reason": None,
                        "eclipse_frac": 0.33, "longest_eclipse_segment_min": 32.0,
                        "date": pd.Timestamp("2021-06-11")}] +
                      [{"orbit_id": f"O{k}", "is_ground_test": False, "suspect_reason": None,
                        "eclipse_frac": 0.3 + 0.01 * k, "longest_eclipse_segment_min": 30.0,
                        "date": pd.Timestamp("2021-03-01")} for k in range(10)])


def test_every_fault_type_has_a_catalogue_passage(cfg, retriever):
    pids = {p.pid for p in retriever.passages}
    for ft in load_catalogue(cfg):
        assert f"catalogue#{ft}" in pids
    assert all(isinstance(x, str) for f in load_catalogue(cfg).values() for x in f.get("first_checks", []))


def test_authored_sections_are_tagged(retriever):
    tagged = [p for p in retriever.passages if p.kind == "authored"]
    assert tagged and all(p.faults for p in tagged)
    assert all("<!--" not in p.text for p in tagged)


def test_search_puts_catalogue_first_and_finds_handbook(retriever):
    res = retriever.search("solar panel zero volts open circuit harness", "panel_open_circuit", k=5)
    assert res[0][0].pid == "catalogue#panel_open_circuit"
    assert any(p.pid.startswith("eps_fault_handbook#solar-panel-produces-no-power") for p, _ in res)


def test_split_long_text_with_overlap():
    text = ". ".join(f"Sentence number {i} about panels" for i in range(200)) + "."
    parts = _split(text)
    assert len(parts) > 1 and all(len(p) <= 1500 for p in parts)


def test_orbit_context_flags_solar_eclipse_not_lunar():
    ctx = orbit_context("SAT_2021-06-11", ORBITS)
    assert ctx["flags"]["solar_eclipse_near"] is True
    assert ctx["flags"]["lunar_eclipse_near"] is False
    assert any("annular solar eclipse" in f for f in ctx["facts"])
    assert ctx["limitations"]


def test_offline_solution_matches_schema_and_cites_sources(cfg, retriever):
    out = advise(_incident(), cfg, mode="offline", retriever=retriever, orbits=ORBITS, write=False)
    sol = out["solution"]
    assert set(SOLUTION_SCHEMA["required"]) <= set(sol)
    assert out["citation_check"]["unknown_citations_removed"] == []
    assert sol["root_causes"][0]["cause"].startswith("electrical fault")
    sids = {s["sid"] for s in out["sources"]}
    assert all(set(c["citations"]) <= sids for c in sol["root_causes"])


def test_offline_commanding_actions_are_not_low_risk(cfg, retriever):
    inc = _incident("battery_overcurrent_discharge", "battery_current_ma")
    sources = [{"sid": "S1", "faults": ["battery_overcurrent_discharge"], "kind": "catalogue", "pid": "catalogue#x"}]
    sol = generate_offline(inc, sources, {"limitations": []}, cfg)
    cycle = [a for a in sol["immediate_actions"] if "power-cycle" in a["action"]]
    assert cycle and cycle[0]["risk"] != "low" and "approval" in cycle[0]["action"]
    risks = [a["risk"] for a in sol["immediate_actions"]]
    assert risks == sorted(risks, key=["low", "medium", "high"].index)


def test_validate_citations_removes_unknown_ids():
    sol = {"root_causes": [{"citations": ["S1", "S9"]}], "immediate_actions": [{"citations": ["S7"]}],
           "investigation_steps": []}
    chk = validate_citations(sol, [{"sid": "S1"}])
    assert chk == {"unknown_citations_removed": ["S7", "S9"], "items_without_citation": 1}
    assert sol["root_causes"][0]["citations"] == ["S1"]


class FakeClient:
    """Stands in for anthropic.Anthropic(); records the request."""

    def __init__(self, payload: dict, stop_reason: str = "end_turn"):
        self.kwargs = None
        outer = self

        class _Messages:
            def create(self, **kw):
                outer.kwargs = kw
                return SimpleNamespace(
                    stop_reason=stop_reason, stop_details=SimpleNamespace(category="cyber"),
                    content=[SimpleNamespace(type="text", text=json.dumps(payload))], model=kw["model"],
                    usage=SimpleNamespace(input_tokens=1000, output_tokens=300, cache_read_input_tokens=0,
                                          cache_creation_input_tokens=900))

        self.beta = SimpleNamespace(messages=_Messages())


def _llm_payload():
    return {"headline": "h", "assessment": "a", "evidence_sufficient": True,
            "root_causes": [{"cause": "c", "likelihood": "high", "reasoning": "r", "citations": ["S1", "S42"]}],
            "immediate_actions": [{"action": "x", "rationale": "y", "risk": "low", "citations": ["S2"]}],
            "investigation_steps": [], "monitoring": [], "operational_impact": "i", "caveats": []}


def test_llm_request_shape_and_citation_check(cfg, retriever):
    fake = FakeClient(_llm_payload())
    out = advise(_incident(), cfg, mode="llm", retriever=retriever, orbits=ORBITS, client=fake, write=False)
    kw = fake.kwargs
    assert kw["model"] == "claude-opus-5-5"
    assert kw["output_config"]["format"] == {"type": "json_schema", "schema": SOLUTION_SCHEMA}
    assert kw["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "<fault_catalogue>" in kw["system"][0]["text"]
    assert kw["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in kw["betas"]
    user = kw["messages"][0]["content"]
    assert "[S1]" in user and "INC9999" in user and "<orbit_context>" in user
    assert out["mode"] == "llm" and out["citation_check"]["unknown_citations_removed"] == ["S42"]
    assert out["meta"]["cache_creation_input_tokens"] == 900


def test_llm_refusal_raises(cfg, retriever):
    fake = FakeClient(_llm_payload(), stop_reason="refusal")
    with pytest.raises(RuntimeError, match="declined"):
        advise(_incident(), cfg, mode="llm", retriever=retriever, orbits=ORBITS, client=fake, write=False)
