"""Primary BIRDS EPS application. Legacy Aurora API remains in legacy_api.py."""
import json
import os
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from .config import ROOT
from .eps_schemas import EPSCreate, AdvanceRequest, InvestigateRequest, DecisionRequest, AcknowledgeRequest
from .eps_service import EPSIncidentService, Conflict
from .eps_backend import catalog, MODEL_DIR
from .eps_knowledge import corpus, search, DIRECTORY, retrieval_status
from . import eps_library
from .observability import tracing_status
from .saved_evaluation import router as saved_evaluation_router

app=FastAPI(title='AstraGuard EPS',version='2.0.0',description='BIRDS recorded telemetry, causal hybrid detection and operator-reviewed investigation')
service=EPSIncidentService()
app.include_router(saved_evaluation_router)

@app.exception_handler(KeyError)
async def missing(request,error):
    return JSONResponse(status_code=404,content={'detail':'Incident not found'})

@app.exception_handler(Conflict)
async def conflict(request,error):
    return JSONResponse(status_code=409,content={'detail':str(error)})

@app.exception_handler(ValueError)
async def invalid(request,error):
    return JSONResponse(status_code=422,content={'detail':str(error)})

@app.get('/api/health')
def health():
    return {'status':'ok','pipeline':'birds-eps-v2','simulation_only':True,
        'llm_configured':bool(os.getenv('OPENAI_API_KEY')),'model':os.getenv('OPENAI_MODEL','gpt-4.1-mini'),
        'detector_available':(MODEL_DIR/'manifest.json').exists(),'corpus_available':(DIRECTORY/'manifest.json').exists(),
        'langsmith':tracing_status(),'retrieval':retrieval_status()}

@app.get('/api/recordings')
def recordings(): return catalog()

@app.get('/api/procedures')
def procedures(): return eps_library.documents()

@app.get('/api/knowledge/search')
def knowledge_search(q:str,method:str | None=None,k:int=Query(6,ge=1,le=10)):
    return search(q,k=k,method=method)

@app.get('/api/project-procedures/search')
def project_procedure_search(q:str):
    return eps_library.search_project_procedures(q)

@app.get('/api/project-procedures/{procedure_id}')
def project_procedure(procedure_id:str):
    if procedure_id not in eps_library.project_procedures():
        raise HTTPException(404,'Procedure not found')
    return FileResponse(eps_library.DIRECTORY / f'{procedure_id}.md', media_type='text/plain')

@app.get('/api/references/{document_id}')
def reference(document_id:str):
    doc=next((d for d in corpus() if d.get('id')==document_id and d.get('file')),None)
    if not doc: raise HTTPException(404,'Reference not found')
    return FileResponse(DIRECTORY/'references'/doc['file'],media_type='application/pdf')

@app.get('/api/results')
def results():
    import pandas as pd
    result={'version':'birds-eps-v2','supplied_batch':pd.read_csv(ROOT/'eps_guard_v/data/processed/ml/comparison.csv').fillna('').to_dict('records')}
    p=MODEL_DIR/'comparison.csv'
    result['causal_batch']=pd.read_csv(p).fillna('').to_dict('records') if p.exists() else []
    for key,path in [('reproduction',MODEL_DIR/'supplied_reproduction.json'),('model_card',MODEL_DIR/'manifest.json'),
        ('retrieval',ROOT/'reports/eps_retrieval.json'),('integration',ROOT/'reports/eps_integration.json'),
        ('corpus',DIRECTORY/'manifest.json'),('live_trials',ROOT/'reports/eps_live_trials.json'),
        ('retrieval_comparison',ROOT/'reports/retrieval_comparison_v3.json')]:
        result[key]=json.loads(path.read_text()) if path.exists() else None
    return result

@app.get('/api/incidents')
def list_incidents():
    return [{'id':r['id'],'status':r['status'],'created_utc':r['created_utc']} for r in service.store.list()]

@app.post('/api/incidents')
def create(config:EPSCreate): return service.create(config.model_dump())

@app.get('/api/incidents/{incident_id}')
def get(incident_id:str): return service.public(service.store.get(incident_id))

@app.post('/api/incidents/{incident_id}/advance')
def advance(incident_id:str,request:AdvanceRequest):
    return service.advance(incident_id,request.seconds,request.state_version)

@app.post('/api/incidents/{incident_id}/investigate')
def investigate(incident_id:str,request:InvestigateRequest):
    try: return service.investigate(incident_id,request.mode)
    except (Conflict,KeyError): raise
    except RuntimeError as error: raise HTTPException(503,str(error)) from error
    except Exception as error:
        raise HTTPException(502,f'Investigation failed ({type(error).__name__}); no action executed.') from error

@app.post('/api/incidents/{incident_id}/decision')
def decide(incident_id:str,request:DecisionRequest): return service.decide(incident_id,request.model_dump())

@app.post('/api/incidents/{incident_id}/acknowledge')
def acknowledge(incident_id:str,request:AcknowledgeRequest):
    return service.acknowledge(incident_id,request.model_dump())

@app.get('/')
def home(): return FileResponse(ROOT/'web/index.html')

app.mount('/assets',StaticFiles(directory=ROOT/'web'),name='assets')
