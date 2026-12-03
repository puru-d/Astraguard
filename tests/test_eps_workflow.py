"""Behavioral checks across real-data ingestion, causal scoring and operator approval."""
import copy
import json
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from astraguard.eps_backend import EPSReplay, resources, detector
from astraguard.eps_investigation import Tools, investigate
from astraguard.eps_safety import validate_plan
from astraguard.eps_service import EPSIncidentService, Conflict
from astraguard.eps_knowledge import search
from astraguard.store import Store
from eps_guard.ml import build_features

SOURCE='TSURU_2021-04-20'
def config(scenario='open_circuit'):
    return {'scenario':scenario,'source_id':SOURCE,'seed':42,'initial_time_s':1800}

@pytest.fixture
def service(tmp_path): return EPSIncidentService(Store(tmp_path/'eps.sqlite'))

def test_split_and_model_are_real_and_separate():
    cfg,tel,orb,split,thr=resources()
    assert len(split['train'])==20 and len(split['test'])==14
    assert not set(split['train']) & set(split['test'])
    assert tel['orbit_id'].nunique()==50
    assert len(detector().models)==18
    assert len(detector().features)==43

def test_future_readings_do_not_change_received_observations_or_scores():
    replay=EPSReplay(config())
    before=replay.detect(); observed=replay.observe(); f=build_features(replay.frame(),causal=True)
    later=replay.base['t_rel_s']>replay.t
    replay.base.loc[later,'battery_current_ma']=2900
    replay.base.loc[later,'py_voltage_v']=6.0
    replay._frame_key=None; replay._event_key=None
    assert replay.observe()==observed
    assert replay.detect()==before
    pd.testing.assert_frame_equal(f,build_features(replay.frame(),causal=True))

def test_causal_ml_load_does_not_use_future_eclipse():
    replay=EPSReplay(config('control'),at_s=3600)
    frame=replay.frame(); k=min(100,len(frame)-1)
    f=build_features(frame,causal=True).iloc[:k]
    future=frame.copy(); future.loc[future.index[k:],'battery_current_ma']=1900
    pd.testing.assert_frame_equal(f,build_features(future,causal=True).iloc[:k])

def test_model_actually_runs_in_live_prefix(monkeypatch):
    model=detector(); called=[]; original=model.score
    def score(*a,**kw): called.append(len(a[0])); return original(*a,**kw)
    monkeypatch.setattr(model,'score',score)
    result=EPSReplay(config()).detect()
    assert called and result['ml_active'] and result['feature_count']==43
    assert result['status']=='anomaly'

def test_hidden_fault_and_clean_counterfactual_never_reach_agent():
    replay=EPSReplay(config()); tools=Tools(replay,replay.detect())
    text=json.dumps({'current':tools.telemetry(),'trends':tools.trends(),'detector':tools.evidence()})
    for secret in ['label_fault_type','source_orbit_id','start_idx_truth','"seed"','"scenario"','"truth"','"original"']:
        assert secret not in text
    assert 'battery_soc_pct' not in text and 'solar_array_position_pct' not in text

def test_operator_gate_and_mitigation_preserve_failed_panel(service):
    record=service.create(config()); record=service.investigate(record['id'],'rules')
    assert record['status']=='awaiting_approval'
    assert not record['executions'] and record['state_version']==1
    assert record['investigation']['plan']['diagnosis']=='panel_open_circuit'
    decision={'plan_id':record['investigation']['plan_id'],'state_version':1,'decision':'approve','operator':'reviewer'}
    end=service.decide(record['id'],decision)
    assert end['status']=='mitigated' and end['outcome']['fault_repair_claimed'] is False
    target=record['investigation']['plan']['target_channel']
    assert end['current'][target] < .01
    with pytest.raises(Conflict): service.decide(record['id'],decision)

def test_real_recording_is_advisory_only(service):
    c=config('real'); c['source_id']='RAAVANA_2021-02-13'
    record=service.create(c); result=service.investigate(record['id'],'rules')
    assert result['status']=='escalated'
    assert result['investigation']['plan']['diagnosis']=='panel_open_circuit'
    assert result['investigation']['plan']['actions']==[]
    assert result['executions']==[]

def test_ambiguous_abstains_and_control_monitors(service):
    for scenario,expected in [('ambiguous','escalated'),('control','monitoring')]:
        record=service.create(config(scenario)); result=service.investigate(record['id'],'rules')
        assert result['status']==expected and not result['investigation']['plan']['actions']

def test_stale_state_and_rejection(service):
    record=service.create(config()); old=service.investigate(record['id'],'rules')
    new=service.investigate(record['id'],'rules')
    with pytest.raises(Conflict):
        service.decide(record['id'],{'plan_id':old['investigation']['plan_id'],'state_version':1,'decision':'approve','operator':'reviewer'})
    end=service.decide(record['id'],{'plan_id':new['investigation']['plan_id'],'state_version':1,'decision':'reject','operator':'reviewer'})
    assert end['status']=='rejected' and not end['executions']

def test_advancing_invalidates_old_plan(service):
    record=service.create(config()); result=service.investigate(record['id'],'rules')
    newer=service.advance(record['id'],300,1)
    assert newer['state_version']==2 and newer['investigation'] is None
    with pytest.raises(Conflict): service.advance(record['id'],300,1)

