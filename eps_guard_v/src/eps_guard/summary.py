"""One row per orbit (capture): coverage, eclipse, battery and data-quality summary."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config


def _orbit_row(g: pd.DataFrame, cfg: Config) -> dict:
    t = g["t_rel_s"].to_numpy(dtype=float)
    dt = np.r_[np.diff(t), np.nan]
    known = g["illumination"].ne("unknown")
    ecl = g["illumination"].eq("eclipse")
    seg_len = g.loc[ecl].groupby("eclipse_segment_id", observed=True)["t_rel_s"].agg(lambda s: s.max() - s.min())
    # Only segments bounded by an entry and an exit are complete eclipses.
    n_entries = int((g["illumination_change"] == "eclipse_entry").sum())
    n_exits = int((g["illumination_change"] == "eclipse_exit").sum())
    q = g["quality_flag"].value_counts()
    sat = g["satellite"].iat[0]
    faults = [f["fault_type"] for f in cfg.get("known_faults", []) if f["satellite"] == sat]
    return {
        "orbit_id": g["orbit_id"].iat[0],
        "satellite": sat,
        "mission": g["mission"].iat[0],
        "date": g["date"].iat[0],
        "sheet": g["sheet"].iat[0],
        "is_ground_test": bool(g["is_ground_test"].iat[0]),
        "n_samples": len(g),
        "sample_period_s": g["sample_period_s"].iat[0],
        "duration_min": round((t.max() - t.min()) / 60.0, 2),
        "eclipse_frac": round(float(ecl[known].mean()), 3) if known.any() else np.nan,
        "eclipse_min": round(float(np.nansum(dt[ecl.to_numpy()])) / 60.0, 2),
        "n_eclipse_entries": n_entries,
        "n_eclipse_exits": n_exits,
        "longest_eclipse_segment_min": round(float(seg_len.max()) / 60.0, 2) if len(seg_len) else np.nan,
        "vbat_min": g["battery_voltage_v"].min(),
        "vbat_max": g["battery_voltage_v"].max(),
        "ibatt_min_ma": g["battery_current_ma"].min(),
        "ibatt_max_ma": g["battery_current_ma"].max(),
        "tbatt_min_c": g["battery_temp_c"].min(),
        "tbatt_max_c": g["battery_temp_c"].max(),
        "charging_frac": round(float(g["battery_mode"].eq("charging").mean()), 3),
        "net_charge_mah": g["battery_net_charge_mah"].iat[-1],
        "pct_valid": round(100.0 * float(g["is_valid"].mean()), 2),
        **{f"n_{k}": int(q.get(k, 0)) for k in ("missing", "sensor_sentinel", "out_of_range", "spike")},
        "known_faults": ",".join(faults) or None,
        "suspect_reason": cfg.get("suspect_orbits", {}).get(g["orbit_id"].iat[0]),
    }


def orbit_summary(df: pd.DataFrame, cfg: Config, load_stats: pd.DataFrame | None = None) -> pd.DataFrame:
    rows = [_orbit_row(g, cfg) for _, g in df.groupby("orbit_id", sort=False)]
    out = pd.DataFrame(rows)
    if load_stats is not None:
        out = out.merge(load_stats, on="orbit_id", how="left")
    return out
