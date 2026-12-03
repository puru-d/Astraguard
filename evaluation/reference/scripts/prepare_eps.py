"""Reproduce the supplied benchmark and train the causal operational detector.

Original artifacts are read-only inputs. All new outputs go to models/eps_v2.
"""
import argparse
import hashlib
import json
from pathlib import Path
import pickle
import pandas as pd
from astraguard.config import ROOT
from eps_guard.config import load_config
from eps_guard.ml import build_features, events_from_scores, combine_with_rules
from eps_guard.ml_benchmark import run, _metrics

class ContributedModelUnpickler(pickle.Unpickler):
    """Remap the contributor's Conda Cython module name for trusted local artifacts."""
    def find_class(self, module, name):
        return super().find_class('sklearn._loss._loss' if module == '_loss' else module, name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--detectors', nargs='+', default=['virtual', 'pca', 'iforest'])
    args = parser.parse_args()
    cfg = load_config(ROOT / 'eps_guard_v/config/eps.yaml')
    d = cfg.processed_dir
    out = ROOT / 'models/eps_v2'
    out.mkdir(parents=True, exist_ok=True)
    split = json.loads((d / 'injected/split.json').read_text())
    assert not set(split['train']) & set(split['test'])
    # Re-score the supplied saved virtual model before fitting anything new.
    with (d / 'ml/models.pkl').open('rb') as f:
        original = ContributedModelUnpickler(f).load()['virtual']
    truth = pd.read_parquet(d / 'injected/truth.parquet')
    truth = truth[truth['split'] == 'test']
    x = pd.read_parquet(d / 'injected/telemetry.parquet')
    x = x[x['run_id'].isin(truth['run_id'])].reset_index(drop=True)
    scores, top = original.score(build_features(x), x['run_id'].to_numpy())
    ml = events_from_scores(x, scores, top, original.threshold, 'virtual', original.hybrid_min_duration_s)
    rules = pd.read_parquet(d / 'injected/rule_events.parquet')
    rules = rules[rules['orbit_id'].isin(truth['run_id'])]
    reproduced, _ = _metrics(combine_with_rules(rules, ml), truth, x, True)
    expected = pd.read_csv(d / 'ml/comparison.csv').query("detector == 'virtual' and mode == 'hybrid'").iloc[0]
    checks = {k: abs(float(reproduced[k]) - float(expected[k])) < 0.0011
              for k in ['recall', 'precision', 'benign_false_alarm_rate']}
    reproduction = {'metrics': reproduced, 'matches_supplied_metrics': checks}
    (out / 'supplied_reproduction.json').write_text(json.dumps(reproduction, indent=2))
    print('Supplied hybrid reproduction:', reproduction, flush=True)
    if not all(checks.values()):
        raise RuntimeError('Supplied detector results did not reproduce; inspect before migration')
    result = run(cfg, detectors=args.detectors, causal=True, output_dir=out)
    import sklearn
    import numpy as np
    manifest = {'version': 'birds-eps-causal-v2', 'sklearn': sklearn.__version__,
                'numpy': np.__version__, 'pandas': pd.__version__, 'feature_count': 43,
                'feature_mode': 'causal load estimate; chronological prefix preprocessing in service',
                'split': split, 'benchmark': 'injected faults on held-out real BIRDS captures; batch scoring',
                'files': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in sorted((ROOT/'eps_guard_v/raw').glob('*.xlsx'))},
                'model_sha256': hashlib.sha256((out/'models.pkl').read_bytes()).hexdigest()}
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2))
    print(result.comparison.to_string(index=False), flush=True)


if __name__ == '__main__':
    main()
