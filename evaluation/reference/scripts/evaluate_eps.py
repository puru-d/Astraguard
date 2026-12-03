"""Frozen chronological EPS evaluation, retrieval checks and bounded optional live trials."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path
import time
from astraguard.config import ROOT
from astraguard.eps_backend import EPSReplay, clean_json
from astraguard.eps_service import EPSIncidentService
from astraguard.eps_knowledge import search
from astraguard.store import Store

RETRIEVAL_CASES=[
 ('one solar panel has near zero voltage while other faces are lit','EPS-PANEL-OPEN-CIRCUIT'),
 ('one panel peak voltage is half of its siblings','EPS-PANEL-DEGRADATION'),
 ('a telemetry voltage reading is frozen while neighbouring panels rotate','EPS-STUCK-SENSOR'),
 ('battery current pulses during eclipse and voltage sags','EPS-BATTERY-OVERCURRENT-DISCHARGE'),
 ('battery is discharging despite strong solar supply in sunlight','EPS-CHARGE-PATH-FAULT'),
 ('battery voltage below operating margin during discharge','EPS-BATTERY-UNDERVOLTAGE'),
 ('one solar panel temperature is unusually hot compared with other faces','EPS-PANEL-OVER-TEMPERATURE'),
 ('battery temperature above forty degrees heater charging','EPS-BATTERY-OVER-TEMPERATURE'),
 ('battery charging below zero degrees','EPS-BATTERY-COLD-CHARGING'),
 ('all panels read dark longer than the expected eclipse','EPS-EXTENDED-ECLIPSE'),
 ('missing measurements cannot distinguish faulty sensor from failed panel','EPS-OPS-UNKNOWN'),
]

def retrieval_report():
 rows=[]
 for query,expected in RETRIEVAL_CASES:
  got=search(query,6,method='lexical')
  rows.append({'query':query,'expected_sop':expected,'sop_in_top6':any(c.get('procedure_id')==expected for c in got),
               'source_page_present':any(c.get('page') for c in got),'chunks':[c['chunk_id'] for c in got]})
 return {'protocol':'11 authored retrieval wiring probes; not an expert-labelled answer-quality benchmark',
         'sop_recall_at_6':sum(r['sop_in_top6'] for r in rows)/len(rows),'cases':rows}

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--live',action='store_true');parser.add_argument('--retrieval-only',action='store_true');parser.add_argument('--live-only',action='store_true')
 args=parser.parse_args(); reports=ROOT/'reports';reports.mkdir(exist_ok=True)
 retrieval=retrieval_report();(reports/'eps_retrieval.json').write_text(json.dumps(retrieval,indent=2))
 print('Retrieval SOP recall@6',retrieval['sop_recall_at_6'],flush=True)
 if args.retrieval_only:return
 cases=json.loads((ROOT/'benchmarks/eps_replay_v2.json').read_text())['cases']
 if args.live_only: cases=[]
 results=[]
 with tempfile.TemporaryDirectory() as tmp:
  service=EPSIncidentService(Store(Path(tmp)/'evaluation.sqlite'))
  for case in cases:
   cfg={k:case[k] for k in ['scenario','source_id','seed']};cfg['initial_time_s']=300
   try: replay=EPSReplay(cfg)
   except ValueError as e:
    results.append({'case_id':case['id'],'error':str(e),'evaluated':False});continue
   truth=replay.truth
   fault=bool(truth and truth['fault_type'])
   start_s=float(replay.base['t_rel_s'].iat[truth['start_idx']]) if fault else None
   first=None;alarm=None;updates=0;latency=time.perf_counter()
   while True:
    event=replay.detect();updates+=1
    if event['status']=='anomaly' or event['status']=='insufficient_data':
     first=replay.t;alarm=event;break
    if replay.t >= replay.base['t_rel_s'].max():break
    replay.step(300)
   accepted=set(truth.get('accepted',[])) if truth else set()
   matches=bool(alarm and any(e['fault_type'] in accepted for e in alarm.get('events',[]))) if fault else None
   detected=bool(first is not None and fault and first>=start_s and matches)
   record=service.create({**cfg,'initial_time_s':int(replay.t)})
   result=service.investigate(record['id'],'rules');plan=result['investigation']['plan']
   expected_abstention=case['scenario']=='ambiguous'
   correct=plan['diagnosis'] in accepted if fault else plan['diagnosis']=='unknown' if expected_abstention else plan['diagnosis']=='normal'
   outcome=None
   if result['status']=='awaiting_approval':
    final=service.decide(record['id'],{'plan_id':result['investigation']['plan_id'],'state_version':1,'decision':'approve','operator':'evaluation operator'})
    outcome=final['status']
   row={'case_id':case['id'],'scenario':case['scenario'],'source_id':case['source_id'],'evaluated':True,
        'is_injected_fault':fault,'alarm_time_s':first,'updates':updates,'detected_correct_type':detected if fault else None,
        'false_alarm':not fault and not expected_abstention and first is not None,
        'delay_min':(first-start_s)/60 if detected else None,'diagnosis':plan['diagnosis'],
        'correct_diagnosis':bool(correct),'policy_valid':result['investigation']['validation']['valid'],
        'action':plan['actions'],'status':result['status'],'response_outcome':outcome,
        'elapsed_s':round(time.perf_counter()-latency,3)}
   results.append(row);print(case['id'],row['diagnosis'],row['status'],outcome,flush=True)
  live=[]
  if args.live or args.live_only:
   for mode in ['rag','deepagents']:
    for scenario in ['open_circuit','deep_discharge','ambiguous']:
     record=service.create({'scenario':scenario,'source_id':'TSURU_2021-04-20','seed':42,'initial_time_s':3600 if scenario=='deep_discharge' else 1800})
     try:
      result=service.investigate(record['id'],mode)
      trial={'scenario':scenario,'mode':mode,'status':result['status'],**result['investigation']}
      if result['status']=='awaiting_approval':
       final=service.decide(record['id'],{'plan_id':result['investigation']['plan_id'],'state_version':1,
            'decision':'approve','operator':'live evaluation operator'})
       trial['approved_replay']={'status':final['status'],'outcome':final['outcome'],
            'protocol':'Real OpenAI plan independently validated and approved by a simulated evaluation operator.'}
      live.append(trial)
     except Exception as e:live.append({'scenario':scenario,'mode':mode,'error_type':type(e).__name__})
     print('Live',mode,scenario,live[-1].get('status',live[-1].get('error_type')),flush=True)
   (reports/'eps_live_trials.json').write_text(json.dumps(clean_json(live),indent=2))
 if args.live_only:
  print('Saved live trials:',len(live),flush=True)
  return
 evaluated=[r for r in results if r.get('evaluated')];faults=[r for r in evaluated if r['is_injected_fault']]
 benign=[r for r in evaluated if not r['is_injected_fault'] and r['scenario']!='ambiguous']
 report={'pipeline_version':'birds-eps-v2','benchmark_sha256':hashlib.sha256((ROOT/'benchmarks/eps_replay_v2.json').read_bytes()).hexdigest(),
  'protocol':'Frozen two-recording integration probes; 300-second chronological prefixes, stop at first confirmed alarm. Known clean counterfactual is hidden from detector/investigator. Not a large independent anomaly benchmark.',
  'cases_requested':len(cases),'cases_evaluated':len(evaluated),'fault_cases':len(faults),
  'chronological_fault_recall':sum(r['detected_correct_type'] for r in faults)/max(1,len(faults)),
  'benign_runs_with_alarm':sum(r['false_alarm'] for r in benign),
  'diagnosis_accuracy':sum(r['correct_diagnosis'] for r in evaluated)/max(1,len(evaluated)),
  'policy_valid_rate':sum(r['policy_valid'] for r in evaluated)/max(1,len(evaluated)),
  'response_counts':{s:sum(r['response_outcome']==s for r in evaluated) for s in ['mitigated','recovered','not_stabilized']},
  'live_trials':len(live),'cases':results}
 (reports/'eps_integration.json').write_text(json.dumps(clean_json(report),indent=2))
 print({k:v for k,v in report.items() if k!='cases'},flush=True)

if __name__=='__main__':main()
