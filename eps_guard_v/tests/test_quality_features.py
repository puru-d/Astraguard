import numpy as np
import pandas as pd
import pytest

from eps_guard.config import load_config
from eps_guard.features import _smooth_runs, add_features
from eps_guard.quality import assess_quality
from eps_guard.schema import CHANNELS, PANEL_CURRENT, PANEL_VOLTAGE


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def _frame(n=20, period=10.0):
    """Synthetic healthy capture: eclipse for the first half, sunlit for the second."""
    sunlit = np.arange(n) >= n // 2
    df = pd.DataFrame(
        {
            "satellite": "SAT",
            "mission": "M",
            "orbit_id": "SAT_X",
            "is_ground_test": False,
            "sample_idx": np.arange(n),
            "t_rel_s": np.arange(n) * period,
        }
    )
    for c in PANEL_VOLTAGE:
        df[c] = np.where(sunlit, 5.0, 1.3)
    for c in PANEL_CURRENT:
        df[c] = np.where(sunlit, 100.0, 4.66)
    for c in [c for c in CHANNELS if c.endswith("temp_c") and c != "battery_temp_c"]:
        df[c] = 0.0
    df["battery_voltage_v"] = 4.1
    df["battery_current_ma"] = np.where(sunlit, -200.0, 250.0)
    df["battery_temp_c"] = 5.0
    df["raw_battery_temp_c"] = "BD"
    df["raw_battery_voltage_v"] = "A4"
    return df


def test_quality_sentinel_range_and_spike(cfg):
    df = _frame()
    df.loc[2, "raw_battery_temp_c"] = "FF"
    df.loc[2, "battery_temp_c"] = -22.68
    df.loc[5, "battery_voltage_v"] = 6.44          # impossible -> out_of_range
    df.loc[8, "battery_voltage_v"] = 3.5           # one-sample dip -> spike
    df.loc[11, "py_current_ma"] = np.nan           # missing
    out = assess_quality(df, cfg)
    assert out.loc[2, "quality_flag"] == "sensor_sentinel"
    assert out.loc[5, "quality_flag"] == "out_of_range"
    assert out.loc[8, "quality_flag"] == "spike"
    assert out.loc[11, "quality_flag"] == "missing"
    assert out.loc[0, "quality_flag"] == "ok"
    # bad values are masked
    assert np.isnan(out.loc[2, "battery_temp_c"]) and np.isnan(out.loc[5, "battery_voltage_v"])
    assert "battery_temp_c" in out.loc[2, "quality_reason"]
    assert out["is_valid"].sum() == len(df) - 4


def test_smooth_runs_removes_flicker():
    s = np.array([0, 0, 0, 1, 0, 0, 1, 1, 1, 1], dtype=bool)
    assert _smooth_runs(s, 3).tolist() == [0, 0, 0, 0, 0, 0, 1, 1, 1, 1]


def test_features_eclipse_context_and_battery(cfg):
    df = assess_quality(_frame(), cfg)
    out = add_features(df, cfg)
    assert out["illumination"].astype(str).tolist() == ["eclipse"] * 10 + ["sunlit"] * 10
    assert out.loc[10, "illumination_change"] == "eclipse_exit"
    assert out["illumination_change"].notna().sum() == 1
    assert out.loc[10, "orbit_phase"] == 0.0
    assert out.loc[15, "min_since_eclipse_exit"] == pytest.approx(50 / 60, abs=1e-3)
    assert out.loc[3, "eclipse_segment_id"] == 1 and pd.isna(out.loc[12, "eclipse_segment_id"])
    assert out.loc[0, "battery_mode"] == "discharging" and out.loc[15, "battery_mode"] == "charging"
    assert out.loc[15, "lit_panel_count"] == 5 and out.loc[0, "lit_panel_count"] == 0
    assert out.loc[15, "py_power_mw"] == pytest.approx(500.0)
    # 10 s at 250 mA discharge per step -> charge decreasing during eclipse
    assert out.loc[9, "battery_net_charge_mah"] < 0


def test_dead_panel_does_not_hide_sunlight(cfg):
    df = _frame()
    df["py_voltage_v"] = 0.001  # RAAVANA-style dead +Y panel
    out = add_features(assess_quality(df, cfg), cfg)
    assert out["illumination"].astype(str).iloc[-1] == "sunlit"
