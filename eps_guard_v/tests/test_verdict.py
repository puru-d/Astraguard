import numpy as np
import pandas as pd
import pytest

from eps_guard.config import load_config
from eps_guard.features import add_features
from eps_guard.quality import assess_quality
from eps_guard.verdict import dimming_mask, predict_windows, summarize, truth_windows
from tests.test_rules import make_capture


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def clean(cfg):
    df = make_capture(n=600, eclipse=(200, 400))       # 100 min: sunlit, 33 min eclipse, sunlit
    return add_features(assess_quality(df, cfg), cfg)


def _ev(a, b, ft="panel_open_circuit", sev="critical"):
    return pd.DataFrame([{"orbit_id": "SAT_X", "start_t_min": a, "end_t_min": b, "severity": sev,
                          "fault_type": ft, "fault_title": "Dead panel"}])


def test_eclipse_and_normal_windows_without_events(clean):
    w = predict_windows(clean, pd.DataFrame(columns=["orbit_id", "start_t_min", "end_t_min", "severity",
                                                     "fault_type", "fault_title"]))
    assert set(w["pred"]) == {"normal", "eclipse"}
    mid = w[(w["start_min"] >= 35) & (w["end_min"] <= 65)]
    assert (mid["pred"] == "eclipse").all()


def test_anomaly_window_and_latched_hardware_fault(clean):
    w = predict_windows(clean, _ev(10, 20))
    assert (w.loc[w["start_min"] >= 10, "pred"] == "anomaly").all()     # latched to the end
    w2 = predict_windows(clean, _ev(10, 20, ft="battery_overcurrent_discharge"))
    assert w2.loc[w2["start_min"] >= 40, "pred"].ne("anomaly").all()      # transient: not latched


def test_dimming_counts_as_eclipse_related(cfg):
    df = make_capture(n=600, eclipse=(400, 600))
    for p in ("py", "px", "mz", "mx", "pz"):
        df.loc[100:160, f"{p}_current_ma"] *= 0.2                         # all panels dim together
    g = add_features(assess_quality(df, cfg), cfg)
    assert dimming_mask(g)[110:150].any()
    w = predict_windows(g, pd.DataFrame(columns=["orbit_id", "start_t_min", "end_t_min", "severity",
                                                 "fault_type", "fault_title"]))
    assert "eclipse" in set(w.loc[(w["start_min"] >= 15) & (w["end_min"] <= 30), "pred"])


def test_truth_and_summary(clean):
    truth = {"fault_type": "panel_overheat", "scenario": "panel_overheat", "start_idx": 30, "end_idx": 90}
    tw = truth_windows(clean, clean, truth)
    assert set(tw["truth"]) == {"normal", "eclipse", "anomaly"}
    pred = tw.rename(columns={"truth": "pred"})
    s = summarize(tw.merge(pred, on="window"))
    assert s["accuracy"] == 1.0 and s["eclipse_flagged_as_anomaly"] == 0
