"""Readable derived columns: illumination/eclipse context, power, battery state.

All features are computed per orbit (one capture) on the quality-masked values.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config
from .schema import PANEL_CURRENT, PANEL_VOLTAGE, PANELS


def _smooth_runs(state: np.ndarray, min_run: int) -> np.ndarray:
    """Replace runs shorter than ``min_run`` that sit between two runs of the same state."""
    s = state.copy()
    if len(s) == 0 or min_run <= 1:
        return s
    # run boundaries
    change = np.flatnonzero(s[1:] != s[:-1]) + 1
    starts = np.r_[0, change]
    ends = np.r_[change, len(s)]
    for i in range(1, len(starts) - 1):
        a, b = starts[i], ends[i]
        if b - a < min_run and s[starts[i - 1]] == s[starts[i + 1]]:
            s[a:b] = s[starts[i - 1]]
    return s


def _orbit_features(g: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    ill = cfg["illumination"]
    period_s = cfg["orbit_period_min"] * 60.0
    t = g["t_rel_s"].to_numpy(dtype=float)
    out = pd.DataFrame(index=g.index)

    # --- illumination -------------------------------------------------------------
    # In sunlight at least two panels sit at the bus voltage 99.75 % of the time (the
    # satellite spins, so some faces are dark); in eclipse none do. Requiring two lit
    # panels tolerates one dead panel (RAAVANA +Y) *and* one reading frozen high.
    volts = g[PANEL_VOLTAGE]
    known = volts.notna().any(axis=1).to_numpy()
    n_lit = (volts > ill["sunlit_panel_voltage_v"]).sum(axis=1).to_numpy()
    sunlit = n_lit >= ill.get("min_lit_panels", 2)
    if known.any():
        idx = np.flatnonzero(known)
        sunlit[idx] = _smooth_runs(sunlit[idx], ill["min_run_samples"])
    out["illumination"] = np.where(~known, "unknown", np.where(sunlit, "sunlit", "eclipse"))

    # Transitions are judged between consecutive *known* samples.
    change = np.full(len(g), None, dtype=object)
    entries, exits = [], []
    idx = np.flatnonzero(known)
    for prev, cur in zip(idx[:-1], idx[1:]):
        if sunlit[prev] and not sunlit[cur]:
            change[cur] = "eclipse_entry"
            entries.append(cur)
        elif not sunlit[prev] and sunlit[cur]:
            change[cur] = "eclipse_exit"
            exits.append(cur)
    out["illumination_change"] = change

    # Number each eclipse run within the orbit (1, 2, ...); NaN while sunlit/unknown.
    is_ecl = out["illumination"].eq("eclipse").to_numpy()
    seg_start = is_ecl & ~np.r_[False, is_ecl[:-1]]
    seg = np.cumsum(seg_start).astype(float)
    seg[~is_ecl] = np.nan
    out["eclipse_segment_id"] = pd.array(seg, dtype="Int64") if len(seg) else pd.array([], dtype="Int64")

    def _since(events: list[int]) -> np.ndarray:
        res = np.full(len(g), np.nan)
        for k, e in enumerate(events):
            stop = events[k + 1] if k + 1 < len(events) else len(g)
            res[e:stop] = (t[e:stop] - t[e]) / 60.0
        return res

    out["min_since_eclipse_entry"] = np.round(_since(entries), 3)
    out["min_since_eclipse_exit"] = np.round(_since(exits), 3)
    # Orbit phase: 0 at the first observed eclipse exit (sunrise), wraps every orbit.
    out["orbit_phase"] = np.round(((t - t[exits[0]]) / period_s) % 1.0, 4) if exits else np.nan

    # --- panels -------------------------------------------------------------------
    out["lit_panel_count"] = (g[PANEL_CURRENT] > cfg["lit_panel_current_ma"]).sum(axis=1)
    for p in PANELS:
        out[f"{p}_power_mw"] = (g[f"{p}_voltage_v"] * g[f"{p}_current_ma"]).round(2)
    out["total_panel_current_ma"] = g[PANEL_CURRENT].sum(axis=1, min_count=1).round(2)
    out["total_panel_power_mw"] = out[[f"{p}_power_mw" for p in PANELS]].sum(axis=1, min_count=1).round(2)

    # --- battery (Ibatt sign: negative = charging, positive = discharging) ------------
    vb, ib = g["battery_voltage_v"], g["battery_current_ma"]
    idle = cfg["battery"]["idle_current_ma"]
    out["battery_power_mw"] = (vb * ib).round(2)
    out["battery_mode"] = np.select(
        [ib.isna(), ib < -idle, ib > idle], ["unknown", "charging", "discharging"], default="idle"
    )
    dt_h = np.r_[0.0, np.diff(t)] / 3600.0
    # Positive = net charge/energy stored since the start of the capture.
    out["battery_net_charge_mah"] = np.round(np.cumsum((-ib.fillna(0)).to_numpy() * dt_h), 3)
    out["battery_net_energy_mwh"] = np.round(np.cumsum((-out["battery_power_mw"].fillna(0)).to_numpy() * dt_h), 3)

    dt_min = np.r_[np.nan, np.diff(t)] / 60.0
    out["dvbat_dt_v_per_min"] = np.round(vb.diff().to_numpy() / dt_min, 4)
    out["dtbatt_dt_c_per_min"] = np.round(g["battery_temp_c"].diff().to_numpy() / dt_min, 4)
    return out


def add_features(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    parts = [_orbit_features(g, cfg) for _, g in df.groupby("orbit_id", sort=False)]
    feats = pd.concat(parts).loc[df.index]
    out = pd.concat([df, feats], axis=1)
    for col in ("illumination", "battery_mode"):
        out[col] = out[col].astype("category")
    return out
