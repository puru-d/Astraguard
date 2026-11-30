import numpy as np
import pandas as pd
import pytest

from eps_guard.config import load_config
from eps_guard.features import add_features
from eps_guard.live import prefix_frame, replay
from eps_guard.quality import assess_quality
from eps_guard.thresholds import learn_thresholds
from tests.test_rules import make_capture


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def thr(cfg):
    healthy = add_features(assess_quality(make_capture(n=600, eclipse=(200, 400)), cfg), cfg)
    return learn_thresholds(healthy, cfg)


def test_prefix_never_uses_future_readings(cfg):
    base = make_capture(n=600, eclipse=(200, 400))
    a = prefix_frame(base, 150, cfg)
    full = add_features(assess_quality(base.copy(), cfg), cfg)
    base2 = base.copy()
    base2.loc[150:, "battery_current_ma"] = 5000.0          # change only the future
    b = prefix_frame(base2, 150, cfg)
    assert len(a) == 150
    pd.testing.assert_frame_equal(a, b)
    assert a["battery_current_ma"].equals(full["battery_current_ma"].iloc[:150])


def test_single_glitch_never_alarms(cfg, thr):
    df = make_capture(n=600, eclipse=(200, 400))
    df.loc[300, "battery_current_ma"] = 1200.0               # one reading only
    res = replay(cfg, df, thr, step_s=60, watch=False)
    assert res.alarms.empty


def test_confirmed_spike_alarms_quickly_and_after_it_starts(cfg, thr):
    df = make_capture(n=600, eclipse=(200, 400))
    df.loc[300:303, "battery_current_ma"] = 1200.0            # 40 s of spikes in eclipse
    t0 = df.loc[300, "t_rel_s"] / 60
    res = replay(cfg, df, thr, step_s=60, watch=True,
                 truth={"fault_type": "battery_overcurrent_discharge", "start_t_min": t0,
                        "accepted": ["battery_overcurrent_discharge"], "channels": ["battery_current_ma"]})
    assert res.summary["caught"] and 0 <= res.summary["time_to_alarm_min"] <= 1.5
    assert res.summary["alarms_before_fault"] == 0


def test_dead_panel_is_watched_before_alarm(cfg, thr):
    df = make_capture(n=600, eclipse=(400, 600))
    df.loc[60:, "px_voltage_v"] = 0.0
    df.loc[60:, "px_current_ma"] = 0.0
    res = replay(cfg, df, thr, step_s=30, watch=True)
    s = res.steps
    first_alarm = s.index[s["status"] == "alarm"][0]
    assert (s.loc[:first_alarm - 1, "status"] == "watching").any()   # watched first, then confirmed
    # the generic "outside normal range" alarm can confirm first; the specific diagnosis follows
    assert res.alarms.iloc[0]["channel"].startswith("px_")
    assert "panel_open_circuit" in set(res.alarms["fault_type"])
