"""Learned nominal-state detector and a transparent statistical/rules comparator."""
from functools import lru_cache
import joblib
import numpy as np
from .config import MODEL_DIR

FEATURES = ["generation_ratio", "payload_ratio", "attitude_scaled", "deployment_scaled", "power_deficit_scaled", "temperature_scaled", "missing_fraction"]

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

@lru_cache(maxsize=1)
def load_model():
    path = MODEL_DIR / "aurora_detector.joblib"
    if not path.exists():
        raise RuntimeError("Train the detector first: python -m scripts.train_models")
    return joblib.load(path)

def detect(rows, bundle=None):
    bundle = bundle or load_model()
    x = features(rows)
    scores = -bundle["model"].score_samples(x)
    flags = scores > bundle["threshold"]
    latest = rows[-1]
    evidence = []
    if latest.get("illumination") == "eclipse":
        evidence.append("Low generation occurs in reported eclipse; do not infer deployment failure from solar power alone.")
    if latest.get("solar_input_w") is not None and latest["solar_input_w"] < 800:
        evidence.append("Solar generation is below 800 W.")
    if latest.get("payload_power_w") is not None and latest["payload_power_w"] > 850:
        evidence.append("Payload demand exceeds 850 W.")
    if len(rows) >= 30 and rows[-1].get("battery_soc_pct") is not None and rows[-30].get("battery_soc_pct") is not None and rows[-1]["battery_soc_pct"] < rows[-30]["battery_soc_pct"]:
        evidence.append("Battery charge has declined over the recent window.")
    if any(v is False for v in latest["sensor_validity"].values()):
        evidence.append("Some diagnostic sensors are unavailable.")
    return {"detector_version": bundle["version"], "status": "anomaly" if bool(flags[-10:].mean() >= 0.6) else "nominal", "anomaly_score": round(float(scores[-1]), 5), "threshold": bundle["threshold"], "score_is_probability": False, "recent_anomalous_fraction": round(float(flags[-10:].mean()), 3), "evidence": evidence, "point_flags": flags.tolist()}

def threshold_flags(rows):
    return [bool(r["illumination"] == "sunlight" and (r["solar_input_w"] < 800 or (r.get("payload_power_w") or 0) > 850)) for r in rows]
