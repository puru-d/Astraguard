import json
import os
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .config import ROOT, REPORT_DIR
from pydantic import BaseModel, Field
from .schemas import CreateIncident, InvestigateRequest, DecisionRequest
from .service import IncidentService, Conflict
from .esa_replay import EsaReplayService
from .knowledge import corpus

class EsaReplayRequest(BaseModel):
    scenario_id: str = Field(min_length=1, max_length=64)

app = FastAPI(title="AstraGuard AI", version="0.1.0", description="Synthetic mission operations and separate real telemetry benchmark")
service = IncidentService()
esa_service = EsaReplayService()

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

ESA_DIR = ROOT / "esa/mission1/scenarios"

def esa_index() -> list[dict]:
    return json.loads((ESA_DIR / "index.json").read_text())

@app.get("/api/esa/scenarios")
def esa_scenarios():
    return esa_index()

@app.get("/api/esa/metrics")
def esa_metrics():
    path = REPORT_DIR / "esa_results.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Run scripts/evaluate_esa.py first")
    payload = json.loads(path.read_text())
    # Optional: the Colab run without reshuffle, written by scripts/evaluate_esa_unshuffled.py.
    unshuffled = REPORT_DIR / "esa_unshuffled_run.json"
    if unshuffled.exists():
        payload["unshuffled_colab_run"] = json.loads(unshuffled.read_text())
    strategies = REPORT_DIR / "esa_strategy_comparison.json"
    if strategies.exists():
        payload["strategy_comparison"] = json.loads(strategies.read_text())
    return payload

@app.get("/api/esa/scenarios/{scenario_id}")
def esa_scenario(scenario_id: str):
    # Only IDs listed in index.json are served, so the path is never built from raw user input.
    if scenario_id not in {item["id"] for item in esa_index()}:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return json.loads((ESA_DIR / f"{scenario_id}.json").read_text())

@app.post("/api/esa/replays")
def esa_create(request: EsaReplayRequest):
    try:
        return esa_service.create(request.scenario_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Scenario not found") from error

@app.get("/api/esa/replays/{replay_id}")
def esa_replay(replay_id: str):
    try:
        return esa_service.get(replay_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Replay not found") from error

@app.post("/api/esa/replays/{replay_id}/decision")
def esa_decide(replay_id: str, request: DecisionRequest):
    try:
        return esa_service.decide(replay_id, request.model_dump())
    except KeyError as error:
        raise HTTPException(status_code=404, detail="Replay not found") from error

@app.get("/")
def home():
    return FileResponse(ROOT / "web/index.html")

app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")
