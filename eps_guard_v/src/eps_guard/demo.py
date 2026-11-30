"""End-to-end demo: insert a chosen fault (or take a real recording), then detect,
diagnose and suggest a fix, exactly as the full pipeline does.

Used by the app's "Try a fault" tab so the whole story can be shown on one screen.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from .advisor import advise
from .config import Config
from .faults import annotate
from .incidents import Incident, build_incidents
from .inject import SCENARIOS, make_run
from .ml import build_features, combine_with_rules, events_from_scores
from .rules import run_rules

# Friendly names for the demo menu: (label, what gets inserted, is it a fault?)
SCENARIO_INFO: dict[str, tuple[str, str, bool]] = {
    "open_circuit": ("Dead solar panel",
                     "One panel's voltage drops to ~0 V and its current freezes for the rest of the recording.", True),
    "degradation": ("Weak solar panel",
                    "One panel's peak voltage is capped at 2.6–3.4 V and its current is cut to 20–50 %.", True),
    "stuck_sensor": ("Frozen sensor",
                     "One panel's current or voltage reading freezes at its last value for 20–35 minutes.", True),
    "panel_overheat": ("Panel overheating",
                       "One panel's temperature rises to 60–75 °C for 10–20 minutes.", True),
    "overcurrent_pulses": ("Battery current spikes",
                           "3–7 pulses of 900–1,300 mA during eclipse, with a battery-voltage sag.", True),
    "charge_path_fault": ("Battery not charging",
                          "In sunlight the battery keeps discharging (150–300 mA) for 10–20 minutes.", True),
    "deep_discharge": ("Battery voltage too low",
                       "The battery voltage sinks 0.25–0.4 V through an eclipse.", True),
    "extended_eclipse": ("Panels dark too long",
                         "All panels stay dark after the eclipse ends, so 'night' lasts over 39 minutes.", True),
    "battery_temp_drift": ("Battery temperature drift (subtle)",
                           "Battery temperature slowly rises by 8–15 °C.", True),
    "current_gain_error": ("Sensor gain error (subtle)",
                           "One panel's current sensor reads 30–60 % too high.", True),
    "partial_solar_eclipse": ("Partial solar eclipse (harmless)",
                              "The Moon dims all panels together for 5–20 minutes. Nothing is broken; "
                              "the system should stay quiet.", False),
    "control": ("No change (healthy recording)",
                "The recording is left untouched; the system should stay quiet.", False),
}


@dataclass
class DemoResult:
    run_id: str
    source_orbit_id: str
    scenario: str | None              # None = real recording, nothing inserted
    telemetry: pd.DataFrame           # the data that was analysed
    original: pd.DataFrame | None     # the same recording before the fault was inserted
    truth: dict | None                # what was inserted, where
    events: pd.DataFrame
    incidents: list[Incident]
    solution: dict | None             # for the top incident
    verdict: dict = field(default_factory=dict)


def _thresholds(cfg: Config, synthetic: bool) -> pd.DataFrame | None:
    """Synthetic demo: limits learned without the held-out test recordings (honest).
    Real recording: the limits the normal pipeline uses."""
    d = cfg.processed_dir
    path = d / "injected" / "thresholds_train.csv" if synthetic else d / "thresholds.csv"
    return pd.read_csv(path) if path.exists() else None


def demo_recordings(cfg: Config) -> list[str]:
    """Healthy recordings the system never learned from (the held-out test set)."""
    p = cfg.processed_dir / "injected" / "split.json"
    if p.exists():
        return json.loads(p.read_text())["test"]
    from .inject import clean_pool
    from .pipeline import load_events, load_processed

    tel, orbits = load_processed(cfg)
    return clean_pool(tel, orbits, load_events(cfg), cfg)


def _add_ml(frame: pd.DataFrame, rule_events: pd.DataFrame, models: dict | None, cfg: Config) -> pd.DataFrame:
    mcfg = cfg.get("ml", {}) or {}
    det = (models or {}).get(mcfg.get("detector", "virtual")) if mcfg.get("enabled") else None
    if det is None:
        return rule_events
    s, top = det.score(build_features(frame), frame["orbit_id"].to_numpy())
    ml = events_from_scores(frame, s, top, det.threshold, det.name, det.hybrid_min_duration_s)
    ml["message"] = "Virtual-sensor model: " + ml["message"]
    return combine_with_rules(rule_events, ml)


def _verdict(events: pd.DataFrame, truth: dict, frame: pd.DataFrame) -> dict:
    from .benchmark import score

    tr = pd.DataFrame([{**truth, "run_id": truth["run_id"], "split": "demo",
                        "accepted": ",".join(truth["accepted"]), "channels": ",".join(truth["channels"])}])
    res, _ = score(events, tr, frame.assign(run_id=frame["orbit_id"]))
    r = res.iloc[0]
    return {"is_fault": bool(r["is_fault"]), "detected": bool(r["detected"]), "attributed": bool(r["attributed"]),
            "delay_min": None if pd.isna(r["delay_min"]) else float(r["delay_min"]),
            "detected_as": r["detected_as"], "false_alarms": int(r["false_alarms"])}


def run_demo(cfg: Config, tel: pd.DataFrame, orbits: pd.DataFrame, *, orbit_id: str,
             scenario: str | None, seed: int = 0, models: dict | None = None, retriever=None,
             advisor_mode: str = "auto", history: pd.DataFrame | None = None) -> DemoResult:
    """Insert ``scenario`` into ``orbit_id`` (or analyse it as-is when scenario is None),
    then detect -> diagnose -> suggest, like the full pipeline."""
    synthetic = scenario is not None
    if synthetic:
        run_id = f"{orbit_id}__demo_{scenario}_{seed}"
        made = make_run(tel, orbit_id, scenario, np.random.default_rng(seed), cfg, run_id)
        if made is None:
            raise ValueError(f"'{SCENARIO_INFO.get(scenario, (scenario,))[0]}' does not fit this recording "
                             f"(e.g. no long enough sunlit or eclipse stretch). Pick another recording or seed.")
        frame, truth = made
        frame = frame.drop(columns=["run_id", "source_orbit_id", "scenario"])
        original = tel[tel["orbit_id"] == orbit_id].reset_index(drop=True)
        truth_d = {"run_id": run_id, **asdict(truth)}
    else:
        run_id = orbit_id
        frame = tel[tel["orbit_id"] == orbit_id].reset_index(drop=True)
        original, truth_d = None, None

    thr = _thresholds(cfg, synthetic)
    events = run_rules(frame, cfg, thresholds=thr).events if thr is not None else run_rules(frame, cfg).events
    events = annotate(_add_ml(frame, events, models, cfg), cfg)
    events["event_id"] = [f"D{i:03d}" for i in range(len(events))]

    # Orbit table entry for the analysed run (synthetic runs inherit their source recording's).
    src = orbits[orbits["orbit_id"] == orbit_id].copy()
    src["orbit_id"] = run_id
    demo_orbits = pd.concat([orbits[orbits["orbit_id"] != run_id], src], ignore_index=True)
    incidents = build_incidents(events, frame, cfg, orbits=demo_orbits,
                                history=None if synthetic else history)
    incidents = [i for i in incidents if i.severity != "info"] or incidents
    incidents.sort(key=lambda i: (-i.confidence, i.start_t_min))

    solution = None
    if incidents:
        solution = advise(incidents[0].to_dict(), cfg, mode=advisor_mode, retriever=retriever,
                          orbits=demo_orbits, write=False)
    verdict = _verdict(events, truth_d, frame) if synthetic else {}
    return DemoResult(run_id, orbit_id, scenario, frame, original, truth_d, events, incidents, solution, verdict)


__all__ = ["SCENARIO_INFO", "DemoResult", "demo_recordings", "run_demo", "SCENARIOS"]
