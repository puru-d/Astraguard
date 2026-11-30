"""Incidents: group related events, run automated evidence checks, rank a diagnosis.

An *incident* is one problem as an operator would see it: the overcurrent spike and the
voltage sag it causes, or a dead panel's events across several sunlit stretches of a
capture. For each incident we

1. pick the primary event (most specific rule, then severity, then duration),
2. run the automated "first checks" from the fault catalogue against the telemetry
   (each returns supports / contradicts / neutral, with numbers),
3. compute a transparent confidence score and a most-likely cause,
4. attach fleet history (does it recur in other captures?) and a retrieval query.

The resulting evidence package is the input to the RAG step (Phase 6).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from .config import Config
from .faults import load_catalogue
from .rules import RULE_PRIORITY, SEVERITY_RANK
from .schema import CHANNELS, PANELS, channel_label

LINK_GAP_MIN = 2.0          # events closer than this (and related) form one incident
ML_PRIORITY = 8

# Fault-type pairs that are causally related when they happen at the same time.
RELATED = {
    frozenset({"battery_overcurrent_discharge", "battery_undervoltage"}),
    frozenset({"charge_path_fault", "battery_undervoltage"}),
    frozenset({"battery_overcurrent_charge", "battery_over_temperature"}),
    frozenset({"extended_eclipse", "battery_undervoltage"}),
}
GEOMETRY = {"extended_eclipse", "no_eclipse_observed"}
PERSISTENT = {"panel_open_circuit", "panel_degradation", "stuck_sensor"}

COMPONENTS = {  # used in the retrieval query
    "Solar array": "solar panel cell string, panel harness, blocking diode, LMP8640 current-sense amplifier",
    "EPS telemetry / sensors": "EPS ADC channel, analogue multiplexer, LMP8640 current sensor",
    "Battery / power distribution": "NiMH 3S2P battery pack (Eneloop), ACS722 current sensor, load switches, latch-up protection",
    "Battery charger": "battery charge regulator, ACS722 current sensor",
    "Battery charger / power path": "battery charge regulator, power-path switch, solar input",
    "Battery": "NiMH 3S2P battery pack (Eneloop), depth of discharge, capacity fade",
    "Solar array / thermal": "solar panel thermistor, attitude spin rate, beta angle",
    "Battery / thermal": "NiMH battery thermistor, battery heater",
    "Orbit geometry / sensing": "eclipse prediction, TLE, beta angle, panel illumination sensing",
    "Orbit geometry / operations": "beta angle, eclipse season, operating mode",
}


@dataclass
class Evidence:
    check: str
    verdict: str            # "supports" | "contradicts" | "neutral"
    detail: str
    value: float | None = None
    weight: float = 1.0
    cause_hint: str | None = None
    hint_priority: int = 1  # higher = more specific cause; the most specific hint wins


@dataclass
class Incident:
    incident_id: str
    orbit_id: str
    satellite: str
    capture_status: str
    severity: str
    primary_event_id: str
    primary_rule: str
    fault_type: str
    fault_title: str
    subsystem: str
    channel: str
    channels: list[str]
    event_ids: list[str]
    fault_types: list[str]
    start_idx: int
    end_idx: int
    start_t_min: float
    end_t_min: float
    evidence: list[Evidence] = field(default_factory=list)
    confidence: float = 0.0
    confidence_label: str = ""
    confidence_breakdown: dict = field(default_factory=dict)
    likely_cause: str | None = None
    recurrence: dict = field(default_factory=dict)
    summary: str = ""
    rag_query: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["evidence"] = [asdict(e) for e in self.evidence]
        return d


# --------------------------------------------------------------------------- grouping


def _priority(rule_id: str) -> int:
    return ML_PRIORITY if rule_id.startswith("ml_") else RULE_PRIORITY.get(rule_id, 9)


def _related(a, b) -> bool:
    """Are two events (namedtuples) about the same problem?"""
    ca, cb = set(str(a.channels).split(",")), set(str(b.channels).split(","))
    if a.fault_type == b.fault_type and a.channel == b.channel:
        return True                               # same fault on the same channel, anywhere in the capture
    if (a.fault_type in PERSISTENT or b.fault_type in PERSISTENT) and ca & cb:
        return True                               # symptoms of a hardware fault that lasts the whole capture
    close = (a.start_t_min <= b.end_t_min + LINK_GAP_MIN) and (b.start_t_min <= a.end_t_min + LINK_GAP_MIN)
    if not close:
        return False
    if ca & cb:
        return True
    if frozenset({a.fault_type, b.fault_type}) in RELATED:
        return True
    if a.rule_id.startswith("ml_") or b.rule_id.startswith("ml_"):
        return True
    panel_ch = lambda cs: any(c.split("_", 1)[0] in PANELS for c in cs)  # noqa: E731
    if (a.fault_type in GEOMETRY and panel_ch(cb)) or (b.fault_type in GEOMETRY and panel_ch(ca)):
        return True
    return False


def group_events(events: pd.DataFrame) -> list[pd.DataFrame]:
    """Union-find over related events within each capture. Returns one frame per group."""
    groups = []
    for _, ev in events.groupby("orbit_id", sort=False):
        rows = list(ev.itertuples())
        parent = list(range(len(rows)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                if _related(rows[i], rows[j]):
                    parent[find(i)] = find(j)
        comp: dict[int, list[int]] = {}
        for i in range(len(rows)):
            comp.setdefault(find(i), []).append(i)
        for members in comp.values():
            groups.append(ev.iloc[sorted(members)])
    return groups


# ------------------------------------------------------------------------ evidence checks


def _seg(g: pd.DataFrame, inc: Incident) -> pd.DataFrame:
    return g.iloc[inc.start_idx:inc.end_idx + 1]


def _panel(inc: Incident) -> str | None:
    head = inc.channel.split("_", 1)[0]
    return head if head in PANELS else None


def _swing(x: pd.Series) -> float:
    x = x.dropna()
    return float(x.quantile(0.95) - x.quantile(0.05)) if len(x) else np.nan


def check_panel_lit(g, inc, ctx) -> list[Evidence]:
    """Is the face still being lit? Its temperature should swing like the other faces."""
    p = _panel(inc)
    if p is None or inc.fault_type not in PANEL_FAULTS:
        return []
    w = _seg(g, inc)
    sun = w["illumination"].astype(str).eq("sunlit")
    own = _swing(w.loc[sun, f"{p}_temp_c"])
    sib = np.nanmedian([_swing(w.loc[sun, f"{q}_temp_c"]) for q in PANELS if q != p])
    if not np.isfinite(own) or not np.isfinite(sib) or sib <= 0:
        return [Evidence("Face still illuminated", "neutral", "Not enough sunlit temperature data.")]
    ratio = own / sib
    if ratio >= 0.5:
        return [Evidence("Face still illuminated", "supports",
                         f"{PANELS[p]} temperature swings {own:.1f} °C in sunlight vs {sib:.1f} °C for the other "
                         f"faces, so the face is being lit. The missing power is an electrical fault, not attitude.",
                         ratio, cause_hint="electrical fault in the panel string or its harness")]
    return [Evidence("Face still illuminated", "contradicts",
                     f"{PANELS[p]} temperature barely moves ({own:.1f} °C vs {sib:.1f} °C): the face may not be "
                     f"lit (attitude) or its thermistor is also affected.", ratio,
                     cause_hint="attitude / shadowing, or a common sensing fault")]


def check_current_frozen(g, inc, ctx) -> list[Evidence]:
    p = _panel(inc)
    if p is None or inc.fault_type not in PANEL_FAULTS:
        return []
    w = _seg(g, inc)
    i = w.loc[w["illumination"].astype(str).eq("sunlit"), f"{p}_current_ma"].dropna()
    if i.empty:
        return []
    spread = _swing(i)
    if spread <= 10:
        return [Evidence("Panel current reading", "supports",
                         f"{PANELS[p]} current stays at {i.median():.2f} mA in sunlight (spread {spread:.1f} mA): no "
                         f"power is delivered; a constant non-zero value is most likely the sensor's offset.", spread)]
    return [Evidence("Panel current reading", "neutral",
                     f"{PANELS[p]} current still varies ({spread:.0f} mA spread in sunlight).", spread)]


def check_voltage_cap(g, inc, ctx) -> list[Evidence]:
    """Degradation: a cap near half the bus voltage fits the loss of one of two series cells."""
    p = _panel(inc)
    if p is None or inc.fault_type != "panel_degradation":
        return []
    w = _seg(g, inc)
    sun = w["illumination"].astype(str).eq("sunlit")
    own = w.loc[sun, f"{p}_voltage_v"].quantile(0.99)
    sib = np.nanmedian([w.loc[sun, f"{q}_voltage_v"].quantile(0.99) for q in PANELS if q != p])
    ratio = own / sib if sib else np.nan
    hint = None
    if 0.4 <= ratio <= 0.7:
        hint = "loss of one of the two series cells in the panel string"
        detail = (f"Peak {own:.2f} V is {ratio:.0%} of the other faces' {sib:.2f} V, consistent with one of the two "
                  f"series cells no longer contributing.")
    else:
        detail = f"Peak {own:.2f} V is {ratio:.0%} of the other faces' {sib:.2f} V."
    return [Evidence("Voltage cap level", "supports", detail, ratio, cause_hint=hint, hint_priority=2)]


def check_other_quantity_moves(g, inc, ctx) -> list[Evidence]:
    """Stuck sensor: if the same panel's other quantity still swings, the sensor (not the panel) froze."""
    if inc.fault_type != "stuck_sensor" or _panel(inc) is None:
        return []
    p, qty = inc.channel.split("_", 1)
    other = f"{p}_current_ma" if qty == "voltage_v" else f"{p}_voltage_v"
    seg = _seg(g, inc)
    spread = _swing(seg[other])
    thr = 100 if other.endswith("current_ma") else 1.0
    if spread >= thr:
        return [Evidence("Same panel's other reading", "supports",
                         f"{channel_label(other)} still swings {spread:.2f} while {channel_label(inc.channel)} is flat, "
                         f"so the panel works and the reading froze.", spread,
                         cause_hint="frozen ADC/multiplexer channel or sensor supply", hint_priority=2)]
    return [Evidence("Same panel's other reading", "contradicts",
                     f"{channel_label(other)} is also flat: the panel may genuinely be idle.", spread)]


