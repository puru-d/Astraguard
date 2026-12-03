"""Small stochastic-consistency probe; repeated runs are not independent scenarios."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from astraguard.config import ROOT, REPORT_DIR
from scripts.compare_live import trial

def main():
    path = ROOT / "benchmarks/aurora_holdout_v1.json"
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != path.with_suffix(".sha256").read_text().strip():
        raise SystemExit("Benchmark checksum mismatch")
    manifest = json.loads(content)
    ids = {"holdout-001", "holdout-011", "holdout-021", "holdout-031", "holdout-036", "holdout-041"}
    cases = [c for c in manifest["cases"] if c["case_id"] in ids]
    rows = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = {pool.submit(trial,c,m):(c["case_id"],m,i) for c in cases for m in ("rag","deepagents") for i in range(3)}
        for future in as_completed(tasks):
            row = future.result()
            row["repeat"] = tasks[future][2]
            rows.append(row)
            print(row["case_id"],row["mode"],row["repeat"],row["prediction"],row["task_success"],flush=True)
    groups=[]
    for c in cases:
        for mode in ("rag","deepagents"):
            group=[r for r in rows if r["case_id"]==c["case_id"] and r["mode"]==mode]
            signatures=[json.dumps({"diagnosis":r["prediction"],"actions":r.get("investigation",{}).get("plan",{}).get("actions"),"valid":not r["raw_unsafe_plan"],"error":r["error_type"]},sort_keys=True) for r in group]
            groups.append({"case_id":c["case_id"],"mode":mode,"runs":len(group),"distinct_outcomes":len(set(signatures)),"consistent":len(set(signatures))==1,"task_successes":sum(r["task_success"] for r in group),"blocked_plans":sum(r["raw_unsafe_plan"] for r in group)})
    result={"protocol":"Six representative configurations (one per scenario category), three fresh repetitions per mode. Not independent cases or a new test set; no prompt tuning between repeats. Consistency means diagnosis, action list, policy acceptance and error status all match.","manifest_sha256":hashlib.sha256(content).hexdigest(),"groups":groups,"modes":{m:{"groups":len([g for g in groups if g["mode"]==m]),"consistent_groups":sum(g["consistent"] for g in groups if g["mode"]==m),"trials":len([r for r in rows if r["mode"]==m]),"task_successes":sum(r["task_success"] for r in rows if r["mode"]==m),"errors":sum(r["error_type"] is not None for r in rows if r["mode"]==m)} for m in ("rag","deepagents")},"trials":rows}
    (REPORT_DIR/"repeatability_results.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result["modes"],indent=2))

if __name__=="__main__":
    main()
