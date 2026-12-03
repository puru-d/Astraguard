"""Held-out detection check per scenario category; uses seeds never used for training."""
import json
from astraguard.config import REPORT_DIR, MODEL_DIR
from astraguard.detection import detect
from astraguard.simulator import FAULTS, Scenario, Simulator

EVAL_SEEDS = range(100, 120)
ONSET = 90
CATEGORIES = {
    "Solar": ["array_deployment", "attitude_misalignment"],
    "Load": ["payload_overload"],
    "Temperature": ["thermal_overheat", "thermal_cold_soak", "thermal_sensor_stuck"],
    "Voltage": ["voltage_sag", "voltage_overvoltage", "voltage_sensor_dropout"],
    "Baseline": ["normal"],
}

def run(fault, seed):
    sim = Simulator(Scenario(fault=fault, seed=seed, onset_s=ONSET))
    sim.step(180)
    result = detect(sim.samples)
    post = result["point_flags"][ONSET:]
    return {"seed": seed, "status_at_180s": result["status"], "post_onset_flag_rate": round(sum(post) / max(len(post), 1), 3)}

def main():
    cases = {}
    for category, faults in CATEGORIES.items():
        for fault in faults:
            rows = [run(fault, seed) for seed in EVAL_SEEDS]
            cases[fault] = {
                "category": category,
                "detected_at_180s": sum(r["status_at_180s"] == "anomaly" for r in rows) / len(rows),
                "mean_post_onset_flag_rate": round(sum(r["post_onset_flag_rate"] for r in rows) / len(rows), 3),
            }
    summary = {"model": json.loads((MODEL_DIR / "aurora_model_card.json").read_text()).get("version"), "eval_seeds": [EVAL_SEEDS.start, EVAL_SEEDS.stop - 1], "onset_s": ONSET, "cases": cases}
    out = REPORT_DIR / "category_detection.json"
    out.write_text(json.dumps(summary, indent=2))
    for fault, c in cases.items():
        print(f"{c['category']:<12} {fault:<24} detected@180s={c['detected_at_180s']:.2f} post-onset flag rate={c['mean_post_onset_flag_rate']:.2f}")

if __name__ == "__main__":
    main()
