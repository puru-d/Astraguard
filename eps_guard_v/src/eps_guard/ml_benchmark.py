"""Train, tune and compare ML detectors against the rule engine (Phase 4).

Protocol (same held-out captures as the Phase 3 rule benchmark):
1. Fit each detector on the *clean train captures* (real telemetry, no injections).
2. Tune (calibration quantile x minimum duration) on the *train* injected runs: maximise
   recall subject to benign false-alarm rate <= ``max_benign_fa`` and precision >=
   ``min_precision``. Done separately for standalone and hybrid (rules + ML) use.
3. Report on the *test* injected runs, which were never used for fitting or tuning.
4. Sanity check on the real captures: events on normal captures (false-alarm proxy) and
   the known RAAVANA / UGUISU +Y faults.
"""

from __future__ import annotations

import itertools
import json
import pickle
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .benchmark import by_scenario, score
from .config import Config, load_config
from .evaluate import false_alarm_report, known_fault_report
from .inject import SUBTLE
from .ml import DETECTORS, build_features, combine_with_rules, events_from_scores
from .pipeline import load_events, load_processed

GRID = {"q": [0.99, 0.995, 0.999], "min_duration_s": [120, 300, 600]}


@dataclass
class MLBenchmark:
    comparison: pd.DataFrame        # test metrics per detector x mode
    scenario_recall: pd.DataFrame   # test recall per scenario x detector/mode
    tuning: pd.DataFrame            # train grid results
    real: pd.DataFrame              # real-data check per detector
    real_events: pd.DataFrame       # ML events on real telemetry (chosen settings)


def _metrics(events, truth, tel, match_type) -> tuple[dict, pd.DataFrame]:
    res, s = score(events, truth, tel, match_type=match_type)
    sub = res[res["scenario"].isin(SUBTLE)]
    s["recall_subtle"] = round(float(sub["detected"].mean()), 3) if len(sub) else np.nan
    return s, res


def _pick(rows: pd.DataFrame, max_fa: float, min_prec: float) -> pd.Series:
    ok = rows[(rows["benign_false_alarm_rate"] <= max_fa) & (rows["precision"] >= min_prec)]
    if ok.empty:
        return rows.sort_values(["benign_false_alarm_rate", "recall"], ascending=[True, False]).iloc[0]
    return ok.sort_values(["recall", "median_delay_min"], ascending=[False, True]).iloc[0]


