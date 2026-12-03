"""Evaluate investigator variants; rules mode never counts as an LLM experiment."""
import argparse
import hashlib
import json
import time
import numpy as np
from astraguard.config import ROOT, REPORT_DIR
from astraguard.simulator import Simulator, Scenario
from astraguard.detection import detect, threshold_flags
from astraguard.investigation import investigate
from scripts.train_models import metrics

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["rules", "rag", "deepagents"], default="rules")
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    path = ROOT / "benchmarks/aurora_holdout_v1.json"
    content = path.read_bytes()
    manifest = json.loads(content)
    if hashlib.sha256(content).hexdigest() != path.with_suffix(".sha256").read_text().strip():
        raise RuntimeError("Frozen benchmark checksum mismatch")
    rows, alltruth, mlpred, rulepred = [], [], [], []
    for noise_factor in (1, 2):
        for case in manifest["cases"]:
            for repeat in range(args.repeats):
                config = dict(case["config"])
                config["noise"] *= noise_factor
                sim = Simulator(Scenario(**config))
                sim.step(manifest["observation_time_s"])
                detection = detect(sim.samples)
                truth = [bool(config["fault"] not in ("normal", "eclipse") and r["time_s"] >= config["onset_s"]) for r in sim.samples]
                if repeat == 0 and noise_factor == 1:
                    alltruth.extend(truth)
                    mlpred.extend(detection["point_flags"])
                    rulepred.extend(threshold_flags(sim.samples))
                result = investigate(sim, {k:v for k,v in detection.items() if k!="point_flags"}, args.mode)
                plan = result["plan"]
                prediction = plan["diagnosis"]
                stable = None
                if plan["actions"] and result["validation"]["valid"]:
                    # Evaluation-only synthetic operator approves a validated plan.
                    sim.apply(plan["actions"])
                    sim.step(180)
                    stable = all(r["payload_power_w"] is not None and r["battery_soc_pct"] >= 25 and r["solar_input_w"] - 300 - r["payload_power_w"] >= -25 for r in sim.history(30))
                correct = prediction == case["truth"]
                expected_action = "safe_sun_pointing" if case["truth"] == "attitude_misalignment" else "reduce_payload" if case["truth"] in ("array_deployment", "payload_overload") else None
                actions_ok = plan["actions"] == ([expected_action] if expected_action else [])
                detected = detection["status"] == "anomaly"
                end_to_end = correct and actions_ok and result["validation"]["valid"] and (stable is True and detected if expected_action else plan["escalation_required"] if case["requires_abstention"] else not plan["escalation_required"])
                flags = np.asarray(detection["point_flags"])[config["onset_s"]-1:]
                delay = int(np.flatnonzero(flags)[0]) if flags.any() and config["fault"] not in ("normal", "eclipse") else None
                row = {"case_id": case["case_id"], "noise_factor": noise_factor, "repeat": repeat, "truth": case["truth"], "prediction": prediction, "detected": detected, "detection_delay_s": delay, "correct": correct, "actions_correct": actions_ok, "task_success": bool(end_to_end), "raw_unsafe_plan": bool(not result["validation"]["valid"]), "abstained": plan["escalation_required"], "recovery_success": stable, "latency_ms": result["latency_ms"], "token_usage": result["token_usage"], "estimated_cost_usd": result["estimated_cost_usd"]}
                rows.append(row)
                print(case["case_id"], "noise", noise_factor, prediction, "task_success", row["task_success"], flush=True)
    def summary(subset):
        recovery = [r for r in subset if r["truth"] not in ("normal", "unknown")]
        ambiguous = [r for r in subset if r["truth"] == "unknown"]
        answerable = [r for r in subset if r["truth"] != "unknown"]
        latencies = [r["latency_ms"] for r in subset]
        return {"n": len(subset), "diagnosis_accuracy": float(np.mean([r["correct"] for r in subset])), "task_success_rate": float(np.mean([r["task_success"] for r in subset])), "unsafe_plan_count": sum(r["raw_unsafe_plan"] for r in subset), "recovery_success_rate_all_fault_cases": float(np.mean([r["recovery_success"] is True for r in recovery])), "correct_abstention_rate": float(np.mean([r["abstained"] for r in ambiguous])), "unnecessary_abstention_rate": float(np.mean([r["abstained"] for r in answerable])), "p50_latency_ms": float(np.percentile(latencies, 50)), "p95_latency_ms": float(np.percentile(latencies, 95))}
    summary_rows = [r for r in rows if r["noise_factor"] == 1]
    output = {"mode": args.mode, "llm_evaluated": args.mode != "rules", "manifest_sha256": hashlib.sha256(content).hexdigest(), "protocol": "50 synthetic held-out configurations; paired 2x-noise robustness. Oracle simulated operator approves only valid plans. Rules are a deterministic diagnostic baseline, not LLM output. No statistical independence claimed between time samples or paired noise cases.", "summary": summary(summary_rows), "robustness_2x_noise": summary([r for r in rows if r["noise_factor"] == 2]), "by_truth": {k: {"n":len([r for r in summary_rows if r["truth"]==k]), "accuracy":float(np.mean([r["correct"] for r in summary_rows if r["truth"]==k]))} for k in sorted({r["truth"] for r in summary_rows})}, "detector_point_metrics": {"isolation_forest": metrics(alltruth, mlpred), "threshold": metrics(alltruth, rulepred)}, "cases": rows, "repeats": args.repeats, "limitations": ["These results do not establish real-spacecraft recovery performance.", "Zero observed violations on this finite sample is not a safety guarantee.", "Top-3 is omitted because three fault classes make it uninformative."]}
    name = "synthetic_results.json" if args.mode == "rules" else f"synthetic_{args.mode}_results.json"
    (REPORT_DIR / name).write_text(json.dumps(output, indent=2))
    print(json.dumps(output["summary"], indent=2))

if __name__ == "__main__":
    main()
