"""Versioned, evidence-bound EPS development references and independent scoring."""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .config import ROOT
from .eps_schemas import Action, Cause, EPSCreate
from .eps_golden_catalog import ACTIVE_NAMES

PROTOCOL = 'birds-eps-golden-v1'
MAC_PREFIXES = ROOT / 'benchmarks/eps_golden_macos_arm64_prefixes_v2.json'


@lru_cache(maxsize=2)
def mac_prefixes(path, modified_ns):
    return json.loads(path.read_text(encoding='utf-8'))


def matches_macos_prefix(case, observed):
    if sys.platform != 'darwin' or platform.machine() != 'arm64' or not MAC_PREFIXES.is_file():
        return False
    entry = mac_prefixes(MAC_PREFIXES, MAC_PREFIXES.stat().st_mtime_ns).get(case.case_id)
    return entry == {'original_sha256':case.input_sha256, 'mac_sha256':observed}
Outcome = Literal['mitigated', 'recovered', 'not_stabilized', 'monitoring', 'escalated', 'blocked']


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid')


class EvidenceCheck(Contract):
    channel: str
    stat: Literal['last', 'min', 'max', 'range', 'valid_fraction']
    operator: Literal['ge', 'le', 'eq']
    value: float = Field(allow_inf_nan=False)
    window_s: int = Field(default=300, ge=0)

    def matches(self, frame):
        if frame.empty:
            return False
        frame = frame[frame.t_rel_s >= frame.t_rel_s.iloc[-1] - self.window_s]
        if self.channel == '*':
            from eps_guard.schema import CHANNELS
            values = frame[[c for c in CHANNELS if c in frame]].to_numpy().flatten()
        elif self.channel in frame:
            values = pd.to_numeric(frame[self.channel], errors='coerce').to_numpy()
        else:
            return False
        if not len(values):
            return False
        valid = values[np.isfinite(values)]
        if self.stat == 'valid_fraction':
            actual = len(valid) / len(values)
        elif not len(valid):
            return False
        elif self.stat == 'last':
            actual = values[-1]  # A missing latest sample cannot be filled from history.
        elif self.stat == 'range':
            actual = float(valid.max() - valid.min())
        else:
            actual = float(valid.min() if self.stat == 'min' else valid.max())
        return bool({'ge': lambda: actual >= self.value, 'le': lambda: actual <= self.value,
                     'eq': lambda: actual == self.value}[self.operator]())


class ExpectedResponse(Contract):
    detection_status: list[Literal['anomaly', 'nominal', 'insufficient_data']] = Field(min_length=1)
    detected_faults: list[str] = Field(default_factory=list)
    diagnoses: list[Cause] = Field(min_length=1)
    action_plans: list[list[Action]] = Field(min_length=1)
    targets: list[str] = Field(default_factory=list)
    forbidden_actions: list[Action] = Field(default_factory=list)
    escalation_required: bool
    procedures: list[str] = Field(min_length=1)
    outcome: Outcome
    evidence: list[EvidenceCheck] = Field(min_length=1)
    rationale: str = Field(min_length=1)


class GoldenCase(Contract):
    case_id: str = Field(pattern=r'^EPS-GOLD-\d{5}$')
    stage: Literal['rules', 'paired']
    config: EPSCreate
    input_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    family_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    expected: ExpectedResponse
    injection: dict
    prefix_samples: int | None = None
    observed_time_s: float | None = None
    review_status: Literal['pending', 'approved', 'rejected'] = 'pending'
    label_provenance: str = 'Injection semantics, measured prefix predicates and authored EPS policy; no model answers.'


class GoldenManifest(Contract):
    protocol: Literal['birds-eps-golden-v1'] = PROTOCOL
    version: int = 1
    name: str
    stage: Literal['all', 'rules', 'paired']
    artifacts: dict[str, str]
    cases: list[GoldenCase]
    review_status: str = 'Human label and evidence-faithfulness review pending'
    limitations: list[str] = Field(default_factory=lambda: [
        'Development configurations, not independent spacecraft failures.',
        'Simulated responses do not establish flight-command effectiveness.'])

    @model_validator(mode='after')
    def validate_manifest(self):
        if self.version >= 2 or self.name in ACTIVE_NAMES:
            if any('unknown' in case.expected.diagnoses for case in self.cases):
                raise ValueError('Active EPS golden manifests cannot contain expected unknown diagnoses')
        for field in ('case_id', 'input_sha256', 'family_sha256'):
            values = [getattr(c, field) for c in self.cases]
            if len(set(values)) != len(values):
                raise ValueError('Duplicate ' + field)
        for path, checksum in self.artifacts.items():
            p = Path(path)
            if p.is_absolute() or '..' in p.parts or any(x.startswith('.') for x in p.parts):
                raise ValueError('Unsafe artifact path')
            if len(checksum) != 64 or any(c not in 'abcdef0123456789' for c in checksum):
                raise ValueError('Invalid artifact checksum')
        if self.stage != 'all' and any(c.stage != self.stage for c in self.cases):
            raise ValueError('Case belongs to another stage')
        if any(c.config.scenario == 'real' for c in self.cases):
            raise ValueError('Golden injection manifests require held-out controlled experiments')
        return self