def check_raw_constant(g, inc, ctx) -> list[Evidence]:
    raw = ctx.get("raw")
    if raw is None or inc.fault_type != "stuck_sensor":
        return []
    r = raw[(raw["orbit_id"] == inc.orbit_id)
            & raw["sample_idx"].between(inc.start_idx, inc.end_idx)].get(f"raw_{inc.channel}")
    if r is None or r.dropna().empty:
        return []
    n = r.dropna().nunique()
    return [Evidence("Raw telemetry code", "supports" if n == 1 else "neutral",
                     f"{n} distinct raw code(s) in the window" + (f" (always {r.dropna().iat[0]})" if n == 1 else ""), n)]


def check_pulse_pattern(g, inc, ctx) -> list[Evidence]:
    if inc.fault_type != "battery_overcurrent_discharge":
        return []
    lim = ctx["cfg"]["rules"]["battery_overcurrent"]["discharge_limit_ma"]
    seg = _seg(g, inc)
    hi = (seg["battery_current_ma"] > lim).to_numpy()
    t = seg["t_rel_s"].to_numpy()
    starts = t[1:][hi[1:] & ~hi[:-1]]
    if hi[0]:
        starts = np.r_[t[0], starts]
    out = [Evidence("Number of pulses", "neutral", f"{len(starts)} pulse(s) above {lim:.0f} mA.", len(starts))]
    if len(starts) >= 3:
        iv = np.diff(starts)
        cv = float(np.std(iv) / np.mean(iv))
        # sampling every ~10 s alone adds jitter of about one period to each interval
        period = float(g["sample_period_s"].iat[0]) if np.isfinite(g["sample_period_s"].iat[0]) else 10.0
        if cv < 0.25 + period / float(np.median(iv)):
            out.append(Evidence("Pulse regularity", "neutral",
                                f"Regular train: one pulse every {np.median(iv):.0f} s (variation {cv:.0%}). Regular "
                                f"pulses usually come from a scheduled load such as a transmitter duty cycle.",
                                float(np.median(iv)), cause_hint="scheduled high-power load (e.g. radio transmission)",
                                hint_priority=2))
        else:
            out.append(Evidence("Pulse regularity", "neutral", f"Irregular intervals (variation {cv:.0%}).", cv,
                                cause_hint="unplanned load or latch-up"))
    return out


