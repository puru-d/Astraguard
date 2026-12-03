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
from astraguard.detection import features, channel_features, FEATURES, CHANNEL_SPECS, CHANNEL_FEATURES, ECLIPSE_MASKED_CHANNELS, BAND_CHANNELS
from scripts.download_data import CHANNELS

BAND_MARGIN = 0.25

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
    channel_train = {name: [] for name in CHANNEL_SPECS}
    channel_validation = {name: [] for name in CHANNEL_SPECS}
    for seed in range(50):
        sim = Simulator(Scenario(fault="eclipse" if seed % 2 else "normal", seed=seed, noise=0.5 + (seed % 5) * 0.3, initial_soc=60 + seed % 30))
        sim.step(360)
        (train if seed < 40 else validation).extend(sim.samples[20::3])
        cf = channel_features(sim.samples)
        sunlit = np.asarray([r.get("illumination") != "eclipse" for r in sim.samples[20::3]])
        for name in CHANNEL_SPECS:
            rows_cf = cf[name][20::3]
            if name in ECLIPSE_MASKED_CHANNELS:
                rows_cf = rows_cf[sunlit]
            (channel_train if seed < 40 else channel_validation)[name].append(rows_cf)
    model = IsolationForest(n_estimators=160, max_samples=256, random_state=42, n_jobs=1).fit(features(train))
    threshold = float(np.quantile(-model.score_samples(features(validation)), 0.99))
    channel_models = {}
    for name in CHANNEL_SPECS:
        fit = np.vstack(channel_train[name])
        check = np.vstack(channel_validation[name])
        if name in BAND_CHANNELS:
            # Band in scaled level units; margin covers simulator noise (~75 W for the solar deficit).
            level = fit[:, 0]
            low = float(np.quantile(level, 0.001) - BAND_MARGIN)
            high = float(np.quantile(level, 0.999) + BAND_MARGIN)
            channel_models[name] = {"kind": "band", "low": low, "high": high, "threshold": 0.0, "telemetry": CHANNEL_SPECS[name][0], "features": CHANNEL_FEATURES, "validation_flag_rate": float(np.mean((check[:, 0] < low) | (check[:, 0] > high)))}
            continue
        channel = IsolationForest(n_estimators=100, max_samples=256, random_state=42, n_jobs=1).fit(fit)
        channel_models[name] = {"kind": "forest", "model": channel, "threshold": float(np.quantile(-channel.score_samples(check), 0.99)), "telemetry": CHANNEL_SPECS[name][0], "features": CHANNEL_FEATURES}
    bundle = {"model": model, "threshold": threshold, "channel_models": channel_models, "version": VERSION + "-iforest-2", "features": FEATURES, "train_seeds": [0, 39], "validation_seeds": [40, 49], "sklearn_version": sklearn.__version__}
    path = MODEL_DIR / "aurora_detector.joblib"
    joblib.dump(bundle, path)
    card = {k: v for k, v in bundle.items() if k not in ("model", "channel_models")}
    card["channel_thresholds"] = {name: spec["threshold"] for name, spec in channel_models.items()}
    card.update({"algorithm": "IsolationForest nominal-state novelty detection: one global power model plus per-channel models for bus temperature and battery voltage; solar deficit uses a learned nominal band fitted on sunlit data", "train_samples": len(train), "validation_samples": len(validation), "threshold_policy": "Forests: 99th percentile of separate nominal validation scores. Solar band: 0.1th and 99.9th percentiles of sunlit nominal solar level, widened by BAND_MARGIN (0.25 scaled units); its channel_thresholds entry is unused", "decision_rule": "A sample is flagged by the global model, a channel model or the solar band (solar masked during eclipse), or by the frozen-sensor check (bus temperature unchanged for 30 samples). Status: anomaly if at least 60% of the last 10 samples are flagged; otherwise unknown if a channel has no readings in at least half of the last 10 samples; otherwise nominal.", "trained_utc": datetime.now(timezone.utc).isoformat(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "limits": "Toy simulator, no operational validity; anomaly score is not probability"})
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
