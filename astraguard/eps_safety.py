"""Independent EPS experiment policy: retrieved SOP, observed fault, explicit approval."""
from .eps_knowledge import corpus

ACTION_CAUSES = {'derate_panel': {'panel_open_circuit','panel_degradation'},
    'reset_sensor': {'stuck_sensor'}, 'shed_loads': {'battery_overcurrent_discharge','battery_undervoltage'},
    'reduce_thermal_load': {'panel_over_temperature'}, 'disable_heater': {'battery_over_temperature'},
    'review_power_path': {'charge_path_fault'}}

def validate_plan(plan, observed, retrieved, event):
    errors = []
    docs = {d['id']:d for d in corpus() if d.get('kind')=='team_authored_procedure'}
    retrieved_procs = {c.get('procedure_id') for c in retrieved
                       if c.get('procedure_id') in docs or c.get('kind')=='project_procedure'}
    retrieved_chunks = {c['chunk_id'] for c in retrieved}
    if any(p not in retrieved_procs for p in plan.procedure_ids):
        errors.append('E01: cite an EPS SOP or project procedure actually retrieved in this investigation')
    if any(c not in retrieved_chunks for c in plan.evidence_ids):
        errors.append('E02: evidence citations must name retrieved chunk IDs')
    if not plan.evidence_ids:
        errors.append('E03: cite at least one retrieved evidence chunk')
    if plan.diagnosis == 'unknown' and not plan.escalation_required:
        errors.append('E04: unknown cause requires escalation')
    if plan.actions:
        if plan.escalation_required or plan.diagnosis in ('normal','unknown','out_of_family'):
            errors.append('E05: unresolved, normal or escalated plans cannot execute')
        if observed.get('operating_mode') != 'controlled_experiment':
            errors.append('E06: real recordings permit advisory plans only')
        if event.get('status') != 'anomaly':
            errors.append('E07: no confirmed anomaly supports an experiment action')
        target = plan.target_channel
        if target is None or not observed.get('sensor_validity',{}).get(target):
            errors.append('E08: a valid measured target channel is required')
        # Require an observed event of the proposed type on the specified channel.
        supported = [e for e in event.get('events',[]) if e['fault_type']==plan.diagnosis and
                     target in str(e.get('channels','')).split(',')]
        if not supported:
            errors.append('E09: diagnosis and target lack matching detector evidence')
        for action in plan.actions:
            if plan.diagnosis not in ACTION_CAUSES.get(action,set()):
                errors.append('E10: action does not match the proposed diagnosis')
            if not any(action in docs.get(pid,{}).get('allowed_actions',[]) and
                       docs.get(pid,{}).get('fault_type')==plan.diagnosis for pid in plan.procedure_ids):
                errors.append('E11: retrieved applicable procedure does not authorize this experiment action')
    return {'valid':not errors,'violations':errors,'policy_version':'birds-eps-policy-v2',
            'approval_required':bool(plan.actions),'simulation_only':True}
