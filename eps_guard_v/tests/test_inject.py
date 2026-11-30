import numpy as np
import pandas as pd
import pytest

from eps_guard.benchmark import by_scenario, score
from eps_guard.config import load_config
from eps_guard.features import add_features
from eps_guard.inject import SCENARIOS, build_injected, make_run, split_pool
from eps_guard.quality import assess_quality
from eps_guard.rules import run_rules
from eps_guard.schema import CHANNELS
from eps_guard.thresholds import learn_thresholds
from tests.test_rules import make_capture


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def tel(cfg):
    """Two clean synthetic captures: 100 min each, 33 min eclipse in the middle."""
    frames = []
    for k in range(2):
        df = make_capture(n=600, eclipse=(200, 400), seed=k)
        df["orbit_id"] = f"SAT_{k}"
        for c in ("sheet", "date", "t_reconstructed"):
            df[c] = None if c != "t_reconstructed" else False
        df["t_min"] = df["t_rel_s"] / 60
        frames.append(add_features(assess_quality(df, cfg), cfg))
    return pd.concat(frames, ignore_index=True)


@pytest.mark.parametrize("scenario", list(SCENARIOS))
def test_scenario_produces_consistent_truth(tel, cfg, scenario):
    rng = np.random.default_rng(1)
    res = make_run(tel, "SAT_0", scenario, rng, cfg, f"SAT_0__{scenario}")
    assert res is not None, f"{scenario} found no placement"
    frame, truth = res
    assert 0 <= truth.start_idx <= truth.end_idx < len(frame)
    base = tel[tel.orbit_id == "SAT_0"].reset_index(drop=True)
    labelled = frame["label"].to_numpy()
    if truth.fault_type is None:
        assert not labelled.any()
    else:
        assert labelled[truth.start_idx] and labelled[truth.end_idx] and labelled.sum() == truth.end_idx - truth.start_idx + 1
        changed = [c for c in truth.channels if c in CHANNELS
                   and not np.allclose(frame[c].to_numpy(), base[c].to_numpy(), equal_nan=True)]
        assert changed, f"{scenario} did not modify any of {truth.channels}"


def test_partial_eclipse_dims_all_panels_together(tel, cfg):
    frame, truth = make_run(tel, "SAT_0", "partial_solar_eclipse", np.random.default_rng(3), cfg, "r")
    base = tel[tel.orbit_id == "SAT_0"].reset_index(drop=True)
    w = slice(truth.start_idx, truth.end_idx + 1)
    for p in ("py", "px", "mz", "mx", "pz"):
        assert (frame[f"{p}_current_ma"][w] <= base[f"{p}_current_ma"][w] + 1e-9).all()


def test_rules_catch_injected_faults_without_false_alarms(tel, cfg):
    thr = learn_thresholds(tel, cfg)
    scen = ["open_circuit", "overcurrent_pulses", "panel_overheat", "partial_solar_eclipse", "control"]
    inj, truth = build_injected(tel, cfg, ["SAT_0", "SAT_1"], "test", per_capture=1, seed=0, scenarios=scen)
    ev = run_rules(inj, cfg, thresholds=thr).events
    res, s = score(ev, truth, inj)
    assert s["recall"] == 1.0
    assert s["attribution_acc"] == 1.0
    assert s["benign_false_alarm_rate"] == 0.0
    table = by_scenario(res)
    assert set(table["scenario"]) == set(scen)


def test_score_counts_false_alarms_and_symptoms():
    tel = pd.DataFrame({"run_id": ["a"] * 10 + ["b"] * 10, "t_min": list(range(10)) * 2})
    truth = pd.DataFrame([
        {"run_id": "a", "scenario": "x", "split": "test", "fault_type": "f", "accepted": "f",
         "channels": "c1", "start_idx": 2, "end_idx": 5},
        {"run_id": "b", "scenario": "benign", "split": "test", "fault_type": None, "accepted": "",
         "channels": "", "start_idx": 0, "end_idx": 9},
    ])
    ev = pd.DataFrame([
        {"event_id": "E1", "orbit_id": "a", "severity": "warning", "fault_type": "f", "channel": "c1",
         "channels": "c1", "start_t_min": 3, "end_t_min": 4},            # detection
        {"event_id": "E2", "orbit_id": "a", "severity": "warning", "fault_type": "out_of_family", "channel": "c1",
         "channels": "c1", "start_t_min": 4, "end_t_min": 5},            # symptom of the same fault
        {"event_id": "E3", "orbit_id": "a", "severity": "warning", "fault_type": "g", "channel": "c9",
         "channels": "c9", "start_t_min": 8, "end_t_min": 9},            # unrelated -> false alarm
        {"event_id": "E4", "orbit_id": "b", "severity": "info", "fault_type": "g", "channel": "c9",
         "channels": "c9", "start_t_min": 1, "end_t_min": 2},            # info is not an alarm
    ])
    res, s = score(ev, truth, tel)
    a = res.set_index("run_id").loc["a"]
    assert a["detected"] and a["attributed"] and a["delay_min"] == 1
    assert a["supporting_events"] == 1 and a["false_alarms"] == 1
    assert s["precision"] == pytest.approx(2 / 3, abs=1e-3)
    assert s["benign_false_alarm_rate"] == 0.0


def test_split_is_disjoint_and_deterministic():
    pool = [f"C{i}" for i in range(20)]
    tr, te = split_pool(pool, 0.4, seed=7)
    assert len(te) == 8 and not set(tr) & set(te) and set(tr) | set(te) == set(pool)
    assert split_pool(pool, 0.4, seed=7) == (tr, te)
