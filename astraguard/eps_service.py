"""Versioned EPS incident state machine; model output can never execute directly."""
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4
from .config import RUNTIME_DIR
from .eps_backend import EPSReplay, clean_json
from .eps_investigation import investigate
from .eps_safety import validate_plan
from .eps_schemas import EPSPlan, AcknowledgeRequest
from .schemas import DecisionRequest
from .service import Conflict
from .store import Store

COMPLETED = {'recovered','mitigated','not_stabilized','rejected'}
REVIEWABLE = {'monitoring','escalated','blocked'}

class EPSIncidentService:
    def __init__(self,store=None):
        RUNTIME_DIR.mkdir(parents=True,exist_ok=True)
        self.store=store or Store(RUNTIME_DIR/'eps_incidents.sqlite')
        self.lock=RLock()

    def restore(self,record):
        return EPSReplay(record['config'],record['time_s'],record['executions'])

    def public(self,record):
        replay=self.restore(record)
        return clean_json({**{k:v for k,v in record.items() if k!='config'},
            'source':{'recording':replay.source_id,'scenario':record['config']['scenario'],
                      'simulation_only':True},
            'current':replay.observe(),'telemetry':replay.history(7200),'event':replay.detect(),
            'end_time_s':float(replay.base['t_rel_s'].max())})

    def create(self,config):
        replay=EPSReplay(config)
        record={'id':uuid4().hex[:12],'config':config,'created_utc':datetime.now(timezone.utc).isoformat(),
            'time_s':replay.t,'state_version':1,'status':'observing','investigation':None,
            'executions':[],'approval':None,'human_review':None,'outcome':None,'pipeline_version':'birds-eps-v2'}
        # Detect before persistence: no incomplete record if model/data setup fails.
        public=self.public(record)
        self.store.save(record); self.store.audit(record['id'],{'type':'created','state_version':1})
        return public

    def advance(self,incident_id,seconds,version):
        with self.lock:
            record=self.store.get(incident_id)
            if record['state_version']!=version: raise Conflict('Stale state version')
            if record['status'] in COMPLETED: raise Conflict('Create a new incident after completion')
            if record['status'] in REVIEWABLE and record.get('investigation') and not record.get('human_review'):
                raise Conflict('Acknowledge the current report before resuming telemetry')
            replay=self.restore(record); replay.step(seconds)
            if replay.t==record['time_s']: raise Conflict('End of recording reached')
            record.update(time_s=replay.t,state_version=version+1,status='observing',investigation=None,approval=None,human_review=None)
            self.store.save(record); self.store.audit(incident_id,{'type':'advanced','time_s':replay.t})
            return self.public(record)

    def investigate(self,incident_id,mode):
        with self.lock:
            record=self.store.get(incident_id)
            if record['status'] in COMPLETED: raise Conflict('Create a new incident after completion')
            version=record['state_version']; previous=(record.get('investigation') or {}).get('plan_id')
            replay=self.restore(record)
        result=investigate(replay,replay.detect(),mode)
        with self.lock:
            record=self.store.get(incident_id)
            if record['status'] in COMPLETED:
                raise Conflict('Incident completed during investigation; result discarded')
            if record['state_version']!=version or (record.get('investigation') or {}).get('plan_id')!=previous:
                raise Conflict('Incident changed during investigation; result discarded')
            result.update(plan_id=uuid4().hex,state_version=version)
            record['investigation']=result
            record['human_review']=None
            plan=result['plan']
            record['status']='blocked' if not result['validation']['valid'] else 'escalated' if plan['escalation_required'] else 'awaiting_approval' if plan['actions'] else 'monitoring'
            self.store.save(record)
            self.store.audit(incident_id,{'type':'investigated','mode':mode,'plan_id':result['plan_id'],'status':record['status']})
            return self.public(record)

    def acknowledge(self,incident_id,request):
        """Record review of a non-executable/blocked report; never approve or execute an action."""
        request=AcknowledgeRequest.model_validate(request).model_dump()
        with self.lock:
            record=self.store.get(incident_id);result=record.get('investigation')
            if not result or record['status'] not in REVIEWABLE:
                raise Conflict('No monitoring, escalation or blocked report awaiting acknowledgement')
            if request['plan_id']!=result['plan_id'] or request['state_version']!=record['state_version']:
                raise Conflict('Stale report or state version')
            if record.get('human_review'):
                raise Conflict('This report has already been acknowledged')
            record['human_review']={**request,'at_utc':datetime.now(timezone.utc).isoformat(),
                'report_status':record['status'],'meaning':'Report reviewed; no action authorized or executed.'}
            self.store.save(record)
            self.store.audit(incident_id,{'type':'report_acknowledged',**record['human_review']})
            return self.public(record)

    def decide(self,incident_id,decision):
        decision=DecisionRequest.model_validate(decision).model_dump()
        with self.lock:
            record=self.store.get(incident_id); result=record.get('investigation')
            if record['status']!='awaiting_approval' or not result: raise Conflict('No executable plan awaiting approval')
            if decision['plan_id']!=result['plan_id'] or decision['state_version']!=record['state_version']:
                raise Conflict('Stale plan or state version')
            record['approval']={**decision,'at_utc':datetime.now(timezone.utc).isoformat()}
            if decision['decision']=='reject': record['status']='rejected'
            else:
                replay=self.restore(record); plan=EPSPlan.model_validate(result['plan'])
                check=validate_plan(plan,replay.observe(),result['citations'],replay.detect())
                preview=replay.preview(plan.actions,plan.target_channel)
                if not check['valid'] or not result['validation']['valid'] or not preview.get('ready'):
                    raise Conflict('Independent execution-time policy or preview failed')
                self.store.audit(incident_id,{'type':'approved','operator':decision['operator'],'plan_id':result['plan_id']})
                command={'at_s':replay.t,'actions':plan.actions,'target_channel':plan.target_channel,
                         'effect':preview['effect'],'plan_id':result['plan_id']}
                record['executions'].append(command)
                replay.executions=record['executions']; replay.step(preview['horizon_s'])
                after=replay.detect()
                cutoff=(replay.t-180)/60
                active=[e for e in after.get('events',[]) if e['end_t_min']>=cutoff]
                mitigated=preview['effect']=='mitigated'
                final_samples=int((replay.frame()['t_rel_s']>=replay.t-180).sum())
                ml_clear=not any(after.get('point_flags',[True])[-final_samples:])
                cleared=not active and ml_clear and after['status']!='insufficient_data'
                record.update(time_s=replay.t,state_version=record['state_version']+1,
                              status='mitigated' if mitigated else 'recovered' if cleared else 'not_stabilized')
                record['outcome']={'simulation_only':True,'fault_repair_claimed':False,
                    'detector_clear':cleared,'active_events_final_window':len(active),'verified_window_s':180,
                    'ml_clear_final_window':ml_clear,
                    'meaning':'Power-budget mitigation acknowledged; faulty readings persist.' if mitigated else
                        'Injected disturbance decayed toward the original recording; detector rechecked. This is an idealized response experiment.',
                    'effect':preview['effect'],'at_s':replay.t}
            self.store.save(record)
            self.store.audit(incident_id,{'type':'operator_decision','decision':decision,'status':record['status']})
            return self.public(record)
