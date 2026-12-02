"""Public names are keys, never paths supplied by clients."""
from .config import ROOT

ALL_STAGE = 'eps_golden_development_v2'
RULES_STAGE = 'eps_golden_rules_v2'
COMPARISON_STAGE = 'eps_golden_paired_v2'
STATUS_FILE = 'eps_golden_progress_v2.json'
ACTIVE_NAMES = {ALL_STAGE: 'EPS Golden Suite · 385 cases', RULES_STAGE: 'Rules-only development · v2',
                COMPARISON_STAGE: 'Paired comparison · v2'}
NAMES = ACTIVE_NAMES
VISIBLE_NAMES = {ALL_STAGE: ACTIVE_NAMES[ALL_STAGE]}


def require_active(name):
    if name not in ACTIVE_NAMES:
        raise ValueError('Unknown EPS golden manifest')


def manifest_path(name):
    if name not in NAMES:
        raise ValueError('Unknown EPS golden manifest')
    return ROOT / 'benchmarks' / (name + '.json')
