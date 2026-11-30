"""Learn per-satellite x regime x channel thresholds from healthy data.

Two methods, picked per channel in ``rules.band.methods``:

* ``mad``      median ± k·1.4826·MAD. Good for smooth channels (temperatures, battery V).
* ``quantile`` [q_lo, q_hi] widened by ``quantile_margin`` of the band width. Needed for
               stepped (4.66 mA LSB) or heavily skewed channels, where MAD collapses to 0.

A satellite gets its own row only when it has enough healthy samples in that regime;
otherwise the fleet-wide row (satellite = "*") is used.
"""

from __future__ import annotations

import pandas as pd

from .config import Config
from .schema import CHANNELS
from .stats import healthy_values

FLEET = "*"
_MAD_TO_SIGMA = 1.4826


def channel_method(channel: str, methods: dict[str, str]) -> str:
    for key, method in methods.items():
        if key != "default" and (channel == key or channel.endswith(key)):
            return method
    return methods.get("default", "quantile")


def _band(x: pd.Series, method: str, bcfg: dict) -> tuple[float, float, float, str]:
    med = float(x.median())
    if method == "mad":
        sigma = float((x - med).abs().median()) * _MAD_TO_SIGMA
        if sigma > 0:
            return med, med - bcfg["k"] * sigma, med + bcfg["k"] * sigma, "mad"
        method = "quantile"  # degenerate spread -> fall through
    lo_q, hi_q = bcfg["quantiles"]
    lo, hi = float(x.quantile(lo_q)), float(x.quantile(hi_q))
    margin = bcfg["quantile_margin"] * (hi - lo)
    return med, lo - margin, hi + margin, "quantile"


def learn_thresholds(df: pd.DataFrame, cfg: Config, **overrides) -> pd.DataFrame:
    """Return one row per (satellite|*, illumination, channel) with lower/upper limits."""
    bcfg = {**cfg["rules"]["band"], **overrides}
    base = healthy_values(df, cfg)
    base = base[base["illumination"].astype(str).isin(["sunlit", "eclipse"])]
    # Keep the guard zone around transitions out of the baseline as well.
    guard = cfg["rules"]["transition_guard_s"] / 60.0
    near = (base["min_since_eclipse_entry"] < guard) | (base["min_since_eclipse_exit"] < guard)
    base = base[~near.fillna(False)]

    regime_free = bcfg.get("regime_free", [])
    rows = []
    groups = [(FLEET, base)] + [(s, g) for s, g in base.groupby("satellite")]
    for sat, g in groups:
        min_n = 1 if sat == FLEET else bcfg["min_samples_per_group"]
        for c in CHANNELS:
            method = channel_method(c, bcfg["methods"])
            if any(c == k or c.endswith(k) for k in regime_free):
                # One band for both regimes, stored under each regime key.
                x = g[c].dropna()
                if len(x) < min_n:
                    continue
                med, lo, hi, used = _band(x, method, bcfg)
                for regime in ("sunlit", "eclipse"):
                    rows.append({"satellite": sat, "illumination": regime, "channel": c, "method": used + "/any",
                                 "n": len(x), "median": med, "lower": lo, "upper": hi})
                continue
            for regime, gr in g.groupby(g["illumination"].astype(str)):
                x = gr[c].dropna()
                if len(x) < min_n:
                    continue
                med, lo, hi, used = _band(x, method, bcfg)
                rows.append({"satellite": sat, "illumination": regime, "channel": c, "method": used,
                             "n": len(x), "median": med, "lower": lo, "upper": hi})
    return pd.DataFrame(rows).round(4)


def lookup(thresholds: pd.DataFrame) -> dict[tuple[str, str, str], tuple[float, float]]:
    """{(satellite, illumination, channel): (lower, upper)} including fleet rows."""
    return {(r.satellite, r.illumination, r.channel): (r.lower, r.upper) for r in thresholds.itertuples()}


def limits_for(table: dict, satellite: str, illumination: str, channel: str) -> tuple[float, float] | None:
    return table.get((satellite, illumination, channel)) or table.get((FLEET, illumination, channel))
