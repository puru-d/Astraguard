"""Telemetry-integrity checks.

These flag problems with the *data* (lost frames, sensor error codes, impossible values,
one-sample glitches), not faults in the power system. Bad channel values are set to NaN
in the clean table so they cannot pollute EDA thresholds or detectors; the original
values stay in the raw table.

Severity order for ``quality_flag``: missing > sensor_sentinel > out_of_range > spike > ok.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config
from .schema import CHANNELS, limit_group

SEVERITY = ["missing", "sensor_sentinel", "out_of_range", "spike"]


def _spikes(x: pd.Series, threshold: float) -> pd.Series:
    """True where a value jumps away from both neighbours that agree with each other."""
    prev, nxt = x.shift(1), x.shift(-1)
    away = ((x - prev).abs() > threshold) & ((x - nxt).abs() > threshold)
    neighbours_agree = (prev - nxt).abs() <= threshold
    return (away & neighbours_agree).fillna(False)


def assess_quality(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Add quality_flag, quality_reason, is_valid; mask bad channel values to NaN."""
    qcfg = cfg["quality"]
    df = df.copy()
    issues: dict[str, dict[str, pd.Series]] = {k: {} for k in SEVERITY}

    for c in CHANNELS:
        issues["missing"][c] = df[c].isna()

    for c, codes in qcfg.get("sentinel_raw", {}).items():
        rc = f"raw_{c}"
        if rc in df.columns:
            issues["sensor_sentinel"][c] = df[rc].isin(codes)

    for c in CHANNELS:
        lo, hi = qcfg["limits"][limit_group(c)]
        issues["out_of_range"][c] = df[c].notna() & ((df[c] < lo) | (df[c] > hi))

    for c, thr in qcfg.get("spike_threshold", {}).items():
        # Ignore values already flagged so a sentinel isn't double-counted as a spike.
        already = issues["sensor_sentinel"].get(c, False) | issues["out_of_range"][c]
        clean = df[c].mask(already)
        issues["spike"][c] = (
            clean.groupby(df["orbit_id"], sort=False).transform(lambda s, _t=thr: _spikes(s, _t)).astype(bool)
        )

    flag = pd.Series("ok", index=df.index, dtype=object)
    reason_parts: list[pd.Series] = []
    # Walk from least to most severe so the most severe flag wins.
    for kind in reversed(SEVERITY):
        any_kind = pd.Series(False, index=df.index)
        names = pd.Series("", index=df.index, dtype=object)
        for c, mask in issues[kind].items():
            mask = pd.Series(mask, index=df.index).fillna(False).astype(bool)
            any_kind |= mask
            names = names.where(~mask, names + np.where(names == "", "", ",") + c)
        flag = flag.where(~any_kind, kind)
        reason_parts.append(np.where(any_kind, kind + ":" + names, ""))

    reasons = pd.DataFrame(reason_parts[::-1]).T
    df["quality_reason"] = reasons.apply(lambda r: "; ".join(x for x in r if x), axis=1).replace("", None)
    df["quality_flag"] = pd.Categorical(flag, categories=["ok", *SEVERITY])
    df["is_valid"] = df["quality_flag"] == "ok"

    # Mask invalid values (missing ones are NaN already).
    for kind in ("sensor_sentinel", "out_of_range", "spike"):
        for c, mask in issues[kind].items():
            df.loc[pd.Series(mask, index=df.index).fillna(False).astype(bool), c] = np.nan
    return df
