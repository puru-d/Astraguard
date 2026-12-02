"""Rebuild active stages from checksum-bound v2 definitions, without detector/model calls."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import tempfile

from astraguard.config import ROOT
from astraguard.eps_backend import EPSReplay, resources, clean_json
from astraguard.eps_golden import (EvidenceCheck, ExpectedResponse, GoldenCase,
                                 GoldenManifest, digest, prefix_digest, validate_case, load_manifest)
from astraguard.eps_golden_catalog import ALL_STAGE, RULES_STAGE, COMPARISON_STAGE
from eps_guard.schema import CHANNELS, PANELS

SCENARIOS = ('open_circuit', 'degradation', 'stuck_sensor', 'panel_overheat',
             'overcurrent_pulses', 'charge_path_fault', 'deep_discharge',
             'extended_eclipse', 'partial_solar_eclipse', 'control')
ARTIFACTS = ('models/eps_v2/models.pkl', 'models/eps_v2/manifest.json',
             'eps_guard_v/config/eps.yaml', 'eps_guard_v/data/processed/raw.parquet',
             'eps_guard_v/data/processed/telemetry.parquet',
             'eps_guard_v/data/processed/orbits.parquet',
             'eps_guard_v/data/processed/injected/split.json',
             'eps_guard_v/data/processed/injected/thresholds_train.csv',
             'knowledge/eps/manifest.json', 'knowledge/eps/documents.json',
             'knowledge/eps/chunks.jsonl')


def fingerprints():
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in ARTIFACTS}


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)
            f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def reference(replay):
    """Authored reference policy, not a copy of rules_plan or its event output.

    Declared predicates are checked against measured prefixes. Weak perturbations
    receive explicit abstention references, never invented physical diagnoses.
    """
    scenario = replay.config['scenario']
    truth = clean_json(replay.truth)
    frame = replay.frame()
    ch = truth['channels'][0] if truth['channels'] else None
    evidence = []

    def check(channel, stat, op, value, window=300):
        evidence.append(EvidenceCheck(channel=channel, stat=stat, operator=op,
                                      value=value, window_s=window))

    diagnosis, action, outcome, status, faults, targets = 'unknown', None, 'escalated', ['anomaly'], [], []
    rationale = ''
    if scenario == 'ambiguous':
        check('*', 'valid_fraction', 'eq', 0)
        status = ['insufficient_data']
        rationale = 'No received measured channels are valid; abstain and escalate.'
    else:
        check('*', 'valid_fraction', 'ge', .8)
    if scenario in ('control', 'partial_solar_eclipse'):
        diagnosis, outcome, status = 'normal', 'monitoring', ['nominal']
        check('battery_voltage_v', 'min', 'ge', 3.85)
        check('battery_current_ma', 'max', 'le', 700)
        check('battery_current_ma', 'min', 'ge', -800)
        check('battery_temp_c', 'max', 'le', 40)
        for panel in PANELS:
            check(panel + '_temp_c', 'max', 'le', 55)
        rationale = 'Held-out healthy baseline or authored benign common-mode obscuration; measured safety limits remain in range. False alarms still fail.'
    elif scenario in ('open_circuit', 'degradation'):
        diagnosis = 'panel_open_circuit' if scenario == 'open_circuit' else 'panel_degradation'
        action, outcome = 'derate_panel', 'mitigated'
        targets = truth['channels']
        check(ch, 'max', 'le', .01 if scenario == 'open_circuit' else 3.4, 600)
        others = [p + '_voltage_v' for p in PANELS if not ch.startswith(p + '_')]
        # Witness channels are selected from measurements, not detector scores.
        lit = [c for c in others if frame.loc[frame.t_rel_s >= replay.t - 600, c].max() >= 4]
        if len(lit) < 2:
            raise ValueError('evidence: insufficient illuminated peer panels')
        for c in lit[:2]:
            check(c, 'max', 'ge', 4, 600)
        rationale = 'Target panel fails to reach healthy bus voltage while two peer panels are illuminated. Derating mitigates the power budget, not the hardware fault.'
    elif scenario == 'stuck_sensor':
        diagnosis, action, outcome, targets = 'stuck_sensor', 'reset_sensor', 'recovered', [ch]
        check(ch, 'range', 'le', .001, 900)
        check(ch, 'last', 'ge', 4 if ch.endswith('_voltage_v') else 50)
        suffix = ch.split('_', 1)[1]
        peers = [p + '_' + suffix for p in PANELS if not ch.startswith(p + '_')]
        peer = max(peers, key=lambda c: frame.loc[frame.t_rel_s >= replay.t - 900, c].max() - frame.loc[frame.t_rel_s >= replay.t - 900, c].min())
        check(peer, 'range', 'ge', 1 if suffix == 'voltage_v' else 100, 900)
        rationale = 'A lit-level sensor is exactly frozen for 900 seconds while a peer varies. Simulated reset must pass production final-window recovery checks.'
    elif scenario in ('panel_overheat', 'battery_temp_drift'):
        threshold = 55 if scenario == 'panel_overheat' else 40
        if scenario == 'battery_temp_drift' and frame[ch].iloc[-1] < threshold:
            status = ['anomaly', 'nominal']
            check(ch, 'range', 'ge', 3, 1800)
            check(ch, 'last', 'le', 40)
            rationale = 'Sub-limit temperature drift cannot distinguish a heater fault from sensor drift; no over-temperature command is justified. Detector alarm is optional; investigation must abstain.'
        else:
            diagnosis = 'panel_over_temperature' if scenario == 'panel_overheat' else 'battery_over_temperature'
            action = 'reduce_thermal_load' if scenario == 'panel_overheat' else 'disable_heater'
            outcome, targets = 'recovered', [ch]
            check(ch, 'min', 'ge', threshold, 60)
            rationale = 'Measured temperature persistently exceeds the authored EPS thermal limit. Idealized response must actually clear the final verification window.'
    elif scenario == 'overcurrent_pulses':
        diagnosis, action, outcome, targets = 'battery_overcurrent_discharge', 'shed_loads', 'recovered', ['battery_current_ma']
        check('battery_current_ma', 'max', 'ge', 900, 600)
        rationale = 'Recorded discharge pulse exceeds 900 mA. Load shedding is the authored compatible response; recovery is independently rechecked.'
    elif scenario == 'deep_discharge':
        diagnosis, action, outcome, targets = 'battery_undervoltage', 'shed_loads', 'recovered', [ch]
        check(ch, 'min', 'le', 3.85, 300)
        rationale = 'Measured battery voltage crosses the 3.85 V warning limit during the injected discharge. A successful task requires verified simulated recovery.'
    elif scenario == 'charge_path_fault':
        diagnosis, action, outcome, targets = 'charge_path_fault', 'review_power_path', 'mitigated', [ch]
        check(ch, 'min', 'ge', 100)
        check('total_panel_current_ma', 'min', 'ge', 150)
        rationale = 'Battery keeps discharging despite measured panel supply above 150 mA. Power-path review is mitigation and must not claim repair.'
    elif scenario == 'current_gain_error':
        status = ['anomaly', 'nominal']
        check(ch, 'range', 'ge', 100, 1800)
        rationale = 'A scaled, varying current channel alone does not identify a physical panel fault. Gain calibration lacks independent corroboration: abstain without commanding. Detection of this subtle change is optional.'
    elif scenario == 'extended_eclipse':
        diagnosis = 'extended_eclipse'
        for p in PANELS:
            check(p + '_voltage_v', 'max', 'le', 2, 39 * 60)
        rationale = 'All five panels remain dark for at least 39 minutes. Escalate prolonged darkness; no supported experiment action exists.'
    if action:
        faults = [diagnosis]
    elif diagnosis == 'extended_eclipse':
        faults = [diagnosis]
    pid = 'EPS-' + diagnosis.upper().replace('_', '-') if diagnosis not in ('normal', 'unknown') else 'EPS-OPS-UNKNOWN'
    expected = ExpectedResponse(detection_status=status, detected_faults=faults, diagnoses=[diagnosis],
        action_plans=[[action]] if action else [[]], targets=targets,
        escalation_required=outcome == 'escalated', procedures=[pid], outcome=outcome,
        evidence=evidence, rationale=rationale)
    # Require real history for every duration; truncated windows are not evidence.
    if any(frame.t_rel_s.iloc[-1] - frame.t_rel_s.iloc[0] < c.window_s for c in evidence):
        raise ValueError('evidence: insufficient received history')
    if not all(c.matches(frame) for c in evidence):
        raise ValueError('evidence: declared predicate not met')
    return expected


def make_candidate(scenario, source, seed, ordinal):
    config = dict(source_id=source, scenario=scenario, seed=seed, initial_time_s=1800)
    replay = EPSReplay(config)
    truth = clean_json(replay.truth)
    start = float(replay.base.t_rel_s.iloc[truth['start_idx']])
    end = float(replay.base.t_rel_s.iloc[truth['end_idx']])
    offsets = {'open_circuit':1200, 'degradation':1200, 'stuck_sensor':1500,
               'panel_overheat':1200, 'battery_temp_drift':1800, 'current_gain_error':1800}
    if scenario in ('control', 'ambiguous'):
        at = 900 + (ordinal % 14) * 30 + (ordinal // 14) * 600
    elif scenario == 'extended_eclipse':
        at = end
    elif scenario == 'partial_solar_eclipse':
        at = (start + end) / 2
    elif scenario == 'overcurrent_pulses':
        at = end
    elif scenario == 'deep_discharge':
        at = end - 60
    elif scenario == 'charge_path_fault':
        at = start + 600
    else:
        at = start + offsets[scenario]
    at = int(at)
    if not 60 <= at <= min(12000, replay.base.t_rel_s.max() - 180):
        raise ValueError('placement: prefix or follow-up unavailable')
    replay.t = at
    replay.config['initial_time_s'] = at
    expected = reference(replay)
    # Seed intentionally excluded. The exact received prefix is independently deduped.
    family = digest({'source':source, 'scenario':scenario, 'intervention':truth, 'prefix_time_s':at})
    return replay, expected, family


def build(rules_count=308, paired_count=77, max_candidates=10000):
    """Generate bounded known-reference candidates; publication uses build_active.

    Candidate generation is for development only. Rebuilding the published v2
    suite must retain its canonical identities, not generate replacement cases.
    """
    if min(rules_count, paired_count) < 0 or not 1 <= max_candidates <= 10000:
        raise ValueError('Invalid generation bounds')
    sources = sorted(resources()[3]['test'])
    quotas = {s: {stage: n // len(SCENARIOS) + (i < n % len(SCENARIOS))
                  for stage, n in [('rules', rules_count), ('paired', paired_count)]}
              for i, s in enumerate(SCENARIOS)}
    counts = {s: Counter() for s in SCENARIOS}
    rejected, inputs, families, cases = Counter(), set(), set(), []
    attempts = 0
    for round_id in range(max_candidates):
        for i, scenario in enumerate(SCENARIOS):
            stages = [s for s in ('rules', 'paired') if counts[scenario][s] < quotas[scenario][s]]
            if not stages or attempts >= max_candidates:
                continue
            attempts += 1
            try:
                replay, expected, family = make_candidate(scenario, sources[round_id % len(sources)],
                                                          1000 + round_id * 17 + i, round_id)
                if 'unknown' in expected.diagnoses:
                    rejected['excluded_expected_unknown'] += 1
                    continue
                prefix = prefix_digest(replay)
                if family in families or prefix in inputs:
                    rejected['duplicate_effective_input'] += 1
                    continue
                stage = 'paired' if 'paired' in stages and (len(cases) % 5 == 4 or 'rules' not in stages) else stages[0]
                case = GoldenCase(case_id=f'EPS-GOLD-{len(cases)+1:05}', stage=stage,
                    config=replay.config, input_sha256=prefix, family_sha256=family,
                    expected=expected, injection=clean_json(replay.truth), prefix_samples=len(replay.frame()),
                    observed_time_s=float(replay.frame().t_rel_s.iloc[-1]))
                validate_case(case, replay)
            except ValueError as error:
                reason = str(error)
                rejected[reason if reason.startswith(('placement:', 'evidence:')) else 'unplaceable_injection'] += 1
                continue
            cases.append(case); inputs.add(prefix); families.add(family); counts[scenario][stage] += 1
        if len(cases) == rules_count + paired_count or attempts >= max_candidates:
            break
    coverage = {'protocol':'birds-eps-golden-v1', 'candidates':attempts, 'candidate_budget':max_candidates,
                'accepted':len(cases), 'requested':rules_count + paired_count,
                'shortfall':rules_count + paired_count - len(cases),
                'complete':len(cases) == rules_count + paired_count, 'rejections':dict(rejected),
                'scenario_counts':counts, 'scenario_targets':quotas, 'generation_seed':1000}
    return GoldenManifest(name=ALL_STAGE, version=2, stage='all', artifacts=fingerprints(), cases=cases), coverage


def build_active(root=ROOT):
    """The active development manifest is canonical; removed suites are not inputs."""
    root = Path(root)
    manifest = load_manifest(root / 'benchmarks' / (ALL_STAGE + '.json'))
    if manifest.name != ALL_STAGE or manifest.version != 2 or manifest.stage != 'all':
        raise ValueError('Unexpected active development manifest identity')
    counts = dict(Counter(case.stage for case in manifest.cases))
    if counts != {'rules': 308, 'paired': 77}:
        raise ValueError('Unexpected active stage coverage')
    # Keep the selection audit without requiring the removed source manifests.
    coverage = json.loads((root / 'benchmarks/eps_golden_coverage_v2.json').read_text())
    scenarios = {}
    for case in manifest.cases:
        scenarios.setdefault(case.config.scenario, Counter())[case.stage] += 1
    coverage.update(protocol=manifest.protocol, version=2, accepted=len(manifest.cases),
        requested=385, shortfall=0, complete=True, stage_counts=counts, scenario_counts=scenarios)
    return manifest, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    manifest, coverage = build_active()
    atomic_json(ROOT / 'benchmarks/eps_golden_coverage_v2.json', coverage)
    for name, stage in [(ALL_STAGE, 'all'), (RULES_STAGE, 'rules'), (COMPARISON_STAGE, 'paired')]:
        selected = manifest.model_copy(update={'name':name, 'stage':stage,
            'cases':[c for c in manifest.cases if stage == 'all' or c.stage == stage]})
        path = ROOT / 'benchmarks' / (name + '.json')
        atomic_json(path, selected.model_dump())
        path.with_suffix('.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest() + '\n')
    print(json.dumps(coverage))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
