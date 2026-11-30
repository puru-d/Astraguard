"""Rule-based EPS anomaly detection with fault attribution.

Each rule looks at one capture and returns ``Hit`` objects: a per-sample boolean mask
plus what was compared (value vs threshold) and which channel(s) it concerns. The
engine then

1. merges hits closer than ``merge_gap_s`` and drops runs shorter than the rule's
   ``min_duration_s`` (debounce),
2. turns each run into an *event* with structured evidence (peak value, limit, regime,
   duration, message), escalating to ``critical`` where a rule defines a critical limit,
3. removes generic events already explained by a more specific one on the same channel
   (e.g. a band violation on +Y voltage during a dead-panel event).

The events table is the hand-off to attribution and RAG in later phases.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import Config
from .schema import BATTERY, CHANNELS, PANEL_TEMP, PANELS, channel_label
from .thresholds import learn_thresholds, limits_for, lookup

SEVERITY_RANK = {"info": 0, "warning": 1, "critical": 2}

# Specific rules outrank generic ones when they explain the same channel at the same time.
RULE_PRIORITY = {
    "dead_panel": 0,
    "degraded_panel": 1,
    "stuck_sensor": 2,
    "battery_overcurrent": 3,
    "battery_undervoltage": 3,
    "panel_over_temperature": 3,
    "battery_temperature": 3,
    "not_charging_in_sun": 4,
    "eclipse_duration": 4,
    "no_eclipse": 5,
    "band": 9,
}

EVENT_COLUMNS = [
    "event_id", "orbit_id", "satellite", "capture_status", "rule_id", "fault_type", "severity",
    "channel", "channels", "start_idx", "end_idx", "start_t_min", "end_t_min", "duration_s", "n_samples",
    "illumination", "comparison", "peak_value", "threshold", "median_value", "message",
]


@dataclass
class Hit:
    rule_id: str
    fault_type: str
    channel: str
    mask: np.ndarray
    value: np.ndarray
    threshold: np.ndarray | float
    comparison: str  # ">", "<" or "~" (value stays within a tolerance, i.e. stuck)
    channels: list[str] = field(default_factory=list)
    critical: float | None = None
    min_duration_s: float | None = None  # overrides the rule default


@dataclass
class Ctx:
    cfg: dict
    satellite: str
    thr: dict
    t: np.ndarray
    period: float
    guard: np.ndarray
    illum: np.ndarray


@dataclass
class RuleResult:
    events: pd.DataFrame
    flags: pd.DataFrame
    thresholds: pd.DataFrame


# ----------------------------------------------------------------------------- helpers


def _guard_mask(g: pd.DataFrame, guard_s: float) -> np.ndarray:
    """True for samples within ``guard_s`` of any eclipse entry/exit (either side)."""
    t = g["t_rel_s"].to_numpy(float)
    changes = t[g["illumination_change"].notna().to_numpy()]
    if len(changes) == 0:
        return np.zeros(len(g), bool)
    return (np.abs(t[:, None] - changes[None, :]) < guard_s).any(axis=1)


def _window_peaks(g: pd.DataFrame, cols: list[str], window_s: float) -> tuple[pd.DataFrame, np.ndarray]:
    """Trailing time-window maxima over *sunlit* samples. Returns (peaks, covered seconds)."""
    sun = g["illumination"].astype(str).eq("sunlit").to_numpy()
    peaks = pd.DataFrame(np.nan, index=g.index, columns=cols)
    span = np.zeros(len(g))
    if sun.sum() < 2:
        return peaks, span
    s = g.loc[sun, cols + ["t_rel_s"]].copy()
    s.index = pd.to_timedelta(s["t_rel_s"], unit="s")
    roll = s[cols].rolling(f"{int(window_s)}s")
    peaks.loc[sun, cols] = roll.max().to_numpy()
    tmin = s["t_rel_s"].rolling(f"{int(window_s)}s").min().to_numpy()
    span[sun] = s["t_rel_s"].to_numpy() - tmin
    return peaks, span


def _window_stat(g: pd.DataFrame, cols: list[str], window_s: float, q: float) -> tuple[pd.DataFrame, np.ndarray]:
    """Trailing time-window quantile over *sunlit* samples. Returns (stat, covered seconds)."""
    sun = g["illumination"].astype(str).eq("sunlit").to_numpy()
    stat = pd.DataFrame(np.nan, index=g.index, columns=cols)
    span = np.zeros(len(g))
    if sun.sum() < 2:
        return stat, span
    s = g.loc[sun, cols + ["t_rel_s"]].copy()
    s.index = pd.to_timedelta(s["t_rel_s"], unit="s")
    stat.loc[sun, cols] = s[cols].rolling(f"{int(window_s)}s").quantile(q).to_numpy()
    tmin = s["t_rel_s"].rolling(f"{int(window_s)}s").min().to_numpy()
    span[sun] = s["t_rel_s"].to_numpy() - tmin
    return stat, span


# ------------------------------------------------------------------------------- rules


def rule_band(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    for ch in CHANNELS:
        lo = np.full(len(g), np.nan)
        hi = np.full(len(g), np.nan)
        for regime in ("sunlit", "eclipse"):
            lim = limits_for(c.thr, c.satellite, regime, ch)
            if lim:
                sel = c.illum == regime
                lo[sel], hi[sel] = lim
        x = g[ch].to_numpy(float)
        ok = np.isfinite(x) & np.isfinite(lo)
        if not ch.endswith("temp_c"):
            ok &= ~c.guard  # V/I jump at transitions; temperatures do not
        yield Hit("band", "out_of_family", ch, ok & (x > hi), x, hi, ">", [ch])
        yield Hit("band", "out_of_family", ch, ok & (x < lo), x, lo, "<", [ch])


def _panel_window_rule(g: pd.DataFrame, c: Ctx, rcfg: dict) -> tuple[pd.DataFrame, np.ndarray]:
    vcols = [f"{p}_voltage_v" for p in PANELS]
    peaks, span = _window_peaks(g, vcols, rcfg["window_s"])
    return peaks, span >= rcfg["min_window_coverage_s"] - c.period


def rule_dead_panel(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    r = c.cfg["dead_panel"]
    peaks, covered = _panel_window_rule(g, c, r)
    for p in PANELS:
        own = peaks[f"{p}_voltage_v"].to_numpy()
        others = peaks.drop(columns=f"{p}_voltage_v").median(axis=1).to_numpy()
        mask = covered & (own < r["dead_voltage_v"]) & (others >= r["others_lit_voltage_v"])
        yield Hit("dead_panel", "panel_open_circuit", f"{p}_voltage_v", mask, own, r["dead_voltage_v"], "<",
                  [f"{p}_voltage_v", f"{p}_current_ma"])


def rule_degraded_panel(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    r = c.cfg["degraded_panel"]
    dead_v = c.cfg["dead_panel"]["dead_voltage_v"]
    peaks, covered = _panel_window_rule(g, c, r)
    for p in PANELS:
        own = peaks[f"{p}_voltage_v"].to_numpy()
        others = peaks.drop(columns=f"{p}_voltage_v").median(axis=1).to_numpy()
        limit = r["ratio"] * others
        mask = covered & (own >= dead_v) & (own < limit) & (others >= r["others_lit_voltage_v"])
        yield Hit("degraded_panel", "panel_degradation", f"{p}_voltage_v", mask, own, limit, "<",
                  [f"{p}_voltage_v", f"{p}_current_ma"])


def rule_stuck_sensor(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    """A panel reading that stays flat over a long sunlit window while its siblings move.

    The satellite spins (~3 deg/s), so over ~15 min of sunlight every healthy panel's
    current and voltage swing widely (healthy minimum swing ~40 mA). A flat line means
    a frozen sensor or a panel that produces nothing.
    """
    r = c.cfg["stuck_sensor"]
    tol, active = r["tolerance"], r["others_active_spread"]
    spread, level = {}, {}
    covered = None
    for qty in ("current_ma", "voltage_v"):
        cols = [f"{p}_{qty}" for p in PANELS]
        lo, span = _window_stat(g, cols, r["window_s"], 0.05)
        hi, _ = _window_stat(g, cols, r["window_s"], 0.95)
        level[qty], _ = _window_stat(g, cols, r["window_s"], 0.5)
        spread[qty] = hi - lo
        covered = span >= r["min_window_coverage_s"] - c.period
    for qty, other_qty in (("current_ma", "voltage_v"), ("voltage_v", "current_ma")):
        for p in PANELS:
            ch = f"{p}_{qty}"
            own = spread[qty][ch].to_numpy()
            siblings = spread[qty].drop(columns=ch).median(axis=1).to_numpy()
            # Evidence the reading *should* move: siblings swing, or this panel's other
            # quantity swings (a lit/unlit cycle shows in current even when voltages sit
            # at the bus most of the time).
            moving = (siblings >= active[qty]) | (spread[other_qty][f"{p}_{other_qty}"].to_numpy() >= active[other_qty])
            # A flat line at the dark level is just a face turned away from the Sun;
            # only a flat line *above* it is a frozen reading.
            mask = covered & (own <= tol[qty]) & moving & (level[qty][ch].to_numpy() > r["dark_level"][qty])
            yield Hit("stuck_sensor", "stuck_sensor", ch, mask, own, tol[qty], "<", [ch])


def rule_battery_overcurrent(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    r = c.cfg["battery_overcurrent"]
    x = g["battery_current_ma"].to_numpy(float)
    yield Hit("battery_overcurrent", "battery_overcurrent_discharge", "battery_current_ma",
              np.nan_to_num(x) > r["discharge_limit_ma"], x, r["discharge_limit_ma"], ">",
              ["battery_current_ma"], critical=r["critical_ma"])
    yield Hit("battery_overcurrent", "battery_overcurrent_charge", "battery_current_ma",
              np.nan_to_num(x) < r["charge_limit_ma"], x, r["charge_limit_ma"], "<",
              ["battery_current_ma"], critical=-r["critical_ma"])


def rule_not_charging_in_sun(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    """Battery discharges in sunlight *and* the energy balance says power is missing.

    Expected battery current = load - ratio * panel supply, with the load measured in this
    capture's eclipse. A partial solar eclipse lowers the supply and the battery follows
    (balance holds); a broken charge path keeps the supply but the charge never arrives.
    """
    r = c.cfg["not_charging_in_sun"]
    x = g["battery_current_ma"].to_numpy(float)
    supply = np.nan_to_num(g["total_panel_current_ma"].to_numpy(float))
    ecl = x[(c.illum == "eclipse") & ~c.guard]
    ecl = ecl[np.isfinite(ecl)]
    load = float(np.median(ecl)) if len(ecl) * c.period >= 300 else r["default_load_ma"]
    expected = load - r["supply_to_battery_ratio"] * supply
    limit = expected + r["min_residual_ma"]
    xv = np.nan_to_num(x, nan=-np.inf)
    mask = ((c.illum == "sunlit") & ~c.guard & (supply > r["min_panel_current_ma"])
            & (xv > r["min_discharge_ma"]) & (xv > limit))
    yield Hit("not_charging_in_sun", "charge_path_fault", "battery_current_ma", mask, x,
              np.maximum(limit, r["min_discharge_ma"]), ">", ["battery_current_ma", "total_panel_current_ma"])


def rule_battery_undervoltage(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    r = c.cfg["battery_undervoltage"]
    x = g["battery_voltage_v"].to_numpy(float)
    yield Hit("battery_undervoltage", "battery_undervoltage", "battery_voltage_v",
              np.isfinite(x) & (x < r["warning_v"]), x, r["warning_v"], "<", ["battery_voltage_v"],
              critical=r["critical_v"])


def rule_panel_over_temperature(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    r = c.cfg["panel_over_temperature"]
    for ch in PANEL_TEMP:
        x = g[ch].to_numpy(float)
        yield Hit("panel_over_temperature", "panel_over_temperature", ch, np.isfinite(x) & (x > r["warning_c"]),
                  x, r["warning_c"], ">", [ch], critical=r["critical_c"])


def rule_battery_temperature(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    r = c.cfg["battery_temperature"]
    x = g["battery_temp_c"].to_numpy(float)
    charging = g["battery_mode"].astype(str).eq("charging").to_numpy()
    yield Hit("battery_temperature", "battery_cold_charging", "battery_temp_c",
              charging & np.isfinite(x) & (x < r["charge_min_c"]), x, r["charge_min_c"], "<",
              ["battery_temp_c", "battery_current_ma"])
    yield Hit("battery_temperature", "battery_over_temperature", "battery_temp_c",
              np.isfinite(x) & (x > r["max_c"]), x, r["max_c"], ">", ["battery_temp_c"])


def rule_eclipse_duration(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    r = c.cfg["eclipse_duration"]
    seg = g["eclipse_segment_id"]
    dur = np.full(len(g), np.nan)
    mask = np.zeros(len(g), bool)
    for _, idx in g.groupby(seg, dropna=True).groups.items():
        pos = g.index.get_indexer(idx)
        minutes = (c.t[pos].max() - c.t[pos].min() + c.period) / 60.0
        dur[pos] = minutes
        if minutes > r["max_eclipse_min"]:
            mask[pos] = True
    yield Hit("eclipse_duration", "extended_eclipse", "illumination", mask, dur, r["max_eclipse_min"], ">",
              ["illumination", "total_panel_current_ma"], min_duration_s=0)


def rule_no_eclipse(g: pd.DataFrame, c: Ctx) -> Iterator[Hit]:
    r = c.cfg["no_eclipse"]
    known = c.illum != "unknown"
    span_orbits = (c.t.max() - c.t.min()) / (c.cfg["_period_s"])
    if span_orbits >= r["min_capture_orbits"] and known.any() and not (c.illum == "eclipse").any():
        frac = np.full(len(g), 0.0)
        yield Hit("no_eclipse", "no_eclipse_observed", "illumination", known.copy(), frac, 0.0, "~",
                  ["illumination"], min_duration_s=0)


RULES: dict[str, Callable[[pd.DataFrame, Ctx], Iterator[Hit]]] = {
    "band": rule_band,
    "dead_panel": rule_dead_panel,
    "degraded_panel": rule_degraded_panel,
    "stuck_sensor": rule_stuck_sensor,
    "battery_overcurrent": rule_battery_overcurrent,
    "not_charging_in_sun": rule_not_charging_in_sun,
    "battery_undervoltage": rule_battery_undervoltage,
    "panel_over_temperature": rule_panel_over_temperature,
    "battery_temperature": rule_battery_temperature,
    "eclipse_duration": rule_eclipse_duration,
    "no_eclipse": rule_no_eclipse,
}

# ------------------------------------------------------------------------------ engine


def _runs(mask: np.ndarray, t: np.ndarray, gap_s: float) -> list[tuple[int, int]]:
    """Contiguous True runs (inclusive index pairs), merging runs separated by <= gap_s."""
    idx = np.flatnonzero(mask)
    if len(idx) == 0:
        return []
    runs, start, prev = [], idx[0], idx[0]
    for i in idx[1:]:
        if t[i] - t[prev] > gap_s:
            runs.append((start, prev))
            start = i
        prev = i
    runs.append((start, prev))
    return runs


def _fmt(v: float, ch: str) -> str:
    if ch == "illumination":
        return f"{v:.1f} min"
    unit = channel_label(ch).rsplit("(", 1)[-1].rstrip(")") if ch in CHANNELS else ""
    return f"{v:.2f} {unit}".strip()


def _events_from_hit(h: Hit, g: pd.DataFrame, c: Ctx, rcfg: dict, gap_s: float) -> list[dict]:
    min_dur = h.min_duration_s if h.min_duration_s is not None else rcfg.get("min_duration_s", 0)
    out = []
    thr_arr = np.broadcast_to(np.asarray(h.threshold, dtype=float), (len(g),))
    for a, b in _runs(h.mask, c.t, gap_s):
        dur = c.t[b] - c.t[a] + c.period
        if dur < min_dur:
            continue
        seg = slice(a, b + 1)
        vals = h.value[seg]
        if not np.isfinite(vals).any():
            continue
        k = int(np.nanargmin(vals) if h.comparison == "<" else np.nanargmax(vals))
        peak, thr = float(vals[k]), float(thr_arr[a + k])
        sev = rcfg.get("severity", "warning")
        if h.critical is not None and ((h.comparison == ">" and peak >= h.critical) or
                                       (h.comparison == "<" and peak <= h.critical)):
            sev = "critical"
        regimes = pd.Series(c.illum[seg]).value_counts()
        regime = regimes.index[0] if len(regimes) else "unknown"
        what = channel_label(h.channel) if h.channel in CHANNELS else "Eclipse"
        if h.comparison == "~":
            msg = (f"{what} did not change across an eclipse transition (spread {_fmt(peak, h.channel)})"
                   if h.rule_id == "stuck_sensor" else "No eclipse seen during a capture of about one orbit or more")
        else:
            word = "above" if h.comparison == ">" else "below"
            msg = f"{what} {_fmt(peak, h.channel)} {word} limit {_fmt(thr, h.channel)} for {dur:.0f} s ({regime})"
        out.append({
            "rule_id": h.rule_id, "fault_type": h.fault_type, "severity": sev,
            "channel": h.channel, "channels": ",".join(h.channels or [h.channel]),
            "start_idx": int(a), "end_idx": int(b),
            "start_t_min": round(c.t[a] / 60, 3), "end_t_min": round(c.t[b] / 60, 3),
            "duration_s": round(float(dur), 1), "n_samples": int(b - a + 1),
            "illumination": regime, "comparison": h.comparison,
            "peak_value": round(peak, 4), "threshold": round(thr, 4),
            "median_value": round(float(np.nanmedian(vals)), 4), "message": msg,
        })
    return out


def _dedupe(ev: pd.DataFrame) -> pd.DataFrame:
    """Drop events whose channel is already explained by a higher-priority overlapping event."""
    if ev.empty:
        return ev
    ev = ev.assign(prio_=ev["rule_id"].map(RULE_PRIORITY).fillna(9)).sort_values("prio_", kind="stable")
    keep, kept = [], []
    for row in ev.itertuples():
        explained = any(
            k.rule_id != row.rule_id and k.prio_ < row.prio_ and row.channel in k.channels.split(",")
            and k.start_idx <= row.end_idx and row.start_idx <= k.end_idx
            for k in kept
        )
        keep.append(not explained)
        if not explained:
            kept.append(row)
    return ev[keep].drop(columns="prio_").sort_values(["start_idx", "rule_id"], kind="stable")


def _capture_status(g: pd.DataFrame, cfg: Config) -> str:
    if bool(g["is_ground_test"].iat[0]):
        return "ground_test"
    if g["orbit_id"].iat[0] in cfg.get("suspect_orbits", {}):
        return "suspect"
    return "normal"


def detect_orbit(g: pd.DataFrame, cfg: Config, thr_table: dict) -> pd.DataFrame:
    g = g.reset_index(drop=True)
    rcfg = dict(cfg["rules"])
    rcfg["_idle_ma"] = cfg["battery"]["idle_current_ma"]
    rcfg["_period_s"] = cfg["orbit_period_min"] * 60.0
    t = g["t_rel_s"].to_numpy(float)
    period = float(g["sample_period_s"].iat[0]) if np.isfinite(g["sample_period_s"].iat[0]) else 10.0
    c = Ctx(cfg=rcfg, satellite=g["satellite"].iat[0], thr=thr_table, t=t, period=period,
            guard=_guard_mask(g, rcfg["transition_guard_s"]), illum=g["illumination"].astype(str).to_numpy())
    events = []
    for rule_id, fn in RULES.items():
        r = rcfg.get(rule_id, {})
        if not r.get("enabled", True):
            continue
        for h in fn(g, c):
            if h.mask.any():
                events += _events_from_hit(h, g, c, r, r.get("merge_gap_s", rcfg["merge_gap_s"]))
    ev = pd.DataFrame(events)
    if ev.empty:
        return pd.DataFrame(columns=EVENT_COLUMNS)
    ev = _dedupe(ev)
    ev.insert(0, "orbit_id", g["orbit_id"].iat[0])
    ev.insert(1, "satellite", c.satellite)
    ev.insert(2, "capture_status", _capture_status(g, cfg))
    return ev


def _flags(tel: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Per-sample view of the events (one row per telemetry sample)."""
    f = tel[["orbit_id", "sample_idx"]].copy()
    f["max_severity"] = None
    f["rule_ids"] = None
    f["fault_types"] = None
    f["channels"] = None
    rank = np.full(len(f), -1)
    pos = {k: v for k, v in zip(zip(f["orbit_id"], f["sample_idx"]), range(len(f)))}
    acc: dict[int, list[tuple[str, str, str]]] = {}
    for e in events.itertuples():
        for s in range(e.start_idx, e.end_idx + 1):
            i = pos.get((e.orbit_id, s))
            if i is None:
                continue
            acc.setdefault(i, []).append((e.rule_id, e.fault_type, e.channel))
            rank[i] = max(rank[i], SEVERITY_RANK[e.severity])
    inv = {v: k for k, v in SEVERITY_RANK.items()}
    for i, items in acc.items():
        f.iat[i, 3] = ",".join(sorted({a for a, _, _ in items}))
        f.iat[i, 4] = ",".join(sorted({b for _, b, _ in items}))
        f.iat[i, 5] = ",".join(sorted({c for _, _, c in items}))
    f["max_severity"] = [inv.get(r) for r in rank]
    f["is_anomaly"] = rank >= SEVERITY_RANK["warning"]
    return f


def run_rules(tel: pd.DataFrame, cfg: Config, thresholds: pd.DataFrame | None = None, **band_overrides) -> RuleResult:
    thresholds = thresholds if thresholds is not None else learn_thresholds(tel, cfg, **band_overrides)
    if band_overrides:
        cfg = Config({**cfg.data, "rules": {**cfg["rules"], "band": {**cfg["rules"]["band"], **band_overrides}}},
                     cfg.root)
    table = lookup(thresholds)
    parts = [detect_orbit(g, cfg, table) for _, g in tel.groupby("orbit_id", sort=False)]
    parts = [p for p in parts if not p.empty]
    if parts:
        events = pd.concat(parts, ignore_index=True)
        events.insert(0, "event_id", [f"EV{i:05d}" for i in range(len(events))])
        events = events[EVENT_COLUMNS]
    else:
        events = pd.DataFrame(columns=EVENT_COLUMNS)
    return RuleResult(events=events, flags=_flags(tel, events), thresholds=thresholds)
