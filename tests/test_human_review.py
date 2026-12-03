import copy
import json

from fastapi.testclient import TestClient
import pytest

from astraguard import api, eps_investigation
from astraguard.eps_backend import EPSReplay
from astraguard.eps_safety import validate_plan
from astraguard.eps_schemas import EPSPlan
from astraguard.eps_service import EPSIncidentService, Conflict
from astraguard.store import Store


@pytest.fixture
def service(tmp_path):
    return EPSIncidentService(Store(tmp_path/'review.sqlite'))


def config(scenario='control'):
    return {'scenario':scenario,'source_id':'TSURU_2021-04-20','seed':42,'initial_time_s':1800}


def review_request(record,reviewer='reviewer'):
    return {'plan_id':record['investigation']['plan_id'],
            'state_version':record['state_version'],'reviewer':reviewer}


@pytest.mark.parametrize('scenario,status',[('control','monitoring'),('ambiguous','escalated')])
def test_acknowledgement_is_required_to_resume_and_never_executes(service,scenario,status):
    record=service.create(config(scenario));record=service.investigate(record['id'],'rules')
    assert record['status']==status and not record['investigation']['plan']['actions']
    with pytest.raises(Conflict,match='Acknowledge'):
        service.advance(record['id'],200,record['state_version'])
    reviewed=service.acknowledge(record['id'],review_request(record,'  presenter  '))
    assert reviewed['status']==status and reviewed['state_version']==record['state_version']
    assert reviewed['human_review']['reviewer']=='presenter'
    assert reviewed['executions']==[] and reviewed['approval'] is None and reviewed['outcome'] is None
    with pytest.raises(Conflict):
        service.decide(record['id'],{**review_request(record),'operator':'presenter','decision':'approve'})
    with pytest.raises(Conflict,match='already'):
        service.acknowledge(record['id'],review_request(record))
    newer=service.advance(record['id'],200,record['state_version'])
    assert newer['human_review'] is None and newer['investigation'] is None and newer['executions']==[]
    with service.store.connect() as db:
        audit=[json.loads(row[0]) for row in db.execute('SELECT event FROM audit WHERE incident_id=?',(record['id'],))]
    assert len([row for row in audit if row['type']=='report_acknowledged'])==1


def test_stale_report_cannot_be_acknowledged_and_reinvestigation_requires_new_review(service):
    created=service.create(config());old=service.investigate(created['id'],'rules')
    new=service.investigate(created['id'],'rules')
    with pytest.raises(Conflict,match='Stale'):
        service.acknowledge(created['id'],review_request(old))
    with pytest.raises(Conflict,match='Stale'):
        service.acknowledge(created['id'],{**review_request(new),'state_version':2})
    service.acknowledge(created['id'],review_request(new))
    again=service.investigate(created['id'],'rules')
    assert again['human_review'] is None
    with pytest.raises(Conflict):
        service.advance(created['id'],10,again['state_version'])


def test_actionable_plan_requires_execution_decision_not_acknowledgement(service):
    record=service.create(config('open_circuit'));record=service.investigate(record['id'],'rules')
    assert record['status']=='awaiting_approval'
    with pytest.raises(Conflict):service.acknowledge(record['id'],review_request(record))
    assert service.store.get(record['id'])['executions']==[]

def test_late_investigation_cannot_reopen_a_rejected_incident(service,monkeypatch):
    from astraguard import eps_service
    record=service.create(config('open_circuit'))
    pending=service.investigate(record['id'],'rules')
    original=eps_service.investigate

    def reject_while_investigating(replay,event,mode):
        # Model calls happen outside the service lock. Simulate the operator
        # rejecting the existing plan while a replacement request is in flight.
        service.decide(record['id'],{
            'plan_id':pending['investigation']['plan_id'],
            'state_version':pending['state_version'],
            'operator':'reviewer','decision':'reject'})
        return original(replay,event,mode)

    monkeypatch.setattr(eps_service,'investigate',reject_while_investigating)
    with pytest.raises(Conflict,match='completed during investigation'):
        service.investigate(record['id'],'rules')
    saved=service.store.get(record['id'])
    assert saved['status']=='rejected' and saved['executions']==[]
    assert saved['investigation']['plan_id']==pending['investigation']['plan_id']
    assert saved['approval']['decision']=='reject'


def test_real_recording_acknowledgement_remains_advisory(service):
    record=service.create({**config('real'),'source_id':'RAAVANA_2021-02-13'})
    record=service.investigate(record['id'],'rules')
    assert record['status']=='escalated' and not record['investigation']['plan']['actions']
    reviewed=service.acknowledge(record['id'],review_request(record))
    assert reviewed['status']=='escalated' and reviewed['executions']==[]
    assert reviewed['approval'] is None


def test_reviewing_a_blocked_external_proposal_does_not_unblock_it(service,monkeypatch):
    def invalid(tools,mode):
        plan=eps_investigation.rules_plan(tools)
        plan.procedure_ids=['NASA-FM-DRAFT2']
        return plan,[],'mock-external-model'
    monkeypatch.setattr(eps_investigation,'live_plan',invalid)
    record=service.create(config('open_circuit'));record=service.investigate(record['id'],'rag')
    assert record['status']=='blocked'
    reviewed=service.acknowledge(record['id'],review_request(record))
    assert reviewed['status']=='blocked' and not reviewed['investigation']['validation']['valid']
    assert reviewed['executions']==[] and reviewed['approval'] is None


def test_review_api_rejects_blank_names_and_execution_fields(service,monkeypatch):
    monkeypatch.setattr(api,'service',service);client=TestClient(api.app)
    record=service.create(config());record=service.investigate(record['id'],'rules')
    path=f"/api/incidents/{record['id']}/acknowledge"
    assert client.post(path,json=review_request(record,'   ')).status_code==422
    assert client.post(path,json={**review_request(record),'decision':'approve'}).status_code==422
    response=client.post(path,json=review_request(record))
    assert response.status_code==200 and response.json()['executions']==[]


@pytest.mark.parametrize('scenario',['control','ambiguous','open_circuit'])
def test_recommendation_names_resolve_to_real_retrieved_passages(scenario):
    replay=EPSReplay(config(scenario));event=replay.detect()
    result=eps_investigation.investigate(replay,event,'rules')
    assert result['validation']['valid'] and result['recommendation_sources']
    citations={c['chunk_id']:c for c in result['citations']}
    for source in result['recommendation_sources']:
        actual=citations[source['chunk_id']]
        assert source['title']==actual['title'] and source['text']==actual['text']
        assert source['procedure_id']==actual['procedure_id']
        assert source['title'] in result['plan']['summary']
    plan=EPSPlan.model_validate(result['plan'])
    plan.recommendation_basis[0].chunk_id='NOT-RETRIEVED'
    check=validate_plan(plan,replay.observe(),result['citations'],event,require_basis=True)
    assert not check['valid'] and any(v.startswith('E13:') for v in check['violations'])
    plan=EPSPlan.model_validate(result['plan']);plan.recommendation_basis=[]
    assert validate_plan(plan,replay.observe(),result['citations'],event)['valid']  # old saved plan compatibility
    assert not validate_plan(plan,replay.observe(),result['citations'],event,require_basis=True)['valid']
