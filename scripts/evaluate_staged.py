"""Run the v4 Rules stages and optionally resume the paid paired comparison."""
import argparse
import fcntl
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from astraguard.config import REPORT_DIR, ROOT
from astraguard.golden_catalog import COMPARISON_STAGE, COMPARISON_STATUS, EXPANDED, EXPANDED_VIEWS, RULES_STAGE
from scripts.evaluate_golden import atomic_report, digest, load_manifest, quota_code, run_case, source_hashes, summarize, summarize_by_class

MODES = ("rules", "rag", "deepagents")


def now():
    return datetime.now(timezone.utc).isoformat()


def identity(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def probe(model):
    from openai import OpenAI

    if not os.getenv("OPENAI_API_KEY"):
        return "missing_api_key"
    try:
        with OpenAI(timeout=20, max_retries=0) as client:
            client.responses.create(model=model, input="Reply OK.", max_output_tokens=16)
    except Exception as error:
        return quota_code(error) or type(error).__name__
    return None


def open_journal(path):
    db = sqlite3.connect(path)
    db.execute("""CREATE TABLE IF NOT EXISTS attempts (
        run_id TEXT NOT NULL, mode TEXT NOT NULL, case_id TEXT NOT NULL, result TEXT,
        PRIMARY KEY (run_id, mode, case_id)
    )""")
    db.commit()
    return db


def trial(db, run_id, case, seconds, mode):
    key = (run_id, mode, case.case_id)
    existing = db.execute("SELECT result FROM attempts WHERE run_id=? AND mode=? AND case_id=?", key).fetchone()
    if existing and existing[0] is not None:
        return json.loads(existing[0])
    if existing:
        # A crash may have interrupted a paid request after submission. Never submit it again.
        row = {"case_id": case.case_id, "scenario_class": case.scenario_class, "repeat": 0,
               "expected": case.expected.model_dump(), "review_status": case.review.status,
               "semantic_evidence_review": "pending_human_review", "error_type": "InterruptedAttempt",
               "failure_reasons": ["execution_error"], "recovery": None, "executed": False,
               "investigation_success": False, "task_success": False}
    else:
        with db:
            db.execute("INSERT INTO attempts VALUES (?,?,?,NULL)", key)
        row = run_case(case, seconds, mode)
    with db:
        db.execute("UPDATE attempts SET result=? WHERE run_id=? AND mode=? AND case_id=?",
                   (json.dumps(row, allow_nan=False), *key))
    return row


def results(db, run_id, mode):
    return {key: json.loads(row) for key, row in db.execute(
        "SELECT case_id,result FROM attempts WHERE run_id=? AND mode=? AND result IS NOT NULL", (run_id, mode))}


def export(report_dir, path, manifest, mode, rows, hashes, run_id, model=None):
    planned = [case.case_id for case in manifest.cases]
    selected = [rows[case_id] for case_id in planned if case_id in rows]
    filename = f"{path.stem}_{mode}_{run_id[:12]}.json"
    destination = report_dir / filename
    report = {"manifest": path.name, "manifest_sha256": digest(path), "mode": mode, "model": model,
              "partition": manifest.partition, "dataset_status": manifest.status, "label_status": manifest.label_review_status,
              "created_utc": now(), "run_status": "complete" if len(selected) == len(planned) else "running",
              "run_id": run_id, "planned_trials": len(planned), "repeats": 1, "origin": "staged_cli",
              "scope": "full_set", "source_sha256": hashes, "limitations": manifest.limitations,
              "cases": selected, "summary": summarize(selected), "by_class": summarize_by_class(selected)}
    atomic_report(destination, report)
    print(f"{filename} {len(selected)}/{len(planned)}", flush=True)


def mode_status(rows, planned):
    usage = [row.get("investigation", {}) for row in rows.values()]
    token_usage = {"input_tokens": 0, "output_tokens": 0}
    for result in usage:
        for key in token_usage:
            token_usage[key] += result.get("token_usage", {}).get(key, 0) or 0
    estimates = [result.get("estimated_cost_usd") for result in usage]
    return {"planned": planned, "attempted": len(rows), "errors": sum(row["error_type"] is not None for row in rows.values()),
            "task_successes": sum(row["task_success"] for row in rows.values()), "token_usage": token_usage,
            "estimated_cost_usd": sum(estimates) if estimates and all(value is not None for value in estimates) else None}


def save_progress(report_dir, path, run_id, model, modes, state, reason=None):
    paired_ids = set.intersection(*(set(rows) for rows in modes.values()))
    paired = {mode: mode_status({key: rows[key] for key in paired_ids}, len(paired_ids))
              for mode, rows in modes.items()}
    atomic_report(report_dir / COMPARISON_STATUS, {
        "manifest": path.name, "manifest_sha256": digest(path), "run_id": run_id, "model": model,
        "updated_utc": now(), "paid_status": state, "block_reason": reason,
        "matched_attempts": len(paired_ids), "matched_results": paired,
        "modes": {mode: mode_status(rows, 100) for mode, rows in modes.items()},
    })


def evaluate(db, directory, paid):
    paths = {name: ROOT / "benchmarks" / name for name in (EXPANDED, RULES_STAGE, COMPARISON_STAGE, *EXPANDED_VIEWS)}
    manifests = {name: load_manifest(path) for name, path in paths.items()}
    all_cases = manifests[EXPANDED]
    first = manifests[RULES_STAGE].cases
    comparison = manifests[COMPARISON_STAGE].cases
    staged_ids = {case.case_id for case in [*first, *comparison]}
    remaining = [case for case in all_cases.cases if case.case_id not in staged_ids]
    if (len(all_cases.cases), len(first), len(comparison), len(staged_ids), len(remaining)) != (582, 400, 100, 500, 82):
        raise ValueError("Invalid v4 stage or inherited counts")
    if any(m.observation_time_s != all_cases.observation_time_s for m in manifests.values()):
        raise ValueError("Stages and focused views require the same observation time")
    hashes = source_hashes()
    for source in (Path(__file__), ROOT / "requirements.lock.txt"):
        hashes[str(source.relative_to(ROOT))] = digest(source)
    rules_id = identity({"manifests": {name: digest(paths[name]) for name in (EXPANDED, RULES_STAGE, COMPARISON_STAGE)},
                         "sources": hashes, "mode": "rules"})
    seconds = all_cases.observation_time_s
    for label, cases in (("Rules-only stage", first), ("Comparison Rules", comparison), ("Inherited Rules", remaining)):
        for case in cases:
            trial(db, rules_id, case, seconds, "rules")
        print(f"{label} complete ({len(cases)} cases)", flush=True)
        if label == "Rules-only stage":
            export(directory, paths[RULES_STAGE], manifests[RULES_STAGE], "rules", results(db, rules_id, "rules"), hashes, rules_id)
    rules = results(db, rules_id, "rules")
    for name in (EXPANDED, COMPARISON_STAGE, *EXPANDED_VIEWS):
        export(directory, paths[name], manifests[name], "rules", rules, hashes, rules_id)

    path = paths[COMPARISON_STAGE]
    model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
    run_id = identity({"rules_run": rules_id, "manifest": digest(path), "model": model, "sources": hashes,
                       "agent_steps": os.getenv("AGENT_MAX_STEPS", "16"),
                       "prices": [os.getenv(key) for key in ("INPUT_PRICE_PER_MILLION", "OUTPUT_PRICE_PER_MILLION")]})
    modes = {"rules": {case.case_id: rules[case.case_id] for case in comparison},
             **{mode: results(db, run_id, mode) for mode in MODES[1:]}}
    if all(len(modes[mode]) == len(comparison) for mode in MODES[1:]):
        publish_comparison(directory, path, manifests[COMPARISON_STAGE], hashes, run_id, model, modes)
    elif paid:
        run_paid(db, directory, path, manifests[COMPARISON_STAGE], hashes, run_id, model, modes)
    else:
        existing = directory / COMPARISON_STATUS
        if not existing.exists() or json.loads(existing.read_text()).get("run_id") != run_id:
            save_progress(directory, path, run_id, model, modes, "pending")


def publish_comparison(directory, path, manifest, hashes, run_id, model, modes):
    for mode in MODES[1:]:
        if modes[mode]:
            export(directory, path, manifest, mode, modes[mode], hashes, run_id, model)
    save_progress(directory, path, run_id, model, modes, "complete")


def run_paid(db, directory, path, manifest, hashes, run_id, model, modes):
    if reason := probe(model):
        save_progress(directory, path, run_id, model, modes, "blocked", reason)
        print(f"Paid comparison blocked ({reason})", flush=True)
        return
    save_progress(directory, path, run_id, model, modes, "running")
    for case in manifest.cases:
        for mode in MODES[1:]:
            if case.case_id in modes[mode]:
                continue
            row = trial(db, run_id, case, manifest.observation_time_s, mode)
            modes[mode][case.case_id] = row
            if reason := row.get("provider_code"):
                save_progress(directory, path, run_id, model, modes, "blocked", reason)
                print(f"Paid comparison blocked ({reason})", flush=True)
                return
            save_progress(directory, path, run_id, model, modes, "running")
    publish_comparison(directory, path, manifest, hashes, run_id, model, modes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paid", action="store_true", help="Check API access and resume pending paid attempts")
    parser.add_argument("--report-dir", type=Path, default=REPORT_DIR)
    args = parser.parse_args()
    args.report_dir.mkdir(parents=True, exist_ok=True)
    with (args.report_dir / ".staged_v4.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("A staged evaluation is already running for this report directory")
        with closing(open_journal(args.report_dir / ".staged_v4.sqlite")) as db:
            evaluate(db, args.report_dir, args.paid)


if __name__ == "__main__":
    main()
