"""Orbit and eclipse context for a capture: computed facts, not retrieved text.

Answers "could geometry explain this?" for the advisor:
  * the capture's eclipse fraction vs the fleet's normal range (beta-angle season),
  * whether a solar eclipse (Moon's shadow; can dim the panels) or a lunar eclipse (no EPS
    effect) happened within a day of the capture date.

The eclipse calendar is static (dataset period 2020-2022). An exact shadow computation from a
TLE needs the capture's absolute start time, which the dataset does not record; that is listed
as a limitation in every context so the advisor does not over-claim.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

SOLAR_ECLIPSES = {date(2020, 6, 21): "annular", date(2020, 12, 14): "total",
                  date(2021, 6, 10): "annular", date(2021, 12, 4): "total"}
LUNAR_ECLIPSES = {date(2020, 1, 10): "penumbral", date(2020, 6, 5): "penumbral", date(2020, 7, 5): "penumbral",
                  date(2020, 11, 30): "penumbral", date(2021, 5, 26): "total", date(2021, 11, 19): "partial"}
NEAR_DAYS = 1


def _nearest(d: date, table: dict) -> tuple[date, str, int] | None:
    best = min(table, key=lambda x: abs((x - d).days))
    return best, table[best], (best - d).days


def orbit_context(orbit_id: str, orbits: pd.DataFrame) -> dict:
    o = orbits.set_index("orbit_id")
    if orbit_id not in o.index:
        return {"facts": [], "limitations": ["Capture not in the orbit table (e.g. an injected test run)."]}
    row = o.loc[orbit_id]
    normal = orbits[~orbits["is_ground_test"] & orbits["suspect_reason"].isna()]["eclipse_frac"]
    lo, med, hi = normal.quantile([0.1, 0.5, 0.9])
    facts, flags = [], {}
    frac = row["eclipse_frac"]
    if bool(row["is_ground_test"]):
        facts.append("This is a ground-test capture, not on-orbit telemetry.")
    if np.isfinite(frac):
        where = "below" if frac < lo else "above" if frac > hi else "within"
        facts.append(f"Eclipse fraction {frac:.0%} is {where} the fleet's usual range "
                     f"({lo:.0%}-{hi:.0%}, median {med:.0%}).")
        flags["eclipse_fraction"] = where
        if where == "below":
            facts.append("A short or absent eclipse fits a high beta-angle season: the satellite stays in the Sun "
                         "longer, panels run hotter and the battery cycles less.")
        if pd.notna(row.get("longest_eclipse_segment_min")) and row["longest_eclipse_segment_min"] > 36:
            facts.append(f"Longest eclipse {row['longest_eclipse_segment_min']:.1f} min exceeds the ~36 min "
                         f"physical maximum at ~400 km.")
    if pd.notna(row["date"]):
        d = pd.Timestamp(row["date"]).date()
        s_day, s_kind, s_off = _nearest(d, SOLAR_ECLIPSES)
        l_day, l_kind, l_off = _nearest(d, LUNAR_ECLIPSES)
        flags["solar_eclipse_near"] = abs(s_off) <= NEAR_DAYS
        flags["lunar_eclipse_near"] = abs(l_off) <= NEAR_DAYS
        if flags["solar_eclipse_near"]:
            facts.append(f"{_a(s_kind)} {s_kind} solar eclipse occurred on {s_day} ({s_off:+d} day(s)). If the satellite crossed "
                         f"the Moon's shadow, all panels would dim together for a few minutes.")
        else:
            facts.append(f"No solar eclipse within {NEAR_DAYS} day of {d} (nearest: {s_kind}, {s_day}, "
                         f"{s_off:+d} days), so Moon shadowing cannot explain reduced generation.")
        if flags["lunar_eclipse_near"]:
            facts.append(f"{_a(l_kind)} {l_kind} lunar eclipse occurred on {l_day}; lunar eclipses do not affect the EPS.")
    return {"facts": facts, "flags": flags,
            "limitations": ["Exact shadow entry/exit from a TLE needs the capture's absolute start time, which the "
                            "dataset does not record; eclipse state here is measured from the panel voltages."]}


def _a(word: str) -> str:
    return "An" if word[:1].lower() in "aeiou" else "A"
