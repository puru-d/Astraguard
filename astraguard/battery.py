"""Battery evidence derived solely from observed telemetry, never scenario truth."""
import math

NOMINAL_CAPACITY_WH = 1500
DISCHARGE_RATIO_LIMIT = 1.5
WINDOW_S = 60
BATTERY_METRICS = ("valid_window", "discharging", "soc_drop_pct", "expected_soc_drop_pct", "discharge_ratio")


def discharge_summary(rows):
    """Compare a complete 60-second observed discharge interval with a nominal battery.

    61 samples delimit 60 one-second intervals. Integrate power from each interval's
    ending sample, matching the simulator's update convention. No latent capacity,
    seed, fault configuration or expected diagnosis is accessed.
    """
    result = {"window_s": WINDOW_S, "nominal_capacity_wh": NOMINAL_CAPACITY_WH,
              "ratio_threshold": DISCHARGE_RATIO_LIMIT, "valid_window": False,
              "discharging": False, "soc_drop_pct": None, "expected_soc_drop_pct": None,
              "discharge_ratio": None, "status": "insufficient_evidence"}
    window = rows[-(WINDOW_S + 1):]
    if len(window) != WINDOW_S + 1:
        return result
    required = ("solar_input_w", "payload_power_w", "battery_soc_pct")
    for i, row in enumerate(window):
        if i and row.get("time_s", -1) != window[i-1].get("time_s", -3) + 1:
            return result
        if any(row.get(k) is None or not isinstance(row[k], (int, float)) or not math.isfinite(row[k])
               or row.get("sensor_validity", {}).get(k) is not True for k in required):
            return result
        if not 1 < row["battery_soc_pct"] < 99:
            return result
    result["valid_window"] = True
    deficits = [300 + r["payload_power_w"] - r["solar_input_w"] for r in window[1:]]
    if any(d <= 0 for d in deficits):
        result["status"] = "not_discharging"
        return result
    expected = sum(deficits) * 100 / (NOMINAL_CAPACITY_WH * 3600)
    result["expected_soc_drop_pct"] = round(expected, 6)
    if expected < 0.1:
        result["status"] = "insufficient_discharge"
        return result
    observed = window[0]["battery_soc_pct"] - window[-1]["battery_soc_pct"]
    result.update(discharging=True, soc_drop_pct=round(observed, 6),
                  discharge_ratio=round(observed / expected, 6), status="consistent")
    if observed / expected < 0.5:
        result["status"] = "inconsistent_evidence"
    elif observed / expected >= DISCHARGE_RATIO_LIMIT:
        result["status"] = "excess_discharge"
    return result
