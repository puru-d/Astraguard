"""Per-window verdicts (Normal / Normal: eclipse-related / Anomaly) and the detection scorecard.

Every recording is cut into 5-minute windows. Each window gets one verdict:

* ``anomaly``  a warning or critical detector event overlaps the window
* ``eclipse``  otherwise, if the window is mostly in Earth's shadow, or all panels dimmed
               together (a partial solar eclipse): unusual-looking but explained, not a fault
* ``normal``   everything else

The scorecard compares these verdicts with ground truth on the held-out injected test runs
(where we know exactly what was inserted) and reports a confusion matrix, accuracy, per-class
precision/recall and, the key number, how often eclipse-related windows are wrongly flagged.

Ground truth per window: ``anomaly`` if it overlaps an inserted fault; else ``eclipse`` if
the *original, unmodified* recording was mostly in shadow there or a partial solar eclipse was
inserted; else ``normal``. Note that eclipse truth comes from the panels' physical signature
(all dark), since the dataset has no independent eclipse labels.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import Config
from .rules import SEVERITY_RANK

WINDOW_S = 300
CLASSES = ["normal", "eclipse", "anomaly"]
LABELS = {"normal": "Normal", "eclipse": "Normal: eclipse-related", "anomaly": "Anomaly"}
DIM_RATIO = 0.65        # 3-min mean panel supply below 65 % of the recording's sunlit median
DIM_WINDOW_S = 180      # (healthy recordings never go below ~71 %; see README)
DIM_GUARD_MIN = 3.0     # ignore the minutes right after sunrise / before sunset
MIN_ECLIPSE_SHARE = 0.5
LATCHED = {"panel_open_circuit", "panel_degradation"}   # hardware faults stay active once detected


def dimming_mask(g: pd.DataFrame) -> np.ndarray:
    """Sunlit samples where all panels together deliver much less than usual."""
    g = g.sort_values("sample_idx")
    sun = g["illumination"].astype(str).eq("sunlit").to_numpy()
    supply = g["total_panel_current_ma"].to_numpy(float)
    if sun.sum() < 10:
        return np.zeros(len(g), bool)
    ref = np.nanmedian(supply[sun])
    s = pd.Series(np.where(sun, supply, np.nan), index=pd.to_timedelta(g["t_rel_s"].to_numpy(), unit="s"))
    mean = s.rolling(f"{DIM_WINDOW_S}s", min_periods=5).mean().to_numpy()
    near = ((g["min_since_eclipse_exit"].fillna(99) < DIM_GUARD_MIN)
            | (g["min_since_eclipse_entry"].fillna(99) < DIM_GUARD_MIN)).to_numpy()
    return sun & ~near & (mean < DIM_RATIO * ref)


def _windows(g: pd.DataFrame, window_s: int) -> list[tuple[int, float, float, np.ndarray]]:
    t = g["t_rel_s"].to_numpy(float)
    period = float(g["sample_period_s"].iat[0]) if np.isfinite(g["sample_period_s"].iat[0]) else 10.0
    out, k = [], 0
    while k * window_s <= t.max():
        a, b = k * window_s, (k + 1) * window_s
        m = (t >= a) & (t < b)
        if m.sum() * period >= 60:          # skip tiny tail windows
            out.append((k, a / 60, min(b, t.max() + period) / 60, m))
        k += 1
    return out


def predict_windows(frame: pd.DataFrame, events: pd.DataFrame, window_s: int = WINDOW_S,
                    key: str = "orbit_id") -> pd.DataFrame:
    """One predicted verdict per window per recording, with a short reason."""
    ev = events[events["severity"].map(SEVERITY_RANK) >= SEVERITY_RANK["warning"]] if len(events) else events
    if len(ev):
        # A detected hardware fault does not heal in eclipse (a dead panel just looks like any
        # dark panel there), so keep it active until the end of the recording.
        ev = ev.copy()
        latched = ev["fault_type"].isin(LATCHED).to_numpy()
        ev.loc[latched, "end_t_min"] = np.inf
    by_run = {k: e for k, e in ev.groupby("orbit_id")} if len(ev) else {}
    rows = []
    for rid, g in frame.groupby(key, sort=False):
        g = g.sort_values("sample_idx").reset_index(drop=True)
        ill = g["illumination"].astype(str).to_numpy()
        dim = dimming_mask(g)
        e = by_run.get(rid)
        period = float(g["sample_period_s"].iat[0]) if np.isfinite(g["sample_period_s"].iat[0]) else 10.0
        for k, a, b, m in _windows(g, window_s):
            hits = e[(e["start_t_min"] < b) & (e["end_t_min"] >= a)] if e is not None else []
            ecl = float((ill[m] == "eclipse").mean())
            dim_s = float(dim[m].sum() * period)
            if len(hits):
                pred = "anomaly"
                reason = "; ".join(sorted(set(hits["fault_title"] if "fault_title" in hits else hits["fault_type"])))
            elif ecl >= MIN_ECLIPSE_SHARE:
                pred, reason = "eclipse", f"In Earth's shadow ({ecl:.0%} of window)"
            elif dim_s >= 30:
                pred, reason = "eclipse", "All panels dimmed together (partial solar eclipse / shading)"
            else:
                pred, reason = "normal", "Readings within normal behaviour"
            rows.append({"run_id": rid, "window": k, "start_min": round(a, 2), "end_min": round(b, 2),
                         "eclipse_share": round(ecl, 2), "pred": pred, "reason": reason})
    return pd.DataFrame(rows)


def truth_windows(frame: pd.DataFrame, original: pd.DataFrame, truth: dict | None,
                  window_s: int = WINDOW_S) -> pd.DataFrame:
    """Ground-truth verdict per window for one injected run (or a clean recording)."""
    g = frame.sort_values("sample_idx").reset_index(drop=True)
    o = original.sort_values("sample_idx").reset_index(drop=True)
    ill = o["illumination"].astype(str).to_numpy()
    idx = np.arange(len(g))
    rows = []
    for k, a, b, m in _windows(g, window_s):
        inside = np.zeros(len(g), bool)
        if truth and truth.get("start_idx", -1) >= 0:
            inside = (idx >= truth["start_idx"]) & (idx <= truth["end_idx"])
        overlap = (m & inside).any()
        is_fault = bool(truth and isinstance(truth.get("fault_type"), str) and truth["fault_type"])
        if overlap and is_fault:
            t = "anomaly"
        elif (ill[m] == "eclipse").mean() >= MIN_ECLIPSE_SHARE:
            t = "eclipse"
        elif overlap and truth and truth.get("scenario") == "partial_solar_eclipse":
            t = "eclipse"
        else:
            t = "normal"
        rows.append({"window": k, "truth": t})
    return pd.DataFrame(rows)


def summarize(win: pd.DataFrame) -> dict:
    """Confusion matrix and headline metrics from columns ``truth`` and ``pred``."""
    cm = pd.crosstab(win["truth"], win["pred"]).reindex(index=CLASSES, columns=CLASSES, fill_value=0)
    n = int(cm.values.sum())
    per = {}
    for c in CLASSES:
        tp = int(cm.loc[c, c])
        per[c] = {"precision": round(tp / max(int(cm[c].sum()), 1), 3),
                  "recall": round(tp / max(int(cm.loc[c].sum()), 1), 3),
                  "support": int(cm.loc[c].sum())}
    return {
        "windows": n,
        "accuracy": round(float(np.trace(cm.values)) / max(n, 1), 3),
        "per_class": per,
        "eclipse_flagged_as_anomaly": round(int(cm.loc["eclipse", "anomaly"]) / max(int(cm.loc["eclipse"].sum()), 1), 4),
        "normal_flagged_as_anomaly": round(int(cm.loc["normal", "anomaly"]) / max(int(cm.loc["normal"].sum()), 1), 4),
        "anomaly_missed": round(1 - per["anomaly"]["recall"], 3),
        "confusion": cm.to_dict(orient="index"),
    }


def _ml_events_for(frame: pd.DataFrame, rule_events: pd.DataFrame, cfg: Config) -> pd.DataFrame | None:
    from .ml import build_features, combine_with_rules, events_from_scores
    from .ml_benchmark import load_models

    try:
        det = load_models(cfg).get((cfg.get("ml", {}) or {}).get("detector", "virtual"))
    except FileNotFoundError:
        return None
    if det is None:
        return None
    s, top = det.score(build_features(frame), frame["orbit_id"].to_numpy())
    ml = events_from_scores(frame, s, top, det.threshold, det.name, det.hybrid_min_duration_s)
    ml["fault_title"] = "Unusual readings (ML model)"
    return combine_with_rules(rule_events, ml)


def build_scorecard(cfg: Config, window_s: int = WINDOW_S, write: bool = True) -> dict:
    """Score window verdicts on the held-out injected test runs, for rules and rules + ML."""
    from .faults import annotate
    from .pipeline import load_processed

    d = cfg.processed_dir / "injected"
    truth = pd.read_parquet(d / "truth.parquet")
    test = truth[truth["split"] == "test"]
    ids = set(test["run_id"])
    inj = pd.read_parquet(d / "telemetry.parquet")
    inj = inj[inj["run_id"].isin(ids)].reset_index(drop=True)
    rule_ev = annotate(pd.read_parquet(d / "rule_events.parquet"), cfg)
    rule_ev = rule_ev[rule_ev["orbit_id"].isin(ids)]
    tel, _ = load_processed(cfg)
    originals = {k: g for k, g in tel.groupby("orbit_id")}

    truths = []
    for t in test.itertuples():
        g = inj[inj["run_id"] == t.run_id]
        tw = truth_windows(g, originals[t.source_orbit_id],
                           {"fault_type": t.fault_type, "scenario": t.scenario,
                            "start_idx": t.start_idx, "end_idx": t.end_idx}, window_s)
        truths.append(tw.assign(run_id=t.run_id, scenario=t.scenario))
    truth_w = pd.concat(truths, ignore_index=True)

    modes = {"rules": rule_ev}
    hybrid = _ml_events_for(inj.assign(orbit_id=inj["run_id"]), rule_ev, cfg)
    if hybrid is not None:
        modes["rules+ml"] = hybrid
    out = {"window_s": window_s, "test_runs": len(test), "modes": {}}
    all_w = []
    for mode, ev in modes.items():
        pred = predict_windows(inj.assign(orbit_id=inj["run_id"]), ev, window_s)
        w = truth_w.merge(pred, on=["run_id", "window"], how="inner").assign(mode=mode)
        all_w.append(w)
        s = summarize(w)
        from .inject import SUBTLE
        clear = summarize(w[~w["scenario"].isin(SUBTLE)])
        s["clear_faults_only"] = {k: clear[k] for k in ("windows", "accuracy", "anomaly_missed")}
        s["clear_faults_only"]["anomaly_recall"] = clear["per_class"]["anomaly"]["recall"]
        per_scen = (w.assign(correct=w["truth"] == w["pred"],
                             eclipse_misflag=(w["truth"] == "eclipse") & (w["pred"] == "anomaly"),
                             normal_misflag=(w["truth"] == "normal") & (w["pred"] == "anomaly"))
                    .groupby("scenario").agg(windows=("window", "size"), accuracy=("correct", "mean"),
                                             eclipse_misflag=("eclipse_misflag", "sum"),
                                             normal_misflag=("normal_misflag", "sum"))
                    .round(3).reset_index())
        s["per_scenario"] = per_scen.to_dict(orient="records")
        out["modes"][mode] = s
    windows = pd.concat(all_w, ignore_index=True)
    if write:
        sd = cfg.processed_dir / "scorecard"
        sd.mkdir(parents=True, exist_ok=True)
        windows.to_parquet(sd / "windows.parquet", index=False)
        (sd / "scorecard.json").write_text(json.dumps(out, indent=2))
    return out
