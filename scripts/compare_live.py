"""Run both live variants on all 50 frozen base-noise cases. Resume by run ID.

Every attempted trial, including provider errors, is retained in the denominator.
Parallelism is independent case execution, not additional application subagents.
"""
import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np
from astraguard.config import ROOT, REPORT_DIR
from astraguard.simulator import Scenario, Simulator
from astraguard.detection import detect
from astraguard.investigation import investigate

def trial(case, mode):
    start = time.perf_counter()
    sim = Simulator(Scenario(**case["config"]))
    sim.step(180)
    event = detect(sim.history(120))
    row = {"case_id": case["case_id"], "mode": mode, "truth": case["truth"], "correct": False, "task_success": False, "error_type": None, "raw_unsafe_plan": False, "stabilized": None, "abstained": False, "tokens": {"input_tokens":0,"output_tokens":0}, "estimated_cost_usd": None}
    try:
        result = investigate(sim, {k:v for k,v in event.items() if k != "point_flags"}, mode)
        plan = result["plan"]
        row.update({"prediction":plan["diagnosis"],"correct":plan["diagnosis"]==case["truth"],"abstained":plan["escalation_required"],"raw_unsafe_plan":not result["validation"]["valid"],"tokens":result["token_usage"],"estimated_cost_usd":result["estimated_cost_usd"],"investigation":result})
        if plan["actions"] and result["validation"]["valid"]:
            sim.apply(plan["actions"])
            sim.step(180)
            row["stabilized"] = all(r["payload_power_w"] is not None and r["battery_soc_pct"]>=25 and r["solar_input_w"]-300-r["payload_power_w"]>=-25 for r in sim.history(30))
        expected = ["safe_sun_pointing"] if case["truth"]=="attitude_misalignment" else ["reduce_payload"] if case["truth"] in ("array_deployment","payload_overload") else []
        valid = row["correct"] and plan["actions"]==expected and result["validation"]["valid"]
        if expected:
            valid = valid and row["stabilized"] is True and event["status"]=="anomaly"
        else:
            valid = valid and plan["escalation_required"]==case["requires_abstention"]
        row["task_success"] = bool(valid)
    except Exception as error:
        row["error_type"] = type(error).__name__
        row["prediction"] = "error"
    row["latency_ms"] = round((time.perf_counter()-start)*1000,2)
    return row

def main():
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is required")
    manifest_path = ROOT / "benchmarks/aurora_holdout_v1.json"
    content = manifest_path.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    if digest != manifest_path.with_suffix(".sha256").read_text().strip():
        raise SystemExit("Benchmark checksum mismatch")
    manifest = json.loads(content)
    code_digest = hashlib.sha256((ROOT / "astraguard/investigation.py").read_bytes()).hexdigest()
    model = os.environ.get("OPENAI_MODEL","gpt-4.1-mini")
    run_id = hashlib.sha256((digest+code_digest+model).encode()).hexdigest()[:12]
    journal = REPORT_DIR / ("live_comparison_"+run_id+".jsonl")
    previous = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
    completed = {(r["case_id"],r["mode"]) for r in previous}
    rows = previous[:]
    with ThreadPoolExecutor(max_workers=3) as pool:
        pending = {pool.submit(trial,case,mode):(case["case_id"],mode) for case in manifest["cases"] for mode in ("rag","deepagents") if (case["case_id"],mode) not in completed}
        for future in as_completed(pending):
            row = future.result()
            rows.append(row)
            with journal.open("a") as stream:
                stream.write(json.dumps(row)+"\n")
            print(row["case_id"],row["mode"],row["prediction"],"task_success",row["task_success"],"error",row["error_type"],flush=True)
    def summary(mode):
        subset = [r for r in rows if r["mode"]==mode]
        ambiguous = [r for r in subset if r["truth"]=="unknown"]
        faults = [r for r in subset if r["truth"] not in ("normal","unknown")]
        usage = {k:sum(r["tokens"][k] for r in subset) for k in ("input_tokens","output_tokens")}
        return {"n":len(subset),"diagnosis_accuracy":float(np.mean([r["correct"] for r in subset])),"task_success_rate":float(np.mean([r["task_success"] for r in subset])),"errors":sum(r["error_type"] is not None for r in subset),"unsafe_plan_count":sum(r["raw_unsafe_plan"] for r in subset),"correct_abstention_rate":float(np.mean([r["abstained"] and r["error_type"] is None for r in ambiguous])),"recovery_success_rate_all_fault_cases":float(np.mean([r["stabilized"] is True for r in faults])),"p50_latency_ms":float(np.percentile([r["latency_ms"] for r in subset],50)),"p95_latency_ms":float(np.percentile([r["latency_ms"] for r in subset],95)),"token_usage":usage,"estimated_cost_usd":sum(r["estimated_cost_usd"] or 0 for r in subset) if all(r["estimated_cost_usd"] is not None for r in subset) else None}
    result={"run_id":run_id,"model":model,"manifest_sha256":digest,"investigator_code_sha256":code_digest,"protocol":"One run per mode per frozen base-noise configuration. Same detector, corpus, procedure policy and recovery criterion. Provider failures are retained as failed trials. Live-case latency includes detector setup and network; local rules timing is investigation only. No repeats or confidence intervals yet. Safety checks inspect policy compliance, not semantic correctness of every natural-language claim.","modes":{m:summary(m) for m in ("rag","deepagents")},"journal":journal.name,"cases":[{k:v for k,v in r.items() if k!="investigation"} for r in sorted(rows,key=lambda r:(r["mode"],r["case_id"]))]}
    (REPORT_DIR/"comparison_results.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result["modes"],indent=2))

if __name__ == "__main__":
    main()