def check_voltage_sag(g, inc, ctx) -> list[Evidence]:
    if inc.fault_type not in ("battery_overcurrent_discharge", "battery_undervoltage"):
        return []
    seg = _seg(g, inc)
    before = g.iloc[max(0, inc.start_idx - 30):inc.start_idx]["battery_voltage_v"].median()
    low = seg["battery_voltage_v"].min()
    after = g.iloc[inc.end_idx + 1:inc.end_idx + 31]["battery_voltage_v"].median()
    out = []
    if np.isfinite(before) and np.isfinite(low):
        sag = before - low
        out.append(Evidence("Battery voltage response", "supports" if sag >= 0.05 else "neutral",
                            f"Battery voltage {before:.2f} V before, {low:.2f} V minimum ({sag:.2f} V sag)"
                            + (f", {after:.2f} V after." if np.isfinite(after) else "."), sag))
        if (np.isfinite(after) and after >= before - 0.03
                and "battery_overcurrent_discharge" in inc.fault_types):
            out.append(Evidence("Recovery", "neutral", "Voltage recovers afterwards: a transient load, not lost "
                                "capacity.", after - low, cause_hint="transient high load"))
    if inc.fault_type == "battery_undervoltage" and "battery_overcurrent_discharge" not in inc.fault_types:
        out.append(Evidence("Concurrent current spike", "neutral", "No current spike at the same time: low voltage "
                            "comes from state of charge or capacity, not a load sag.",
                            cause_hint="deep discharge or capacity fade", hint_priority=2))
    return out


