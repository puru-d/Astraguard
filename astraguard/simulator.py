"""Simplified energy-balance model; not flight dynamics or real mission limits.

Only observe()/history() cross the agent boundary. Hidden fault/seed stay internal.
"""
import copy
import math
from dataclasses import dataclass, field
import numpy as np

FAULTS = ("normal", "array_deployment", "attitude_misalignment", "payload_overload", "eclipse", "ambiguous", "thermal_overheat", "thermal_cold_soak", "thermal_sensor_stuck", "voltage_sag", "voltage_overvoltage", "voltage_sensor_dropout")
SENSORS = ("solar_input_w", "battery_soc_pct", "battery_voltage_v", "battery_current_a", "sun_angle_deg", "attitude_error_deg", "solar_array_position_pct", "payload_power_w", "bus_temperature_c")
# Simulator policy envelope (not flight limits); (low, high) per channel.
ENVELOPE = {"bus_temperature_c": (5.0, 45.0), "battery_voltage_v": (24.0, 30.0)}

def outside_envelope(key, value):
    if value is None or key not in ENVELOPE:
        return False
    low, high = ENVELOPE[key]
    return not low <= value <= high

@dataclass
class Scenario:
    fault: str = "array_deployment"
    seed: int = 42
    onset_s: int = 90
    severity: float = 0.7
    noise: float = 1.0
    initial_soc: float = 78.0
    missing: tuple[str, ...] = ()

    def __post_init__(self):
        if self.fault not in FAULTS:
            raise ValueError("Unknown scenario")

@dataclass
class Simulator:
    scenario: Scenario
    t: int = 0
    soc: float = field(init=False)
    payload_limit: float | None = None
    sun_correction: bool = False
    correction_at: int | None = None
    frozen_temp: float | None = field(default=None, init=False)
    samples: list = field(default_factory=list)

    def __post_init__(self):
        self.soc = self.scenario.initial_soc
        self.rng = np.random.default_rng(self.scenario.seed)

    def step(self, seconds=1):
        for _ in range(seconds):
            self.t += 1
            s = self.scenario
            active = self.t >= s.onset_s
            eclipse = s.fault == "eclipse" and active and self.t < s.onset_s + 240
            # Mission-scale periodic eclipse is represented in explicit eclipse scenarios.
            angle = 2.0 + 0.6 * math.sin(self.t / 45)
            deployment = 100.0
            payload = 550.0 + 18 * math.sin(self.t / 21)
            if active and s.fault in ("array_deployment", "ambiguous"):
                deployment = 100 * (1 - 0.85 * s.severity)
            if active and s.fault == "attitude_misalignment":
                angle = 45 + 40 * s.severity
                if self.sun_correction:
                    angle = 2 + (angle - 2) * math.exp(-(self.t - self.correction_at) / 12)
            if active and s.fault == "payload_overload":
                payload += 750 * s.severity + 250
            if self.payload_limit is not None:
                payload = min(payload, self.payload_limit)
            generation = 0.0 if eclipse else 1200 * deployment / 100 * max(0, math.cos(math.radians(angle)))
            generation *= 1 + 0.012 * math.sin(self.t / 100)
            demand = 300 + payload
            balance = generation - demand
            self.soc = float(np.clip(self.soc + 100 * balance / (1500 * 3600), 0, 100))
            # Thermal and voltage effects ramp in over 120 s after onset; observed values only.
            ramp = min(1.0, (self.t - s.onset_s) / 120) if active else 0.0
            thermal = 0.0
            if active and s.fault == "thermal_overheat":
                thermal = (20 + 30 * s.severity) * ramp
            if active and s.fault == "thermal_cold_soak":
                thermal = -(15 + 25 * s.severity) * ramp
            volt_shift = 0.0
            if active and s.fault == "voltage_sag":
                volt_shift = -(4 + 4 * s.severity) * ramp
            if active and s.fault == "voltage_overvoltage":
                volt_shift = (2 + 3 * s.severity) * ramp
            voltage = 25.0 + 4 * self.soc / 100 + balance * 0.00012 + volt_shift
            noise = s.noise
            n = lambda scale: float(self.rng.normal(0, scale * noise))
            row = {
                "time_s": self.t,
                "solar_input_w": generation + n(8),
                "battery_soc_pct": self.soc + n(0.02),
                "battery_voltage_v": voltage + n(0.015),
                "battery_current_a": -balance / voltage + n(0.06),
                "sun_angle_deg": angle + n(0.2),
                "attitude_error_deg": max(0, angle - 2 + n(0.08)),
                "solar_array_position_pct": deployment + n(0.12),
                "payload_power_w": payload + n(3),
                "bus_temperature_c": 23 + max(0, demand - 850) * 0.002 + thermal + n(0.1),
                "illumination": "eclipse" if eclipse else "sunlight",
                "sensor_validity": {},
            }
            if active and s.fault == "thermal_sensor_stuck":
                # Sensor freezes at its onset reading; the physical bus temperature is not changed.
                if self.frozen_temp is None:
                    self.frozen_temp = row["bus_temperature_c"]
                row["bus_temperature_c"] = self.frozen_temp
            missing = set(s.missing)
            if s.fault == "ambiguous" and active:
                missing.update(("sun_angle_deg", "attitude_error_deg", "solar_array_position_pct", "payload_power_w"))
            if s.fault == "voltage_sensor_dropout" and active:
                missing.add("battery_voltage_v")
            for key in SENSORS:
                row["sensor_validity"][key] = key not in missing
                if key in missing:
                    row[key] = None
                elif isinstance(row[key], float):
                    row[key] = round(row[key], 4)
            self.samples.append(row)
        return self.observe()

    def observe(self):
        return copy.deepcopy(self.samples[-1]) if self.samples else {}

    def history(self, window_s=120):
        return copy.deepcopy(self.samples[-min(max(int(window_s), 1), 600):])

    def apply(self, actions):
        """Internal execution only: callers must perform validation and approval first."""
        for action in actions:
            if action == "reduce_payload":
                self.payload_limit = 40.0
            elif action == "safe_sun_pointing":
                self.sun_correction = True
                self.correction_at = self.t
            else:
                raise ValueError("Command is not allowlisted")

    def preview(self, actions, horizon_s=180):
        clone = copy.deepcopy(self)
        clone.apply(actions)
        clone.step(horizon_s)
        tail = clone.history(30)
        # All final-window samples must satisfy the declared stabilization criteria.
        balances = [r["solar_input_w"] - 300 - r["payload_power_w"] for r in tail if r["payload_power_w"] is not None]
        complete = len(balances) == len(tail)
        safe = complete and min(r["battery_soc_pct"] for r in tail) >= 25 and min(balances) >= -25
        return {"stabilized": bool(safe), "criterion": "Final 30s: SOC >=25%; generation-demand >=-25W; required sensors present", "horizon_s": horizon_s, "min_balance_w": round(min(balances), 2) if balances else None, "final_soc_pct": clone.observe()["battery_soc_pct"], "outcome": "power_stabilized" if safe else "not_stabilized", "fault_repair_claimed": False, "forecast": clone.history(horizon_s)[::5]}
