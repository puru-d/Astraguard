"""Causal BIRDS telemetry replay and hybrid detection, shared by UI and evaluation."""
from dataclasses import asdict
from functools import lru_cache
import copy
import json
import pickle
import numpy as np
import pandas as pd
from .config import ROOT
from eps_guard.config import load_config
from eps_guard.pipeline import load_processed
from eps_guard.schema import CHANNELS
from eps_guard.inject import SCENARIOS, PERSISTABLE, META
from eps_guard.live import prefix_frame
from eps_guard.ml import build_features, events_from_scores, combine_with_rules
from eps_guard.rules import run_rules, SEVERITY_RANK
from eps_guard.faults import annotate
from eps_guard.incidents import build_incidents

MODEL_DIR = ROOT / 'models/eps_v2'

def clean_json(value):
    """Strict JSON: missing sensors remain null, never NaN or fabricated zero."""
    if isinstance(value, dict): return {str(k):clean_json(v) for k,v in value.items()}
    if isinstance(value, (list,tuple)): return [clean_json(v) for v in value]
    if isinstance(value, np.generic): return clean_json(value.item())
    if isinstance(value,float) and not np.isfinite(value): return None
    return value

@lru_cache(maxsize=1)
def resources():
    cfg = load_config(ROOT / 'eps_guard_v/config/eps.yaml')
    tel, orbits = load_processed(cfg)
    split = json.loads((cfg.processed_dir/'injected/split.json').read_text())
    thresholds = pd.read_csv(cfg.processed_dir/'injected/thresholds_train.csv')
    return cfg, tel, orbits, split, thresholds

@lru_cache(maxsize=1)
def detector():
    manifest = json.loads((MODEL_DIR/'manifest.json').read_text())
    import sklearn
    if manifest['sklearn'] != sklearn.__version__:
        raise RuntimeError('EPS model requires scikit-learn '+manifest['sklearn']+'; install requirements.lock.txt or retrain with scripts.prepare_eps')
    import hashlib
    raw = (MODEL_DIR/'models.pkl').read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest['model_sha256']:
        raise RuntimeError('EPS model checksum mismatch; run python -m scripts.prepare_eps')
    return pickle.loads(raw)['virtual']

def catalog():
    _, _, orbits, split, _ = resources()
    result = []
    for row in orbits.to_dict('records'):
        oid = row['orbit_id']
        if oid in split['test'] or row['satellite'] in ('RAAVANA', 'UGUISU'):
            result.append({'id': oid, 'satellite': row['satellite'],
                           'held_out': oid in split['test'], 'injection_allowed': oid in split['test']})
    return result

@lru_cache(maxsize=32)
def raw_recording(source):
    """Start before amplitude cleaning: batch spike masks can depend on a later sample."""
    cfg,tel,_,_,_=resources()
    raw=pd.read_parquet(cfg.processed_dir/'raw.parquet')
    raw=raw[raw['orbit_id']==source].drop(columns=['satellite'])
    meta=tel[tel['orbit_id']==source][META+['illumination']].copy()
    result=meta.merge(raw,on=['orbit_id','sample_idx'],how='left',validate='one_to_one')
    return result.rename(columns={f'orig_{c}':c for c in CHANNELS}).reset_index(drop=True)

def hybrid(frame, use_ml=True):
    cfg, _, _, _, thresholds = resources()
    rules = run_rules(frame, cfg, thresholds=thresholds).events
    model = detector()
    features = build_features(frame, causal=True)
    scores, top = model.score(features, frame['orbit_id'].to_numpy())
    events = events_from_scores(frame, scores, top, model.threshold, 'virtual', model.hybrid_min_duration_s)
    events = combine_with_rules(rules, events) if use_ml else rules
    events = annotate(events, cfg)
    alarms = events[events['severity'].map(SEVERITY_RANK) >= SEVERITY_RANK['warning']]
    packages = build_incidents(alarms, frame, cfg) if len(alarms) else []
    packages.sort(key=lambda i: (-SEVERITY_RANK[i.severity], i.start_t_min))
    latest = float(scores[-1])
    return clean_json({'detector_version': 'birds-eps-causal-v2', 'status': 'anomaly' if len(alarms) else 'nominal',
        'anomaly_score': latest, 'threshold': float(model.threshold), 'score_is_probability': False,
        'ml_active': use_ml, 'ml_point_anomaly': bool(latest > model.threshold),
        'attributed_channel': str(top[-1]), 'feature_count': len(features.columns),
        'score_meaning': 'Largest smoothed channel prediction residual, normalized by clean out-of-fold residuals. Rules can alarm even when ML is below threshold.',
        'events': alarms.to_dict('records'), 'incidents': [i.to_dict() for i in packages],
        'evidence': alarms['message'].tolist(), 'point_flags': (scores > model.threshold).tolist()})

