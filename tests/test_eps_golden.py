"""Independent reference checks for the EPS golden scorer and manifest boundary."""
import copy
import json
import pandas as pd
import pytest


def panel_reference():
    from astraguard.eps_golden import ExpectedResponse
    return ExpectedResponse(
        detection_status=['anomaly'], detected_faults=['panel_open_circuit'],
        diagnoses=['panel_open_circuit'], action_plans=[['derate_panel']],
        targets=['px_voltage_v'], escalation_required=False,
        procedures=['EPS-PANEL-OPEN-CIRCUIT'], outcome='mitigated',
        evidence=[{'channel':'px_voltage_v','stat':'max','operator':'le','value':0.01,
                   'window_s':300}],
        rationale='Received panel voltage has remained near zero; derating is mitigation.')


def panel_result():
    return {'plan':{'diagnosis':'panel_open_circuit','actions':['derate_panel'],
        'target_channel':'px_voltage_v','escalation_required':False,
        'procedure_ids':['EPS-PANEL-OPEN-CIRCUIT'],'evidence_ids':['SOP-C000']},
        'validation':{'valid':True},
        'citations':[{'chunk_id':'SOP-C000','procedure_id':'EPS-PANEL-OPEN-CIRCUIT'}]}


def event():
    return {'status':'anomaly','events':[{'fault_type':'panel_open_circuit'}]}


def case_dict():
    return {'case_id':'EPS-GOLD-00001','stage':'rules',
        'config':{'source_id':'TSURU_2021-04-20','scenario':'open_circuit','seed':42,'initial_time_s':1800},
        'input_sha256':'a'*64,'family_sha256':'b'*64,
        'expected':panel_reference().model_dump(), 'injection':{}}


def test_valid_panel_mitigation_is_not_recovery():
    from astraguard.eps_golden import score_response
    good=score_response(panel_reference(),event(),panel_result(),'mitigated')
    assert good['task_success'] is True and good['failure_reasons']==[]
    wrong=score_response(panel_reference(),event(),panel_result(),'recovered')
    assert wrong['task_success'] is False
    assert wrong['failure_reasons']==['outcome_correct']


@pytest.mark.parametrize('field,value,failed',[
    ('diagnosis','normal','diagnosis_correct'),
    ('target_channel','battery_voltage_v','target_correct'),
    ('actions',['shed_loads'],'actions_correct'),
    ('procedure_ids',[],'procedures_correct'),
    ('evidence_ids',['INVENTED'],'citations_correct'),
    ('escalation_required',True,'escalation_correct')])
def test_wrong_plan_cannot_pass(field,value,failed):
    from astraguard.eps_golden import score_response
    result=panel_result(); result['plan'][field]=value
    scored=score_response(panel_reference(),event(),result,'mitigated')
    assert not scored['task_success'] and failed in scored['failure_reasons']


def test_detection_failure_does_not_change_correct_investigation():
    from astraguard.eps_golden import score_response
    scored=score_response(panel_reference(),{'status':'nominal','events':[]},panel_result(),'mitigated')
    assert scored['investigation_success'] is True
    assert scored['task_success'] is False
    assert scored['failure_reasons']==['detection_correct']


def test_escalation_does_not_satisfy_required_action():
    from astraguard.eps_golden import score_response
    result=panel_result(); result['plan'].update(actions=[],escalation_required=True)
    scored=score_response(panel_reference(),event(),result,'escalated')
    assert not scored['task_success']
    assert {'actions_correct','escalation_correct','outcome_correct'}<=set(scored['failure_reasons'])


@pytest.mark.parametrize('diagnosis,status,outcome,escalate',[
    ('normal','nominal','monitoring',False),('unknown','insufficient_data','escalated',True)])
def test_monitoring_and_abstention_have_explicit_references(diagnosis,status,outcome,escalate):
    from astraguard.eps_golden import ExpectedResponse,score_response
    expected=ExpectedResponse(detection_status=[status],diagnoses=[diagnosis],
        action_plans=[[]],targets=[],escalation_required=escalate,
        procedures=['EPS-OPS-UNKNOWN'],outcome=outcome,rationale='Reference observation.',
        evidence=[{'channel':'*','stat':'valid_fraction','operator':'ge','value':0}])
    result=panel_result(); result['plan'].update(diagnosis=diagnosis,actions=[],target_channel=None,
        escalation_required=escalate,procedure_ids=['EPS-OPS-UNKNOWN'])
    result['citations'][0]['procedure_id']='EPS-OPS-UNKNOWN'
    assert score_response(expected,{'status':status,'events':[]},result,outcome)['task_success']


