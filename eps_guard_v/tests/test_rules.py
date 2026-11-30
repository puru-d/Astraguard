import numpy as np
import pandas as pd
import pytest

from eps_guard.config import load_config
from eps_guard.features import add_features
from eps_guard.quality import assess_quality
from eps_guard.rules import _dedupe, _runs, run_rules
from eps_guard.schema import PANELS

PERIOD = 10.0


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def make_capture(n=360, eclipse=(0, 0), seed=0):
    """Synthetic processed capture of a spinning satellite (10 s samples).

    Each panel faces the Sun part of every 2-minute rotation, so voltage swings between
    the dark level (~1.3 V) and the bus (~5 V) and current between 0 and ~400 mA.
    Samples in ``eclipse`` (index range) are dark for every panel.
    """
    rng = np.random.default_rng(seed)
    t = np.arange(n) * PERIOD
    dark = np.zeros(n, bool)
    dark[eclipse[0]:eclipse[1]] = True
    df = pd.DataFrame({"satellite": "SAT", "mission": "M", "orbit_id": "SAT_X", "is_ground_test": False,
                       "sample_idx": np.arange(n), "t_rel_s": t, "sample_period_s": PERIOD})
    for k, p in enumerate(PANELS):
        lit = (np.sin(2 * np.pi * t / 120 + k * 1.3) > -0.2) & ~dark
        df[f"{p}_voltage_v"] = np.where(lit, 5.0 + rng.normal(0, 0.05, n), 1.3)
        # realistic scale: total supply ~300-500 mA in sunlight (real median ~280 mA)
        df[f"{p}_current_ma"] = np.where(lit, 60 + 80 * np.abs(np.sin(2 * np.pi * t / 120 + k)), 0.0).round(2)
        df[f"{p}_temp_c"] = 10.0 + rng.normal(0, 1, n)
    df["battery_voltage_v"] = 4.1
    # physics: battery current = load (~250 mA) - share of panel supply that charges it
    supply = df[[f"{p}_current_ma" for p in PANELS]].sum(axis=1).to_numpy()
    # periodic 1-min load bursts (radio etc.): real satellites discharge in ~6 % of sunlit samples
    burst = ((t % 600) < 60) * 300.0
    df["battery_current_ma"] = (250.0 + burst - 1.14 * supply + rng.normal(0, 15, n)).round(2)
    df["battery_temp_c"] = 5.0
    df["raw_battery_temp_c"] = "BD"
    df["raw_battery_voltage_v"] = "A4"
    return df


def run(df, cfg):
    tel = add_features(assess_quality(df, cfg), cfg)
    return run_rules(tel, cfg)


def kinds(events):
    return set(zip(events["fault_type"], events["channel"]))


def test_healthy_capture_raises_nothing(cfg):
    ev = run(make_capture(), cfg).events
    assert ev[ev["severity"] != "info"].empty, ev[["rule_id", "channel", "message"]]


def test_dead_panel(cfg):
    df = make_capture()
    df["px_voltage_v"] = 0.0
    df["px_current_ma"] = 18.64  # stuck current, like RAAVANA +Y
    ev = run(df, cfg).events
    assert ("panel_open_circuit", "px_voltage_v") in kinds(ev)
    dead = ev[ev["fault_type"] == "panel_open_circuit"].iloc[0]
    assert dead["severity"] == "critical"
    assert "px_current_ma" in dead["channels"]
    # the stuck current is explained by the dead-panel event, so it is not reported twice
    assert not ((ev["fault_type"] == "stuck_sensor") & (ev["channel"] == "px_current_ma")).any()


def test_degraded_panel(cfg):
    df = make_capture()
    df["mz_voltage_v"] = np.minimum(df["mz_voltage_v"], 3.0)  # capped like UGUISU +Y
    ev = run(df, cfg).events
    assert ("panel_degradation", "mz_voltage_v") in kinds(ev)


def test_stuck_sensor_above_dark_level(cfg):
    df = make_capture()
    df["pz_current_ma"] = 150.0  # frozen mid-scale reading
    ev = run(df, cfg).events
    assert ("stuck_sensor", "pz_current_ma") in kinds(ev)


def test_unlit_face_is_not_stuck(cfg):
    df = make_capture()
    df["pz_current_ma"] = 0.0  # face never in the Sun: flat at the dark level
    ev = run(df, cfg).events
    assert ("stuck_sensor", "pz_current_ma") not in kinds(ev)


def test_overcurrent_pulse_train_is_one_critical_event(cfg):
    df = make_capture()
    for start in (100, 107, 114):  # three 20 s pulses, ~70 s apart
        df.loc[start:start + 1, "battery_current_ma"] = 1150.0
    ev = run(df, cfg).events
    oc = ev[ev["fault_type"] == "battery_overcurrent_discharge"]
    assert len(oc) == 1
    assert oc.iloc[0]["severity"] == "critical"
    assert oc.iloc[0]["peak_value"] == pytest.approx(1150.0)


def test_undervoltage_and_over_temperature(cfg):
    df = make_capture()
    df.loc[200:210, "battery_voltage_v"] = 3.80
    df.loc[50:60, "px_temp_c"] = 70.0
    ev = run(df, cfg).events
    assert ("battery_undervoltage", "battery_voltage_v") in kinds(ev)
    assert ("panel_over_temperature", "px_temp_c") in kinds(ev)


def test_not_charging_in_sun(cfg):
    df = make_capture()
    df.loc[100:130, "battery_current_ma"] = 250.0  # carries the full load for 5 min while panels produce
    ev = run(df, cfg).events
    assert ("charge_path_fault", "battery_current_ma") in kinds(ev)


def test_extended_eclipse(cfg):
    df = make_capture(n=400, eclipse=(50, 300))  # 250 samples x 10 s = ~42 min of darkness
    ev = run(df, cfg).events
    assert "extended_eclipse" in set(ev["fault_type"])


def test_runs_merge_gaps():
    t = np.arange(10) * 10.0
    mask = np.array([1, 1, 0, 0, 1, 0, 0, 0, 0, 1], bool)
    assert _runs(mask, t, gap_s=30) == [(0, 4), (9, 9)]
    assert _runs(mask, t, gap_s=10) == [(0, 1), (4, 4), (9, 9)]


def test_dedupe_keeps_specific_rule():
    ev = pd.DataFrame([
        {"rule_id": "band", "channel": "py_voltage_v", "channels": "py_voltage_v", "start_idx": 10, "end_idx": 20},
        {"rule_id": "dead_panel", "channel": "py_voltage_v", "channels": "py_voltage_v,py_current_ma",
         "start_idx": 0, "end_idx": 50},
        {"rule_id": "band", "channel": "px_voltage_v", "channels": "px_voltage_v", "start_idx": 10, "end_idx": 20},
    ])
    out = _dedupe(ev)
    assert list(out["rule_id"]) == ["dead_panel", "band"]
    assert list(out["channel"]) == ["py_voltage_v", "px_voltage_v"]
