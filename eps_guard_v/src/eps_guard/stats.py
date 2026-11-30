"""Healthy-baseline selection and EDA-driven robust thresholds.

Thresholds are learned separately for sunlit and eclipse samples, because almost every
EPS channel behaves differently in the two regimes (panel currents drop to the floor,
the battery switches from charging to discharging).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config
from .schema import CHANNELS

# MAD -> standard-deviation factor for normally distributed data.
_MAD_TO_SIGMA = 1.4826


def healthy_mask(df: pd.DataFrame, cfg: Config) -> pd.Series:
    """Rows usable for baseline statistics: on-orbit, not in a suspect orbit."""
    suspect = set(cfg.get("suspect_orbits", {}))
    return ~df["is_ground_test"] & ~df["orbit_id"].isin(suspect)


def healthy_values(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Channel values with known-faulty channels blanked out (per satellite)."""
    base = df.loc[healthy_mask(df, cfg)].copy()
    for f in cfg.get("known_faults", []):
        rows = base["satellite"] == f["satellite"]
        base.loc[rows, f["channels"]] = np.nan
    return base


def robust_thresholds(
    df: pd.DataFrame,
    cfg: Config,
    k: float = 4.0,
    quantiles: tuple[float, float] = (0.001, 0.999),
    by: str = "illumination",
) -> pd.DataFrame:
    """Per channel x regime: median, MAD, median ± k·σ(MAD), and extreme quantiles.

    ``k`` is a starting point; it will be tuned on injected-fault data in a later phase.
    """
    base = healthy_values(df, cfg)
    base = base[base[by].astype(str) != "unknown"]
    rows = []
    for regime, g in base.groupby(by, observed=True):
        for c in CHANNELS:
            x = g[c].dropna()
            if x.empty:
                continue
            med = float(x.median())
            mad = float((x - med).abs().median()) * _MAD_TO_SIGMA
            rows.append(
                {
                    "channel": c,
                    by: regime,
                    "n": len(x),
                    "median": med,
                    "robust_sigma": mad,
                    "lower_mad": med - k * mad,
                    "upper_mad": med + k * mad,
                    f"q{quantiles[0]:g}": float(x.quantile(quantiles[0])),
                    f"q{quantiles[1]:g}": float(x.quantile(quantiles[1])),
                    "min": float(x.min()),
                    "max": float(x.max()),
                }
            )
    return pd.DataFrame(rows).round(4)
