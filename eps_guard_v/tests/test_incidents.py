import json

import numpy as np
import pandas as pd
import pytest

from eps_guard.config import load_config
from eps_guard.features import add_features
from eps_guard.incidents import build_incidents, diagnosis_accuracy, group_events, to_frame
from eps_guard.quality import assess_quality
from eps_guard.rules import run_rules
from tests.test_rules import make_capture


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def _ev(eid, ft, ch, a, b, rule="r", chans=None, sev="warning"):
    return {"event_id": eid, "orbit_id": "X", "rule_id": rule, "fault_type": ft, "channel": ch,
            "channels": chans or ch, "start_t_min": a, "end_t_min": b, "severity": sev}


def test_grouping_links_causes_and_symptoms():
    ev = pd.DataFrame([
        _ev("E1", "battery_overcurrent_discharge", "battery_current_ma", 10, 12),
        _ev("E2", "battery_undervoltage", "battery_voltage_v", 11, 13),          # sag caused by E1
        _ev("E3", "panel_open_circuit", "py_voltage_v", 20, 40, chans="py_voltage_v,py_current_ma"),
        _ev("E4", "out_of_family", "py_current_ma", 60, 80, rule="band"),         # same panel, later
        _ev("E5", "panel_over_temperature", "px_temp_c", 85, 90),                 # unrelated
    ])
    groups = sorted(sorted(g["event_id"]) for g in group_events(ev))
    assert groups == [["E1", "E2"], ["E3", "E4"], ["E5"]]


def _processed(df, cfg):
    return add_features(assess_quality(df, cfg), cfg)


def test_dead_panel_incident_has_evidence_and_cause(cfg):
    df = make_capture(n=600, eclipse=(200, 400))
    df["px_voltage_v"] = 0.0
    df["px_current_ma"] = 18.64
    tel = _processed(df, cfg)
    ev = run_rules(tel, cfg).events
    incs = build_incidents(ev, tel, cfg)
    dead = [i for i in incs if i.fault_type == "panel_open_circuit"]
    assert len(dead) == 1
    i = dead[0]
    checks = {e.check: e.verdict for e in i.evidence}
    assert checks["Face still illuminated"] == "supports"
    assert checks["Panel current reading"] == "supports"
    assert i.likely_cause and "electrical" in i.likely_cause
    assert 0.05 <= i.confidence <= 0.95 and i.confidence_label in {"low", "medium", "high"}
    assert "px" in i.channel and i.rag_query


def test_regular_pulse_train_points_to_scheduled_load(cfg):
    df = make_capture(n=600, eclipse=(200, 400))
    for k in range(5):                                  # pulses every 70 s in eclipse
        a = 230 + 7 * k
        df.loc[a:a + 1, "battery_current_ma"] = 1100.0
        df.loc[a:a + 1, "battery_voltage_v"] -= 0.15
    tel = _processed(df, cfg)
    incs = build_incidents(run_rules(tel, cfg).events, tel, cfg)
    oc = [i for i in incs if i.fault_type == "battery_overcurrent_discharge"]
    assert len(oc) == 1
    assert "battery_undervoltage" in oc[0].fault_types or len(oc[0].event_ids) >= 1
    assert oc[0].likely_cause.startswith("scheduled")


def test_to_frame_and_jsonable(cfg):
    df = make_capture(n=600, eclipse=(200, 400))
    df.loc[50:70, "px_temp_c"] = 70.0
    tel = _processed(df, cfg)
    incs = build_incidents(run_rules(tel, cfg).events, tel, cfg)
    frame = to_frame(incs)
    assert len(frame) == len(incs) and frame["incident_id"].is_unique
    json.dumps(incs[0].to_dict(), default=float)


def test_diagnosis_accuracy_scoring(cfg):
    df = make_capture(n=600, eclipse=(200, 400))
    df["mz_voltage_v"] = np.minimum(df["mz_voltage_v"], 3.0)
    df["orbit_id"] = "RUN1"
    tel = _processed(df, cfg)
    incs = build_incidents(run_rules(tel, cfg).events, tel, cfg)
    truth = pd.DataFrame([
        {"run_id": "RUN1", "scenario": "degradation", "fault_type": "panel_degradation",
         "accepted": "panel_degradation", "channels": "mz_voltage_v,mz_current_ma",
         "start_t_min": 0.0, "end_t_min": 99.0},
        {"run_id": "RUN2", "scenario": "control", "fault_type": None, "accepted": "", "channels": "",
         "start_t_min": 0.0, "end_t_min": 99.0},
    ])
    res, s = diagnosis_accuracy(incs, truth)
    assert s["incident_found"] == 1.0 and s["diagnosis_correct_overall"] == 1.0
    assert s["benign_runs_with_incident"] == 0.0
