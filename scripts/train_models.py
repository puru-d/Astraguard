"""Train separate Aurora and public-data detectors; never fit on public test labels."""
import ast
import csv
import hashlib
import json
import platform
from datetime import datetime, timezone
import joblib
import numpy as np
import sklearn
from sklearn.ensemble import IsolationForest
from sklearn.metrics import precision_recall_fscore_support, average_precision_score
from sklearn.preprocessing import RobustScaler
from astraguard.config import ROOT, MODEL_DIR, REPORT_DIR, VERSION
from astraguard.simulator import Scenario, Simulator
from astraguard.detection import features, FEATURES
from scripts.download_data import CHANNELS

def public_features(y):
    # Causal features only: current telemetry value, deltas and trailing statistics.
    y = np.asarray(y, float)
    n = len(y)
    out = np.zeros((n, 5))
    for t in range(n):
        w = y[max(0, t - 19):t + 1]
        out[t] = [y[t], y[t] - y[max(0, t - 1)], y[t] - y[max(0, t - 5)], w.mean(), w.std()]
    return out

def metrics(truth, pred):
    p, r, f, _ = precision_recall_fscore_support(truth, pred, average="binary", zero_division=0)
    return {"precision": float(p), "recall": float(r), "f1": float(f)}

def train_aurora():
    train, validation = [], []
    for seed in range(50):
        sim = Simulator(Scenario(fault="eclipse" if seed % 2 else "normal", seed=seed, noise=0.5 + (seed % 5) * 0.3, initial_soc=60 + seed % 30))
        sim.step(360)
        (train if seed < 40 else validation).extend(sim.samples[20::3])
    model = IsolationForest(n_estimators=160, max_samples=256, random_state=42, n_jobs=1).fit(features(train))
    threshold = float(np.quantile(-model.score_samples(features(validation)), 0.99))
    bundle = {"model": model, "threshold": threshold, "version": VERSION + "-iforest-1", "features": FEATURES, "train_seeds": [0, 39], "validation_seeds": [40, 49], "sklearn_version": sklearn.__version__}
    path = MODEL_DIR / "aurora_detector.joblib"
    joblib.dump(bundle, path)
    card = {k: v for k, v in bundle.items() if k != "model"}
    card.update({"algorithm": "IsolationForest nominal-state novelty detection", "train_samples": len(train), "validation_samples": len(validation), "threshold_policy": "99th percentile of separate nominal validation scores", "trained_utc": datetime.now(timezone.utc).isoformat(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "limits": "Toy simulator, no operational validity; anomaly score is not probability"})
    (MODEL_DIR / "aurora_model_card.json").write_text(json.dumps(card, indent=2))
    print("Saved", path)

def train_public():
    base = ROOT / "data/raw/telemanom"
    with (base / "labeled_anomalies.csv").open() as stream:
        labels = list(csv.DictReader(stream))
    results = []
    for ch in CHANNELS:
        train = np.load(base / "train" / (ch + ".npy"), allow_pickle=False)[:, 0]
        test = np.load(base / "test" / (ch + ".npy"), allow_pickle=False)[:, 0]
        split = int(len(train) * 0.7)
        xf = public_features(train)
        scaler = RobustScaler().fit(xf[20:split])
        model = IsolationForest(n_estimators=120, random_state=42, n_jobs=1).fit(scaler.transform(xf[20:split]))
        threshold = float(np.quantile(-model.score_samples(scaler.transform(xf[split:])), 0.99))
        scores = -model.score_samples(scaler.transform(public_features(test)))
        truth = np.zeros(len(test), dtype=bool)
        matching = [r for r in labels if r["chan_id"] == ch]
        # Union label intervals if the upstream CSV repeats a channel.
        intervals = []
        for row in matching:
            for a, b in ast.literal_eval(row["anomaly_sequences"]):
                truth[a:b+1] = True
                intervals.append((a, b))
        pred = scores > threshold
        median = float(np.median(train[:split]))
        scale = max(float(np.median(np.abs(train[:split] - median))) * 1.4826, 1e-6)
        zval = np.abs(train[split:] - median) / scale
        zthreshold = max(float(np.quantile(zval, 0.99)), 3.0)
        zpred = np.abs(test - median) / scale > zthreshold
        delays = [int(np.flatnonzero(pred[a:b+1])[0]) if pred[a:b+1].any() else None for a, b in intervals]
        item = {"channel": ch, "spacecraft": matching[0]["spacecraft"], "train_points": len(train), "test_points": len(test), "labelled_anomaly_points": int(truth.sum()), "isolation_forest": metrics(truth, pred), "robust_threshold": metrics(truth, zpred), "average_precision": float(average_precision_score(truth, scores)), "event_recall": sum(d is not None for d in delays)/len(delays), "delays_samples_detected_events": [d for d in delays if d is not None], "threshold": threshold}
        results.append(item)
        joblib.dump({"model": model, "scaler": scaler, "threshold": threshold, "channel": ch, "feature_columns": ["value", "delta1", "delta5", "trailing_mean20", "trailing_std20"]}, MODEL_DIR / ("telemanom_" + ch + ".joblib"))
        # Inspection data, not model training input.
        np.savez_compressed(REPORT_DIR / ("telemanom_" + ch + ".npz"), signal=test, scores=scores, truth=truth, prediction=pred)
        print(ch, item["isolation_forest"])
    report = {"dataset": "NASA SMAP/MSL Telemanom, six-channel preselected pilot subset", "original": "https://github.com/khundman/telemanom", "protocol": "Per-channel first signal column only. First 70% train fits model/scaler; last 30% train sets 99th percentile threshold. Official test used only for scoring. Features causal. No point adjustment. Labels inclusive. Event recall requires >=1 flagged sample in true interval; delay conditional on detected events. This is not the full published benchmark or mission-wide performance.", "python": platform.python_version(), "sklearn": sklearn.__version__, "results": results, "macro_iforest_f1": float(np.mean([r["isolation_forest"]["f1"] for r in results])), "macro_threshold_f1": float(np.mean([r["robust_threshold"]["f1"] for r in results]))}
    (REPORT_DIR / "real_telemetry_results.json").write_text(json.dumps(report, indent=2))

if __name__ == "__main__":
    MODEL_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)
    train_aurora()
    train_public()