def check_full_battery(g, inc, ctx) -> list[Evidence]:
    if inc.fault_type != "charge_path_fault":
        return []
    v = _seg(g, inc)["battery_voltage_v"]
    if v.median() >= 4.17:
        return [Evidence("Battery state of charge", "contradicts",
                         f"Battery voltage {v.median():.2f} V, at the 4.2 V charge limit: the charger may simply be "
                         f"tapering on a full battery.", v.median())]
    return [Evidence("Battery state of charge", "supports",
                     f"Battery voltage {v.median():.2f} V is below the charge limit, so it should be charging.",
                     v.median(), cause_hint="charge regulator or power-path failure")]


def check_overheat_context(g, inc, ctx) -> list[Evidence]:
    if inc.fault_type != "panel_over_temperature" or _panel(inc) is None:
        return []
    p = _panel(inc)
    seg = _seg(g, inc)
    lit = float((seg[f"{p}_current_ma"] > ctx["cfg"]["lit_panel_current_ma"]).mean())
    others = np.nanmax([seg[f"{q}_temp_c"].max() for q in PANELS if q != p])
    out = [Evidence("Face lit during the hot spell", "supports" if lit >= 0.5 else "neutral",
                    f"{PANELS[p]} delivered current in {lit:.0%} of the samples while hot.", lit,
                    cause_hint="face kept in the Sun for longer (spin/attitude)" if lit >= 0.5 else None)]
    peak = seg[f"{p}_temp_c"].max()
    isolated = others < peak - 30 and lit < 0.5
    out.append(Evidence("Other faces", "supports" if others < peak - 10 else "neutral",
                        f"Hottest other face peaked at {others:.1f} °C vs {peak:.1f} °C."
                        + (" One face this much hotter while lit less than half the time is hard to explain by "
                           "sunlight alone." if isolated else ""), others,
                        cause_hint="localized heating on that face or a thermistor fault" if isolated else None,
                        hint_priority=2))
    frac = ctx.get("eclipse_frac", {}).get(inc.orbit_id)
    fleet = ctx.get("fleet_eclipse_median")
    if frac is not None and fleet is not None and np.isfinite(frac):
        low = frac < fleet - 0.1
        out.append(Evidence("Eclipse fraction", "neutral",
                            f"{frac:.0%} of this capture in eclipse vs fleet median {fleet:.0%}"
                            + (": a short eclipse (high beta angle) leaves the satellite in the Sun longer." if low else "."),
                            frac, cause_hint="high beta-angle season" if low else None))
    return out


