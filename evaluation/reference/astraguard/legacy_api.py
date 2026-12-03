import json
import os
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .config import ROOT
from .schemas import CreateIncident, InvestigateRequest, DecisionRequest
from .service import IncidentService, Conflict
from .knowledge import corpus

app = FastAPI(title="AstraGuard AI", version="0.1.0", description="Synthetic mission operations and separate real telemetry benchmark")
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
        result[name] = json.loads(path.read_text()) if path.exists() else None
        if name == "repeatability_results" and result[name]:
            result[name].pop("trials", None)
    return result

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
    return FileResponse(ROOT / "web/legacy/index.html")

app.mount("/assets", StaticFiles(directory=ROOT / "web/legacy"), name="assets")
