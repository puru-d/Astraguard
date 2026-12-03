"""Learned nominal-state detector and a transparent statistical/rules comparator."""
from functools import lru_cache
import joblib
import numpy as np
from .config import MODEL_DIR
from .simulator import outside_envelope

FEATURES = ["generation_ratio", "payload_ratio", "attitude_scaled", "deployment_scaled", "power_deficit_scaled", "temperature_scaled", "missing_fraction"]
# channel -> (telemetry key, nominal centre, scale); each channel gets its own nominal-state model.
# solar_deficit_w is derived: demand minus generation. It is masked to 0 in eclipse, which is expected.
CHANNEL_SPECS = {"thermal": ("bus_temperature_c", 23.0, 5.0), "voltage": ("battery_voltage_v", 27.0, 2.0), "solar": ("solar_deficit_w", 0.0, 300.0)}
CHANNEL_WINDOW = 10
# Samples at 1 Hz; a bus temperature reading unchanged for this long indicates a frozen sensor.
STUCK_WINDOW = 30
CHANNEL_FEATURES = ["level_scaled", "change_10s_scaled"]
# Eclipse is expected; these channels are neither trained on nor flagged during eclipse.
ECLIPSE_MASKED_CHANNELS = {"solar"}
# One-dimensional physical quantity: a learned nominal band is more reliable than a forest for extrapolation.
BAND_CHANNELS = {"solar"}

def features(rows):
    result = []
    for r in rows:
        val = lambda key, default: r[key] if r.get(key) is not None else default
        illuminated = r.get("illumination") == "sunlight"
        solar = val("solar_input_w", 0)
        payload = val("payload_power_w", 550)
        missing = sum(v is False for v in r.get("sensor_validity", {}).values()) / 9
        result.append([solar / 1200 if illuminated else 1, payload / 550, val("attitude_error_deg", 0) / 10, val("solar_array_position_pct", 100) / 100, (300 + payload - solar) / 1200 if illuminated else 0, (val("bus_temperature_c", 23) - 23) / 5, missing])
    return np.asarray(result, dtype=float)

def channel_reading(r, key):
    if key == "solar_deficit_w":
        if r.get("illumination") == "eclipse":
            return 0.0
        if r.get("solar_input_w") is None or r.get("payload_power_w") is None:
            return None
        return 300 + r["payload_power_w"] - r["solar_input_w"]
    return r.get(key)

def channel_features(rows):
    # Causal: each value uses only the current and earlier samples; missing values carry the last reading forward.
    result = {}
    for name, (key, centre, scale) in CHANNEL_SPECS.items():
        values, last = [], centre
        for r in rows:
            reading = channel_reading(r, key)
            if reading is not None:
                last = reading
            values.append(last)
        s = np.asarray(values, float)
        prev = s[np.maximum(np.arange(len(s)) - CHANNEL_WINDOW, 0)]
        result[name] = np.column_stack([(s - centre) / scale, (s - prev) / scale])
    return result

@lru_cache(maxsize=1)
def load_model():
    path = MODEL_DIR / "aurora_detector.joblib"
    if not path.exists():
        raise RuntimeError("Train the detector first: python -m scripts.train_models")
    return joblib.load(path)

def frozen_flags(rows, key="bus_temperature_c", window=STUCK_WINDOW):
    # Real telemetry carries sensor noise, so an identical run of readings means the sensor is stuck.
    values = [r.get(key) for r in rows]
    flags = np.zeros(len(rows), dtype=bool)
    for i in range(window - 1, len(rows)):
        run = values[i - window + 1:i + 1]
        if all(v is not None for v in run) and max(run) == min(run):
            flags[i] = True
    return flags

def detect(rows, bundle=None):
    bundle = bundle or load_model()
    x = features(rows)
    scores = -bundle["model"].score_samples(x)
    flags = scores > bundle["threshold"]
    frozen = frozen_flags(rows)
    flags = flags | frozen
    cx = channel_features(rows)
    eclipsed = np.asarray([r.get("illumination") == "eclipse" for r in rows])
    channel_scores = {}
    channel_flags = {}
    for name, spec in bundle["channel_models"].items():
        if spec.get("kind") == "band":
            level = cx[name][:, 0]
            s = np.maximum(np.maximum(spec["low"] - level, level - spec["high"]), 0)
            flagged = s > 0
        else:
            s = -spec["model"].score_samples(cx[name])
            flagged = s > spec["threshold"]
        channel_scores[name] = round(float(s[-1]), 5)
        if name in ECLIPSE_MASKED_CHANNELS:
            flagged = flagged & ~eclipsed
        channel_flags[name] = flagged
        flags = flags | channel_flags[name]
    latest = rows[-1]
    # A channel without recent telemetry cannot confirm nominal behaviour; report unknown rather than nominal.
    unobserved = []
    for name, (key, _, _) in CHANNEL_SPECS.items():
        missing_recent = np.mean([channel_reading(r, key) is None for r in rows[-CHANNEL_WINDOW:]])
        if missing_recent >= 0.5:
            unobserved.append(name)
    anomalous = bool(flags[-10:].mean() >= 0.6)
    status = "anomaly" if anomalous else ("unknown" if unobserved else "nominal")
    evidence = []
    for name in unobserved:
        evidence.append(f"Telemetry for the {name} channel ({CHANNEL_SPECS[name][0]}) is missing; nominal behaviour cannot be confirmed.")
    for name, flagged in channel_flags.items():
        if flagged[-1]:
            evidence.append(f"Learned {name} channel model flags the latest {CHANNEL_SPECS[name][0]} reading as outside nominal behaviour.")
    if frozen[-1]:
        evidence.append(f"Bus temperature has been unchanged for {STUCK_WINDOW} s; the temperature sensor may be stuck.")
    if latest.get("illumination") == "eclipse":
        evidence.append("Low generation occurs in reported eclipse; do not infer deployment failure from solar power alone.")
    if latest.get("solar_input_w", 1200) < 800:
        evidence.append("Solar generation is below 800 W.")
    if latest.get("payload_power_w") is not None and latest["payload_power_w"] > 850:
        evidence.append("Payload demand exceeds 850 W.")
    if len(rows) >= 30 and rows[-1]["battery_soc_pct"] < rows[-30]["battery_soc_pct"]:
        evidence.append("Battery charge has declined over the recent window.")
    if outside_envelope("bus_temperature_c", latest.get("bus_temperature_c")):
        evidence.append(f"Bus temperature {latest['bus_temperature_c']:.1f} C is outside the 5-45 C envelope.")
    if outside_envelope("battery_voltage_v", latest.get("battery_voltage_v")):
        evidence.append(f"Battery voltage {latest['battery_voltage_v']:.2f} V is outside the 24-30 V envelope.")
    if any(v is False for v in latest["sensor_validity"].values()):
        evidence.append("Some diagnostic sensors are unavailable.")
    return {"detector_version": bundle["version"], "status": status, "anomaly_score": round(float(scores[-1]), 5), "threshold": bundle["threshold"], "score_is_probability": False, "channel_scores": channel_scores, "recent_anomalous_fraction": round(float(flags[-10:].mean()), 3), "evidence": evidence, "point_flags": flags.tolist()}

def threshold_flags(rows):
    return [bool(r["illumination"] == "sunlight" and (r["solar_input_w"] < 800 or (r.get("payload_power_w") or 0) > 850)) for r in rows]
