"""End-to-end build: raw workbooks -> processed Parquet tables.

Outputs (in ``paths.processed_dir``):
  telemetry.parquet   clean, quality-masked values + readable derived columns
  raw.parquet         raw hex codes and the original (unmasked) engineering values
  orbits.parquet/csv  one row per capture
  thresholds_eda.csv  robust per-channel thresholds from healthy data (sunlit/eclipse)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config import Config, load_config
from .features import add_features
from .loader import load_all
from .quality import assess_quality
from .schema import CHANNELS
from .stats import robust_thresholds
from .summary import orbit_summary

KEY = ["orbit_id", "sample_idx"]


@dataclass
class BuildResult:
    telemetry: pd.DataFrame
    raw: pd.DataFrame
    orbits: pd.DataFrame
    thresholds: pd.DataFrame


def build(cfg: Config | None = None, write: bool = True) -> BuildResult:
    cfg = cfg or load_config()
    loaded, load_stats = load_all(cfg)

    raw_cols = [c for c in loaded.columns if c.startswith("raw_")]
    raw = loaded[["satellite", *KEY, *raw_cols, *CHANNELS]].rename(columns={c: f"orig_{c}" for c in CHANNELS})

    tel = assess_quality(loaded, cfg).drop(columns=raw_cols)
    tel = add_features(tel, cfg)
    orbits = orbit_summary(tel, cfg, load_stats)
    thresholds = robust_thresholds(tel, cfg)

    if write:
        out = cfg.processed_dir
        out.mkdir(parents=True, exist_ok=True)
        tel.to_parquet(out / "telemetry.parquet", index=False)
        raw.to_parquet(out / "raw.parquet", index=False)
        orbits.to_parquet(out / "orbits.parquet", index=False)
        orbits.to_csv(out / "orbits.csv", index=False)
        thresholds.to_csv(out / "thresholds_eda.csv", index=False)
        # CSV copies for opening in Excel / sharing (Parquet stays the source the code reads).
        tel.to_csv(out / "telemetry.csv", index=False)
        raw.to_csv(out / "raw.csv", index=False)
    return BuildResult(tel, raw, orbits, thresholds)


def load_processed(cfg: Config | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read (telemetry, orbits) from the processed directory."""
    cfg = cfg or load_config()
    d: Path = cfg.processed_dir
    return pd.read_parquet(d / "telemetry.parquet"), pd.read_parquet(d / "orbits.parquet")


def detect(cfg: Config | None = None, write: bool = True):
    """Run the rule engine on processed telemetry.

    Writes events.parquet/csv (one row per event, with fault title and subsystem),
    flags.parquet (one row per sample) and thresholds.csv (learned band limits).
    """
    from .faults import annotate
    from .rules import run_rules

    cfg = cfg or load_config()
    tel, _ = load_processed(cfg)
    res = run_rules(tel, cfg)
    res.events = add_ml_events(tel, res.events, cfg)
    res.events = annotate(res.events, cfg)
    if write:
        d = cfg.processed_dir
        res.events.to_parquet(d / "events.parquet", index=False)
        res.events.to_csv(d / "events.csv", index=False)
        res.flags.to_parquet(d / "flags.parquet", index=False)
        res.thresholds.to_csv(d / "thresholds.csv", index=False)
        build_incident_files(cfg, events=res.events, telemetry=tel)
    return res


