"""Versioned EPS incident state machine; model output can never execute directly.

Telemetry keeps streaming while an operator investigates and decides, as it would from a
real spacecraft. A plan is therefore tied to the data it was based on (``basis``): new
fault evidence or too much elapsed time marks it ``needs_review`` and blocks approval, and
an approved plan is re-checked against the latest telemetry before it is applied. After
approval the response is verified live as further telemetry arrives (``verifying``).
A closed incident keeps streaming to the end of the recording; its outcome stays fixed."""
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4
from .config import RUNTIME_DIR
from .eps_backend import EPSReplay, clean_json
from .eps_investigation import investigate
from .eps_safety import validate_plan
from .eps_schemas import EPSPlan
from .schemas import DecisionRequest
from .service import Conflict
from .store import Store

COMPLETED = {'recovered','mitigated','not_stabilized','rejected'}
# Statuses that carry an investigation the operator has not finished acting on.
REVIEWABLE = {'awaiting_approval','escalated','blocked','monitoring'}
# A plan older than this (recording time) must be re-investigated before approval.
PLAN_MAX_AGE_S = 900
VERIFY_WINDOW_S = 180

def now_utc(): return datetime.now(timezone.utc).isoformat()

def fault_types(event):
    return sorted({e.get('fault_type') for e in event.get('events',[])}-{None})

def channel_group(channel):
    """Panel face (``py``, ``mx``...) or ``battery``: the unit a fault lives on."""
    channel=str(channel or '')
    return 'battery' if channel.startswith('battery') else channel.split('_')[0]

def basis_of(event, time_s, version):
    return {'time_s':time_s,'state_version':version,'fault_types':fault_types(event),
            'channel_groups':sorted({channel_group(e.get('channel')) for e in event.get('events',[])})}

def new_evidence(basis, event):
    """Evidence the plan did not see: a new specific fault type, or any fault on another unit.
    A generic ML residual (``out_of_family``) on an already-covered unit is the same fault."""
    types=set(basis.get('fault_types',[])); groups=set(basis.get('channel_groups',[]))
    found=set()
    for e in event.get('events',[]):
        kind=e.get('fault_type')
        if (kind and kind!='out_of_family' and kind not in types) or channel_group(e.get('channel')) not in groups:
            found.add(f"{str(kind).replace('_',' ')} on {e.get('channel')}")
    return sorted(found)

def apply_known(record, event):
    """After a mitigation the derated unit's alarms are expected: report them as acknowledged
    (``known_events``) instead of as anomalies. Faults anywhere else still count."""
    known=record.get('known_faults') or []
    if not known or event.get('status')=='insufficient_data': return event
    groups={k['group'] for k in known}
    def acknowledged(e):
        # A derated panel is expected to misbehave in any way; on the battery only the fault
        # types already seen are acknowledged, so a different battery problem still alarms.
        group=channel_group(e.get('channel'))
        return any(k['group']==group and (group!='battery' or e.get('fault_type') in k.get('fault_types',[]))
                   for k in known)
    event=dict(event)
    events=event.get('events',[])
    event['events']=[e for e in events if not acknowledged(e)]
    event['known_events']=[e for e in events if acknowledged(e)]
    event['known_faults']=known
    if event.get('status')=='anomaly' and not event['events']:
        event['status']='nominal'
        event['status_meaning']='Only the acknowledged (derated) fault remains; no other anomaly.'
    event['ml_dominated_by_known']=channel_group(event.get('attributed_channel')) in groups
    return event

def phase_of(record, event, observed):
    """One status per update, drawn as the coloured status bar above the charts."""
    status=record['status']
    if status=='mitigated':
        # Blue for the first minutes after the outcome, then "normal, degraded": the satellite runs
        # on its remaining panels. Any fault beyond the acknowledged one shows as an alarm again.
        if event.get('status')=='anomaly': return 'alarm'
        at=(record.get('outcome') or {}).get('at_s')
        return 'mitigated' if at is None or observed.get('time_s',at)-at<VERIFY_WINDOW_S else 'degraded'
    if status in COMPLETED: return status
    if status=='verifying': return 'verifying'
    if status in ('awaiting_approval','escalated','blocked','needs_review'): return 'decision'
    if event.get('status')=='insufficient_data': return 'no_data'
    if event.get('status')=='anomaly': return 'alarm'
    if event.get('ml_point_anomaly'): return 'watching'
    return 'eclipse' if observed.get('illumination')=='eclipse' else 'normal'

def stale_reason(record, event, t):
    """Why the current plan no longer matches the telemetry, or None while it still does."""
    basis=(record.get('investigation') or {}).get('basis') or {}
    new=new_evidence(basis,event)
    if new: return 'New fault evidence since the investigation: '+'; '.join(new)
    age=t-basis.get('time_s',t)
    if record['status']!='monitoring' and age>PLAN_MAX_AGE_S:
        return f'Plan is {age/60:.0f} min old; plans older than {PLAN_MAX_AGE_S//60} min must be re-investigated'
    return None

