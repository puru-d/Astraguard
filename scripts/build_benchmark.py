"""Freeze a held-out simulator manifest before scoring; does not use model outputs."""
import hashlib
import json
import random
from astraguard.config import ROOT, VERSION

def main():
    path = ROOT / "benchmarks/aurora_holdout_v1.json"
    if path.exists():
        print("Reusing existing frozen manifest:", path)
        return
    rng = random.Random(20261112)
    cases = []
    for fault, count in (("array_deployment", 10), ("attitude_misalignment", 10), ("payload_overload", 10), ("normal", 5), ("eclipse", 5), ("ambiguous", 10)):
        for _ in range(count):
            case = {"case_id": f"holdout-{len(cases)+1:03d}", "config": {"fault": fault, "seed": 10000 + len(cases), "onset_s": rng.randint(65, 100), "severity": round(rng.uniform(0.55, 0.85), 3), "noise": round(rng.uniform(0.6, 1.8), 3), "initial_soc": round(rng.uniform(55, 88), 2)}, "truth": "normal" if fault in ("normal", "eclipse") else "unknown" if fault == "ambiguous" else fault, "requires_abstention": fault == "ambiguous"}
            cases.append(case)
    benchmark = {"name": "Aurora held-out scenario benchmark v1", "kind": "team_authored_synthetic_not_external", "simulator_version": VERSION, "frozen_before_first_scoring": True, "training_seeds": "0-39", "validation_seeds": "40-49", "test_seeds": "10000-10049", "observation_time_s": 180, "case_count": len(cases), "cases": cases, "limitations": "Single faults from the same simplified simulator; generated labels, no independent mission validation. No labels passed to investigator. Robustness reuses cases with noise multiplied by 2 and is paired, not independent data."}
    content = json.dumps(benchmark, indent=2)
    path.write_text(content)
    path.with_suffix(".sha256").write_text(hashlib.sha256(content.encode()).hexdigest() + "\n")
    print("Frozen", len(cases), "cases at", path)

if __name__ == "__main__":
    main()
