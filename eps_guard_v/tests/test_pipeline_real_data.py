"""Integration checks against the real workbooks (skipped if raw/ is absent)."""

import pytest

from eps_guard.config import load_config
from eps_guard.pipeline import build

cfg = load_config()
pytestmark = pytest.mark.skipif(not (cfg.raw_dir / "TSURU.xlsx").exists(), reason="raw data not present")


@pytest.fixture(scope="module")
def result():
    return build(cfg, write=False)


def test_all_captures_loaded(result):
    orb = result.orbits
    assert len(orb) == 50
    assert orb.groupby("satellite").size().to_dict() == {"NEPALISAT": 3, "RAAVANA": 2, "TSURU": 42, "UGUISU": 3}
    assert orb["is_ground_test"].sum() == 2
    assert orb["orbit_id"].is_unique


def test_known_data_errors_are_flagged(result):
    tel = result.telemetry
    ug = tel[tel.orbit_id == "UGUISU_2020-10-23"]
    assert ug.iloc[0]["quality_flag"] == "sensor_sentinel"  # Tbatt raw FF -> -22.68 C
    assert tel["battery_voltage_v"].max() <= 4.35            # 6.44 V glitch masked
    assert (tel["battery_voltage_v"] == 0).sum() == 0         # zero frames gone


def test_eps_faults_are_not_masked(result):
    """Real EPS faults must survive cleaning so detectors can find them."""
    tel = result.telemetry
    ra = tel[tel.satellite == "RAAVANA"]
    assert ra["py_voltage_v"].max() < 0.01 and ra["py_voltage_v"].notna().all()
    assert tel["battery_current_ma"].max() > 1000


def test_on_orbit_captures_show_eclipse(result):
    orb = result.orbits
    normal = orb[~orb.is_ground_test & orb.suspect_reason.isna()]
    assert normal["eclipse_frac"].between(0.1, 0.55).all()
    assert (normal["n_eclipse_entries"] + normal["n_eclipse_exits"] >= 1).all()


def test_thresholds_cover_both_regimes(result):
    th = result.thresholds
    assert set(th["illumination"]) == {"sunlit", "eclipse"}
    assert th["channel"].nunique() == 18


@pytest.fixture(scope="module")
def rules(result):
    from eps_guard.rules import run_rules

    return run_rules(result.telemetry, cfg)


def test_rules_detect_known_panel_faults(result, rules):
    from eps_guard.evaluate import known_fault_report

    kf = known_fault_report(result.telemetry, rules.events, cfg)
    assert len(kf) == 5 and kf["detected"].all()
    assert (kf["sunlit_coverage"] > 0.8).all()


def test_rules_quiet_on_healthy_channels(result, rules):
    from eps_guard.evaluate import false_alarm_report

    fa = false_alarm_report(result.telemetry, rules.events, cfg)
    assert (fa["rule_id"] == "band").sum() == 0
    # everything left is one of the reviewed candidate anomalies
    assert set(fa["fault_type"]) <= {"panel_over_temperature", "battery_overcurrent_discharge", "battery_undervoltage"}


def test_rules_find_reviewed_candidates(rules):
    ev = rules.events
    hot = ev[(ev.orbit_id == "NEPALISAT_2020-11-09") & (ev.fault_type == "panel_over_temperature")]
    assert len(hot) == 1 and hot.iloc[0]["channel"] == "pz_temp_c"
    pulses = ev[(ev.orbit_id == "TSURU_2022-01-24") & (ev.fault_type == "battery_overcurrent_discharge")]
    assert len(pulses) == 1 and pulses.iloc[0]["severity"] == "critical"