class EPSReplay:
    """Only prefix data enters observations. Hidden injection state stays in this object."""
    def __init__(self, config, at_s=None, executions=None):
        self.config = copy.deepcopy(config)
        cfg, tel, _, split, _ = resources()
        scenario = config.get('scenario', 'open_circuit')
        source = config.get('source_id') or 'TSURU_2021-04-20'
        if source not in set(tel['orbit_id']):
            raise ValueError('Unknown source recording')
        self.source_id = source
        original = raw_recording(source).copy()
        keep=META+CHANNELS+[c for c in original if c.startswith('raw_')]
        self.original = original[keep].copy()
        self.truth = None
        if scenario != 'real':
            if source not in split['test']:
                raise ValueError('Fault injection is restricted to held-out test recordings')
            injection = 'control' if scenario == 'ambiguous' else scenario
            # The environment may inspect the recording to place an intervention;
            # the detector only receives the uncleaned prefix. Never feed a batch-
            # masked channel table into a supposedly causal replay.
            frame=original.copy()
            fn=SCENARIOS[injection]
            rng=np.random.default_rng(config.get('seed',42))
            truth=fn(frame,rng,persist=True) if injection in PERSISTABLE else fn(frame,rng)
            if truth is None:
                raise ValueError('This fault does not fit this recording; choose another recording or seed')
            self.base = frame[keep].copy()
            self.truth = asdict(truth)
            if scenario == 'ambiguous':
                # A real-time missing-data challenge; no cause is disclosed to detector/agent.
                self.base.loc[:, CHANNELS] = np.nan
        else:
            self.base = self.original.copy()
        # Runtime ID cannot encode an injected fault or seed.
        self.base['orbit_id'] = 'REPLAY'
        self.original['orbit_id'] = 'REPLAY'
        self.executions = executions or []
        self.t = min(float(at_s if at_s is not None else config.get('initial_time_s', 1800)),
                     float(self.base['t_rel_s'].max()))

    def frame(self):
        key=(self.t,len(self.executions))
        if getattr(self,'_frame_key',None)==key: return self._frame
        cfg = resources()[0]
        base = self.base.copy()
        for command in self.executions:
            if command.get('effect') == 'resolved':
                from eps_guard.response import apply_fix
                base = apply_fix(base, self.original, command['at_s']/60, 'gradual', 3)
        n = int(np.searchsorted(base['t_rel_s'].to_numpy(), self.t, side='right'))
        self._frame=prefix_frame(base, max(1, n), cfg)
        self._frame_key=key
        return self._frame

    def observe(self):
        frame = self.frame()
        r = frame.iloc[-1]
        return clean_json({'time_s': float(r['t_rel_s']), 'satellite': str(r['satellite']),
            'illumination': str(r['illumination']), 'sample_period_s': float(r['sample_period_s']),
            **{c: float(r[c]) for c in CHANNELS}, 'total_panel_power_mw': float(r['total_panel_power_mw']),
            'total_panel_current_ma': float(r['total_panel_current_ma']),
            'sensor_validity': {c: bool(pd.notna(r[c])) for c in CHANNELS},
            'data_origin': 'BIRDS recorded telemetry replay; injected changes when selected',
            'operating_mode': 'recording_advisory' if self.config['scenario'] == 'real' else 'controlled_experiment'})

    def history(self, window_s=1800):
        f = self.frame()
        f = f[f['t_rel_s'] >= self.t-window_s]
        return clean_json([{'time_s': float(r['t_rel_s']), **{c: float(r[c]) for c in CHANNELS},
                           'illumination': str(r['illumination']),
                           'total_panel_power_mw': float(r['total_panel_power_mw'])} for r in f.to_dict('records')])

    def detect(self):
        key=(self.t,len(self.executions))
        if getattr(self,'_event_key',None)==key: return copy.deepcopy(self._event)
        frame = self.frame()
        if frame[CHANNELS].notna().mean().mean() < 0.5:
            return {'detector_version': 'birds-eps-causal-v2', 'status': 'insufficient_data',
                    'anomaly_score': None, 'threshold': float(detector().threshold), 'ml_active': False,
                    'events': [], 'incidents': [], 'evidence': ['Insufficient valid telemetry; abstain and escalate.'],
                    'score_is_probability': False}
        self._event=hybrid(frame)
        self._event['status_meaning']='Confirmed events remain unhandled until an operator response.'
        if self.executions:
            cutoff=(self.t-180)/60
            self._event['historical_events']=self._event['events']
            self._event['events']=[e for e in self._event['events'] if e['end_t_min']>=cutoff]
            self._event['incidents']=[i for i in self._event['incidents'] if i['end_t_min']>=cutoff]
            self._event['evidence']=[e['message'] for e in self._event['events']]
            self._event['status']='anomaly' if self._event['events'] else 'nominal'
            self._event['status_meaning']='Current confirmation after response; historical events remain in the audit evidence.'
        self._event_key=key
        return copy.deepcopy(self._event)

    def preview(self, actions, target_channel=None):
        if self.config['scenario'] == 'real':
            return {'ready': False, 'reason': 'Recorded real telemetry cannot establish counterfactual command effects.'}
        if not actions:
            return {'ready': False, 'reason': 'No action supplied'}
        available = float(self.base['t_rel_s'].max())-self.t
        if available < 180:
            return {'ready': False, 'reason': 'Less than 180 seconds of post-action recording remain.'}
        action = actions[0]
        # These are explicit experiment dynamics, never command authority for BIRDS.
        expected = {'open_circuit':'derate_panel', 'degradation':'derate_panel',
                    'stuck_sensor':'reset_sensor', 'panel_overheat':'reduce_thermal_load',
                    'overcurrent_pulses':'shed_loads', 'deep_discharge':'shed_loads',
                    'battery_temp_drift':'disable_heater', 'charge_path_fault':'review_power_path'}
        matched = expected.get(self.config['scenario']) == action
        channels = (self.truth or {}).get('channels', [])
        target_ok = target_channel in channels or (action == 'derate_panel' and any(
            c.split('_')[0] == str(target_channel).split('_')[0] for c in channels))
        effect = 'mitigated' if action in ('derate_panel','review_power_path') else 'resolved'
        return {'ready': bool(matched and target_ok), 'effect': effect if matched and target_ok else 'no_effect',
                'horizon_s': min(1200, int(available)), 'simulation_only': True,
                'criterion': 'Demo response compatibility only. Post-action prefix telemetry is rechecked after approval; no flight-command effectiveness is established.'}

    def step(self, seconds):
        self.t = min(self.t + seconds, float(self.base['t_rel_s'].max()))
