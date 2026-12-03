"""Compare frozen, fine-tuned and retrained XGBoost detectors on the frozen 2012-2013 ESA holdout.

Frozen: the 2000-2009 model, unchanged.
Fine-tune: the same booster with 50 new trees added on new data. The original 150 trees are not modified.
Full retrain: the same hyperparameters on 2000-2011.
The 2000-2009 scaler is used for every strategy, so all models see the same feature transform.
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.preprocessing import StandardScaler

from astraguard.config import REPORT_DIR, ROOT

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_esa import model_block  # noqa: E402  (reuse the holdout metric code)
from train_esa_chronological import PARAMS, TIMELINE  # noqa: E402

MANIFEST = ROOT / "benchmarks/esa_mission1_holdout_v2.json"
OUT = REPORT_DIR / "esa_strategy_comparison.json"
FINE_TUNE_TREES = 50
THRESHOLD = 0.40


def fit(X, y, mask, params, xgb_model=None):
    model = xgb.XGBClassifier(**params)
    model.fit(X[mask], y[mask], xgb_model=xgb_model)
    return model


def score(model, X, chunk=500_000):
    probs = np.empty(len(X), dtype=np.float64)
    for start in range(0, len(X), chunk):
        probs[start:start + chunk] = model.predict_proba(X[start:start + chunk])[:, 1]
    return probs


def main():
    started = time.time()
    manifest = json.loads(MANIFEST.read_bytes())
    tl = pd.read_parquet(TIMELINE)
    index = tl.index
    feat = [c for c in tl.columns if c not in ("label", "target_binary")]
    cmd = [c for c in feat if c.endswith("_Cmds")]
    cont_idx = [feat.index(c) for c in feat if c not in cmd]
    X = tl[feat].to_numpy(dtype=np.float32, copy=True)
    y = tl["target_binary"].to_numpy(dtype=np.int8)
    del tl

    in_2000_2009 = np.asarray(index < pd.Timestamp("2010-01-01"))
    in_2010_2011 = np.asarray((index >= pd.Timestamp("2010-01-01")) & (index < pd.Timestamp("2012-01-01")))
    in_2011 = np.asarray((index >= pd.Timestamp("2011-01-01")) & (index < pd.Timestamp("2012-01-01")))
    in_2000_2011 = in_2000_2009 | in_2010_2011
    holdout = np.asarray((index >= pd.Timestamp(manifest["holdout_start"])) & (index < pd.Timestamp(manifest["holdout_end"])))

    # Fit the scaler on 2000-2009 once. Every strategy reuses it, so only the model changes.
    scaler = StandardScaler().fit(X[in_2000_2009][:, cont_idx])
    X[:, cont_idx] = scaler.transform(X[:, cont_idx]).astype(np.float32)

    base = fit(X, y, in_2000_2009, PARAMS)
    base_trees = base.get_booster().num_boosted_rounds()
    strategies = [("Frozen (2000-2009, no update)", "2000-2009", base_trees, score(base, X[holdout]))]

    ft_params = {**PARAMS, "n_estimators": FINE_TUNE_TREES}
    for name, mask, window in [
        ("Fine-tune: +50 trees on 2010-2011", in_2010_2011, "2000-2009 frozen + 2010-2011"),
        ("Fine-tune: +50 trees on 2011 only", in_2011, "2000-2009 frozen + 2011"),
    ]:
        ft = fit(X, y, mask, ft_params, xgb_model=base.get_booster())
        strategies.append((name, window, ft.get_booster().num_boosted_rounds(), score(ft, X[holdout])))

    full = fit(X, y, in_2000_2011, PARAMS)
    strategies.append(("Full retrain on 2000-2011", "2000-2011", full.get_booster().num_boosted_rounds(), score(full, X[holdout])))

    y_hold = y[holdout]
    rows = []
    for name, window, trees, probs in strategies:
        block = model_block(y_hold, probs, [THRESHOLD])
        row = block["thresholds"][f"{THRESHOLD:.2f}"]
        rows.append({
            "strategy": name,
            "training_window": window,
            "trees": int(trees),
            "roc_auc": block["roc_auc"],
            "average_precision": block["average_precision"],
            "threshold": THRESHOLD,
            "accuracy": row["accuracy"],
            "precision": row["precision"],
            "recall": row["recall"],
            "f1": row["f1"],
            "events_detected": f"{row['events_detected']}/{row['anomaly_events']}",
            "false_alarm_episodes": row["false_alarm_episodes"],
        })

    # Sanity check: the frozen row must reproduce the saved clean model result (report F1 0.2087 at 0.40).
    saved = json.loads((REPORT_DIR / "esa_results.json").read_text())["model"]["thresholds"]["0.40"]["f1"]
    assert abs(rows[0]["f1"] - saved) < 0.005, (rows[0]["f1"], saved)

    report = {
        "holdout": {"window": [manifest["holdout_start"], manifest["holdout_end"]], "rows_minutes": int(holdout.sum()), "anomalous_minutes": int(y_hold.sum())},
        "fixed_threshold": THRESHOLD,
        "threshold_note": "All strategies use the 0.40 threshold chosen on 2010-2011 for the frozen model. Retrained models were not re-validated, so this is a fixed reference, not a per-strategy choice.",
        "fine_tune_trees": FINE_TUNE_TREES,
        "strategies": rows,
        "runtime_s": round(time.time() - started, 1),
    }
    OUT.write_text(json.dumps(report, indent=2))
    for r in rows:
        print(f"{r['strategy']:<34} trees={r['trees']:<4} F1={r['f1']:.4f} P={r['precision']:.4f} R={r['recall']:.4f} AUC={r['roc_auc']:.4f} events={r['events_detected']}")
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
