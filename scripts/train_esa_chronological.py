"""Retrain the ESA detector on 2000-2009 only; 2010-2011 chooses the threshold; 2012-2013 is never used for fitting."""
import json
import time

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import f1_score
from sklearn.preprocessing import StandardScaler

from astraguard.config import REPORT_DIR, ROOT

TIMELINE = ROOT / "esa/mission1/timeline_mission1.parquet"
OUT_SCORED = ROOT / "esa/mission1/scored_chronological.parquet"
OUT_REPORT = REPORT_DIR / "esa_chronological_model.json"
TRAIN_END = pd.Timestamp("2010-01-01")
VAL_END = pd.Timestamp("2012-01-01")
# Champion hyperparameters from production_champion_model_f1.pkl; device set to CPU.
PARAMS = dict(n_estimators=150, max_depth=10, learning_rate=0.1, subsample=0.8, colsample_bytree=0.8, scale_pos_weight=2.0, tree_method="hist", device="cpu", n_jobs=-1, random_state=42)


def main():
    started = time.time()
    tl = pd.read_parquet(TIMELINE)
    index = tl.index
    feat = [c for c in tl.columns if c not in ("label", "target_binary")]
    cmd = [c for c in feat if c.endswith("_Cmds")]
    cont = [c for c in feat if c not in cmd]
    cont_idx = [feat.index(c) for c in cont]
    X = tl[feat].to_numpy(dtype=np.float32, copy=True)
    y = tl["target_binary"].to_numpy(dtype=np.int8)
    labels = tl["label"].to_numpy(dtype=np.int16)
    del tl

    train = np.asarray(index < TRAIN_END)
    val = np.asarray((index >= TRAIN_END) & (index < VAL_END))

    scaler = StandardScaler().fit(X[train][:, cont_idx])
    X[:, cont_idx] = scaler.transform(X[:, cont_idx]).astype(np.float32)

    model = xgb.XGBClassifier(**PARAMS)
    model.fit(X[train], y[train])

    probs = np.empty(len(X), dtype=np.float32)
    chunk = 500_000
    for start in range(0, len(X), chunk):
        probs[start:start + chunk] = model.predict_proba(X[start:start + chunk])[:, 1]

    sweep = []
    for thr in np.round(np.arange(0.05, 0.96, 0.05), 2):
        f1 = f1_score(y[val], probs[val] >= thr, zero_division=0)
        sweep.append({"threshold": float(thr), "validation_f1": round(float(f1), 4)})
    chosen = max(sweep, key=lambda r: r["validation_f1"])["threshold"]

    out = pd.DataFrame({"probability": probs, "label": labels, "target_binary": y}, index=index)
    out.index.name = "timestamp"
    out.to_parquet(OUT_SCORED)

    report = {
        "model": "XGBoost retrained chronologically",
        "training_window": ["2000-01-01", "2010-01-01"],
        "threshold_window": ["2010-01-01", "2012-01-01"],
        "holdout_window": ["2012-01-01", "2014-01-01"],
        "training_rows": int(train.sum()),
        "training_anomalous_rows": int(y[train].sum()),
        "scaler": "StandardScaler fit on training rows only; 5 command flags left unscaled",
        "params": {k: v for k, v in PARAMS.items() if k != "n_jobs"},
        "threshold_sweep_validation": sweep,
        "chosen_threshold": chosen,
        "scored_output": OUT_SCORED.relative_to(ROOT).as_posix(),
        "runtime_s": round(time.time() - started, 1),
    }
    OUT_REPORT.write_text(json.dumps(report, indent=2))
    print("Chosen threshold", chosen, "| training rows", report["training_rows"], "| runtime", report["runtime_s"], "s")


if __name__ == "__main__":
    main()