def test_policy_blocks_forged_sources_wrong_targets_and_real_execution():
    replay=EPSReplay(config()); event=replay.detect(); result=investigate(replay,event)
    from astraguard.eps_schemas import EPSPlan
    plan=EPSPlan.model_validate(result['plan']); observed=replay.observe()
    assert validate_plan(plan,observed,result['citations'],event)['valid']
    plan.evidence_ids=['NASA-INVENTED-P0001']; assert not validate_plan(plan,observed,result['citations'],event)['valid']
    plan=EPSPlan.model_validate(result['plan']); plan.target_channel='battery_voltage_v'
    assert not validate_plan(plan,observed,result['citations'],event)['valid']
    plan=EPSPlan.model_validate(result['plan']); observed['operating_mode']='recording_advisory'
    assert not validate_plan(plan,observed,result['citations'],event)['valid']

def test_retrieval_returns_real_pdf_pages_and_separate_sop_authority():
    chunks=search('solar panel open circuit voltage current sensor failure',6)
    assert any(c['procedure_id']=='EPS-PANEL-OPEN-CIRCUIT' for c in chunks)
    refs=[c for c in chunks if c['kind']=='engineering_reference']
    assert refs and all(c['page']>0 and c['allowed_actions']==[] for c in refs)
    assert any(c['procedure_id']=='EPS-STUCK-SENSOR' for c in search('EPS-STUCK-SENSOR frozen reading'))

def test_preview_is_readonly():
    replay=EPSReplay(config()); before=replay.observe(); t=replay.t
    replay.preview(['derate_panel'],'px_voltage_v')
    assert replay.t==t and replay.observe()==before and replay.executions==[]

@pytest.mark.parametrize('seconds',[30,50,100,200])
def test_fast_replay_preserves_all_received_samples_and_detector_evidence(seconds):
    slow=EPSReplay(config()); fast=EPSReplay(config())
    initial_samples=len(slow.frame())
    for _ in range(seconds//10): slow.step(10)
    fast.step(seconds)
    assert len(fast.frame())==initial_samples+seconds//10
    pd.testing.assert_frame_equal(slow.frame(),fast.frame())
    assert slow.detect()==fast.detect()

@pytest.mark.parametrize('mode',['rag','deepagents'])
def test_valid_external_proposals_reach_the_same_operator_gate(service,monkeypatch,mode):
    from astraguard import eps_investigation
    # Stand in for the external model only; use real retrieval, policy, approval
    # and response verification. This is not a claim about live LLM behavior.
    monkeypatch.setattr(eps_investigation,'live_plan',
        lambda tools,selected_mode:(eps_investigation.rules_plan(tools),[],'mock-external-model'))
    record=service.create(config());record=service.investigate(record['id'],mode)
    assert record['status']=='awaiting_approval' and record['executions']==[]
    assert record['investigation']['mode']==mode
    final=service.decide(record['id'],{'plan_id':record['investigation']['plan_id'],
        'state_version':record['state_version'],'decision':'approve','operator':'reviewer'})
    assert final['status']=='mitigated' and len(final['executions'])==1

def test_primary_pipeline_never_loads_aurora_detector(monkeypatch):
    import astraguard.detection
    def forbidden(): raise AssertionError('Legacy model must not run in EPS pipeline')
    monkeypatch.setattr(astraguard.detection,'load_model',forbidden)
    assert EPSReplay(config()).detect()['detector_version']=='birds-eps-causal-v2'

def test_real_raw_sensor_errors_are_cleaned_in_the_received_prefix():
    from astraguard.eps_backend import raw_recording
    raw=raw_recording('UGUISU_2020-10-23')
    assert raw.iloc[0]['raw_battery_temp_c']=='FF'
    replay=EPSReplay({'scenario':'real','source_id':'UGUISU_2020-10-23','initial_time_s':60})
    assert replay.frame().iloc[0]['quality_flag']=='sensor_sentinel'
    assert pd.isna(replay.frame().iloc[0]['battery_temp_c'])

def test_nasa_reference_cannot_authorize_response():
    from astraguard.eps_schemas import EPSPlan
    replay=EPSReplay(config()); event=replay.detect(); result=investigate(replay,event)
    plan=EPSPlan.model_validate(result['plan']); plan.procedure_ids=['NASA-FM-DRAFT2']
    assert not validate_plan(plan,replay.observe(),result['citations'],event)['valid']

def test_new_api_contract(service,monkeypatch):
    from astraguard import api
    monkeypatch.setattr(api,'service',service)
    client=TestClient(api.app)
    assert client.get('/api/health').json()['pipeline']=='birds-eps-v2'
    assert client.get('/').status_code==200
    assert client.post('/api/incidents',json={'scenario':'invented'}).status_code==422
    record=client.post('/api/incidents',json=config()).json()
    result=client.post('/api/incidents/'+record['id']+'/investigate',json={'mode':'rules'})
    assert result.status_code==200 and result.json()['status']=='awaiting_approval'
    advanced=client.post('/api/incidents/'+record['id']+'/advance',json={'seconds':10,'state_version':1})
    assert advanced.status_code==200
    assert advanced.json()['time_s']==record['time_s']+10
    assert advanced.json()['state_version']==2 and advanced.json()['investigation'] is None
    assert client.post('/api/incidents/'+record['id']+'/advance',json={'seconds':0,'state_version':2}).status_code==422
    assert client.get('/api/knowledge/search',params={'q':'solar panel fault'}).status_code==200
    assert client.get('/api/references/NASA-FM-DRAFT2').headers['content-type']=='application/pdf'
