"""Public names are keys, never paths supplied by clients."""
from .config import ROOT

ALL_STAGE = 'eps_golden_development_v1'
RULES_STAGE = 'eps_golden_rules_v1'
COMPARISON_STAGE = 'eps_golden_paired_v1'
STATUS_FILE = 'eps_golden_progress_v1.json'
NAMES = {ALL_STAGE: 'All EPS development cases', RULES_STAGE: 'Rules-only development',
         COMPARISON_STAGE: 'Paired comparison'}


def manifest_path(name):
    if name not in NAMES:
        raise ValueError('Unknown EPS golden manifest')
    return ROOT / 'benchmarks' / (name + '.json')
