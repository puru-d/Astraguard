"""Build replayable Mission 1 demo scenarios from the scored timeline.

Writes one JSON file per scenario under scenarios/ plus an index.json, so the
demo server only reads small files and never loads the full timeline.
Selection is deterministic: for each anomaly category pick a fully detected
event of moderate length; pick nominal windows with no label and no alarms.
"""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
REPORT = HERE.parents[1] / "reports" / "esa_chronological_model.json"
LABELS = Path(sys.argv[1] if len(sys.argv) > 1 else r"G:\My Drive\AstraGuardAI\Data\ESA-Mission1\ESA-Mission1")
OUT_DIR = HERE / "scenarios"
PRE_MIN, POST_MIN = 60, 30
NOMINAL_MIN = 180
MIN_EVENT_MIN, MAX_EVENT_MIN = 30, 240
NOMINAL_PER_RUN = 2
# Scenarios come only from the untouched 2012-2013 holdout, so the replay never shows training data.
HOLDOUT_START = pd.Timestamp("2012-01-01")


def load_labels() -> pd.DataFrame:
    lab = pd.read_csv(LABELS / "labels.csv").merge(
        pd.read_csv(LABELS / "anomaly_types.csv")[["ID", "Category"]], on="ID", how="left"
    )
    lab["start"] = pd.to_datetime(lab["StartTime"], utc=True).dt.tz_localize(None)
    lab["end"] = pd.to_datetime(lab["EndTime"], utc=True).dt.tz_localize(None)
    return lab


def window_payload(sc: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    w = sc.loc[start:end]
    return {
        "timestamps": [t.isoformat() for t in w.index],
        "probability": [round(float(p), 4) for p in w["probability"]],
        "predicted": [int(p) for p in w["predicted"]],
        "label": [int(v) for v in w["label"]],
    }


def main() -> None:
    threshold = json.loads(REPORT.read_text())["chosen_threshold"]
    sc = pd.read_parquet(HERE / "scored_chronological.parquet")
    sc["predicted"] = (sc["probability"] >= threshold).astype(int)
    lab = load_labels()
    OUT_DIR.mkdir(exist_ok=True)
    index = []

    # One anomaly scenario per category, using the event with the best detection.
    for category in ("Anomaly", "Rare Event", "Communication Gap"):
        candidates = []
        for _, r in lab[(lab["Category"] == category) & (lab["start"] >= HOLDOUT_START)].iterrows():
            dur = (r["end"] - r["start"]).total_seconds() / 60
            if not MIN_EVENT_MIN <= dur <= MAX_EVENT_MIN:
                continue
            w = sc.loc[r["start"]:r["end"]]
            if len(w) < 0.8 * dur:
                continue
            recall = float((w["predicted"] == 1).mean())
            candidates.append((recall, float(w["probability"].max()), r))
        if not candidates:
            continue
        candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
        recall, _, r = candidates[0]
        start = r["start"] - pd.Timedelta(minutes=PRE_MIN)
        end = r["end"] + pd.Timedelta(minutes=POST_MIN)
        sid = f"anomaly_{category.lower().replace(' ', '_')}"
        payload = window_payload(sc, start, end)
        payload.update({
            "id": sid,
            "kind": "anomaly",
            "title": f"{category} event ({r['ID']})",
            "event_start": r["start"].isoformat(),
            "event_end": r["end"].isoformat(),
            "event_recall": round(recall, 3),
        })
        (OUT_DIR / f"{sid}.json").write_text(json.dumps(payload))
        index.append({k: payload[k] for k in ("id", "kind", "title", "event_start", "event_end", "event_recall")})

    # Nominal windows: label 0 for the whole window and no alarm raised.
    nominal_found = 0
    idx = sc.loc[HOLDOUT_START:].index
    for start in idx[::1440]:
        if nominal_found >= NOMINAL_PER_RUN:
            break
        end = start + pd.Timedelta(minutes=NOMINAL_MIN)
        w = sc.loc[start:end]
        if len(w) < 0.5 * NOMINAL_MIN or w["target_binary"].any() or w["predicted"].any():
            continue
        nominal_found += 1
        sid = f"nominal_{nominal_found}"
        payload = window_payload(sc, start, end)
        payload.update({
            "id": sid,
            "kind": "nominal",
            "title": f"Nominal operations {nominal_found}",
            "event_start": None,
            "event_end": None,
            "event_recall": None,
        })
        (OUT_DIR / f"{sid}.json").write_text(json.dumps(payload))
        index.append({k: payload[k] for k in ("id", "kind", "title", "event_start", "event_end", "event_recall")})

    (OUT_DIR / "index.json").write_text(json.dumps(index, indent=2))
    print(f"Wrote {len(index)} scenarios to {OUT_DIR}")
    for item in index:
        print(item["id"], item["kind"], item["event_start"], item["event_recall"])


if __name__ == "__main__":
    main()
