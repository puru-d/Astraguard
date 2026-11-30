import numpy as np
import pandas as pd
import pytest

from eps_guard.config import load_config
from eps_guard.features import add_features
from eps_guard.ml import (PCADetector, VirtualSensorDetector, build_features, combine_with_rules,
                          events_from_scores, feature_channels)
from eps_guard.quality import assess_quality
from tests.test_rules import make_capture


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def _capture(cfg, k, gain=None):
    df = make_capture(n=600, eclipse=(200, 400), seed=k)
    df["orbit_id"] = f"SAT_{k}"
    if gain is not None:  # current-sensor gain error on +X from sample 420 on
        df.loc[420:, "px_current_ma"] *= gain
    return add_features(assess_quality(df, cfg), cfg)


@pytest.fixture(scope="module")
def clean(cfg):
    return pd.concat([_capture(cfg, k) for k in range(3)], ignore_index=True)


def test_features_are_aligned_and_mapped(clean):
    F = build_features(clean)
    assert len(F) == len(clean) and (F.index == clean.index).all()
    for f in F.columns:
        assert feature_channels(f), f


def test_virtual_sensor_inputs_never_contain_the_target(clean):
    det = VirtualSensorDetector(folds=3)
    det.features = list(build_features(clean).columns)
    for tgt in det.targets:
        for f in det._inputs(tgt):
            assert tgt not in feature_channels(f), (tgt, f)
        assert det._target_feature(tgt) not in det._inputs(tgt)


def test_virtual_sensor_flags_gain_error_on_the_right_panel(cfg, clean):
    F = build_features(clean)
    det = VirtualSensorDetector(folds=3).fit(F, clean["orbit_id"].to_numpy())
    det.calibrate(None, 0.99)
    bad = _capture(cfg, 7, gain=1.8)
    s, top = det.score(build_features(bad), bad["orbit_id"].to_numpy())
    sun_after = (bad["illumination"].astype(str) == "sunlit").to_numpy() & (np.arange(len(bad)) >= 450)
    assert np.nanmean(s[sun_after]) > np.nanmean(s[:150])          # score rises after the fault
    ch = pd.Series(top[sun_after & (s > det.threshold)]).value_counts()
    assert len(ch) and ch.index[0] in {"px_current_ma", "battery_current_ma"}


def test_pca_detector_runs(clean):
    F = build_features(clean)
    det = PCADetector().fit(F, clean["orbit_id"].to_numpy())
    s, top = det.score(F)
    assert len(s) == len(F) and np.isfinite(s).all() and len(top) == len(F)


def test_events_from_scores_debounce_and_attribution(clean):
    g = clean[clean["orbit_id"] == "SAT_0"].reset_index(drop=True)
    s = np.zeros(len(g))
    s[100:130] = 5.0   # 300 s above threshold
    s[300:302] = 5.0   # 20 s blip -> dropped
    top = np.array(["px_current_ma"] * len(g), dtype=object)
    ev = events_from_scores(g, s, top, threshold=1.0, detector="virtual", min_duration_s=120)
    assert len(ev) == 1
    e = ev.iloc[0]
    assert (e["start_idx"], e["end_idx"]) == (100, 129) and e["channel"] == "px_current_ma"
    assert e["rule_id"] == "ml_virtual" and e["fault_type"] == "out_of_family"


def test_combine_keeps_rules_and_only_unexplained_ml():
    rules = pd.DataFrame([{"orbit_id": "A", "start_idx": 10, "end_idx": 50, "severity": "warning", "rule_id": "r"}])
    ml = pd.DataFrame([
        {"orbit_id": "A", "start_idx": 40, "end_idx": 60, "severity": "warning", "rule_id": "ml_virtual"},
        {"orbit_id": "A", "start_idx": 80, "end_idx": 90, "severity": "warning", "rule_id": "ml_virtual"},
        {"orbit_id": "B", "start_idx": 0, "end_idx": 5, "severity": "warning", "rule_id": "ml_virtual"},
    ])
    out = combine_with_rules(rules, ml)
    assert len(out) == 3
    assert list(out["start_idx"]) == [10, 80, 0]
