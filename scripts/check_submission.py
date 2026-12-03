"""Offline submission preflight; temporary incidents, no benchmark or paid calls.

Run from the repository root: python -m scripts.check_submission
The command intentionally ignores .env and disables cloud services in this
process. It verifies shipped artifacts and exercises the public HTTP workflow.
Failures exit nonzero; the output is a software check, not a new accuracy score.
"""
import json
import os
from pathlib import Path
import tempfile


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    # Set before importing application modules, which otherwise load .env.
    os.environ['PYTHON_DOTENV_DISABLED']='1'
    os.environ.pop('OPENAI_API_KEY',None)
    os.environ['LANGSMITH_TRACING']='false'
    os.environ['EPS_RETRIEVAL_MODE']='lexical'
    from fastapi.testclient import TestClient
    from astraguard import api
    from astraguard.embeddings import load_index
    from astraguard.eps_backend import detector
    from astraguard.eps_service import EPSIncidentService
    from astraguard.store import Store

    virtual=detector()  # Includes sklearn compatibility and model SHA checks.
    require(len(virtual.models)==18 and len(virtual.features)==43,'Unexpected detector shape')
    vectors,metadata=load_index()  # Corpus, vector SHA and normalization checks.
    require(vectors.shape==(2138,1536),'Unexpected semantic index shape')
    checks=['saved_detector_integrity','semantic_index_integrity']

    with tempfile.TemporaryDirectory(prefix='astraguard-preflight-') as directory:
        previous=api.service
        api.service=EPSIncidentService(Store(Path(directory)/'incidents.sqlite'))
        try:
            with TestClient(api.app) as client:
                def get(path):
                    response=client.get(path)
                    require(response.status_code==200,f'GET {path}: {response.status_code}')
                    return response

                def post(path,payload,status=200):
                    response=client.post(path,json=payload)
                    require(response.status_code==status,f'POST {path}: {response.status_code}, expected {status}')
                    return response.json()

                require(not get('/api/health').json()['llm_configured'],'Cloud service unexpectedly enabled')
                get('/');get('/assets/app.js');get('/assets/saved-evaluation.js')
                require(any(r['id']=='TSURU_2021-04-20' and r['held_out']
                            for r in get('/api/recordings').json()),'Held-out recording missing')
                checks.append('website_and_recording_catalog')

                config={'source_id':'TSURU_2021-04-20','seed':42,'initial_time_s':1800}
                incident=post('/api/incidents',{**config,'scenario':'open_circuit'})
                path='/api/incidents/'+incident['id']
                proposal=post(path+'/investigate',{'mode':'rules'})
                require(proposal['status']=='awaiting_approval' and not proposal['executions'],
                        'Expected an unexecuted, actionable proposal')
                require(proposal['investigation']['recommendation_sources'],'Missing recommendation sources')
                decision={'plan_id':proposal['investigation']['plan_id'],
                          'state_version':proposal['state_version'],'decision':'approve','operator':'offline preflight'}
                end=post(path+'/decision',decision)
                require(end['status']=='mitigated' and len(end['executions'])==1,'Mitigation workflow failed')
                require(end['outcome']['fault_repair_claimed'] is False,'Unexpected physical-repair claim')
                post(path+'/decision',decision,409)
                checks.append('cited_plan_approval_mitigation_and_duplicate_rejection')

                for scenario,expected in [('control','monitoring'),('ambiguous','escalated')]:
                    incident=post('/api/incidents',{**config,'scenario':scenario})
                    path='/api/incidents/'+incident['id']
                    report=post(path+'/investigate',{'mode':'rules'})
                    require(report['status']==expected and not report['executions'],'Unexpected non-action status')
                    post(path+'/advance',{'seconds':200,'state_version':1},409)
                    reviewed=post(path+'/acknowledge',{'plan_id':report['investigation']['plan_id'],
                                  'state_version':1,'reviewer':'offline preflight'})
                    require(not reviewed['executions'] and reviewed['approval'] is None,'Acknowledgement executed an action')
                    post(path+'/advance',{'seconds':200,'state_version':1})
                    checks.append(scenario+'_review_and_resume')

                incident=post('/api/incidents',{**config,'scenario':'real','source_id':'RAAVANA_2021-02-13'})
                report=post('/api/incidents/'+incident['id']+'/investigate',{'mode':'rules'})
                require(report['status']=='escalated' and not report['investigation']['plan']['actions'],
                        'Original recording must remain advisory')
                checks.append('original_recording_advisory_only')

                incident=post('/api/incidents',{**config,'scenario':'open_circuit'})
                path='/api/incidents/'+incident['id']
                post(path+'/investigate',{'mode':'rag'},503)
                require(not get(path).json()['executions'],'Missing-key request executed an action')
                post('/api/incidents',{**config,'scenario':'unsupported'},422)
                checks.append('missing_key_and_invalid_input_fail_explicitly')

                require(get('/api/evaluation/summary').json()['unique_cases']==385,'Saved summary missing')
                require(len(get('/api/evaluation/cases').json())==385,'Saved cases missing')
                get('/api/evaluation/report');get('/api/evaluation/source/scorer')
                checks.append('read_only_saved_evaluation_available')
        finally:
            api.service=previous

    print(json.dumps({'verified':True,'checks':checks,'paid_calls':0,
                      'embedding_model':metadata['model'],
                      'note':'Offline software/artifact preflight, not an agent benchmark or visual browser test.'},indent=2))


if __name__=='__main__':
    main()
