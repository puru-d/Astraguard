"""Score the full Mission 1 timeline with the ESA champion model.

Applies the notebook's scaler to the 26 continuous columns (sensors, rolling
features, minutes_since_last_command) and leaves the 5 command flags unscaled,
then writes per-minute anomaly probabilities for replay in the demo.
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
MODEL_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else r"G:\My Drive\AstraGuardAI\prod_op_1")
TIMELINE = HERE / "timeline_mission1.parquet"
OUT = HERE / "scored_mission1.parquet"
THRESHOLD = 0.65


def main() -> None:
    with open(MODEL_DIR / "production_scaler_f1.pkl", "rb") as f:
        scaler = pickle.load(f)
    with open(MODEL_DIR / "production_champion_model_f1.pkl", "rb") as f:
        model = pickle.load(f)

    tl = pd.read_parquet(TIMELINE)
    feat = [c for c in tl.columns if c not in ("label", "target_binary")]
    cmd = [c for c in feat if c.endswith("_Cmds")]
    cont = [c for c in feat if c not in cmd]

    X = tl[feat].to_numpy(dtype=np.float32, copy=True)
    cont_idx = [feat.index(c) for c in cont]
    X[:, cont_idx] = scaler.transform(X[:, cont_idx]).astype(np.float32)

    probs = np.empty(len(X), dtype=np.float32)
    chunk = 500_000
    for start in range(0, len(X), chunk):
        probs[start:start + chunk] = model.predict_proba(X[start:start + chunk])[:, 1]

    out = pd.DataFrame(
        {
            "probability": probs,
            "predicted": (probs >= THRESHOLD).astype(np.int8),
            "label": tl["label"].to_numpy(dtype=np.int16),
            "target_binary": tl["target_binary"].to_numpy(dtype=np.int8),
        },
        index=tl.index,
    )
    out.index.name = "timestamp"
    out.to_parquet(OUT)

    anomaly = out["target_binary"] == 1
    tp = int(((out["predicted"] == 1) & anomaly).sum())
    fp = int(((out["predicted"] == 1) & ~anomaly).sum())
    fn = int(((out["predicted"] == 0) & anomaly).sum())
    f1 = 2 * tp / max(2 * tp + fp + fn, 1)
    print(f"Wrote {OUT} rows={len(out)} threshold={THRESHOLD} full-timeline F1={f1:.4f}")


if __name__ == "__main__":
    main()