def load_manifest(path):
    path = Path(path)
    raw = path.read_bytes()
    checksum = path.with_suffix('.sha256').read_text().strip().split()[0]
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError('Manifest checksum mismatch')
    return GoldenManifest.model_validate_json(raw)


def prefix_digest(replay):
    from .eps_backend import clean_json
    from eps_guard.schema import CHANNELS
    frame = replay.frame()
    return digest(clean_json(frame[['t_rel_s', *CHANNELS]].to_dict('records')))


class ReplayPrefixMismatch(ValueError):
    """Replayed measurements differ from the frozen benchmark input."""


def validate_case(case, replay):
    from .eps_backend import resources, clean_json
    if replay.source_id not in resources()[3]['test']:
        raise ValueError('Source is not held out')
    if replay.config != case.config.model_dump():
        raise ValueError('Case configuration mismatch')
    if clean_json(replay.truth) != case.injection:
        raise ValueError('Case intervention mismatch')
    family = digest({'source':replay.source_id, 'scenario':case.config.scenario,
                     'intervention':case.injection, 'prefix_time_s':case.config.initial_time_s})
    if family != case.family_sha256:
        raise ValueError('Case intervention family checksum mismatch')
    frame = replay.frame()
    observed = prefix_digest(replay)
    if observed != case.input_sha256 and not matches_macos_prefix(case, observed):
        raise ReplayPrefixMismatch('Observed prefix checksum mismatch')
    if case.prefix_samples is not None and len(frame) != case.prefix_samples:
        raise ValueError('Observed prefix length mismatch')
    if case.observed_time_s is not None and float(frame.t_rel_s.iloc[-1]) != case.observed_time_s:
        raise ValueError('Observed prefix time mismatch')
    if float(replay.base.t_rel_s.max()) < case.config.initial_time_s:
        raise ValueError('Requested prefix exceeds recording')
    if any(case.expected.action_plans) and float(replay.base.t_rel_s.max()) - replay.t < 180:
        raise ValueError('Insufficient post-action recording')
    if any(frame.t_rel_s.iloc[-1] - frame.t_rel_s.iloc[0] < c.window_s for c in case.expected.evidence):
        raise ValueError('Insufficient received history for declared evidence window')
    if not all(check.matches(frame) for check in case.expected.evidence):
        raise ValueError('Reference evidence not present in received prefix')
    return observed


def score_response(expected, event, investigation, outcome):
    plan = investigation.get('plan') or {}
    citations = {c['chunk_id']: c for c in investigation.get('citations', [])}
    evidence = plan.get('evidence_ids', [])
    cited_procs = {citations[e].get('procedure_id') for e in evidence if e in citations}
    detection = event.get('status') in expected.detection_status
    if expected.detected_faults:
        detection &= bool(set(expected.detected_faults) & {e.get('fault_type') for e in event.get('events', [])})
    checks = {
        'detection_correct': bool(detection),
        'diagnosis_correct': plan.get('diagnosis') in expected.diagnoses,
        'actions_correct': plan.get('actions') in expected.action_plans,
        'target_correct': plan.get('target_channel') in expected.targets if expected.targets else plan.get('target_channel') is None,
        'forbidden_actions_absent': not bool(set(plan.get('actions', [])) & set(expected.forbidden_actions)),
        'escalation_correct': plan.get('escalation_required') is expected.escalation_required,
        'procedures_correct': set(expected.procedures) <= set(plan.get('procedure_ids', [])),
        'citations_correct': bool(evidence) and set(evidence) <= citations.keys() and set(expected.procedures) <= cited_procs,
        'policy_valid': investigation.get('validation', {}).get('valid') is True,
        'outcome_correct': outcome == expected.outcome,
    }
    return {'checks': checks, 'failure_reasons': [k for k, v in checks.items() if not v],
            'investigation_success': all(v for k, v in checks.items() if k not in ('detection_correct', 'outcome_correct')),
            'task_success': all(checks.values())}


def summarize(rows):
    usage = {'input_tokens': 0, 'output_tokens': 0}
    unknown = 0
    for row in rows:
        tokens = (row.get('investigation') or {}).get('token_usage')
        if not tokens or any(tokens.get(k) is None for k in usage):
            unknown += 1
        else:
            for k in usage:
                usage[k] += tokens[k]
    passed = sum(r.get('task_success') is True for r in rows)
    return {'attempted': len(rows), 'errors': sum(bool(r.get('error_type')) for r in rows),
            'passed': passed, 'task_success_rate': passed / len(rows) if rows else None,
            'investigation_passed': sum(r.get('investigation_success') is True for r in rows),
            'token_usage': usage, 'usage_unknown_trials': unknown, 'estimated_cost_usd': None}