class EPSIncidentService:
    def __init__(self,store=None):
        RUNTIME_DIR.mkdir(parents=True,exist_ok=True)
        self.store=store or Store(RUNTIME_DIR/'eps_incidents.sqlite')
        self.lock=RLock()

    def restore(self,record):
        return EPSReplay(record['config'],record['time_s'],record['executions'])

    def public(self,record,replay=None):
        replay=replay or self.restore(record)
        return clean_json({**{k:v for k,v in record.items() if k!='config'},
            'source':{'recording':replay.source_id,'scenario':record['config']['scenario'],
                      'simulation_only':True},
            'current':replay.observe(),'telemetry':replay.history(7200),'event':apply_known(record,replay.detect()),
            'end_time_s':float(replay.base['t_rel_s'].max())})

    # ------------------------------------------------------------------ bookkeeping
    def _save(self,record):
        record['revision']=record.get('revision',0)+1   # orders responses for the UI
        self.store.save(record)

    def _timeline(self,record,kind,time_s,**extra):
        record.setdefault('timeline',[]).append({'type':kind,'time_s':float(time_s),'at_utc':now_utc(),**extra})

    def _observe(self,record,replay):
        """Latch the first alarm and record this update's phase for the status bar."""
        event=apply_known(record,replay.detect()); observed=replay.observe()
        if not record.get('alarm') and not record['executions'] and event.get('status') in ('anomaly','insufficient_data'):
            starts=[e['start_t_min'] for e in event.get('events',[]) if e.get('start_t_min') is not None]
            record['alarm']={'time_s':replay.t,'kind':'missing_data' if event['status']=='insufficient_data' else 'anomaly',
                             'first_evidence_s':min(starts)*60 if starts else None,'fault_types':fault_types(event)}
            self._timeline(record,'detected',replay.t,fault_types=fault_types(event))
        phases=record.setdefault('phases',[])
        entry=[round(replay.t,1),phase_of(record,event,observed)]
        if phases and phases[-1][0]==entry[0]: phases[-1]=entry
        else: phases.append(entry)
        return event

    def _finalize(self,record,replay):
        """Judge the response on the final verification window (same rule as before streaming)."""
        after=replay.detect()
        cutoff=(replay.t-VERIFY_WINDOW_S)/60
        active=[e for e in after.get('events',[]) if e['end_t_min']>=cutoff]
        mitigated=record['verification']['effect']=='mitigated'
        final_samples=int((replay.frame()['t_rel_s']>=replay.t-VERIFY_WINDOW_S).sum())
        ml_clear=not any(after.get('point_flags',[True])[-final_samples:])
        cleared=not active and ml_clear and after['status']!='insufficient_data'
        record['status']='mitigated' if mitigated else 'recovered' if cleared else 'not_stabilized'
        record['outcome']={'simulation_only':True,'fault_repair_claimed':False,
            'detector_clear':cleared,'active_events_final_window':len(active),'verified_window_s':VERIFY_WINDOW_S,
            'ml_clear_final_window':ml_clear,
            'meaning':'Power-budget mitigation acknowledged; faulty readings persist.' if mitigated else
                'Injected disturbance decayed toward the original recording; detector rechecked. This is an idealized response experiment.',
            'effect':record['verification']['effect'],'at_s':replay.t}
        record['closed_basis']=basis_of(after,replay.t,record['state_version'])
        if mitigated:   # the derated unit's readings stay faulty; from now on they are expected
            target=record['executions'][-1]['target_channel']
            group=channel_group(target)
            seen=after.get('historical_events',after.get('events',[]))
            types=sorted({e.get('fault_type') for e in seen if channel_group(e.get('channel'))==group}-{None}|{'out_of_family'})
            record['known_faults']=[{'group':group,'target_channel':target,'fault_types':types,
                                     'acknowledged_s':record['verification']['start_s'],'since_s':replay.t}]
        self._timeline(record,'verified',replay.t,status=record['status'])

    # ------------------------------------------------------------------ actions
    def create(self,config):
        replay=EPSReplay(config)
        record={'id':uuid4().hex[:12],'config':config,'created_utc':now_utc(),
            'time_s':replay.t,'state_version':1,'status':'observing','investigation':None,
            'executions':[],'approval':None,'outcome':None,'pipeline_version':'birds-eps-v2',
            'alarm':None,'verification':None,'timeline':[],'phases':[]}
        # Detect before persistence: no incomplete record if model/data setup fails.
        self._observe(record,replay)
        public=self.public(record,replay)
        self._save(record); self.store.audit(record['id'],{'type':'created','state_version':1})
        return public

    def advance(self,incident_id,seconds,version):
        with self.lock:
            record=self.store.get(incident_id)
            if record['state_version']!=version: raise Conflict('Stale state version')
            replay=self.restore(record); replay.step(seconds)
            if replay.t==record['time_s']: raise Conflict('End of recording reached')
            record.update(time_s=replay.t,state_version=version+1)
            event=self._observe(record,replay)
            if record['status'] in COMPLETED:
                # A closed incident keeps receiving telemetry, as a spacecraft keeps transmitting.
                # Its outcome is final; a fault the closure did not cover is flagged for a new incident.
                basis=record.get('closed_basis')
                if basis and not record.get('post_close_alert'):
                    new=new_evidence(basis,event)
                    if new:
                        record['post_close_alert']={'time_s':replay.t,'evidence':new}
                        self._timeline(record,'new_fault',replay.t,evidence=new)
            elif record['status']=='verifying':
                end=float(replay.base['t_rel_s'].max())
                if replay.t>=min(record['verification']['until_s'],end):
                    self._finalize(record,replay); self._observe(record,replay)
            elif record.get('investigation') and record['status'] in REVIEWABLE:
                reason=stale_reason(record,event,replay.t)
                if reason:
                    record['status']='needs_review'; record['investigation']['stale_reason']=reason
                    self._timeline(record,'plan_outdated',replay.t,reason=reason); self._observe(record,replay)
            self._save(record); self.store.audit(incident_id,{'type':'advanced','time_s':replay.t,'status':record['status']})
            return self.public(record,replay)

    def investigate(self,incident_id,mode):
        with self.lock:
            record=self.store.get(incident_id)
            if record['status'] in COMPLETED: raise Conflict('Create a new incident after completion')
            if record['status']=='verifying': raise Conflict('A response is being verified; wait for its outcome')
            version=record['state_version']; previous=(record.get('investigation') or {}).get('plan_id')
            replay=self.restore(record)
        event=replay.detect()
        result=investigate(replay,event,mode)
        with self.lock:
            # Telemetry may have streamed on meanwhile; the plan stays tied to the data it used.
            record=self.store.get(incident_id)
            if record['status'] in COMPLETED or record['status']=='verifying' or \
                    (record.get('investigation') or {}).get('plan_id')!=previous:
                raise Conflict('Incident changed during investigation; result discarded')
            result.update(plan_id=uuid4().hex,state_version=version,
                          basis=basis_of(event,replay.t,version))
            record['investigation']=result
            plan=result['plan']
            record['status']='blocked' if not result['validation']['valid'] else 'escalated' if plan['escalation_required'] else 'awaiting_approval' if plan['actions'] else 'monitoring'
            self._timeline(record,'investigated',replay.t,status=record['status'],diagnosis=plan['diagnosis'],mode=mode)
            current=replay
            if record['time_s']>replay.t:
                current=self.restore(record)
                reason=stale_reason(record,current.detect(),current.t)
                if reason:
                    record['status']='needs_review'; result['stale_reason']=reason
                    self._timeline(record,'plan_outdated',current.t,reason=reason)
            self._save(record)
            self.store.audit(incident_id,{'type':'investigated','mode':mode,'plan_id':result['plan_id'],'status':record['status']})
            return self.public(record,current)

    def decide(self,incident_id,decision,live=False):
        """Apply an operator decision. ``live`` (the web app) verifies the response as later
        telemetry streams in; otherwise (tests, batch evaluation) the verification window is
        replayed at once, as before."""
        decision=DecisionRequest.model_validate(decision).model_dump()
        with self.lock:
            record=self.store.get(incident_id); result=record.get('investigation')
            if record['status']!='awaiting_approval' or not result: raise Conflict('No executable plan awaiting approval')
            if decision['plan_id']!=result['plan_id']: raise Conflict('Stale plan or state version')
            record['approval']={**decision,'at_utc':now_utc(),'time_s':record['time_s']}
            if decision['decision']=='reject':
                record['status']='rejected'
                record['closed_basis']=basis_of(self.restore(record).detect(),record['time_s'],record['state_version'])
                self._timeline(record,'rejected',record['time_s'],operator=decision['operator'])
            else:
                # Re-check the plan against the latest telemetry, then apply it now.
                replay=self.restore(record); plan=EPSPlan.model_validate(result['plan'])
                check=validate_plan(plan,replay.observe(),result['citations'],replay.detect())
                preview=replay.preview(plan.actions,plan.target_channel)
                if not check['valid'] or not result['validation']['valid'] or not preview.get('ready'):
                    raise Conflict('Independent execution-time policy or preview failed')
                self.store.audit(incident_id,{'type':'approved','operator':decision['operator'],'plan_id':result['plan_id']})
                command={'at_s':replay.t,'actions':plan.actions,'target_channel':plan.target_channel,
                         'effect':preview['effect'],'plan_id':result['plan_id']}
                record['executions'].append(command)
                record['verification']={'start_s':replay.t,'until_s':replay.t+preview['horizon_s'],
                                        'effect':preview['effect'],'horizon_s':preview['horizon_s']}
                self._timeline(record,'approved',replay.t,operator=decision['operator'],
                               actions=plan.actions,target_channel=plan.target_channel)
                record['state_version']+=1
                if live:
                    record['status']='verifying'
                else:
                    replay.executions=record['executions']; replay.step(preview['horizon_s'])
                    record['time_s']=replay.t
                    self._finalize(record,replay)
            self._save(record)
            self.store.audit(incident_id,{'type':'operator_decision','decision':decision,'status':record['status']})
            return self.public(record)
