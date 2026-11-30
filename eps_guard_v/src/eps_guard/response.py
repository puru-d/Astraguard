"""Who responds to each problem, and a simulation of the fix taking effect.

Real spacecraft handle faults in two layers (FDIR):

* **on board, automatic**: simple, reversible actions that must happen in seconds
  (current limiters power-cycling a latched-up unit, load shedding on low battery voltage,
  heater thermostats);
* **ground operators**: everything that needs judgement, approval or a command uplink at the
  next ground-station pass (re-planning the power budget, recalibration, attitude changes).

The fix simulation only applies to *inserted* faults, where we know what the healthy data
would have been: from the fix time on, the inserted change is removed, either at once or
gradually (temperatures and battery voltage take minutes to recover). Hardware faults that
cannot be repaired in orbit are *mitigated*: the data stays faulty and the alarm is
acknowledged.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .schema import CHANNELS


@dataclass(frozen=True)
class Response:
    onboard: str | None          # automatic on-board action, if the spacecraft can do it itself
    operator: str | None         # what the ground team would do
    default: str                 # "onboard" | "operator"
    outcome: str                 # "resolved" | "mitigated"
    recovery: str = "immediate"  # "immediate" | "gradual"
    tau_min: float = 0.0         # time constant of a gradual recovery (minutes)


RESPONSES: dict[str, Response] = {
    "open_circuit": Response(
        None, "Remove the panel from the power budget and re-plan loads for the remaining four panels",
        "operator", "mitigated"),
    "degradation": Response(
        None, "Derate the panel in the power budget and keep monitoring it for further decline",
        "operator", "mitigated"),
    "stuck_sensor": Response(
        "Watchdog resets the frozen measurement channel",
        "Power-cycle the sensor / reset the measurement (ADC) channel", "operator", "resolved"),
    "panel_overheat": Response(
        None, "Change attitude or spin so the face is not kept in the Sun; switch off any local heat source",
        "operator", "resolved", "gradual", 6.0),
    "overcurrent_pulses": Response(
        "Current limiter trips and power-cycles the latched-up unit",
        "Power-cycle the suspected subsystem and check the operations schedule", "onboard", "resolved"),
    "charge_path_fault": Response(
        None, "Reset the charge regulator / switch to the backup power path", "operator", "resolved"),
    "deep_discharge": Response(
        "Automatic load shedding switches off non-essential loads",
        "Shed loads and review the eclipse power budget", "onboard", "resolved", "gradual", 3.0),
    "battery_temp_drift": Response(
        "Thermostat switches the battery heater off",
        "Command the battery heater off", "onboard", "resolved", "gradual", 8.0),
    "current_gain_error": Response(
        None, "Recalibrate the current sensor on the ground (apply the corrected gain)", "operator", "resolved"),
    "extended_eclipse": Response(
        None, "Investigate panels and sensing; treat as a possible power-generation failure",
        "operator", "mitigated"),
}

# Who would act for each *detected* fault type (for display, e.g. on real recordings).
RESPONDER_BY_FAULT: dict[str, tuple[str, str]] = {
    "panel_open_circuit": ("Operator", RESPONSES["open_circuit"].operator),
    "panel_degradation": ("Operator", RESPONSES["degradation"].operator),
    "stuck_sensor": ("On board or operator", RESPONSES["stuck_sensor"].operator),
    "panel_over_temperature": ("Operator", RESPONSES["panel_overheat"].operator),
    "battery_overcurrent_discharge": ("On board", RESPONSES["overcurrent_pulses"].onboard),
    "charge_path_fault": ("Operator", RESPONSES["charge_path_fault"].operator),
    "battery_undervoltage": ("On board", RESPONSES["deep_discharge"].onboard),
    "battery_over_temperature": ("On board", RESPONSES["battery_temp_drift"].onboard),
    "battery_cold_charging": ("On board", "Thermostat switches the battery heater on / delays charging"),
    "extended_eclipse": ("Operator", RESPONSES["extended_eclipse"].operator),
    "out_of_family": ("Operator", "Investigate the reading; recalibrate if it is a sensor error"),
}


def apply_fix(faulty: pd.DataFrame, original: pd.DataFrame, fix_t_min: float, recovery: str = "immediate",
              tau_min: float = 0.0) -> pd.DataFrame:
    """Data as it would look if the inserted fault were fixed at ``fix_t_min``.

    ``faulty`` and ``original`` are the same recording (same samples) with and without the
    inserted fault. After the fix the difference between them decays: at once
    (``immediate``) or exponentially with time constant ``tau_min`` (``gradual``).
    """
    out = faulty.sort_values("sample_idx").reset_index(drop=True).copy()
    orig = original.sort_values("sample_idx").reset_index(drop=True)
    t = (out["t_min"] if "t_min" in out else out["t_rel_s"] / 60).to_numpy(float)
    after = t >= fix_t_min
    if recovery == "gradual" and tau_min > 0:
        decay = np.exp(-np.clip(t - fix_t_min, 0, None) / tau_min)
    else:
        decay = np.zeros(len(t))
    for c in CHANNELS:
        if c not in out or c not in orig:
            continue
        f = out[c].to_numpy(float)
        o = orig[c].to_numpy(float)
        diff = np.where(np.isfinite(f) & np.isfinite(o), f - o, 0.0)
        fixed = np.where(np.isfinite(o), o + diff * decay, f)
        out[c] = np.where(after, fixed, f)
    return out