def run(cfg: Config | None = None, detectors: list[str] | None = None, max_benign_fa: float = 0.05,
        min_precision: float = 0.9, write: bool = True, verbose: bool = True,
        causal: bool = False, output_dir=None) -> MLBenchmark:
    cfg = cfg or load_config()
    say = print if verbose else (lambda *a, **k: None)
    d = cfg.processed_dir / "injected"
    split = json.loads((d / "split.json").read_text())
    inj = pd.read_parquet(d / "telemetry.parquet")
    truth = pd.read_parquet(d / "truth.parquet")
    rule_ev = pd.read_parquet(d / "rule_events.parquet")
    tel, _ = load_processed(cfg)

    clean = tel[tel["orbit_id"].isin(split["train"])].reset_index(drop=True)
    sets = {}
    for name in ("train", "test"):
        tr = truth[truth["split"] == name]
        x = inj[inj["run_id"].isin(set(tr["run_id"]))].reset_index(drop=True)
        sets[name] = (tr, x, build_features(x, causal=causal))
    F_clean = build_features(clean, causal=causal)
    F_real = build_features(tel, causal=causal)

    tuning, comparison, scen_cols, real_rows, real_events = [], [], {}, [], []
    # Rules alone, for reference.
    for name in ("train", "test"):
        tr, x, _ = sets[name]
        s, res = _metrics(rule_ev[rule_ev["orbit_id"].isin(set(tr["run_id"]))], tr, x, True)
        if name == "test":
            comparison.append({"detector": "rules", "mode": "rules", **s})
            scen_cols["rules"] = by_scenario(res).set_index("scenario")["recall"]

    models = {}
    for det_name in detectors or list(DETECTORS):
        say(f"[{det_name}] fitting on {len(clean):,} clean samples…")
        det = DETECTORS[det_name]().fit(F_clean, clean["orbit_id"].to_numpy())
        scores = {n: det.score(F, x["run_id"].to_numpy()) for n, (_, x, F) in sets.items()}
        chosen = {}
        for mode in ("standalone", "hybrid"):
            rows = []
            for q, md in itertools.product(GRID["q"], GRID["min_duration_s"]):
                thr = det.calibrate(None, q) if det_name == "virtual" else det.calibrate(
                    F_clean, q, clean["orbit_id"].to_numpy())
                tr, x, _ = sets["train"]
                ev = events_from_scores(x.assign(orbit_id=x["run_id"]), *scores["train"], thr, det_name, md)
                if mode == "hybrid":
                    ev = combine_with_rules(rule_ev[rule_ev["orbit_id"].isin(set(tr["run_id"]))], ev)
                s, _ = _metrics(ev, tr, x, match_type=(mode == "hybrid"))
                rows.append({"detector": det_name, "mode": mode, "q": q, "min_duration_s": md,
                             "threshold": thr, **s})
            rows = pd.DataFrame(rows)
            tuning.append(rows)
            best = _pick(rows, max_benign_fa, min_precision)
            chosen[mode] = best
            # Test evaluation with the chosen setting.
            tr, x, _ = sets["test"]
            ev = events_from_scores(x.assign(orbit_id=x["run_id"]), *scores["test"], best["threshold"], det_name,
                                    best["min_duration_s"])
            if mode == "hybrid":
                ev = combine_with_rules(rule_ev[rule_ev["orbit_id"].isin(set(tr["run_id"]))], ev)
            s, res = _metrics(ev, tr, x, match_type=(mode == "hybrid"))
            comparison.append({"detector": det_name, "mode": mode, "q": best["q"],
                               "min_duration_s": best["min_duration_s"], **s})
            scen_cols[f"{det_name}/{mode}"] = by_scenario(res).set_index("scenario")["recall"]
            say(f"  {mode:10s} q={best['q']} md={best['min_duration_s']:.0f} -> test recall {s['recall']}, "
                f"subtle {s['recall_subtle']}, benign FA {s['benign_false_alarm_rate']}, precision {s['precision']}")

        # Real-data check, for both the standalone and the hybrid setting.
        status = tel.groupby("orbit_id")[["is_ground_test"]].first()
        suspect = set(cfg.get("suspect_orbits", {}))
        n_normal = tel.loc[~tel["is_ground_test"] & ~tel["orbit_id"].isin(suspect), "orbit_id"].nunique()
        real_rules = load_events(cfg)
        s_real, top_real = det.score(F_real, tel["orbit_id"].to_numpy())
        for mode in ("standalone", "hybrid"):
            best = chosen[mode]
            ev_real = events_from_scores(tel, s_real, top_real, float(best["threshold"]), det_name,
                                         best["min_duration_s"])
            ev_real["capture_status"] = [
                "ground_test" if status.loc[o, "is_ground_test"] else ("suspect" if o in suspect else "normal")
                for o in ev_real["orbit_id"]]
            if mode == "hybrid":
                # only the ML events the hybrid would add on top of the rules
                rules_cols = real_rules[[c for c in real_rules.columns if c in ev_real.columns]]
                merged = combine_with_rules(rules_cols, ev_real)
                ev_real = merged[merged["rule_id"] == f"ml_{det_name}"]
            kf = known_fault_report(tel, ev_real, cfg, require_type=False)
            fa = false_alarm_report(tel, ev_real, cfg)
            real_rows.append({"detector": det_name, "mode": mode, "q": best["q"],
                              "min_duration_s": best["min_duration_s"],
                              "known_fault_captures_flagged": f"{int(kf['detected'].sum())}/{len(kf)}",
                              "ml_events_on_normal_captures": len(fa),
                              "normal_captures_with_ml_event": int(fa["orbit_id"].nunique())})
            real_events.append(ev_real.assign(mode=mode))
        det.threshold = float(chosen["hybrid"]["threshold"])
        det.hybrid_min_duration_s = float(chosen["hybrid"]["min_duration_s"])
        det.standalone = {"threshold": float(chosen["standalone"]["threshold"]),
                          "min_duration_s": float(chosen["standalone"]["min_duration_s"])}
        models[det_name] = det

    out = MLBenchmark(
        comparison=pd.DataFrame(comparison),
        scenario_recall=pd.DataFrame(scen_cols).round(3),
        tuning=pd.concat(tuning, ignore_index=True),
        real=pd.DataFrame(real_rows),
        real_events=pd.concat(real_events, ignore_index=True) if real_events else pd.DataFrame(),
    )
    if write:
        m = output_dir or cfg.processed_dir / "ml"
        m.mkdir(parents=True, exist_ok=True)
        out.comparison.to_csv(m / "comparison.csv", index=False)
        out.scenario_recall.to_csv(m / "scenario_recall.csv")
        out.tuning.to_csv(m / "tuning.csv", index=False)
        out.real.to_csv(m / "real_check.csv", index=False)
        out.real_events.to_parquet(m / "real_events.parquet", index=False)
        with open(m / "models.pkl", "wb") as fh:
            pickle.dump(models, fh)
    return out


def load_models(cfg: Config | None = None) -> dict:
    cfg = cfg or load_config()
    with open(cfg.processed_dir / "ml" / "models.pkl", "rb") as fh:
        return pickle.load(fh)
