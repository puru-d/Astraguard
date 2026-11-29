import copy
import json
from threading import Event

import pytest
from fastapi.testclient import TestClient

from astraguard.config import ROOT
from astraguard.golden_dashboard import GoldenDashboard, EvaluationRequest
from astraguard.service import Conflict
from scripts.evaluate_golden import atomic_report, digest


@pytest.fixture
def dashboard(tmp_path):
    manager = GoldenDashboard(manifest_path=ROOT / "benchmarks/golden_development_v1.json", report_dir=tmp_path)
    manager.startup()
    yield manager
    manager.shutdown()


@pytest.fixture
def saved():
    return json.loads((ROOT / "reports/golden_development_rules_v1.json").read_text())


def test_report_index_selects_full_set_not_live_or_partial(dashboard, saved):
    atomic_report(dashboard.report_dir / "golden_batch.json", saved)
    single = copy.deepcopy(saved)
    single.update(origin="dashboard", scope="single_case", cases=saved["cases"][:1], planned_trials=1,
                  created_utc="2026-12-01T12:00:00+00:00")
    atomic_report(dashboard.report_dir / "golden_live_example.json", single)
    partial = copy.deepcopy(saved)
    partial.update(cases=saved["cases"][:1], run_status="running")
    atomic_report(dashboard.report_dir / "golden_partial.json", partial)
    stale = copy.deepcopy(saved)
    stale["manifest_sha256"] = "old-reference"
    atomic_report(dashboard.report_dir / "golden_stale.json", stale)
    (dashboard.report_dir / "golden_broken.json").write_text("{not json")
    index = dashboard.reports()
    current = next(g for g in index["groups"] if g["manifest_matches"])
    assert current["latest_full_set"]["report_file"] == "golden_batch.json"
    assert index["history"][0]["report_file"] == "golden_live_example.json"
    assert index["skipped_reports"] == 1
    assert not next(r for r in index["history"] if r["report_file"] == "golden_stale.json")["manifest_matches"]


def test_repeat_completeness_and_recomputed_counts(dashboard, saved):
    repeated = copy.deepcopy(saved)
    repeated.update(repeats=2, planned_trials=14)
    second = copy.deepcopy(saved["cases"])
    for row in second:
        row["repeat"] = 1
    repeated["cases"].extend(second)
    repeated["summary"]["task_success_rate"] = 999
    atomic_report(dashboard.report_dir / "golden_repeated.json", repeated)
    current = dashboard.reports()["groups"][0]["latest_full_set"]
    assert current["summary"]["trials"] == 14
    assert current["summary"]["task_success_rate"] == 6 / 14
    # A duplicate trial cannot disguise an absent case/repeat pair.
    repeated["cases"][-1] = repeated["cases"][0]
    atomic_report(dashboard.report_dir / "golden_repeated.json", repeated)
    assert dashboard.reports()["groups"][0]["latest_full_set"] is None


def test_newer_iso_batch_supersedes_compact_batch(dashboard, saved):
    atomic_report(dashboard.report_dir / "golden_old.json", saved)
    saved["created_utc"] = "2026-12-01T12:00:00+00:00"
    atomic_report(dashboard.report_dir / "golden_new.json", saved)
    assert dashboard.reports()["groups"][0]["latest_full_set"]["report_file"] == "golden_new.json"


def test_restart_marks_only_unfinished_live_runs(dashboard, saved):
    saved.update(origin="dashboard", run_status="running")
    atomic_report(dashboard.report_dir / "golden_live_restart.json", saved)
    cli = copy.deepcopy(saved)
    cli["origin"] = "cli"
    atomic_report(dashboard.report_dir / "golden_cli_running.json", cli)
    dashboard.startup()
    assert dashboard.read_report("golden_live_restart.json")["run_status"] == "interrupted"
    assert dashboard.read_report("golden_cli_running.json")["run_status"] == "running"


def test_worker_concurrency_failure_and_isolation(dashboard, monkeypatch):
    from astraguard import golden_dashboard as module
    from scripts.evaluate_golden import run_case as real_run
    entered, release = Event(), Event()
    def blocked(case, seconds, mode):
        entered.set()
        assert release.wait(5)
        return real_run(case, seconds, mode)
    monkeypatch.setattr(module, "run_case", blocked)
    job = dashboard.start(EvaluationRequest(case_id="golden-demo-001", allow_draft=True))
    assert entered.wait(5)
    try:
        with pytest.raises(Conflict):
            dashboard.start(EvaluationRequest(case_id="golden-demo-001", allow_draft=True))
        assert dashboard.evaluation(job["evaluation_id"])["run_status"] == "running"
    finally:
        release.set()
    dashboard.pool.shutdown(wait=True)
    report = dashboard.evaluation(job["evaluation_id"])
    row = report["cases"][0]
    assert report["run_status"] == "complete"
    assert row["investigation_success"] and not row["task_success"]
    assert row["recovery"] and row["failure_reasons"] == ["detection_correct"]
    assert dashboard.reports()["groups"][0]["latest_full_set"] is None


