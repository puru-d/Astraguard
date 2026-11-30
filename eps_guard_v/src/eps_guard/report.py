"""Extra metrics for presenting the work (``eps-guard report``).

Everything is measured on the 14 held-out test recordings with inserted faults (308 runs):

* ``model_runs.csv``    every detector, standalone and with the rules: recall, precision, F1,
                        accuracy, false-alarm rate on harmless runs (run level);
* ``model_windows.csv`` the same detectors judged per 5-minute window (normal / eclipse /
                        anomaly): accuracy, per-class precision / recall / F1;
* ``ablation.csv``      what each part adds (physics rules → + normal-range rule → + ML → live);
* ``rules.csv``         per rule: alarms on the test runs, how many fell inside a fault, how many
                        on harmless runs.

Accuracy is shown but is not the headline: 266 of the 308 runs contain a fault, so a detector
that always says "fault" would already score 86 %. Precision, recall, F1 and the false-alarm rate
say more.
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import Config

DETECTOR_NAMES = {"rules": "Rules (11 physics rules)", "iforest": "Isolation Forest", "pca": "PCA reconstruction",
                  "virtual": "Virtual sensors (gradient boosting)"}


def _f1(p: float, r: float) -> float:
    return round(2 * p * r / (p + r), 3) if p and r and (p + r) else 0.0


def _run_row(name: str, mode: str, s: dict) -> dict:
    p, r = float(s["precision"]), float(s["recall"])
    fa = float(s["benign_false_alarm_rate"])
    n_f, n_b = int(s["fault_runs"]), int(s["benign_runs"])
    acc = (r * n_f + (1 - fa) * n_b) / (n_f + n_b)
    return {"detector": name, "mode": mode, "label": DETECTOR_NAMES.get(name, name)
            + ("" if mode in ("rules", "standalone") else " + rules"),
            "recall": round(r, 3), "precision": round(p, 3), "f1": _f1(p, r), "accuracy": round(acc, 3),
            "false_alarm_rate_harmless": round(fa, 3), "correct_channel": s.get("attribution_acc"),
            "median_delay_min": s.get("median_delay_min"), "fault_runs": n_f, "harmless_runs": n_b}


def _window_row(label: str, w: pd.DataFrame) -> dict:
    from .verdict import summarize

    s = summarize(w)
    row = {"label": label, "windows": s["windows"], "accuracy": s["accuracy"]}
    f1s = []
    for c in ("normal", "eclipse", "anomaly"):
        pc = s["per_class"][c]
        f1 = _f1(pc["precision"], pc["recall"])
        f1s.append(f1)
        row.update({f"{c}_precision": pc["precision"], f"{c}_recall": pc["recall"], f"{c}_f1": f1})
    row["macro_f1"] = round(float(np.mean(f1s)), 3)
    row["eclipse_called_anomaly"] = s["eclipse_flagged_as_anomaly"]
    row["normal_called_anomaly"] = s["normal_flagged_as_anomaly"]
    return row


def build_report(cfg: Config, write: bool = True) -> dict[str, pd.DataFrame]:
    from .benchmark import score
    from .faults import annotate
    from .ml import build_features, combine_with_rules, events_from_scores
    from .ml_benchmark import load_models
    from .verdict import predict_windows

    d = cfg.processed_dir / "injected"
    truth = pd.read_parquet(d / "truth.parquet")
    test = truth[truth["split"] == "test"].copy()
    for c in ("accepted", "channels"):
        test[c] = test[c].fillna("")
    ids = set(test["run_id"])
    inj = pd.read_parquet(d / "telemetry.parquet")
    inj = inj[inj["run_id"].isin(ids)].reset_index(drop=True)
    frame = inj.assign(orbit_id=inj["run_id"])
    rule_ev = annotate(pd.read_parquet(d / "rule_events.parquet"), cfg)
    rule_ev = rule_ev[rule_ev["orbit_id"].isin(ids)]
    win = pd.read_parquet(cfg.processed_dir / "scorecard" / "windows.parquet")
    truth_w = win[win["mode"] == "rules"][["run_id", "window", "truth", "scenario"]]

    def windows_for(ev: pd.DataFrame) -> pd.DataFrame:
        pred = predict_windows(frame, ev, 300)
        return truth_w.merge(pred, on=["run_id", "window"], how="inner")

    # ---- run level, straight from the ML benchmark (thresholds chosen on the training runs)
    comp = pd.read_csv(cfg.processed_dir / "ml" / "comparison.csv")
    runs = pd.DataFrame([_run_row(r.detector, r.mode, r._asdict()) for r in comp.itertuples()])

    # ---- window level for every detector
    models = load_models(cfg)
    F = build_features(inj)
    wrows = [_window_row(DETECTOR_NAMES["rules"], windows_for(rule_ev))]
    for name, det in models.items():
        s, top = det.score(F, inj["run_id"].to_numpy())
        sa = det.standalone
        ev_sa = events_from_scores(frame, s, top, sa["threshold"], name, sa["min_duration_s"])
        ev_sa["fault_title"] = "Unusual readings (ML model)"
        wrows.append(_window_row(DETECTOR_NAMES[name], windows_for(ev_sa)))
        ml_h = events_from_scores(frame, s, top, det.threshold, name, det.hybrid_min_duration_s)
        ml_h["fault_title"] = "Unusual readings (ML model)"
        ev_h = combine_with_rules(rule_ev, ml_h)
        wrows.append(_window_row(DETECTOR_NAMES[name] + " + rules", windows_for(ev_h)))
    windows = pd.DataFrame(wrows)

    # ---- ablation: what each part adds
    physics = rule_ev[rule_ev["rule_id"] != "band"]
    _, s_phys = score(physics, test, inj)
    _, s_rules = score(rule_ev, test, inj)
    hyb = comp[(comp["detector"] == (cfg.get("ml", {}) or {}).get("detector", "virtual")) & (comp["mode"] == "hybrid")]
    lat_p = cfg.processed_dir / "live" / "latency_summary.json"
    lat = json.loads(lat_p.read_text()) if lat_p.exists() else {}
    ab = [
        {"step": "1. Physics rules only", "what": "10 rules about how the hardware behaves (no learned ranges)",
         **{k: s_phys[k] for k in ("recall", "precision", "benign_false_alarm_rate", "median_delay_min")}},
        {"step": "2. + normal-range rule", "what": "readings outside the ranges learned per satellite and sun/shadow",
         **{k: s_rules[k] for k in ("recall", "precision", "benign_false_alarm_rate", "median_delay_min")}},
    ]
    if len(hyb):
        h = hyb.iloc[0]
        ab.append({"step": "3. + ML (virtual sensors)", "what": "ML alarms only where no rule fired",
                   "recall": h["recall"], "precision": h["precision"],
                   "benign_false_alarm_rate": h["benign_false_alarm_rate"], "median_delay_min": h["median_delay_min"]})
    if lat:
        ab.append({"step": "4. Live, data so far only", "what": "rules on the data received so far, confirmed alarms",
                   "recall": lat["caught_live"], "precision": None,
                   "benign_false_alarm_rate": lat.get("benign_runs_with_alarm"),
                   "median_delay_min": lat["median_time_to_alarm_min"]})
    ablation = pd.DataFrame(ab)
    ablation["f1"] = [_f1(p, r) if p is not None and not pd.isna(p) else None
                      for p, r in zip(ablation["precision"], ablation["recall"])]

    # ---- per rule
    t_of = {rid: g["t_min"].to_numpy() for rid, g in inj.groupby("run_id", sort=False)}
    tr_by = test.set_index("run_id")
    rows = []
    for rid, g in rule_ev[rule_ev["severity"].isin(["warning", "critical"])].groupby("rule_id"):
        inside = harmless = 0
        for e in g.itertuples():
            tr = tr_by.loc[e.orbit_id]
            t = t_of[e.orbit_id]
            if isinstance(tr.fault_type, str) and tr.fault_type:
                if e.start_t_min <= t[tr.end_idx] + 10 and e.end_t_min >= t[tr.start_idx]:
                    inside += 1
            else:
                harmless += 1
        rows.append({"rule_id": rid, "alarms": len(g), "inside_a_fault": inside,
                     "share_inside_fault": round(inside / len(g), 3), "on_harmless_runs": harmless})
    rules = pd.DataFrame(rows).sort_values("alarms", ascending=False)

    out = {"model_runs": runs, "model_windows": windows, "ablation": ablation, "rules": rules}
    if write:
        rd = cfg.processed_dir / "report"
        rd.mkdir(parents=True, exist_ok=True)
        for k, v in out.items():
            v.to_csv(rd / f"{k}.csv", index=False)
    return out
