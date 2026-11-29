"""Local golden dashboard catalog, report discovery, and one isolated evaluation worker."""
import json
import os
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from .config import ROOT, REPORT_DIR
from .service import Conflict
from scripts.evaluate_golden import atomic_report, digest, load_manifest, run_case, source_hashes, summarize, summarize_by_class
from .golden_catalog import COMPARISON_STAGE, COMPARISON_STATUS, EXPANDED, default_manifest, SELECTION_NAMES
from .golden import GoldenManifest


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str = Field(min_length=1, max_length=100)
    mode: Literal["rules", "rag", "deepagents"] = "rules"
    allow_draft: bool = False
    manifest: str | None = None


class GoldenDashboard:
    def __init__(self, manifest_path=None, report_dir=None):
        self.manifest_path = Path(manifest_path or default_manifest())
        self.manifests = {self.manifest_path.name: self.manifest_path}
        if manifest_path is None:
            for name in SELECTION_NAMES:
                path = ROOT / "benchmarks" / name
                if path.exists():
                    self.manifests[name] = path
        self.report_dir = Path(report_dir or REPORT_DIR)
        self.lock = RLock()
        self.active_id = None
        self.catalog_cache = {}
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="golden-evaluation")

    def startup(self):
        self.report_dir.mkdir(parents=True, exist_ok=True)
        for path in self.report_dir.glob("golden_live_*.json"):
            try:
                report = self.read_report(path.name)
                if report.get("origin") == "dashboard" and report["run_status"] == "running":
                    report.update(run_status="interrupted", finished_utc=self.now(), error_type="ServerRestart")
                    atomic_report(path, report)
            except (ValueError, OSError, KeyError):
                continue

    def shutdown(self):
        self.pool.shutdown(wait=True)

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def timestamp(value):
        # CLI v1 used compact UTC timestamps; live reports use ISO 8601.
        try:
            if re.fullmatch(r"\d{8}T\d{12}Z", value):
                return datetime.strptime(value, "%Y%m%dT%H%M%S%fZ").replace(tzinfo=timezone.utc).timestamp()
            date = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return date.replace(tzinfo=date.tzinfo or timezone.utc).timestamp()
        except (ValueError, TypeError) as error:
            raise ValueError("Invalid report timestamp") from error

    def manifest_file(self, name=None):
        if name is None:
            return self.manifest_path
        if name not in self.manifests:
            raise ValueError("Unknown or reserved manifest")
        return self.manifests[name]

    def catalog(self, manifest_id=None):
        path = self.manifest_file(manifest_id)
        checksum = digest(path)
        parsed = GoldenManifest.model_validate_json(path.read_bytes())
        dependencies = [ROOT / "knowledge/procedures.json"]
        if parsed.status == "frozen":
            dependencies.append(path.with_suffix(".sha256"))
        if parsed.parent_manifest and Path(parsed.parent_manifest).name == parsed.parent_manifest:
            dependencies.append(path.parent / parsed.parent_manifest)
        signature = (checksum, tuple(digest(dep) if dep.exists() else None for dep in dependencies))
        with self.lock:
            cached = self.catalog_cache.get(path)
            if cached and cached[0] == signature:
                manifest = cached[1]
            else:
                manifest = load_manifest(path, allow_draft=True)
                self.catalog_cache[path] = (signature, manifest)
        configured = bool(os.environ.get("OPENAI_API_KEY"))
        return {"manifest": path.name, "manifest_sha256": checksum,
                "manifests": [{"id": p.name, "name": SELECTION_NAMES.get(p.name, p.stem)} for p in self.manifests.values()],
                "name": manifest.name, "version": manifest.version, "dataset_status": manifest.status,
                "label_status": manifest.label_review_status,
                "partition": manifest.partition, "limitations": manifest.limitations,
                "cases": [{"case_id": c.case_id, "scenario_class": c.scenario_class, "expected": c.expected.model_dump(),
                           "review": c.review.model_dump()} for c in manifest.cases],
                "modes": [{"id": mode, "available": mode == "rules" or configured,
                           "paid": mode != "rules"} for mode in ("rules", "rag", "deepagents")]}

    def comparison_progress(self, name):
        if name not in (COMPARISON_STAGE, EXPANDED) or COMPARISON_STAGE not in self.manifests:
            return None
        try:
            progress = json.loads((self.report_dir / COMPARISON_STATUS).read_text())
            if progress.get("manifest_sha256") == digest(self.manifests[COMPARISON_STAGE]):
                return progress
        except (ValueError, OSError, AttributeError):
            pass
        return None

    def read_report(self, filename):
        if not re.fullmatch(r"golden_[A-Za-z0-9_.-]+\.json", filename):
            raise ValueError("Invalid report identifier")
        path = self.report_dir / filename
        if path.resolve().parent != self.report_dir.resolve():
            raise ValueError("Invalid report location")
        report = json.loads(path.read_text())
        if not isinstance(report, dict) or report.get("mode") not in ("rules", "rag", "deepagents"):
            raise ValueError("Invalid report mode")
        if report.get("run_status") not in ("running", "complete", "failed", "interrupted"):
            raise ValueError("Invalid report status")
        if not isinstance(report.get("manifest_sha256"), str) or not isinstance(report.get("created_utc"), str):
            raise ValueError("Missing report identity")
        self.timestamp(report["created_utc"])
        rows = report.get("cases")
        if not isinstance(rows, list):
            raise ValueError("Invalid report rows")
        if rows:
            try:
                # Recompute rates; do not trust stale/corrupt saved summaries.
                report["summary"] = summarize(rows)
                report["by_class"] = summarize_by_class(rows)
            except (KeyError, TypeError, ValueError, AttributeError) as error:
                raise ValueError("Invalid report cases") from error
        # Legacy reports used label_status for dataset status. Normalize in memory.
        report["dataset_status"] = report.get("dataset_status", report.get("label_status", "draft"))
        report["label_status"] = "reviewed" if rows and all(r.get("review_status") == "reviewed" for r in rows) else "draft"
        report["report_file"] = filename
        report["report_url"] = "/api/golden/reports/" + filename
        return report

    def reports(self, manifest_id=None):
        catalog = self.catalog(manifest_id)
        current_hash = catalog["manifest_sha256"]
        ids = {case["case_id"] for case in catalog["cases"]}
        groups, history, skipped = {}, [], 0
        for path in self.report_dir.glob("golden_*.json"):
            try:
                report = self.read_report(path.name)
                repeats = report.get("repeats", 1)
                if not isinstance(repeats, int) or isinstance(repeats, bool) or repeats < 1:
                    raise ValueError("Invalid repeat count")
                pairs = Counter((r["case_id"], r["repeat"]) for r in report["cases"])
                full = (report["run_status"] == "complete" and report.get("origin") != "dashboard"
                        and report.get("scope") != "single_case" and report["manifest_sha256"] == current_hash
                        and pairs == Counter((case_id, repeat) for case_id in ids for repeat in range(repeats))
                        and report.get("planned_trials") == len(ids) * repeats)
                metadata = {k: report.get(k) for k in ("report_file", "report_url", "evaluation_id", "mode",
                            "manifest", "manifest_sha256", "partition", "dataset_status", "label_status", "created_utc",
                            "run_status", "planned_trials", "summary", "origin", "scope", "error_type")}
                metadata.update(full_set=full, manifest_matches=report["manifest_sha256"] == current_hash,
                                completed_trials=len(report["cases"]))
                history.append(metadata)
                key = report["manifest_sha256"] + ":" + report["mode"]
                group = groups.setdefault(key, {"manifest_sha256": report["manifest_sha256"],
                    "mode": report["mode"], "manifest_matches": metadata["manifest_matches"], "latest_full_set": None})
                previous = group["latest_full_set"]
                if full and (previous is None or self.timestamp(metadata["created_utc"]) > self.timestamp(previous["created_utc"])):
                    group["latest_full_set"] = metadata
            except (ValueError, OSError, KeyError, TypeError):
                skipped += 1
        return {"groups": list(groups.values()),
                "history": sorted(history, key=lambda r: self.timestamp(r["created_utc"]), reverse=True)[:50],
                "paired_comparison": self.comparison_progress(catalog["manifest"]),
                "skipped_reports": skipped, "active_id": self.active_id}

    def start(self, request):
        with self.lock:
            if self.active_id:
                raise Conflict("A golden evaluation is already running")
            path = self.manifest_file(request.manifest)
            manifest = load_manifest(path, allow_draft=request.allow_draft)
            if manifest.partition == "confirmation":
                raise ValueError("Single-case dashboard runs require a development manifest")
            case = next((c for c in manifest.cases if c.case_id == request.case_id), None)
            if case is None:
                raise KeyError(request.case_id)
            if request.mode != "rules" and not os.environ.get("OPENAI_API_KEY"):
                raise RuntimeError("OpenAI modes require OPENAI_API_KEY in the server environment")
            evaluation_id = uuid4().hex
            report = {"evaluation_id": evaluation_id, "origin": "dashboard", "scope": "single_case",
                      "manifest": path.name, "manifest_sha256": digest(path),
                      "manifest_version": manifest.version, "partition": manifest.partition,
                      "dataset_status": manifest.status, "label_status": manifest.label_review_status, "mode": request.mode,
                      "model": None if request.mode == "rules" else os.environ.get("OPENAI_MODEL", "gpt-4.1-mini"),
                      "created_utc": self.now(), "run_status": "running", "planned_trials": 1,
                      "case_id": case.case_id, "repeats": 1, "source_sha256": source_hashes(),
                      "limitations": manifest.limitations, "cases": [],
                      "protocol": "Single development case; shared CLI evaluator; isolated simulator and evaluation-only operator. Semantic evidence review pending."}
            atomic_report(self.report_dir / f"golden_live_{evaluation_id}.json", report)
            self.active_id = evaluation_id
            try:
                self.pool.submit(self._run, report, case, manifest.observation_time_s)
            except Exception:
                self.active_id = None
                report.update(run_status="failed", error_type="WorkerUnavailable")
                atomic_report(self.report_dir / f"golden_live_{evaluation_id}.json", report)
                raise RuntimeError("Evaluation worker is unavailable")
            return {"evaluation_id": evaluation_id, "run_status": "running"}

    def _run(self, report, case, observation_time_s):
        try:
            row = run_case(case, observation_time_s, report["mode"])
            report.update(cases=[row], summary=summarize([row]),
                          by_class=summarize_by_class([row]),
                          run_status="failed" if row["error_type"] else "complete",
                          error_type=row["error_type"], finished_utc=self.now())
        except Exception as error:
            report.update(run_status="failed", error_type=type(error).__name__, finished_utc=self.now())
        finally:
            try:
                atomic_report(self.report_dir / f"golden_live_{report['evaluation_id']}.json", report)
            finally:
                with self.lock:
                    self.active_id = None

    def evaluation(self, evaluation_id):
        if not re.fullmatch(r"[a-f0-9]{32}", evaluation_id):
            raise ValueError("Invalid evaluation identifier")
        return self.read_report(f"golden_live_{evaluation_id}.json")