def test_api_gates_and_get_requests_do_not_run_models(dashboard, monkeypatch):
    from astraguard import api
    from astraguard import golden_dashboard as module
    monkeypatch.setattr(api, "golden", dashboard)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    calls = []
    def forbidden(*args):
        calls.append(args)
        raise AssertionError("GET must never invoke investigator")
    monkeypatch.setattr(module, "run_case", forbidden)
    with TestClient(api.app) as client:
        catalog = client.get("/api/golden/cases").json()
        assert len(catalog["cases"]) == 7
        assert not next(m for m in catalog["modes"] if m["id"] == "rag")["available"]
        assert client.get("/api/golden/reports").status_code == 200
        assert client.post("/api/golden/evaluations", json={"case_id":"golden-demo-001"}).status_code == 422
        assert client.post("/api/golden/evaluations", json={"case_id":"missing", "allow_draft":True}).status_code == 404
        assert client.post("/api/golden/evaluations", json={"case_id":"golden-demo-001", "allow_draft":True,"mode":"rag"}).status_code == 503
        assert client.post("/api/golden/evaluations", json={"case_id":"golden-demo-001", "allow_draft":True,"expected":{}}).status_code == 422
        assert client.get("/api/golden/evaluations/not-a-run").status_code == 422
        assert client.get("/api/golden/reports/golden_missing.json").status_code == 404
    assert not calls


def test_provider_error_is_saved_as_failed_attempt(dashboard, monkeypatch):
    from scripts import evaluate_golden
    monkeypatch.setenv("OPENAI_API_KEY", "test-not-a-real-key")
    def fail(*args):
        raise RuntimeError("secret provider body")
    monkeypatch.setattr(evaluate_golden, "investigate", fail)
    job = dashboard.start(EvaluationRequest(case_id="golden-demo-001", mode="rag", allow_draft=True))
    dashboard.pool.shutdown(wait=True)
    report = dashboard.evaluation(job["evaluation_id"])
    assert report["run_status"] == "failed" and report["summary"]["errors"] == 1
    assert report["summary"]["task_success_rate"] == 0
    assert "secret provider body" not in json.dumps(report)


def test_frozen_manifest_validation_and_confirmation_gate(dashboard, tmp_path):
    data = json.loads(dashboard.manifest_path.read_text())
    data.update(status="frozen", partition="confirmation")
    for case in data["cases"]:
        case["review"].update(status="reviewed", reviewer="test fixture reviewer")
    path = tmp_path / "confirmation.json"
    path.write_text(json.dumps(data))
    manager = GoldenDashboard(path, tmp_path / "confirmation-reports")
    try:
        with pytest.raises(ValueError, match="checksum"):
            manager.catalog()
        path.with_suffix(".sha256").write_text(digest(path))
        assert manager.catalog()["partition"] == "confirmation"
        with pytest.raises(ValueError, match="development"):
            manager.start(EvaluationRequest(case_id="golden-demo-001"))
    finally:
        manager.shutdown()


def test_reports_cannot_escape_directory(dashboard, tmp_path):
    outside = tmp_path.parent / "not-a-report.json"
    outside.write_text("{}")
    link = dashboard.report_dir / "golden_link.json"
    link.symlink_to(outside)
    with pytest.raises(ValueError, match="location"):
        dashboard.read_report(link.name)
    with pytest.raises(ValueError, match="identifier"):
        dashboard.read_report("../not-a-report.json")


def test_bad_legacy_report_does_not_break_results_endpoint(tmp_path, monkeypatch):
    from astraguard import api
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "real_telemetry_results.json").write_text("{bad json")
    (reports / "repeatability_results.json").write_text("[]")
    monkeypatch.setattr(api, "ROOT", tmp_path)
    response = TestClient(api.app).get("/api/results")
    assert response.status_code == 200
    assert response.json()["real_telemetry_results"] is None
    assert response.json()["repeatability_results"] is None