def check_geometry(g, inc, ctx) -> list[Evidence]:
    if inc.fault_type not in GEOMETRY:
        return []
    out = []
    ib = g["battery_current_ma"]
    cycle = (ib < -50).mean() > 0.2 and (ib > 50).mean() > 0.1
    special = not cycle and inc.fault_type == "no_eclipse_observed"
    out.append(Evidence("Battery charge/discharge cycle", "neutral",
                        "Normal charge/discharge cycle present." if cycle else
                        "No normal charge/discharge cycle in this recording.",
                        float(cycle), cause_hint="special mode or ground data" if special else None))
    if inc.fault_type == "no_eclipse_observed":
        out.append(Evidence("Season", "neutral", "No eclipse can be legitimate near maximum beta angle. Compute the "
                            "beta angle for the date from the TLE to confirm.", cause_hint="high beta angle"))
    return out


def check_out_of_family(g, inc, ctx) -> list[Evidence]:
    if inc.fault_type != "out_of_family":
        return []
    prim = ctx["events"].set_index("event_id").loc[inc.primary_event_id]
    if inc.primary_rule.startswith("ml_"):
        return [Evidence("Model disagreement", "neutral",
                         f"Virtual-sensor model cannot explain {channel_label(inc.channel)} from the other channels "
                         f"(score {prim['peak_value']:.2f} vs threshold {prim['threshold']:.2f}). No specific rule fired.",
                         float(prim["peak_value"]), cause_hint="sensor calibration drift or an unmodelled load")]
    word = "above" if prim["comparison"] == ">" else "below"
    return [Evidence("Outside learned range", "neutral",
                     f"{channel_label(inc.channel) if inc.channel in CHANNELS else inc.channel} {prim['peak_value']:.2f} "
                     f"{word} its learned limit {prim['threshold']:.2f} ({prim['illumination']}).",
                     float(prim["peak_value"]), cause_hint=_band_hint(inc.channel, prim["comparison"]))]


def _band_hint(channel: str, comparison: str) -> str:
    """Most common explanation for a reading outside its range, by channel and direction."""
    qty = channel.rsplit("_", 1)[0].split("_", 1)[-1] if channel in CHANNELS else channel
    high = comparison == ">"
    if channel == "battery_temp_c":
        return "battery heater stuck on, high load, or thermistor drift" if high else "heater off or thermistor fault"
    if channel == "battery_voltage_v":
        return "charge regulation fault or sensor offset" if high else "high load or reduced capacity"
    if channel == "battery_current_ma":
        return "unexpected load or current-sensor offset" if high else "charge current higher than usual or sensor offset"
    if qty == "current":
        return "current-sensor gain/offset error" if high else "partial shading, degradation or sensor fault"
    if qty == "voltage":
        return "voltage-sense fault or unusual bus condition" if high else "panel string degradation or sense fault"
    if qty == "temp":
        return "longer Sun exposure (attitude/spin) or thermistor drift" if high else "longer shadowing or thermistor fault"
    return "sensor calibration drift or an unusual operating condition"