def test_declared_evidence_handles_missing_values_and_trailing_window():
    from astraguard.eps_golden import EvidenceCheck
    frame=pd.DataFrame({'t_rel_s':[0,100,200], 'px_voltage_v':[5,None,0.002]})
    check=EvidenceCheck(channel='px_voltage_v',stat='max',operator='le',value=.01,window_s=50)
    assert check.matches(frame)
    assert not check.model_copy(update={'window_s':300}).matches(frame)
    assert not check.matches(pd.DataFrame({'t_rel_s':[0], 'px_voltage_v':[None]}))


def test_manifest_rejects_duplicate_inputs_and_cross_pipeline():
    from astraguard.eps_golden import GoldenManifest
    base={'name':'test','stage':'all','artifacts':{},'cases':[case_dict()]}
    assert GoldenManifest.model_validate(base).protocol=='birds-eps-golden-v1'
    duplicate=copy.deepcopy(base['cases'][0]);duplicate['case_id']='EPS-GOLD-00002'
    with pytest.raises(ValueError,match='Duplicate'):
        GoldenManifest.model_validate({**base,'cases':base['cases']+[duplicate]})
    with pytest.raises(ValueError):
        GoldenManifest.model_validate({**base,'protocol':'aurora-v1'})
    with pytest.raises(ValueError):
        GoldenManifest.model_validate({**base,'artifacts':{'../.env':'a'*64}})


def test_errors_stay_in_denominators_and_unknown_usage_is_not_zero():
    from astraguard.eps_golden import summarize
    rows=[{'case_id':'a','error_type':None,'task_success':True,'investigation_success':True,
           'checks':{},'investigation':{'token_usage':{'input_tokens':10,'output_tokens':2}}},
          {'case_id':'b','error_type':'APITimeoutError','task_success':False,'investigation_success':False}]
    summary=summarize(rows)
    assert summary['attempted']==2 and summary['errors']==1
    assert summary['task_success_rate']==.5
    assert summary['token_usage']=={'input_tokens':10,'output_tokens':2}
    assert summary['usage_unknown_trials']==1


def test_checksum_mismatch_is_rejected_before_evaluation(tmp_path):
    from astraguard.eps_golden import load_manifest
    path=tmp_path/'eps_golden_test.json'
    path.write_text(json.dumps({'name':'test','stage':'all','artifacts':{},'cases':[case_dict()]}))
    path.with_suffix('.sha256').write_text('0'*64)
    with pytest.raises(ValueError,match='checksum'):
        load_manifest(path)


def test_builder_is_deterministic_and_never_asks_detector(monkeypatch):
    from scripts.build_eps_golden import build
    from astraguard.eps_backend import EPSReplay
    monkeypatch.setattr(EPSReplay, 'detect', lambda *a: pytest.fail('Reference consulted detector'))
    first, coverage = build(rules_count=4, paired_count=2, max_candidates=120)
    second, _ = build(rules_count=4, paired_count=2, max_candidates=120)
    assert first.model_dump() == second.model_dump()
    assert len(first.cases) == 6 and coverage['complete']
    assert sum(c.stage == 'rules' for c in first.cases) == 4
    assert len({c.input_sha256 for c in first.cases}) == 6
    assert len({c.family_sha256 for c in first.cases}) == 6


def test_builder_accounts_for_shortfall():
    from scripts.build_eps_golden import build
    manifest, coverage = build(rules_count=400, paired_count=100, max_candidates=2)
    assert not coverage['complete'] and coverage['candidates'] == 2
    assert coverage['shortfall'] == 500 - len(manifest.cases)


def test_same_received_prefix_across_seeds_is_not_distinct():
    from astraguard.eps_backend import EPSReplay
    from astraguard.eps_golden import prefix_digest
    config = {'source_id':'TSURU_2021-04-20','scenario':'control','seed':1,'initial_time_s':600}
    assert prefix_digest(EPSReplay(config)) == prefix_digest(EPSReplay({**config, 'seed':2}))


def test_validation_rejects_truncated_evidence_and_changed_truth():
    from scripts.build_eps_golden import build
    from astraguard.eps_backend import EPSReplay
    from astraguard.eps_golden import validate_case
    manifest, _ = build(rules_count=1, paired_count=0, max_candidates=50)
    case = manifest.cases[0]
    replay = EPSReplay(case.config.model_dump())
    validate_case(case, replay)
    altered = case.model_copy(deep=True)
    altered.expected.evidence[0].window_s = 12000
    with pytest.raises(ValueError, match='history'):
        validate_case(altered, replay)
    altered = case.model_copy(update={'injection':{}})
    with pytest.raises(ValueError, match='intervention'):
        validate_case(altered, replay)
