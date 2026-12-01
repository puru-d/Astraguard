"""Fault injection: synthetic EPS faults with exact ground truth.

Each scenario takes one clean capture (channels only), modifies some channels in a
physically plausible way, and returns a ``Truth`` record saying what was injected, where,
and which detector fault types count as a correct detection. The modified capture is then
pushed through the normal quality + feature pipeline, so detectors see it exactly as they
would see real telemetry.

Benign scenarios (``fault_type=None``) modify the data in ways that are *not* faults (a
partial solar eclipse) and measure false alarms.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from .config import Config
from .features import add_features
from .quality import assess_quality
from .schema import CHANNELS, PANELS

META = ["satellite", "mission", "orbit_id", "sheet", "date", "is_ground_test", "sample_idx",
        "t_rel_s", "t_min", "sample_period_s", "t_reconstructed"]
DARK_V = 1.3
CHARGE_EFF = 1.14  # battery-current change per mA of panel supply (fitted on healthy captures)


@dataclass
class Truth:
    scenario: str
    fault_type: str | None              # None = benign scenario (no fault should be reported)
    accepted: list[str]                 # detector fault types that count as correct
    channels: list[str]                 # channels the fault lives on (for attribution)
    start_idx: int = -1
    end_idx: int = -1
    params: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- placement


def _segments(state: np.ndarray, value: str) -> list[tuple[int, int]]:
    """Inclusive (start, end) index runs where state == value."""
    m = state == value
    if not m.any():
        return []
    change = np.flatnonzero(np.diff(m.astype(int))) + 1
    bounds = np.r_[0, change, len(m)]
    return [(a, b - 1) for a, b in zip(bounds[:-1], bounds[1:]) if m[a]]


def _pick_segment(g: pd.DataFrame, value: str, min_s: float, rng) -> tuple[int, int] | None:
    t = g["t_rel_s"].to_numpy()
    segs = [(a, b) for a, b in _segments(g["illumination"].astype(str).to_numpy(), value)
            if t[b] - t[a] >= min_s]
    return segs[rng.integers(len(segs))] if segs else None


def _n(seconds: float, g: pd.DataFrame) -> int:
    return max(1, int(round(seconds / float(g["sample_period_s"].iat[0]))))


def _sunlit(g: pd.DataFrame) -> np.ndarray:
    return g["illumination"].astype(str).eq("sunlit").to_numpy()


# --------------------------------------------------------------------------- scenarios


def open_circuit(g: pd.DataFrame, rng) -> Truth | None:
    """A panel stops delivering power for the rest of the capture (like RAAVANA +Y)."""
    seg = _pick_segment(g, "sunlit", 25 * 60, rng)
    if seg is None:
        return None
    p = rng.choice(list(PANELS))
    a = seg[0] + _n(rng.uniform(0, 5 * 60), g)
    v, i = f"{p}_voltage_v", f"{p}_current_ma"
    old_i = g[i].to_numpy().copy()
    g.loc[a:, v] = rng.uniform(0.0, 0.005, len(g) - a)
    stuck = float(rng.choice([0.0, 4.66, 18.64]))
    g.loc[a:, i] = stuck
    lost = np.clip(old_i[a:] - stuck, 0, None) * _sunlit(g)[a:]
    g.loc[a:, "battery_current_ma"] += CHARGE_EFF * lost
    return Truth("open_circuit", "panel_open_circuit", ["panel_open_circuit"], [v, i], a, len(g) - 1,
                 {"panel": p, "stuck_current_ma": stuck})


def degradation(g: pd.DataFrame, rng) -> Truth | None:
    """A panel loses part of its string: voltage capped, current reduced (like UGUISU +Y)."""
    seg = _pick_segment(g, "sunlit", 25 * 60, rng)
    if seg is None:
        return None
    p = rng.choice(list(PANELS))
    a = seg[0] + _n(rng.uniform(0, 5 * 60), g)
    v, i = f"{p}_voltage_v", f"{p}_current_ma"
    cap, scale = rng.uniform(2.6, 3.4), rng.uniform(0.2, 0.5)
    old_i = g[i].to_numpy().copy()
    g.loc[a:, v] = np.minimum(g.loc[a:, v], cap)
    g.loc[a:, i] = (g.loc[a:, i] * scale).round(2)
    lost = (old_i[a:] - g[i].to_numpy()[a:]) * _sunlit(g)[a:]
    g.loc[a:, "battery_current_ma"] += CHARGE_EFF * lost
    return Truth("degradation", "panel_degradation", ["panel_degradation"], [v, i], a, len(g) - 1,
                 {"panel": p, "voltage_cap_v": round(cap, 2), "current_scale": round(scale, 2)})


def stuck_sensor(g: pd.DataFrame, rng, persist: bool = False) -> Truth | None:
    """A panel current or voltage reading freezes at its last lit value (``persist``: until fixed)."""
    seg = _pick_segment(g, "sunlit", 30 * 60, rng)
    if seg is None:
        return None
    p = rng.choice(list(PANELS))
    qty = rng.choice(["current_ma", "voltage_v"])
    ch = f"{p}_{qty}"
    x = g[ch].to_numpy()
    floor = 50.0 if qty == "current_ma" else 4.0
    cand = [k for k in range(seg[0], seg[0] + _n(8 * 60, g)) if k < len(g) and np.isfinite(x[k]) and x[k] > floor]
    if not cand:
        return None
    a = int(rng.choice(cand))
    b = min(len(g) - 1, a + _n(rng.uniform(20, 35) * 60, g))
    if persist:
        b = len(g) - 1
    g.loc[a:b, ch] = x[a]
    return Truth("stuck_sensor", "stuck_sensor", ["stuck_sensor"], [ch], a, b,
                 {"channel": ch, "frozen_value": round(float(x[a]), 3)})


def panel_overheat(g: pd.DataFrame, rng, persist: bool = False) -> Truth | None:
    """A panel heats well above the fleet range (e.g. slower spin keeps one face in the Sun).
    ``persist``: it heats up and stays hot until fixed, instead of cooling down by itself."""
    seg = _pick_segment(g, "sunlit", 20 * 60, rng)
    if seg is None:
        return None
    p = rng.choice(list(PANELS))
    ch = f"{p}_temp_c"
    n = _n(rng.uniform(10, 20) * 60, g)
    a = seg[0] + _n(rng.uniform(0, 3 * 60), g)
    b = min(len(g) - 1, a + n)
    target = rng.uniform(60, 75)
    if persist:
        b = len(g) - 1
    base = g.loc[a:b, ch].to_numpy()
    shape = np.sin(np.linspace(0, np.pi, len(base)))
    if persist:     # same rise as the transient fault, then held at the peak
        shape = np.sin(np.linspace(0, np.pi / 2, min(len(base), max(2, n // 2))))
        shape = np.concatenate([shape, np.ones(len(base) - len(shape))])
    g.loc[a:b, ch] = np.maximum(base, base * (1 - shape) + target * shape)  # peaks exactly at target
    return Truth("panel_overheat", "panel_over_temperature", ["panel_over_temperature"], [ch], a, b,
                 {"panel": p, "peak_c": round(target, 1)})


def overcurrent_pulses(g: pd.DataFrame, rng, persist: bool = False) -> Truth | None:
    """A train of high-current discharge pulses in eclipse with battery voltage sag
    (``persist``: the pulse train keeps repeating until the end of the recording)."""
    seg = _pick_segment(g, "eclipse", 12 * 60, rng)
    if seg is None:
        return None
    n_pulses, period = int(rng.integers(3, 8)), rng.uniform(60, 80)
    width, amp, sag = rng.uniform(20, 40), rng.uniform(900, 1300), rng.uniform(0.05, 0.25)
    t = g["t_rel_s"].to_numpy()
    t0 = t[seg[0]] + rng.uniform(60, 180)
    hit = np.zeros(len(g), bool)
    if persist:     # a misbehaving load keeps firing until an operator sheds it
        n_pulses = int(np.ceil((t[-1] - t0) / period)) + 1
    for k in range(n_pulses):
        hit |= (t >= t0 + k * period) & (t < t0 + k * period + width)
    if not persist:
        hit &= np.arange(len(g)) <= seg[1]
    if hit.sum() < 2:
        return None
    g.loc[hit, "battery_current_ma"] = amp + rng.normal(0, 15, hit.sum())
    g.loc[hit, "battery_voltage_v"] -= sag
    idx = np.flatnonzero(hit)
    return Truth("overcurrent_pulses", "battery_overcurrent_discharge",
                 ["battery_overcurrent_discharge", "battery_undervoltage"],
                 ["battery_current_ma", "battery_voltage_v"], int(idx[0]), int(idx[-1]),
                 {"pulses": n_pulses, "amplitude_ma": round(amp), "sag_v": round(sag, 2)})


def charge_path_fault(g: pd.DataFrame, rng, persist: bool = False) -> Truth | None:
    """In sunlight the battery keeps discharging: the charge path is broken (``persist``: for the
    rest of the sunlit period, until fixed)."""
    seg = _pick_segment(g, "sunlit", 20 * 60, rng)
    if seg is None:
        return None
    a = seg[0] + _n(rng.uniform(3, 6) * 60, g)
    b = min(seg[1], a + _n(rng.uniform(10, 20) * 60, g))
    load = rng.uniform(150, 300)
    # persist: the broken charge path shows in this and every later sunlit period.
    spans = [(a, seg[1])] + [(s, e) for s, e in _segments(g["illumination"].astype(str).to_numpy(), "sunlit")
                             if s > seg[1]] if persist else [(a, b)]
    for s, e in spans:
        n = e - s + 1
        g.loc[s:e, "battery_current_ma"] = load + rng.normal(0, 10, n)
        g.loc[s:e, "battery_voltage_v"] = np.round(g.loc[s:e, "battery_voltage_v"] - np.linspace(0, 0.1, n), 2)
    b = spans[-1][1]
    return Truth("charge_path_fault", "charge_path_fault", ["charge_path_fault", "battery_undervoltage"],
                 ["battery_current_ma"], a, b, {"load_ma": round(load)})


def deep_discharge(g: pd.DataFrame, rng, persist: bool = False) -> Truth | None:
    """Battery voltage sinks through an eclipse (capacity fade / excess load).
    ``persist``: capacity fade does not heal, so every later eclipse sinks the same way."""
    seg = _pick_segment(g, "eclipse", 15 * 60, rng)
    if seg is None:
        return None
    a, b = seg
    drop = rng.uniform(0.25, 0.4)
    spans = [(s, e) for s, e in _segments(g["illumination"].astype(str).to_numpy(), "eclipse")
             if s >= a] if persist else [(a, b)]
    for s, e in spans:
        ramp = np.linspace(0, drop, e - s + 1)
        g.loc[s:e, "battery_voltage_v"] = np.round(g.loc[s:e, "battery_voltage_v"] - ramp, 2)
    b = spans[-1][1]
    return Truth("deep_discharge", "battery_undervoltage", ["battery_undervoltage", "out_of_family"],
                 ["battery_voltage_v"], a, b, {"drop_v": round(drop, 2)})


def battery_temp_drift(g: pd.DataFrame, rng) -> Truth | None:
    """Battery temperature drifts upward (heater stuck on / sensor drift). Subtle."""
    a = int(rng.integers(0, max(1, len(g) // 3)))
    n_ramp = _n(rng.uniform(20, 30) * 60, g)
    rise = rng.uniform(8, 15)
    delta = np.minimum(np.arange(len(g) - a) / n_ramp, 1.0) * rise
    g.loc[a:, "battery_temp_c"] += delta
    return Truth("battery_temp_drift", "battery_over_temperature", ["out_of_family", "battery_over_temperature"],
                 ["battery_temp_c"], a, len(g) - 1, {"rise_c": round(rise, 1)})


def current_gain_error(g: pd.DataFrame, rng) -> Truth | None:
    """A panel current sensor reads high (gain error). Subtle."""
    p = rng.choice(list(PANELS))
    ch = f"{p}_current_ma"
    a = int(rng.integers(0, max(1, len(g) // 3)))
    gain = rng.uniform(1.3, 1.6)
    g.loc[a:, ch] = (g.loc[a:, ch] * gain).round(2)
    return Truth("current_gain_error", "out_of_family", ["out_of_family"], [ch], a, len(g) - 1,
                 {"panel": p, "gain": round(gain, 2)})


def extended_eclipse(g: pd.DataFrame, rng, persist: bool = False) -> Truth | None:
    """Panels stay dark well past the end of a real eclipse (darkness that is not an eclipse).
    ``persist``: the panels stay dark until the end of the recording."""
    ill = g["illumination"].astype(str).to_numpy()
    segs = [(a, b) for a, b in _segments(ill, "eclipse") if a > 0 and b < len(g) - 1]
    if not segs:
        return None
    a, b = segs[int(rng.integers(len(segs)))]
    t = g["t_rel_s"].to_numpy()
    base_min = (t[b] - t[a]) / 60
    extra = max(8.0, 40 - base_min) + rng.uniform(1, 8)
    end = min(len(g) - 1, b + _n(extra * 60, g))
    if persist:
        end = len(g)    # exclusive bound below: dark through the final sample
    if (t[min(end, len(g) - 1)] - t[a]) / 60 < 39:
        return None
    k = end - b - 1
    eclipse_load = float(np.nanmedian(g["battery_current_ma"].to_numpy()[a:b]))
    for p in PANELS:
        # Each sensor's own dark reading (e.g. TSURU +Y current reads ~14 mA in eclipse).
        dark_v = float(np.nanmedian(g[f"{p}_voltage_v"].to_numpy()[a:b + 1]))
        dark_i = float(np.nanmedian(g[f"{p}_current_ma"].to_numpy()[a:b + 1]))
        g.loc[b + 1:end - 1, f"{p}_voltage_v"] = dark_v + rng.normal(0, 0.002, k)
        g.loc[b + 1:end - 1, f"{p}_current_ma"] = dark_i
    g.loc[b + 1:end - 1, "battery_current_ma"] = eclipse_load + rng.normal(0, 5, k)
    chans = [f"{p}_{q}" for p in PANELS for q in ("voltage_v", "current_ma")] + ["illumination"]
    return Truth("extended_eclipse", "extended_eclipse", ["extended_eclipse"], chans, a, end - 1,
                 {"eclipse_min": round((t[end - 1] - t[a]) / 60, 1)})


def partial_solar_eclipse(g: pd.DataFrame, rng) -> Truth | None:
    """BENIGN: the Moon partly covers the Sun. All panels dim together; nothing is broken."""
    seg = _pick_segment(g, "sunlit", 15 * 60, rng)
    if seg is None:
        return None
    a = seg[0] + _n(rng.uniform(2, 5) * 60, g)
    b = min(seg[1], a + _n(rng.uniform(5, 20) * 60, g))
    depth = rng.uniform(0.3, 0.8)
    f = depth * np.sin(np.linspace(0, np.pi, b - a + 1))  # obscuration in and out
    lost = np.zeros(b - a + 1)
    for p in PANELS:
        i = g.loc[a:b, f"{p}_current_ma"].to_numpy()
        new = np.round(i * (1 - f), 2)
        lost += np.nan_to_num(i - new)
        g.loc[a:b, f"{p}_current_ma"] = new
        lit = g.loc[a:b, f"{p}_voltage_v"].to_numpy() > 2.0
        g.loc[a:b, f"{p}_voltage_v"] = np.where(lit, g.loc[a:b, f"{p}_voltage_v"] - 0.15 * f, g.loc[a:b, f"{p}_voltage_v"])
    g.loc[a:b, "battery_current_ma"] += CHARGE_EFF * lost
    return Truth("partial_solar_eclipse", None, [], [], a, b, {"max_obscuration": round(depth, 2)})


def control(g: pd.DataFrame, rng) -> Truth | None:
    """BENIGN: unchanged capture (baseline false-alarm rate on held-out data)."""
    return Truth("control", None, [], [], 0, len(g) - 1, {})


SCENARIOS: dict[str, Callable[[pd.DataFrame, np.random.Generator], Truth | None]] = {
    "open_circuit": open_circuit,
    "degradation": degradation,
    "stuck_sensor": stuck_sensor,
    "panel_overheat": panel_overheat,
    "overcurrent_pulses": overcurrent_pulses,
    "charge_path_fault": charge_path_fault,
    "deep_discharge": deep_discharge,
    "battery_temp_drift": battery_temp_drift,
    "current_gain_error": current_gain_error,
    "extended_eclipse": extended_eclipse,
    "partial_solar_eclipse": partial_solar_eclipse,
    "control": control,
}
SUBTLE = {"battery_temp_drift", "current_gain_error"}

# --------------------------------------------------------------------------- dataset


def clean_pool(tel: pd.DataFrame, orbits: pd.DataFrame, events: pd.DataFrame, cfg: Config) -> list[str]:
    """Normal captures of satellites without known faults and without reviewed events."""
    faulty_sats = {f["satellite"] for f in cfg.get("known_faults", [])}
    ok = orbits[~orbits["is_ground_test"] & orbits["suspect_reason"].isna() & ~orbits["satellite"].isin(faulty_sats)]
    flagged = set(events.loc[events["severity"].isin(["warning", "critical"]), "orbit_id"])
    return sorted(set(ok["orbit_id"]) - flagged)


def split_pool(pool: list[str], test_frac: float = 0.4, seed: int = 7) -> tuple[list[str], list[str]]:
    rng = np.random.default_rng(seed)
    ids = list(rng.permutation(pool))
    n_test = max(1, int(round(len(ids) * test_frac)))
    return sorted(ids[n_test:]), sorted(ids[:n_test])


def _base(tel: pd.DataFrame, orbit_id: str) -> pd.DataFrame:
    g = tel[tel["orbit_id"] == orbit_id]
    return g[META + CHANNELS + ["illumination"]].reset_index(drop=True).copy()


# Live replays pass ``persist=True``: a real fault lasts until an operator acts on it. The batch
# benchmark keeps the transient versions, so its scores are unchanged.
PERSISTABLE = {"stuck_sensor", "panel_overheat", "charge_path_fault", "overcurrent_pulses",
               "deep_discharge", "extended_eclipse"}


def make_run(tel: pd.DataFrame, orbit_id: str, scenario: str, rng, cfg: Config, run_id: str, *,
             persist: bool = False):
    """Inject one scenario into one capture. Returns (processed frame, Truth) or None.

    ``persist`` (live mission): faults that a ground operator fixes last until the end of the
    recording (or of the sunlit period) instead of ending by themselves, as a real fault would.
    The benchmark uses the default, so its scores are unchanged."""
    g = _base(tel, orbit_id)
    fn = SCENARIOS[scenario]
    truth = fn(g, rng, persist=True) if persist and scenario in PERSISTABLE else fn(g, rng)
    if truth is None:
        return None
    g = g.drop(columns="illumination")
    g["orbit_id"] = run_id
    out = add_features(assess_quality(g, cfg), cfg)
    out.insert(0, "run_id", run_id)
    out.insert(1, "source_orbit_id", orbit_id)
    out.insert(2, "scenario", scenario)
    # sample-level labels: inside the injected window = anomalous (for faults)
    idx = np.arange(len(out))
    inside = (idx >= truth.start_idx) & (idx <= truth.end_idx)
    out["label"] = inside & (truth.fault_type is not None)
    out["label_fault_type"] = np.where(out["label"], truth.fault_type or "", None)
    out["label_channels"] = np.where(out["label"], ",".join(truth.channels), None)
    return out, truth


def build_injected(tel: pd.DataFrame, cfg: Config, orbit_ids: list[str], split: str,
                   per_capture: int = 2, seed: int = 0, scenarios: list[str] | None = None):
    """Every scenario x capture x ``per_capture`` placements. Returns (telemetry, truth table)."""
    rng = np.random.default_rng(seed)
    frames, truths = [], []
    for oid in orbit_ids:
        for scen in scenarios or SCENARIOS:
            reps = 1 if scen == "control" else per_capture
            for k in range(reps):
                run_id = f"{oid}__{scen}_{k}"
                res = make_run(tel, oid, scen, rng, cfg, run_id)
                if res is None:
                    continue
                frame, truth = res
                frames.append(frame)
                truths.append({"run_id": run_id, "source_orbit_id": oid, "split": split, **asdict(truth),
                               "accepted": ",".join(truth.accepted), "channels": ",".join(truth.channels),
                               "start_t_min": float(frame["t_min"].iat[truth.start_idx]),
                               "end_t_min": float(frame["t_min"].iat[truth.end_idx]),
                               "params": str(truth.params)})
    return pd.concat(frames, ignore_index=True), pd.DataFrame(truths)