def check_same_phase(inc: Incident, history: pd.DataFrame, ctx: dict) -> list[Evidence]:
    """Recurring transient: does it happen at the same point of the orbit each time?"""
    if inc.fault_type not in ("battery_overcurrent_discharge", "battery_undervoltage") or history is None:
        return []
    tel_by = ctx["tel_by"]

    def phase(oid, idx):
        g = tel_by.get(oid)
        if g is None or idx >= len(g):
            return np.nan
        return float(g["orbit_phase"].iat[idx])

    h = history[(history["satellite"] == inc.satellite) & (history["fault_type"] == inc.fault_type)
                & (history["capture_status"] == "normal")]
    first = h.sort_values("start_t_min").groupby("orbit_id").first()
    ph = np.array([phase(o, int(r.start_idx)) for o, r in first.iterrows()])
    ph = ph[np.isfinite(ph)]
    if len(ph) < 2:
        return []
    ang = 2 * np.pi * ph
    R = float(np.hypot(np.cos(ang).mean(), np.sin(ang).mean()))   # 1 = identical phase
    mean = (np.arctan2(np.sin(ang).mean(), np.cos(ang).mean()) / (2 * np.pi)) % 1
    if R >= 0.9:
        return [Evidence("Orbital phase", "neutral",
                         f"In {len(ph)} captures it starts at nearly the same point of the orbit (phase {mean:.2f}, "
                         f"0 = sunrise; concentration {R:.2f}). A repeatable timing points to a scheduled operation.",
                         R, cause_hint="scheduled operation at a fixed point of the orbit", hint_priority=3)]
    return [Evidence("Orbital phase", "neutral",
                     f"Start phase varies between captures (concentration {R:.2f}): not tied to the orbit.", R)]


CHECKS: list[Callable] = [check_panel_lit, check_current_frozen, check_voltage_cap, check_other_quantity_moves,
                          check_raw_constant, check_pulse_pattern, check_voltage_sag, check_full_battery,
                          check_overheat_context, check_geometry, check_out_of_family]

# -------------------------------------------------------------------- scoring / packaging

BASE_CONFIDENCE = {"band": 0.45}
PANEL_FAULTS = {"panel_open_circuit", "panel_degradation"}


def _recurrence(inc: Incident, history: pd.DataFrame | None, orbits: pd.DataFrame | None) -> dict:
    if history is None or history.empty:
        return {}
    h = history[(history["satellite"] == inc.satellite) & (history["fault_type"] == inc.fault_type)
                & (history["capture_status"] == "normal")]
    if inc.fault_type in PANEL_FAULTS | {"stuck_sensor", "out_of_family"}:
        h = h[h["channel"] == inc.channel]
    caps = sorted(set(h["orbit_id"]))
    total = int((orbits["satellite"] == inc.satellite).sum() - orbits.loc[orbits["satellite"] == inc.satellite,
                                                                            "is_ground_test"].sum()) if orbits is not None else None
    return {"captures_with_same_fault": len(caps), "captures_of_satellite": total,
            "first_seen": caps[0] if caps else None, "last_seen": caps[-1] if caps else None, "captures": caps}


def _score(inc: Incident, n_events: int) -> None:
    base = BASE_CONFIDENCE.get(inc.primary_rule, 0.4 if inc.primary_rule.startswith("ml_") else 0.6)
    sup = sum(e.weight for e in inc.evidence if e.verdict == "supports")
    con = sum(e.weight for e in inc.evidence if e.verdict == "contradicts")
    rec = inc.recurrence.get("captures_with_same_fault", 0)
    parts = {
        "base (rule specificity)": base,
        "supporting checks": round(0.1 * sup, 3),
        "contradicting checks": round(-0.15 * con, 3),
        "recurs in other captures": 0.1 if rec >= 2 else 0.0,
        "corroborating events": round(min(0.1, 0.05 * (n_events - 1)), 3),
        "critical severity": 0.05 if inc.severity == "critical" else 0.0,
    }
    inc.confidence_breakdown = parts
    inc.confidence = round(float(np.clip(sum(parts.values()), 0.05, 0.95)), 2)
    inc.confidence_label = "high" if inc.confidence >= 0.75 else "medium" if inc.confidence >= 0.5 else "low"


def _likely_cause(inc: Incident, cat: dict) -> str | None:
    hints = sorted((e for e in inc.evidence if e.cause_hint and e.verdict != "contradicts"),
                   key=lambda e: -e.hint_priority)
    if hints:
        return hints[0].cause_hint
    causes = cat.get(inc.fault_type, {}).get("likely_causes", [])
    return causes[0] if causes else None