def build_incident_files(cfg: Config | None = None, events: pd.DataFrame | None = None,
                         telemetry: pd.DataFrame | None = None) -> list:
    """Group events into diagnosed incidents and write incidents.parquet / .jsonl.

    If the Phase 3 benchmark exists, also scores the diagnoses against injected ground
    truth (held-out test runs) and writes diagnosis_validation.json.
    """
    import json

    from .incidents import build_incidents, diagnosis_accuracy, to_frame, write_jsonl

    cfg = cfg or load_config()
    tel, orbits = load_processed(cfg)
    tel = telemetry if telemetry is not None else tel
    events = events if events is not None else load_events(cfg)
    raw = pd.read_parquet(cfg.processed_dir / "raw.parquet")
    incs = build_incidents(events, tel, cfg, history=events, orbits=orbits, raw=raw)
    d = cfg.processed_dir / "incidents"
    d.mkdir(parents=True, exist_ok=True)
    to_frame(incs).to_parquet(d / "incidents.parquet", index=False)
    write_jsonl(incs, d / "incidents.jsonl")

    inj = cfg.processed_dir / "injected"
    if (inj / "rule_events.parquet").exists():
        truth = pd.read_parquet(inj / "truth.parquet")
        test = truth[truth["split"] == "test"]
        ids = set(test["run_id"])
        itel = pd.read_parquet(inj / "telemetry.parquet")
        iev = pd.read_parquet(inj / "rule_events.parquet")
        val_incs = build_incidents(iev[iev["orbit_id"].isin(ids)], itel[itel["run_id"].isin(ids)], cfg)
        res, summary = diagnosis_accuracy(val_incs, test)
        res.to_csv(d / "diagnosis_validation.csv", index=False)
        (d / "diagnosis_validation.json").write_text(json.dumps(summary, indent=2))
    return incs


@dataclass
class InjectionResult:
    telemetry: pd.DataFrame      # injected runs (both splits), processed, with labels
    truth: pd.DataFrame          # one row per run
    events: pd.DataFrame         # rule events on the injected runs
    results: pd.DataFrame        # per-run scoring (test split)
    summary: dict                # headline metrics (test split)
    by_scenario: pd.DataFrame    # per-scenario metrics (test split)
    split: dict                  # {"train": [...], "test": [...]}


def benchmark_rules(cfg: Config | None = None, per_capture: int = 2, seed: int = 0,
                    test_frac: float = 0.4, write: bool = True) -> InjectionResult:
    """Inject faults into held-out captures and score the rule engine.

    Thresholds are learned *without* the held-out captures, so recall is measured on data
    the thresholds have never seen. Train-split runs are generated too (for Phase 4 ML).
    """
    import json

    from .benchmark import by_scenario, score
    from .inject import build_injected, clean_pool, split_pool
    from .rules import run_rules
    from .thresholds import learn_thresholds

    cfg = cfg or load_config()
    tel, orbits = load_processed(cfg)
    events = load_events(cfg)
    if events is None:
        events = detect(cfg).events
    train_ids, test_ids = split_pool(clean_pool(tel, orbits, events, cfg), test_frac, seed=7 + seed)
    thr = learn_thresholds(tel[~tel["orbit_id"].isin(test_ids)], cfg)

    inj_test, truth_test = build_injected(tel, cfg, test_ids, "test", per_capture, seed=seed)
    inj_train, truth_train = build_injected(tel, cfg, train_ids, "train", per_capture, seed=seed + 1000)
    inj = pd.concat([inj_test, inj_train], ignore_index=True)
    truth = pd.concat([truth_test, truth_train], ignore_index=True)

    ev = run_rules(inj, cfg, thresholds=thr).events
    results, summary = score(ev, truth_test, inj_test)
    table = by_scenario(results)
    split = {"train": train_ids, "test": test_ids}

    if write:
        d = cfg.processed_dir / "injected"
        d.mkdir(parents=True, exist_ok=True)
        inj.to_parquet(d / "telemetry.parquet", index=False)
        truth.to_parquet(d / "truth.parquet", index=False)
        ev.to_parquet(d / "rule_events.parquet", index=False)
        thr.to_csv(d / "thresholds_train.csv", index=False)
        results.to_csv(d / "rule_results.csv", index=False)
        table.to_csv(d / "rule_by_scenario.csv", index=False)
        (d / "split.json").write_text(json.dumps(split, indent=2))
        (d / "rule_summary.json").write_text(json.dumps(summary, indent=2))
    return InjectionResult(inj, truth, ev, results, summary, table, split)


