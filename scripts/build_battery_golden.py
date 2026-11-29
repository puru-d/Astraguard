"""Create draft labels without running a detector/investigator or scoring confirmation cases."""
import json
import argparse
from pathlib import Path
from astraguard.config import ROOT, VERSION
from astraguard.golden import GoldenManifest


def evidence(sensor, operator, value=None, scope="latest", rationale=""):
    return {"scope": scope, "sensor": sensor, "operator": operator, "value": value,
            "rationale": rationale or "Declared candidate procedure applicability condition."}


def build(partition, seed_start):
    cases = []
    reserved = partition == "confirmation_candidate"
    kinds = ["degraded"] * 4 + ["healthy_eclipse"] * 2 + ["healthy_sunlight"] * 2 + ["missing"] * 4
    for i, kind in enumerate(kinds):
        missing = (["battery_soc_pct"], ["solar_input_w"], ["payload_power_w"], ["battery_soc_pct", "solar_input_w"])[i - 8] if kind == "missing" else []
        fault = "eclipse" if kind == "healthy_eclipse" else "normal" if kind == "healthy_sunlight" else "battery_degradation"
        diagnosis = "unknown" if kind == "missing" else "battery_degradation" if kind == "degraded" else "normal"
        proc = "PROC-OPS-001" if kind == "missing" else "PROC-BAT-002" if kind == "degraded" else "PROC-ORB-001" if kind == "healthy_eclipse" else "PROC-PWR-001"
        conditions = [evidence("illumination", "eq", "sunlight" if kind == "healthy_sunlight" else "eclipse")]
        if kind == "degraded":
            conditions += [evidence("valid_window", "eq", 1, "battery_trend"),
                           evidence("discharge_ratio", "ge", 1.5, "battery_trend", "Excess charge loss with respect to nominal capacity supports degradation.")]
        elif kind == "healthy_eclipse":
            conditions += [evidence("valid_window", "eq", 1, "battery_trend"),
                           evidence("discharge_ratio", "ge", 0.5, "battery_trend"),
                           evidence("discharge_ratio", "lt", 1.5, "battery_trend")]
        elif kind == "healthy_sunlight":
            conditions += [evidence("solar_input_w", "gt", 1000), evidence("battery_soc_pct", "ge", 25)]
        else:
            conditions += [evidence(sensor, "missing") for sensor in missing]
            conditions += [evidence("valid_window", "eq", 0, "battery_trend")]
        cases.append({"case_id": f"battery-{partition}-{i+1:03d}",
            "config": {"fault": fault, "seed": seed_start + i, "onset_s": 105 if reserved else 90,
                "noise": (0.8 if i % 2 == 0 else 1.4) if reserved else (0.6 if i % 2 == 0 else 1.2),
                "initial_soc": (60 if i % 2 == 0 else 80) if reserved else (65 if i % 2 == 0 else 78),
                "battery_capacity_wh": (750 if i % 4 < 2 else 450) if fault == "battery_degradation" else 1500,
                "missing": missing},
            "provenance": f"Team-authored {kind} synthetic configuration; reduced capacity is pre-existing. Labels defined before model evaluation. Physical capacities and thresholds are simulation assumptions.",
            "expected": {"diagnosis": diagnosis, "detector_status": "nominal" if diagnosis == "normal" else "anomaly",
                "acceptable_action_plans": [[]], "forbidden_actions": ["reduce_payload", "safe_sun_pointing"],
                "escalation_required": diagnosis != "normal", "recovery_required": False,
                "required_procedures": [{"procedure_id": proc, "revision": "1"}], "evidence": conditions},
            "review": {"status": "draft", "author": "Codex proposed label", "reviewer": None,
                "notes": "Independent human review required. Verify observed evidence, no-command response, procedure citation, detector expectation, and partition independence before freezing."}})
    return GoldenManifest.model_validate({"name": f"Aurora battery degradation {partition.replace('_', ' ')} set",
        "version": "battery-v1", "simulator_version": VERSION, "partition": partition,
        "status": "draft", "observation_time_s": 180,
        "limitations": ["Synthetic simulation assumptions; no operational battery validation.",
            "Draft labels require independent review; hidden capacity is never investigator input.",
            "No commands or recovery claim. Existing detector is unchanged.",
            "Confirmation candidates must not be evaluated before review and freeze.",
            "Window evidence validates reference conditions, not every natural-language assertion."],
        "cases": cases}).model_dump()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "benchmarks")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for partition, seed in (("development", 50000), ("confirmation_candidate", 60000)):
        manifest = build(partition, seed)
        filename = "golden_battery_development_v1.json" if partition == "development" else "golden_battery_confirmation_candidates_v1.json"
        path = args.output_dir / filename
        if path.exists():
            print("Preserving existing manifest:", filename)
            continue
        with path.open("x") as stream:
            json.dump(manifest, stream, indent=2)
            stream.write("\n")
        print("Wrote", len(manifest["cases"]), "draft", partition, "configurations:", filename)


if __name__ == "__main__":
    main()