def _rag_query(inc: Incident, cat: dict) -> str:
    f = cat.get(inc.fault_type, {})
    facts = "; ".join(e.detail for e in inc.evidence if e.verdict == "supports")[:400]
    comp = COMPONENTS.get(inc.subsystem, "")
    return (f"{f.get('title', inc.fault_type)} on a 1U CubeSat EPS ({channel_label(inc.channel) if inc.channel in CHANNELS else inc.channel}). "
            f"Components: {comp}. Observed: {facts or f.get('description', '').strip()} "
            f"Likely cause: {inc.likely_cause or 'unknown'}. What are the causes, diagnostic steps and recovery actions?")


def build_incidents(events: pd.DataFrame, tel: pd.DataFrame, cfg: Config, *, history: pd.DataFrame | None = None,
                    orbits: pd.DataFrame | None = None, raw: pd.DataFrame | None = None,
                    min_severity: str = "info") -> list[Incident]:
    """Group ``events`` into incidents and attach evidence. ``tel`` is keyed by orbit_id."""
    cat = load_catalogue(cfg)
    ev = events[events["severity"].map(SEVERITY_RANK) >= SEVERITY_RANK[min_severity]]
    ctx = {"cfg": cfg, "events": ev, "raw": raw}
    if orbits is not None:
        ctx["eclipse_frac"] = dict(zip(orbits["orbit_id"], orbits["eclipse_frac"]))
        normal = orbits[~orbits["is_ground_test"] & orbits["suspect_reason"].isna()]
        ctx["fleet_eclipse_median"] = float(normal["eclipse_frac"].median())
    tel_by = {k: g.reset_index(drop=True) for k, g in tel.groupby("orbit_id", sort=False)}
    ctx["tel_by"] = tel_by
    out: list[Incident] = []
    for grp in group_events(ev):
        grp = grp.assign(_prio=grp["rule_id"].map(_priority), _sev=-grp["severity"].map(SEVERITY_RANK))
        prim = grp.sort_values(["_prio", "_sev", "duration_s"], ascending=[True, True, False]).iloc[0]
        f = cat.get(prim["fault_type"], {})
        chans = sorted({c for cs in grp["channels"] for c in str(cs).split(",") if c})
        inc = Incident(
            incident_id="", orbit_id=prim["orbit_id"], satellite=prim["satellite"],
            capture_status=prim["capture_status"],
            severity=max(grp["severity"], key=lambda s: SEVERITY_RANK[s]),
            primary_event_id=prim["event_id"], primary_rule=prim["rule_id"], fault_type=prim["fault_type"],
            fault_title=f.get("title", prim["fault_type"]), subsystem=f.get("subsystem", "unknown"),
            channel=prim["channel"], channels=chans, event_ids=list(grp["event_id"]),
            fault_types=sorted(set(grp["fault_type"])),
            start_idx=int(grp["start_idx"].min()), end_idx=int(grp["end_idx"].max()),
            start_t_min=float(grp["start_t_min"].min()), end_t_min=float(grp["end_t_min"].max()),
        )
        g = tel_by.get(inc.orbit_id)
        if g is not None:
            for chk in CHECKS:
                try:
                    inc.evidence += chk(g, inc, ctx)
                except Exception as exc:  # a failing check must not drop the incident
                    inc.evidence.append(Evidence(chk.__name__, "neutral", f"check failed: {exc}"))
        inc.recurrence = _recurrence(inc, history, orbits)
        if inc.recurrence.get("captures_with_same_fault", 0) >= 2:
            r = inc.recurrence
            share = r["captures_with_same_fault"] / max(r["captures_of_satellite"] or 1, 1)
            kind = ("persistent (present in nearly every capture)" if share >= 0.8 and inc.fault_type in PERSISTENT
                    else "recurring")
            inc.evidence.append(Evidence("Recurrence", "supports",
                                         f"Same fault in {r['captures_with_same_fault']} of {r['captures_of_satellite']} "
                                         f"captures of {inc.satellite} ({r['first_seen']} … {r['last_seen']}): {kind}.",
                                         r["captures_with_same_fault"]))
            inc.evidence += check_same_phase(inc, history, ctx)
        _score(inc, len(grp))
        inc.likely_cause = _likely_cause(inc, cat)
        where = channel_label(inc.channel) if inc.channel in CHANNELS else inc.channel
        inc.summary = (f"{inc.fault_title} on {where} ({inc.orbit_id}, {inc.start_t_min:.0f}–{inc.end_t_min:.0f} min). "
                       f"{inc.severity.capitalize()}, {inc.confidence_label} confidence ({inc.confidence:.2f}). "
                       f"Likely cause: {inc.likely_cause or 'unknown'}.")
        inc.rag_query = _rag_query(inc, cat)
        out.append(inc)
    out.sort(key=lambda i: (i.orbit_id, i.start_t_min))
    for k, inc in enumerate(out):
        inc.incident_id = f"INC{k:04d}"
    return out


