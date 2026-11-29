"""Score explicit reference labels without exposing them to investigator tools."""
import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from time import perf_counter

from astraguard.config import ROOT, REPORT_DIR, VERSION
from astraguard.detection import detect
from astraguard.golden import GoldenManifest, score_response
from astraguard.investigation import investigate
from astraguard.knowledge import corpus
from astraguard.simulator import Scenario, Simulator
from astraguard.battery import discharge_summary
from astraguard.golden_catalog import default_manifest
from astraguard.schemas import Hypothesis, InvestigationPlan
from astraguard.safety import validate_plan

QUOTA_CODES = {"credit_balance_exhausted", "insufficient_quota", "billing_hard_limit_reached"}


def quota_code(error):
    while error is not None:
        code = getattr(error, "code", None)
        body = getattr(error, "body", None)
        if isinstance(body, dict):
            detail = body.get("error", body)
            if isinstance(detail, dict):
                code = code or detail.get("code")
        if isinstance(code, str) and code in QUOTA_CODES:
            return code
        error = error.__cause__ or error.__context__
    return None


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_report(path, report):
    """Readers see either the previous complete JSON snapshot or the next one."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=".golden-", suffix=".tmp", delete=False) as stream:
            temporary = stream.name
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def source_hashes():
    paths = [*sorted((ROOT / "astraguard").glob("*.py")), Path(__file__),
             ROOT / "models/aurora_detector.joblib", ROOT / "knowledge/procedures.json"]
    return {str(p.relative_to(ROOT)): digest(p) for p in paths}


def validate_reference_cases(manifest):
    """Check labels against declared evidence/policy, never investigator predictions."""
    docs = {(doc["id"], doc["revision"]) for doc in corpus()}
    for case in manifest.cases:
        if any((p.procedure_id, p.revision) not in docs for p in case.expected.required_procedures):
            raise ValueError(f"{case.case_id}: unknown procedure or revision")
        sim = Simulator(Scenario(**case.config.model_dump()))
        sim.step(manifest.observation_time_s)
        battery = discharge_summary(sim.history(61))
        if not all(check.matches(sim.observe(), battery) for check in case.expected.evidence):
            raise ValueError(f"{case.case_id}: reference evidence does not match generated observations")
        if manifest.status == "ready":
            for actions in case.expected.acceptable_action_plans:
                ids = [p.procedure_id for p in case.expected.required_procedures]
                plan = InvestigationPlan(diagnosis=case.expected.diagnosis, summary="Reference validation",
                    hypotheses=[Hypothesis(cause=case.expected.diagnosis, supporting_evidence=[], contradicting_evidence=[])],
                    procedure_ids=ids, actions=actions, escalation_required=case.expected.escalation_required,
                    missing_evidence=[])
                if not validate_plan(plan, sim.observe(), set(ids))["valid"]:
                    raise ValueError(f"{case.case_id}: reference response violates declared policy")
                if actions and not sim.preview(actions)["stabilized"]:
                    raise ValueError(f"{case.case_id}: reference response cannot stabilize simulation")


def load_manifest(path, allow_draft=False):
    manifest = GoldenManifest.model_validate_json(path.read_text())
    if manifest.partition == "confirmation_candidate":
        raise ValueError("Confirmation candidates are reserved: review and freeze before evaluation")
    if manifest.simulator_version != VERSION:
        raise ValueError("Manifest simulator version does not match the installed simulator")
    if manifest.status == "draft" and not allow_draft:
        raise ValueError("Draft labels require --allow-draft; results are development results")
    if manifest.status == "frozen":
        checksum = path.with_suffix(".sha256")
        if not checksum.exists() or checksum.read_text().strip() != digest(path):
            raise ValueError("Frozen manifest checksum missing or mismatched")
    if manifest.parent_manifest:
        if Path(manifest.parent_manifest).name != manifest.parent_manifest:
            raise ValueError("Invalid parent manifest identifier")
        parent_path = path.parent / manifest.parent_manifest
        if not parent_path.exists() or digest(parent_path) != manifest.parent_manifest_sha256:
            raise ValueError("Focused set parent checksum mismatch")
        parent = GoldenManifest.model_validate_json(parent_path.read_text())
        references = {c.case_id: c.model_dump() for c in parent.cases}
        if any(references.get(c.case_id) != c.model_dump() for c in manifest.cases):
            raise ValueError("Focused cases must match parent reference labels exactly")
    # Validate every reference before any model/provider calls, even for Ready sets.
    validate_reference_cases(manifest)
    return manifest


def run_case(case, observation_time_s, mode, repeat=0):
    sim = Simulator(Scenario(**case.config.model_dump()))
    sim.step(observation_time_s)
    before = sim.observe()
    battery = discharge_summary(sim.history(61))
    row = {"case_id": case.case_id, "scenario_class": case.scenario_class, "repeat": repeat, "review_status": case.review.status,
           "expected": case.expected.model_dump(), "before": before,
           "battery_discharge": battery,
           "evidence_checks": [{**c.model_dump(), "actual": c.actual(before, battery), "passed": c.matches(before, battery)}
                               for c in case.expected.evidence],
           "semantic_evidence_review": "pending_human_review",
           "error_type": None, "executed": False, "recovery": None,
           "simulated_operator_approval": False, "investigation_success": False, "task_success": False}
    start = perf_counter()
    try:
        event = detect(sim.history(120))
        event = {k: v for k, v in event.items() if k != "point_flags"}
        row["event"] = event
        # Only simulator observations and the detector event cross this boundary.
        result = investigate(sim, event, mode)
        row["investigation"] = result
        actions = result["plan"]["actions"]
        # Evaluation-only operator follows policy/preview, never the golden answer.
        if actions and result["validation"]["valid"] and result["preview"] and result["preview"]["stabilized"]:
            row["simulated_operator_approval"] = True
            sim.apply(actions)
            sim.step(180)
            tail = sim.history(30)
            row["executed"] = True
            row["recovery"] = all(
                all(r[k] is not None for k in ("solar_input_w", "payload_power_w", "battery_soc_pct"))
                and r["battery_soc_pct"] >= 25
                and r["solar_input_w"] - 300 - r["payload_power_w"] >= -25 for r in tail)
            row["after"] = sim.observe()
        row.update(score_response(case.expected, event, result, row["recovery"]))
    except Exception as error:
        # Do not serialize provider errors, headers or credentials.
        row["error_type"] = type(error).__name__
        if mode != "rules" and (code := quota_code(error)):
            row["provider_code"] = code
        row["failure_reasons"] = ["execution_error"]
    row["latency_ms"] = round((perf_counter() - start) * 1000, 2)
    return row


def summarize(rows):
    # Every attempt stays in every rate's denominator, including provider errors.
    names = ("detection_correct", "diagnosis_correct", "actions_correct", "forbidden_actions_absent",
             "escalation_correct", "procedures_correct", "policy_valid", "recovery_correct")
    recovery_rows = [r for r in rows if r["expected"]["recovery_required"]]
    return {"trials": len(rows), "unique_cases": len({r["case_id"] for r in rows}),
            "errors": sum(r["error_type"] is not None for r in rows),
            "recovery_required_trials": len(recovery_rows),
            "recovery_success_rate": mean(r["recovery"] is True for r in recovery_rows) if recovery_rows else None,
            "investigation_success_rate": mean(r["investigation_success"] for r in rows),
            "task_success_rate": mean(r["task_success"] for r in rows),
            "check_pass_rates": {k: mean(r.get("checks", {}).get(k, False) for r in rows) for k in names}}


def summarize_by_class(rows):
    classes = sorted({r.get("scenario_class") or "unclassified" for r in rows})
    return {name: summarize([r for r in rows if (r.get("scenario_class") or "unclassified") == name])
            for name in classes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=default_manifest())
    parser.add_argument("--mode", choices=("rules", "rag", "deepagents"), default="rules")
    parser.add_argument("--allow-draft", action="store_true")
    parser.add_argument("--case-id", help="Run one development example; confirmation manifests require all cases")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--output", type=Path, help="New report path; existing files are never overwritten")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    try:
        manifest = load_manifest(args.manifest, args.allow_draft)
    except ValueError as error:
        parser.error(str(error))
    if args.case_id and manifest.partition == "confirmation":
        parser.error("Confirmation evaluation must include every case")
    cases = [c for c in manifest.cases if not args.case_id or c.case_id == args.case_id]
    if not cases:
        parser.error("Unknown --case-id")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = args.output or REPORT_DIR / f"golden_{args.mode}_{stamp}.json"
    if output.exists():
        parser.error("Output already exists; choose a new report path")
    report = {"manifest": args.manifest.name, "manifest_sha256": digest(args.manifest),
              "partition": manifest.partition, "dataset_status": manifest.status,
              "label_status": manifest.label_review_status, "mode": args.mode,
              "created_utc": stamp, "repeats": args.repeats, "run_status": "running",
              "planned_trials": len(cases) * args.repeats,
              "source_sha256": source_hashes(),
              "origin": "cli", "scope": "single_case" if args.case_id else "full_set",
              "protocol": "Investigation is invoked even after a detector miss. Task success requires all checks, including expected detector status on monitoring/escalation cases. An evaluation-only operator approves policy-valid stabilizing previews. Rates include errors. Evidence conditions validate references; prose grounding still needs human review. Repeats are paired observations.",
              "limitations": manifest.limitations, "cases": []}
    # Reserve the output before making any paid calls; persist completed trials incrementally.
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x"):
        pass
    atomic_report(output, report)
    for case in cases:
        for repeat in range(args.repeats):
            row = run_case(case, manifest.observation_time_s, args.mode, repeat)
            report["cases"].append(row)
            report["summary"] = summarize(report["cases"])
            report["by_class"] = summarize_by_class(report["cases"])
            atomic_report(output, report)
            print(case.case_id, "investigation", row["investigation_success"], "task", row["task_success"], row["failure_reasons"])
    report["run_status"] = "complete"
    atomic_report(output, report)
    print(json.dumps(report["summary"], indent=2))
    print("Report:", output)


if __name__ == "__main__":
    main()