def tune_band(cfg: Config | None = None, grid: dict | None = None) -> pd.DataFrame:
    """Grid-search the generic band rule on the *train* injected runs.

    Reports, per setting: train recall (all faults and subtle ones), benign false-alarm
    rate, and band alarms on the real normal captures. Pick on train, confirm on test with
    ``benchmark_rules``. Requires a previous ``benchmark_rules`` run.
    """
    import itertools
    import json

    from .benchmark import score
    from .evaluate import summary as real_summary
    from .inject import SUBTLE
    from .rules import run_rules
    from .thresholds import learn_thresholds

    cfg = cfg or load_config()
    d = cfg.processed_dir / "injected"
    split = json.loads((d / "split.json").read_text())
    inj = pd.read_parquet(d / "telemetry.parquet")
    truth = pd.read_parquet(d / "truth.parquet")
    tr_truth = truth[truth["split"] == "train"]
    tr_inj = inj[inj["run_id"].isin(set(tr_truth["run_id"]))]
    tel, _ = load_processed(cfg)
    train_tel = tel[~tel["orbit_id"].isin(split["test"])]
    grid = grid or {"k": [3.0, 4.0, 5.0], "quantile_margin": [0.0, 0.05, 0.1], "min_duration_s": [60, 120]}
    rows = []
    for values in itertools.product(*grid.values()):
        params = dict(zip(grid, values))
        thr = learn_thresholds(train_tel, cfg, **params)
        ev = run_rules(tr_inj, cfg, thresholds=thr, **params).events
        res, s = score(ev, tr_truth, tr_inj)
        real = real_summary(tel, run_rules(tel, cfg, **params).events, cfg)
        subtle = res[res["scenario"].isin(SUBTLE)]
        rows.append({**params, "train_recall": s["recall"],
                     "train_recall_subtle": round(float(subtle["detected"].mean()), 3),
                     "train_precision": s["precision"], "benign_false_alarm_rate": s["benign_false_alarm_rate"],
                     "real_band_events_per_capture": real["band_events_per_capture"]})
    out = pd.DataFrame(rows)
    out.to_csv(d / "band_tuning.csv", index=False)
    return out


def add_ml_events(tel: pd.DataFrame, rule_events: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Hybrid detection: add the configured ML detector's events where no rule fired.

    Uses the model saved by ``eps-guard ml`` (trained on clean train captures, threshold
    and minimum duration tuned for hybrid use). Returns the rule events unchanged if ML is
    disabled or no model has been trained yet.
    """
    mcfg = cfg.get("ml", {}) or {}
    path = cfg.processed_dir / "ml" / "models.pkl"
    if not mcfg.get("enabled") or not path.exists():
        return rule_events
    from .ml import build_features, combine_with_rules, events_from_scores
    from .ml_benchmark import load_models

    det = load_models(cfg).get(mcfg.get("detector", "virtual"))
    if det is None:
        return rule_events
    s, top = det.score(build_features(tel), tel["orbit_id"].to_numpy())
    ml = events_from_scores(tel, s, top, det.threshold, det.name, det.hybrid_min_duration_s)
    status = {o: st for o, st in zip(rule_events["orbit_id"], rule_events["capture_status"])}
    suspect = set(cfg.get("suspect_orbits", {}))
    ground = set(tel.loc[tel["is_ground_test"], "orbit_id"])
    ml["capture_status"] = [status.get(o) or ("ground_test" if o in ground else "suspect" if o in suspect
                                              else "normal") for o in ml["orbit_id"]]
    ml["message"] = "Virtual-sensor model: " + ml["message"]
    return combine_with_rules(rule_events, ml)


def load_events(cfg: Config | None = None) -> pd.DataFrame | None:
    cfg = cfg or load_config()
    p = cfg.processed_dir / "events.parquet"
    return pd.read_parquet(p) if p.exists() else None
