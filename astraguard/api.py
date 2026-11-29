import json
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .config import ROOT
from .schemas import CreateIncident, InvestigateRequest, DecisionRequest
from .service import IncidentService, Conflict
from .knowledge import corpus
from .golden_dashboard import GoldenDashboard, EvaluationRequest

golden = GoldenDashboard()

@asynccontextmanager
async def lifespan(app):
    golden.startup()
    yield
    golden.shutdown()

app = FastAPI(title="AstraGuard AI", version="0.1.0", description="Synthetic mission operations and separate real telemetry benchmark", lifespan=lifespan)
service = IncidentService()

@app.exception_handler(KeyError)
async def missing(request, error):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=404, content={"detail": "Incident not found"})

@app.exception_handler(Conflict)
async def conflict(request, error):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=409, content={"detail": str(error)})

@app.get("/api/health")
def health():
    return {"status": "ok", "llm_configured": bool(os.environ.get("OPENAI_API_KEY")), "model": os.environ.get("OPENAI_MODEL", "gpt-4.1-mini"), "detector_available": (ROOT / "models/aurora_detector.joblib").exists(), "simulation_only": True}

@app.get("/api/procedures")
def procedures():
    return corpus()

@app.get("/api/results")
def results():
    result = {}
    for name in ("real_telemetry_results", "synthetic_results", "comparison_results", "repeatability_results"):
        path = ROOT / "reports" / (name + ".json")
        try:
            result[name] = json.loads(path.read_text()) if path.exists() else None
        except (ValueError, OSError):
            result[name] = None
        if result[name] is not None and not isinstance(result[name], dict):
            result[name] = None
        if name == "repeatability_results" and result[name]:
            result[name].pop("trials", None)
    return result

def golden_error(error):
    if isinstance(error, (FileNotFoundError, KeyError)):
        raise HTTPException(status_code=404, detail="Golden case or report not found") from error
    if isinstance(error, ValueError):
        raise HTTPException(status_code=422, detail=str(error)) from error
    raise HTTPException(status_code=503, detail="Golden evaluation unavailable; check local model and manifest configuration") from error

@app.get("/api/golden/cases")
def golden_cases(manifest: str | None = None):
    try:
        return golden.catalog(manifest)
    except (ValueError, OSError, RuntimeError) as error:
        golden_error(error)

@app.get("/api/golden/reports")
def golden_reports(manifest: str | None = None):
    try:
        return golden.reports(manifest)
    except (ValueError, OSError, RuntimeError) as error:
        golden_error(error)

@app.get("/api/golden/reports/{filename}")
def golden_report(filename: str):
    try:
        return golden.read_report(filename)
    except (ValueError, OSError, KeyError) as error:
        golden_error(error)

@app.post("/api/golden/evaluations", status_code=202)
def golden_evaluate(request: EvaluationRequest):
    try:
        return golden.start(request)
    except Conflict:
        raise
    except (ValueError, OSError, KeyError, RuntimeError) as error:
        golden_error(error)

@app.get("/api/golden/evaluations/{evaluation_id}")
def golden_evaluation(evaluation_id: str):
    try:
        return golden.evaluation(evaluation_id)
    except (ValueError, OSError, KeyError) as error:
        golden_error(error)

@app.get("/api/incidents")
def list_incidents():
    return [{"id": r["id"], "status": r["status"], "created_utc": r["created_utc"]} for r in service.store.list()]

@app.post("/api/incidents")
def create(config: CreateIncident):
    return service.create(config.model_dump())

@app.get("/api/incidents/{incident_id}")
def get(incident_id: str):
    return service.public(service.store.get(incident_id))

@app.post("/api/incidents/{incident_id}/investigate")
def investigate(incident_id: str, request: InvestigateRequest):
    try:
        return service.investigate(incident_id, request.mode)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (Conflict, KeyError):
        raise
    except Exception as error:
        # Do not expose provider error bodies, requests, headers or secrets in a UI.
        raise HTTPException(status_code=502, detail=f"Investigation failed ({type(error).__name__}); no command executed. Check model access and configuration.") from error

@app.post("/api/incidents/{incident_id}/decision")
def decide(incident_id: str, request: DecisionRequest):
    return service.decide(incident_id, request.model_dump())

@app.get("/")
def home():
    return FileResponse(ROOT / "web/index.html")

app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")
