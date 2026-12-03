"""Offline first-alert guide for fixed demo inputs; no investigation or model API calls."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time

from astraguard.config import ROOT
from astraguard.eps_backend import EPSReplay, resources

EXPERIMENTS = [
    ('open_circuit','Dead solar panel','panel_open_circuit'),
    ('degradation','Degraded solar panel','panel_degradation'),
    ('stuck_sensor','Frozen measurement','stuck_sensor'),
    ('panel_overheat','Panel overheating','panel_over_temperature'),
    ('overcurrent_pulses','Battery current spikes','battery_overcurrent_discharge'),
    ('charge_path_fault','Battery not charging','charge_path_fault'),
    ('deep_discharge','Battery undervoltage','battery_undervoltage'),
    ('battery_temp_drift','Subtle battery temperature drift','out_of_family'),
    ('current_gain_error','Subtle current sensor gain error','out_of_family'),
    ('extended_eclipse','Extended darkness','extended_eclipse'),
    ('partial_solar_eclipse','Benign partial eclipse',None),
    ('control','Healthy control',None),
    ('ambiguous','Missing evidence',None),
    ('real','Original recording · advisory only',None),
]


def clock(seconds):
    if seconds is None:
        return 'No confirmed alert in this recording'
    minutes, seconds = divmod(int(seconds),60)
    return f'T+{minutes:02d}:{seconds:02d}'


def first_match(replay, predicate):
    """Scan received prefixes at 60 s intervals, refine the first hit at sample spacing.

    Unhandled detector events remain in the received history. This is a guide to
    first visibility from the UI's 1800 s start, not the physical fault onset.
    """
    start=1800; end=float(replay.base.t_rel_s.max())
    period=max(1,int(round(replay.observe()['sample_period_s'])))
    previous=start
    for at in [*range(start,int(end)+1,60),end]:
        replay.t=at
        event=replay.detect()
        if predicate(event):
            if at==start:
                return at,event
            for fine in [*range(previous+period,int(at)+1,period),at]:
                replay.t=fine; refined=replay.detect()
                if predicate(refined):
                    return fine,refined
        previous=at
    return None,None


def build(source='TSURU_2021-04-20',seed=42):
    rows=[]
    for scenario,label,expected in EXPERIMENTS:
        candidates=[source]
        if scenario=='real':
            candidates=['RAAVANA_2021-02-13']
        else:
            candidates += [value for value in sorted(resources()[3]['test']) if value!=source]
        errors=[];replay=None
        for candidate in candidates:
            config={'scenario':scenario,'source_id':candidate,'seed':seed,'initial_time_s':1800}
            try:
                replay=EPSReplay(config);break
            except ValueError as error:
                errors.append({'source':candidate,'reason':str(error)})
        if replay is None:
            rows.append({'scenario':scenario,'label':label,'unavailable':True,'placement_errors':errors})
            continue
        first,event=first_match(replay,lambda e:e['status'] in ('anomaly','insufficient_data'))
        matching,matching_event=(None,None)
        if expected and first is not None:
            if event and any(e['fault_type']==expected for e in event.get('events',[])):
                matching,matching_event=first,event
            else:
                matching,matching_event=first_match(replay,lambda e:any(
                    item['fault_type']==expected for item in e.get('events',[])))
        visible_fast=None
        if first is not None:
            step=max(1,int(round(replay.observe()['sample_period_s'])))*20
            visible_fast=min(1800+math.ceil((first-1800)/step)*step,float(replay.base.t_rel_s.max()))
            replay.t=visible_fast
            if replay.detect()['status'] not in ('anomaly','insufficient_data'):
                visible_fast=None
        row={'scenario':scenario,'label':label,'source_id':replay.source_id,'seed':seed,
             'first_alert_s':first,'first_alert_clock':clock(first),
             'first_alert_status':event['status'] if event else None,
             'first_alert_faults':sorted({e['fault_type'] for e in event.get('events',[])}) if event else [],
             'expected_fault':expected,'first_expected_fault_s':matching,
             'first_expected_fault_clock':clock(matching) if expected else 'Not applicable',
             'first_visible_at_20x_s':visible_fast,'first_visible_at_20x_clock':clock(visible_fast),
             'recording_end_s':float(replay.base.t_rel_s.max()),'placement_errors':errors}
        rows.append(row)
        print(json.dumps({k:row[k] for k in ('label','source_id','first_alert_clock','first_expected_fault_clock')}),flush=True)
    return {'protocol':'fixed-input-demo-timing-v1','initial_time_s':1800,
            'requested_default_source':source,'seed':seed,
            'model_sha256':hashlib.sha256((ROOT/'models/eps_v2/models.pkl').read_bytes()).hexdigest(),
            'notes':['Times depend on recording, seed, detector and sample interval.',
                     'Times start at the UI initial 30-minute prefix, not at physical fault onset.',
                     'First general alert and first intended-fault label are separate.',
                     'A benign-control alert is a false alarm; missing evidence is an abstention.',
                     'Higher replay speeds can display the first alert at a later update boundary.',
                     'No LLM, retrieval, approval or response simulation was run.'],
            'cases':rows}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',default='TSURU_2021-04-20')
    parser.add_argument('--seed',type=int,default=42)
    args=parser.parse_args()
    start=time.monotonic();result=build(args.source,args.seed)
    result['elapsed_s']=round(time.monotonic()-start,2)
    target=ROOT/'reports/demo_timings.json'
    target.write_text(json.dumps(result,indent=2)+'\n')
    lines=['# Fixed-input presentation timing guide','',
           f'Use seed **{args.seed}**, start at **T+30:00**, and select the recording shown in each row. '
           'Times are recorded minutes:seconds, not wall-clock waiting times. '
           'Alerts already present at startup are listed as T+30:00.','',
           '| Experiment | Recording | First UI alert at 1× | First intended-fault label | First UI alert at 20× |',
           '|---|---|---|---|---|']
    for row in result['cases']:
        if row.get('unavailable'):
            lines.append(f"| {row['label']} | Unavailable | — | — | — |")
        else:
            lines.append(f"| {row['label']} | {row['source_id']} | {row['first_alert_clock']} | {row['first_expected_fault_clock']} | {row['first_visible_at_20x_clock']} |")
    lines+=['','## Interpretation','',*['- '+note for note in result['notes']],
            '- A generic `out_of_family` alert does not establish the selected physical fault.',
            '- Normal/benign controls are not supposed to produce an actionable anomaly.',
            '- Original-recording analysis is advisory; it cannot authorize a simulated response.',
            '- If no alert is found, do not promise that accelerating playback will produce one.',
            '', 'Full detector labels, placement exceptions and model identity are in '
            '[the JSON record](../reports/demo_timings.json). This guide is a demo rehearsal aid, '
            'not a new accuracy benchmark or a universal fault schedule.','']
    (ROOT/'docs/DEMO_TIMINGS.md').write_text('\n'.join(lines))
    print('Wrote',target,'in',result['elapsed_s'],'seconds',flush=True)


if __name__=='__main__':
    main()
