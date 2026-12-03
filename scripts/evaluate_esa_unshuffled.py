"""Evaluate the Colab run that uses shuffle=False on the undersampled, time-sorted balanced master.

Reads the scoreboard the notebook saved, re-scores the saved champion on the same split, and writes
reports/esa_unshuffled_run.json. Only the champion can be re-scored: the other models were not saved.
"""
import hashlib
import json
import pickle
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
RUN_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else r"G:\My Drive\AstraGuardAI\prod_op_1")
NOTEBOOK = RUN_DIR / "multi_variate_mission1_291126_1.ipynb"
CSV = RUN_DIR / "production_balanced_master_f1.csv"
MODEL = RUN_DIR / "production_champion_model_f1.pkl"
SCALER = RUN_DIR / "production_scaler_f1.pkl"
OUT = ROOT / "reports" / "esa_unshuffled_run.json"
THRESHOLDS = [0.50, 0.65, 0.75, 0.85, 0.90, 0.95]
BENCHMARK_HEADER = "CONSOLIDATED CAPSTONE ML BENCHMARK"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def notebook_outputs() -> str:
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    for cell in nb["cells"]:
        for out in cell.get("outputs", []):
            text = "".join(out.get("text", []))
            if BENCHMARK_HEADER in text:
                return text
    raise RuntimeError("Scoreboard output not found in notebook")


def parse_scoreboard(text: str) -> list[dict]:
    rows = []
    for line in text.split(BENCHMARK_HEADER)[1].splitlines()[2:]:
        if "CHAMPION" in line:
            break
        parts = line.split()
        try:
            *name, acc, prec, rec, f1 = parts
            rows.append({"model": " ".join(name), "accuracy": float(acc), "precision": float(prec),
                         "recall": float(rec), "f1": float(f1)})
        except ValueError:
            continue
    return rows


def metrics_at(y, proba, threshold):
    pred = (proba >= threshold).astype(int)
    return {
        "threshold": threshold,
        "accuracy": round(accuracy_score(y, pred), 4),
        "precision": round(precision_score(y, pred, zero_division=0), 4),
        "recall": round(recall_score(y, pred, zero_division=0), 4),
        "f1": round(f1_score(y, pred, zero_division=0), 4),
    }


def main() -> None:
    text = notebook_outputs()
    champion_name = re.search(r"CHAMPION MODEL DETECTED: (.+?) \(F1", text).group(1)
    scoreboard = parse_scoreboard(text)

    df = pd.read_csv(CSV, index_col=0)
    df.index = pd.to_datetime(df.index)
    features = [c for c in df.columns if c not in ("label", "target_binary")]
    continuous = [c for c in features if not c.endswith("_Cmds")]
    X = df[features].to_numpy()
    y = df["target_binary"].to_numpy()

    # Same call as the notebook: no shuffle, so the last 30% of time-sorted rows is the test set.
    train_idx, test_idx = train_test_split(np.arange(len(y)), test_size=0.3, shuffle=False)

    scaler = pickle.loads(SCALER.read_bytes())
    assert scaler.n_features_in_ == len(continuous), (scaler.n_features_in_, len(continuous))
    cont_idx = [features.index(c) for c in continuous]
    X_test = X[test_idx].copy()
    X_test[:, cont_idx] = scaler.transform(X_test[:, cont_idx])
    y_test = y[test_idx]

    model = pickle.loads(MODEL.read_bytes())
    proba = model.predict_proba(X_test)[:, 1]
    recomputed_05 = metrics_at(y_test, proba, 0.50)
    notebook_champion = next(r for r in scoreboard if r["model"] == champion_name)
    assert abs(recomputed_05["f1"] - notebook_champion["f1"]) < 1e-3, (recomputed_05, notebook_champion)

    report = {
        "run": "Colab run without reshuffle (shuffle=False), undersampled balanced master",
        "notebook": NOTEBOOK.name,
        "artifacts": {p.name: {"path": str(p), "sha256": sha256(p)} for p in (CSV, MODEL, SCALER)},
        "split": {
            "method": "train_test_split(test_size=0.3, shuffle=False) on undersampled rows sorted by time",
            "train_rows": int(len(train_idx)),
            "test_rows": int(len(test_idx)),
            "train_window": [df.index[train_idx[0]].isoformat(), df.index[train_idx[-1]].isoformat()],
            "test_window": [df.index[test_idx[0]].isoformat(), df.index[test_idx[-1]].isoformat()],
            "train_anomaly_rate": round(float(y[train_idx].mean()), 4),
            "test_anomaly_rate": round(float(y_test.mean()), 4),
        },
        "notebook_scoreboard_threshold_0.50": scoreboard,
        "champion": {
            "name": champion_name,
            "roc_auc": round(roc_auc_score(y_test, proba), 4),
            "average_precision": round(average_precision_score(y_test, proba), 4),
            "threshold_sweep": [metrics_at(y_test, proba, t) for t in THRESHOLDS],
            "note": "Threshold sweep and champion choice use the same test set as the notebook, so 0.50 is not a held-out choice.",
        },
    }
    OUT.write_text(json.dumps(report, indent=2))
    print(json.dumps(report["split"], indent=2))
    print("champion", champion_name, recomputed_05)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
