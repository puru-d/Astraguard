"""Score the frozen ESA Mission 1 holdout with the saved champion's precomputed probabilities."""
import hashlib
import json

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, average_precision_score, f1_score, precision_score, recall_score, roc_auc_score

from astraguard.config import REPORT_DIR, ROOT

SCORED = ROOT / "esa/mission1/scored_chronological.parquet"
LEGACY_SCORED = ROOT / "esa/mission1/scored_mission1.parquet"
MANIFEST = ROOT / "benchmarks/esa_mission1_holdout_v2.json"
OUT = REPORT_DIR / "esa_results.json"
THRESHOLDS = (0.50, 0.65)
# Notebook output, "CONSOLIDATED CAPSTONE ML BENCHMARK" (random 30% stratified split, default threshold 0.5).
NOTEBOOK_RANDOM_SPLIT = [
    {"model": "Logistic Regression", "accuracy": 0.590926, "precision": 0.402365, "recall": 0.468203, "f1": 0.432794},
    {"model": "Decision Tree", "accuracy": 0.769889, "precision": 0.883427, "recall": 0.356743, "f1": 0.508247},
    {"model": "Random Forest", "accuracy": 0.897548, "precision": 0.885841, "recall": 0.795110, "f1": 0.838027},
    {"model": "HistGradientBoosting", "accuracy": 0.946169, "precision": 0.890526, "recall": 0.956034, "f1": 0.922118},
    {"model": "XGBoost (champion)", "accuracy": 0.981826, "precision": 0.957505, "recall": 0.989387, "f1": 0.973185},
    {"model": "Isolation Forest (unsupervised)", "accuracy": 0.676510, "precision": 0.997534, "recall": 0.029603, "f1": 0.057500},
]


def runs(mask: np.ndarray):
    edges = np.diff(np.r_[0, mask.astype(np.int8), 0])
    return list(zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)))


def point_metrics(y, pred):
    tn_fp_fn_tp = (int(((pred == 0) & (y == 0)).sum()), int(((pred == 1) & (y == 0)).sum()), int(((pred == 0) & (y == 1)).sum()), int(((pred == 1) & (y == 1)).sum()))
    return {
        "accuracy": round(accuracy_score(y, pred), 4),
        "precision": round(precision_score(y, pred, zero_division=0), 4),
        "recall": round(recall_score(y, pred, zero_division=0), 4),
        "f1": round(f1_score(y, pred, zero_division=0), 4),
        "confusion": {"tn": tn_fp_fn_tp[0], "fp": tn_fp_fn_tp[1], "fn": tn_fp_fn_tp[2], "tp": tn_fp_fn_tp[3]},
    }


def event_metrics(y, pred):
    events = runs(y == 1)
    delays = []
    for start, end in events:
        hits = np.flatnonzero(pred[start:end])
        if hits.size:
            delays.append(int(hits[0]))
    alarms = runs(pred == 1)
    false_alarms = [(s, e) for s, e in alarms if not y[s:e].any()]
    return {
        "anomaly_events": len(events),
        "events_detected": len(delays),
        "event_recall": round(len(delays) / max(len(events), 1), 4),
        "median_detection_delay_min": float(np.median(delays)) if delays else None,
        "alarm_episodes": len(alarms),
        "false_alarm_episodes": len(false_alarms),
        "false_alarm_minutes": int(sum(e - s for s, e in false_alarms)),
    }


def model_block(y, p, thresholds_to_check):
    out = {}
    for thr in thresholds_to_check:
        pred = (p >= thr).astype(np.int8)
        out[f"{thr:.2f}"] = {**point_metrics(y, pred), **event_metrics(y, pred)}
    return {
        "roc_auc": round(roc_auc_score(y, p), 4),
        "average_precision": round(average_precision_score(y, p), 4),
        "thresholds": out,
    }


def main():
    content = MANIFEST.read_bytes()
    if hashlib.sha256(content).hexdigest() != MANIFEST.with_suffix(".sha256").read_text().strip():
        raise RuntimeError("Frozen ESA holdout checksum mismatch")
    manifest = json.loads(content)
    if hashlib.sha256(SCORED.read_bytes()).hexdigest() != manifest["scored_input_sha256"]:
        raise RuntimeError("Scored timeline changed since the holdout was frozen")

    scored = pd.read_parquet(SCORED)
    window = scored[(scored.index >= manifest["holdout_start"]) & (scored.index < manifest["holdout_end"])]
    y = window["target_binary"].to_numpy(dtype=np.int8)
    p = window["probability"].to_numpy(dtype=np.float64)
    assert len(window) == manifest["rows"], "Holdout row count changed"

    primary = float(manifest["primary_threshold"])
    model = model_block(y, p, sorted({*THRESHOLDS, primary}))

    legacy = pd.read_parquet(LEGACY_SCORED)
    legacy = legacy[(legacy.index >= manifest["holdout_start"]) & (legacy.index < manifest["holdout_end"])]
    legacy_block = model_block(legacy["target_binary"].to_numpy(dtype=np.int8), legacy["probability"].to_numpy(dtype=np.float64), [0.65])

    results = {
        "holdout": {
            "name": manifest["name"],
            "window": [manifest["holdout_start"], manifest["holdout_end"]],
            "rows_minutes": int(len(window)),
            "anomalous_minutes": int(y.sum()),
            "split": manifest["split_rule"],
            "training_window": manifest["training_window"],
            "threshold_window": manifest["threshold_window"],
            "primary_threshold": primary,
            "threshold_source": manifest["threshold_source"],
            "frozen_manifest_sha256": hashlib.sha256(content).hexdigest(),
        },
        "model": {"name": "XGBoost retrained on 2000-2009", **model},
        "legacy_random_split_comparison": {"name": "XGBoost v1 champion (random split, contaminated)", **legacy_block},
        "notebook_random_split": NOTEBOOK_RANDOM_SPLIT,
        "limitations": manifest["limitations"],
    }
    OUT.write_text(json.dumps(results, indent=2))
    row = model["thresholds"][f"{primary:.2f}"]
    print(f"Holdout {len(window)} min, anomalous {int(y.sum())}; @{primary:.2f} F1={row['f1']} recall={row['recall']} events {row['events_detected']}/{row['anomaly_events']} ROC-AUC={model['roc_auc']} AP={model['average_precision']}")
    print("Wrote", OUT)


if __name__ == "__main__":
    main()
