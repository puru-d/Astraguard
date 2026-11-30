"""Evaluate the rule engine without ground-truth labels.

Two kinds of evidence are available today:

* **Weak labels**: the known panel faults in ``known_faults`` (RAAVANA +Y, UGUISU +Y).
  Every capture of those satellites should raise the expected fault, and their sunlit
  samples should be covered by events on the faulty channels.
* **False-alarm proxy**: on normal captures, events on channels that are *not* known to be
  faulty. Some of these are real anomalies (e.g. overcurrent pulses), so the number is an
  upper bound on false alarms; the generic ``band`` rule is reported on its own because
  it is the one most sensitive to threshold choice.

Fault injection (Phase 3) will replace this with true precision/recall.
"""

from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from .config import Config
from .rules import SEVERITY_RANK, run_rules


def _normal_captures(tel: pd.DataFrame, cfg: Config) -> pd.Series:
    suspect = set(cfg.get("suspect_orbits", {}))
    return ~tel["is_ground_test"] & ~tel["orbit_id"].isin(suspect)


def known_fault_report(tel: pd.DataFrame, events: pd.DataFrame, cfg: Config,
                       require_type: bool = True) -> pd.DataFrame:
    """Per known fault and capture: was the expected fault raised, and how much was covered.

    ``require_type=False`` accepts any event on the faulty channels (for ML detectors,
    which flag anomalies without naming a fault type)."""
    rows = []
    guard_min = cfg["rules"]["transition_guard_s"] / 60.0
    for f in cfg.get("known_faults", []):
        chans = set(f["channels"])
        sat_tel = tel[(tel["satellite"] == f["satellite"]) & _normal_captures(tel, cfg)]
        for oid, g in sat_tel.groupby("orbit_id"):
            ev = events[(events["orbit_id"] == oid)]
            on_mask = np.array([bool(chans & set(str(cs).split(","))) for cs in ev["channels"]], dtype=bool)
            on_ch = ev.loc[on_mask]
            sun = g["illumination"].astype(str).eq("sunlit")
            near = (g["min_since_eclipse_entry"] < guard_min) | (g["min_since_eclipse_exit"] < guard_min)
            target = g.loc[sun & ~near.fillna(False), "sample_idx"].to_numpy()
            covered = np.zeros(len(target), bool)
            for e in on_ch.itertuples():
                covered |= (target >= e.start_idx) & (target <= e.end_idx)
            rows.append({
                "satellite": f["satellite"], "orbit_id": oid, "expected_fault": f["fault_type"],
                "detected": bool((on_ch["fault_type"] == f["fault_type"]).any()) if require_type else len(on_ch) > 0,
                "fault_types_raised": ",".join(sorted(set(on_ch["fault_type"]))),
                "sunlit_coverage": round(float(covered.mean()) if len(target) else np.nan, 3),
            })
    return pd.DataFrame(rows)


def false_alarm_report(tel: pd.DataFrame, events: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Events on normal captures, excluding channels of known faults."""
    normal_ids = set(tel.loc[_normal_captures(tel, cfg), "orbit_id"])
    faulty = {(f["satellite"], c) for f in cfg.get("known_faults", []) for c in f["channels"]}
    ev = events[events["orbit_id"].isin(normal_ids)]
    # boolean arrays via .loc: an empty Python list would be read as a column selection
    keep = np.array([(s, c) not in faulty for s, c in zip(ev["satellite"], ev["channel"])], dtype=bool)
    ev = ev.loc[keep]
    return ev.loc[(ev["severity"].map(SEVERITY_RANK) >= SEVERITY_RANK["warning"]).to_numpy(dtype=bool)]


def summary(tel: pd.DataFrame, events: pd.DataFrame, cfg: Config) -> dict:
    kf = known_fault_report(tel, events, cfg)
    fa = false_alarm_report(tel, events, cfg)
    n_normal = tel.loc[_normal_captures(tel, cfg), "orbit_id"].nunique()
    return {
        "known_fault_capture_recall": round(float(kf["detected"].mean()), 3) if len(kf) else np.nan,
        "known_fault_sunlit_coverage": round(float(kf["sunlit_coverage"].mean()), 3) if len(kf) else np.nan,
        "normal_captures": n_normal,
        "other_events_per_capture": round(len(fa) / max(n_normal, 1), 3),
        "band_events_per_capture": round(float((fa["rule_id"] == "band").sum()) / max(n_normal, 1), 3),
        "captures_with_band_event": int(fa.loc[fa["rule_id"] == "band", "orbit_id"].nunique()),
    }


def sweep(tel: pd.DataFrame, cfg: Config, grid: dict[str, list] | None = None) -> pd.DataFrame:
    """Re-run the rules over a grid of band settings and report the trade-off."""
    grid = grid or {"k": [3.0, 4.0, 5.0, 6.0], "quantile_margin": [0.0, 0.05, 0.1, 0.2],
                    "min_duration_s": [20, 60]}
    keys = list(grid)
    rows = []
    for values in itertools.product(*(grid[k] for k in keys)):
        params = dict(zip(keys, values))
        res = run_rules(tel, cfg, **params)
        rows.append({**params, **summary(tel, res.events, cfg)})
    return pd.DataFrame(rows)