def diagnosis_accuracy(incidents: list[Incident], truth: pd.DataFrame, lag_min: float = 20.0) -> tuple[pd.DataFrame, dict]:
    """Score incidents against injected ground truth (one row per run).

    For a fault run, the *top* incident (warning+, highest confidence) overlapping the fault
    window must name an accepted fault type and one of the injected channels. Benign runs
    should have no warning+ incident.
    """
    by_run: dict[str, list[Incident]] = {}
    for i in incidents:
        if SEVERITY_RANK[i.severity] >= SEVERITY_RANK["warning"]:
            by_run.setdefault(i.orbit_id, []).append(i)
    rows = []
    for tr in truth.itertuples():
        incs = by_run.get(tr.run_id, [])
        is_fault = isinstance(tr.fault_type, str) and tr.fault_type != ""
        row = {"run_id": tr.run_id, "scenario": tr.scenario, "is_fault": is_fault, "incidents": len(incs),
               "events": sum(len(i.event_ids) for i in incs)}
        if is_fault:
            hit = [i for i in incs if i.start_t_min <= tr.end_t_min + lag_min and i.end_t_min >= tr.start_t_min]
            top = max(hit, key=lambda i: (i.confidence, SEVERITY_RANK[i.severity]), default=None)
            accepted = set(str(tr.accepted).split(","))
            chans = set(str(tr.channels).split(","))
            row.update(found=top is not None,
                       type_ok=bool(top and top.fault_type in accepted),
                       channel_ok=bool(top and (top.channel in chans or chans & set(top.channels))),
                       top_fault=top.fault_type if top else None,
                       top_confidence=top.confidence if top else np.nan,
                       likely_cause=top.likely_cause if top else None)
        rows.append(row)
    res = pd.DataFrame(rows)
    f, b = res[res["is_fault"]], res[~res["is_fault"]]
    found = f[f["found"]]
    summary = {
        "fault_runs": len(f),
        "incident_found": round(float(f["found"].mean()), 3),
        "diagnosis_correct_given_found": round(float((found["type_ok"] & found["channel_ok"]).mean()), 3),
        "diagnosis_correct_overall": round(float((f["type_ok"] & f["channel_ok"]).mean()), 3),
        "events_per_fault_run": round(float(f["events"].mean()), 2),
        "incidents_per_fault_run": round(float(f["incidents"].mean()), 2),
        "benign_runs_with_incident": round(float((b["incidents"] > 0).mean()), 3) if len(b) else np.nan,
        "median_confidence_correct": float(found.loc[found["type_ok"], "top_confidence"].median()),
    }
    return res, summary


def to_frame(incidents: list[Incident]) -> pd.DataFrame:
    rows = []
    for i in incidents:
        d = i.to_dict()
        d["evidence"] = json.dumps(d["evidence"])
        d["confidence_breakdown"] = json.dumps(d["confidence_breakdown"])
        d["recurrence"] = json.dumps(d["recurrence"])
        for k in ("channels", "event_ids", "fault_types"):
            d[k] = ",".join(d[k])
        rows.append(d)
    return pd.DataFrame(rows)


def write_jsonl(incidents: list[Incident], path) -> None:
    with open(path, "w") as fh:
        for i in incidents:
            fh.write(json.dumps(i.to_dict(), default=float) + "\n")
