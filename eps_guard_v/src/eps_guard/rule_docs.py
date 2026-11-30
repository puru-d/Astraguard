"""The 11 detection rules in plain words, with their exact conditions (read from the config) and
the evidence behind each number. Used by the app's Detection rules page."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config


def rule_table(cfg: Config) -> pd.DataFrame:
    r = cfg["rules"]
    b, dp, dg, ss = r["band"], r["dead_panel"], r["degraded_panel"], r["stuck_sensor"]
    oc, nc, uv = r["battery_overcurrent"], r["not_charging_in_sun"], r["battery_undervoltage"]
    pt, bt, ed = r["panel_over_temperature"], r["battery_temperature"], r["eclipse_duration"]
    m = lambda s: f"{s / 60:g} min" if s >= 60 else f"{s:g} s"  # noqa: E731
    rows = [
        ("dead_panel", "Dead solar panel", "Panel open circuit",
         f"In sunlight, a panel never reaches {dp['dead_voltage_v']:g} V within a {m(dp['window_s'])} window while "
         f"the other panels exceed {dp['others_lit_voltage_v']:g} V", m(dp["min_duration_s"]),
         "Dark panels read ~1.3 V and lit ones 4.5–5.7 V; the spin lights every face within 10 minutes. "
         "Raavana's +Y panel reads ~0 V in every orbit.", "critical"),
        ("degraded_panel", "Weak solar panel", "Panel degradation",
         f"A panel's peak voltage over {m(dg['window_s'])} of sunlight stays below {dg['ratio']:.0%} of the other "
         f"panels' peak", m(dg["min_duration_s"]),
         "Healthy faces reach about the same peak (ratio ≈ 1). Uguisu's +Y panel is capped near 3.1 V "
         "(ratio ≈ 0.55).", "warning"),
        ("stuck_sensor", "Frozen sensor", "Stuck reading",
         f"Over {m(ss['window_s'])} of sunlight a panel reading barely moves (spread < "
         f"{ss['tolerance']['current_ma']:g} mA or {ss['tolerance']['voltage_v']:g} V) while the other panels swing "
         f"by > {ss['others_active_spread']['current_ma']:g} mA or {ss['others_active_spread']['voltage_v']:g} V; "
         "flat at the dark level doesn't count", m(ss["min_duration_s"]),
         "The spin makes healthy panel readings swing by hundreds of mA; one step of the sensor is 4.66 mA.",
         "warning"),
        ("panel_over_temperature", "Panel overheating", "Panel over-temperature",
         f"Panel temperature above {pt['warning_c']:g} °C (critical above {pt['critical_c']:g} °C)",
         m(pt["min_duration_s"]), "Healthy recordings peak at about 50 °C.", "warning / critical"),
        ("battery_overcurrent", "Battery current spikes", "Overcurrent",
         f"Discharge above {oc['discharge_limit_ma']:g} mA or charge beyond {oc['charge_limit_ma']:g} mA "
         f"(critical above {oc['critical_ma']:g} mA); pulses within {m(oc['merge_gap_s'])} merge into one alarm",
         "none (spikes are short)", "Healthy eclipse load ≈ 250 mA (99th percentile ≈ 400 mA); charge peaks "
         "≈ −650 mA.", "warning / critical"),
        ("not_charging_in_sun", "Battery not charging", "Charge-path fault",
         f"In sunlight the panels deliver > {nc['min_panel_current_ma']:g} mA but the battery discharges "
         f"> {nc['min_discharge_ma']:g} mA, or the energy balance (battery ≈ load − {nc['supply_to_battery_ratio']:g} "
         f"× panel supply) is short by > {nc['min_residual_ma']:g} mA", m(nc["min_duration_s"]),
         "Fitted on healthy recordings: ratio 1.13–1.16, error 99th percentile 110–136 mA. Healthy sunlit supply "
         "≈ 280 mA.", "warning"),
        ("battery_undervoltage", "Battery voltage too low", "Under-voltage",
         f"Battery voltage below {uv['warning_v']:g} V (critical below {uv['critical_v']:g} V)",
         m(uv["min_duration_s"]), "Healthy NiMH 3S2P pack stays at 3.9–4.2 V; limit from data-sheet practice "
         "(not the mission's official value).", "warning / critical"),
        ("battery_temperature", "Battery temperature", "Over-temperature / cold charging",
         f"Battery above {bt['max_c']:g} °C, or charging below {bt['charge_min_c']:g} °C",
         m(bt["min_duration_s"]), "NiMH should charge only above 0 °C and stay below 40 °C.", "warning"),
        ("eclipse_duration", "Panels dark too long", "Extended eclipse",
         f"An eclipse lasts longer than {ed['max_eclipse_min']:g} min", "—",
         "The longest possible eclipse at ~400 km is ~36 min; healthy ones reach 35.4 min.", "warning"),
        ("no_eclipse", "No eclipse seen", "Information only",
         f"A recording of ≥ {r['no_eclipse']['min_capture_orbits']:g} orbit has no eclipse", "—",
         "Can be legitimate at a high Sun angle, so it is information, not an alarm.", "info"),
        ("band", "Reading outside its normal range", "Out of family",
         f"Any channel outside its learned normal band for that satellite and sun/shadow: median ± {b['k']:g} × MAD "
         f"for temperatures, 0.1–99.9 % spread + {b['quantile_margin']:.0%} margin for the rest; temperatures and "
         "battery voltage use one band for sun and shadow", m(b["min_duration_s"]),
         "Learned from the 20 healthy learning recordings; the margin was tuned so that no harmless run alarms.",
         "warning"),
    ]
    return pd.DataFrame(rows, columns=["rule_id", "rule", "detects", "condition", "must last at least",
                                       "why these numbers", "severity"])


def evidence(tel: pd.DataFrame, orbits: pd.DataFrame, cfg: Config) -> dict[str, pd.DataFrame]:
    """Healthy-data distributions that back the rule limits (real recordings, known-fault channels removed)."""
    suspect = set(cfg.get("suspect_orbits", {}))
    ok = orbits[~orbits["is_ground_test"] & ~orbits["orbit_id"].isin(suspect)]
    h = tel[tel["orbit_id"].isin(set(ok["orbit_id"])) & tel["is_valid"]]
    faulty_sats = {k["satellite"] for k in cfg.get("known_faults", [])}
    faces = ["py", "px", "mz", "mx", "pz"]
    out = {}
    v = pd.concat([h.loc[~(h["satellite"].isin(faulty_sats) & (f == "py")), f"{f}_voltage_v"] for f in faces])
    out["panel_voltage"] = v.dropna().to_frame("value")
    ecl = h[h["illumination"] == "eclipse"]
    out["battery_current_eclipse"] = ecl["battery_current_ma"].dropna().to_frame("value")
    sun = h[h["illumination"] == "sunlit"]
    out["battery_current_sunlit"] = sun["battery_current_ma"].dropna().to_frame("value")
    out["panel_temp"] = pd.concat([h[f"{f}_temp_c"] for f in faces]).dropna().to_frame("value")
    out["battery_voltage"] = h["battery_voltage_v"].dropna().to_frame("value")
    out["eclipse_length"] = ok[ok["longest_eclipse_segment_min"] > 0][["orbit_id", "longest_eclipse_segment_min"]]
    # Peak-voltage ratio: each panel's peak in a recording vs the median peak of the other panels.
    rows = []
    for oid, g in tel[tel["orbit_id"].isin(set(orbits.loc[~orbits["is_ground_test"], "orbit_id"]))].groupby("orbit_id"):
        peaks = {f: float(g[f"{f}_voltage_v"].quantile(0.99)) for f in faces}
        sat = str(g["satellite"].iat[0])
        for f in faces:
            others = np.median([peaks[o] for o in faces if o != f])
            known = sat in faulty_sats and f == "py"
            rows.append({"orbit_id": oid, "panel": f, "ratio": peaks[f] / others if others else np.nan,
                         "kind": f"{sat} +Y (known fault)" if known else "healthy panel"})
    out["peak_ratio"] = pd.DataFrame(rows)
    return out
