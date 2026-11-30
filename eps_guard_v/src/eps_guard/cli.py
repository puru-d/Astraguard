"""Command line entry point.

  eps-guard build              raw workbooks -> processed tables
  eps-guard detect             run the rule engine -> events / per-sample flags
  eps-guard evaluate [--sweep] weak-label recall, false-alarm proxy, threshold sweep
  eps-guard inject [--tune]    fault-injection benchmark on held-out captures
  eps-guard ml                 train/tune/compare ML detectors (needs `inject` first)
  eps-guard incidents          diagnosed incidents + evidence packages (also run by detect)
  eps-guard kb                 build the knowledge index and evaluate retrieval
  eps-guard scorecard          5-minute window verdicts (normal / eclipse / anomaly) + scores
  eps-guard live [--step 60]   replay test runs as live data and measure time-to-alarm
  eps-guard report             metrics for presenting: per-model run/window scores, ablation, per rule
  eps-guard advise [--incident ID|--all] [--mode auto|llm|offline]
                               suggested fix with cited sources (Claude or offline)
"""

from __future__ import annotations

import argparse
import time

import pandas as pd

from .config import load_config
from .pipeline import build, detect, load_processed


def _print_build(res, cfg, t0: float) -> None:
    tel, orbits = res.telemetry, res.orbits
    print(f"Built in {time.time() - t0:.1f}s -> {cfg.processed_dir}")
    print(f"  telemetry: {len(tel):,} rows x {tel.shape[1]} cols, {orbits.shape[0]} captures")
    print("  quality flags: " + ", ".join(f"{k}={v}" for k, v in tel["quality_flag"].value_counts().items()))
    flagged = orbits[(orbits["pct_valid"] < 99) | orbits["suspect_reason"].notna() | orbits["is_ground_test"]]
    if len(flagged):
        cols = ["orbit_id", "n_samples", "eclipse_frac", "pct_valid", "suspect_reason"]
        print("  captures needing attention:")
        print(flagged[cols].to_string(index=False))


def _print_detect(res, cfg, t0: float) -> None:
    from .evaluate import summary

    ev = res.events
    print(f"Rules ran in {time.time() - t0:.1f}s -> {len(ev)} events")
    with pd.option_context("display.width", 200, "display.max_colwidth", 90):
        print(pd.crosstab(ev["fault_type"], ev["capture_status"]).to_string())
        tel, _ = load_processed(cfg)
        print("evaluation:", summary(tel, ev, cfg))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eps-guard", description="CubeSat EPS anomaly toolkit")
    parser.add_argument("--config", default=None, help="path to eps.yaml")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build", help="process raw workbooks into Parquet tables")
    sub.add_parser("detect", help="run the rule engine on the processed telemetry")
    ev = sub.add_parser("evaluate", help="evaluate the rule engine against known faults")
    ev.add_argument("--sweep", action="store_true", help="sweep band-rule settings")
    inj = sub.add_parser("inject", help="inject synthetic faults and score the rule engine")
    inj.add_argument("--per-capture", type=int, default=2, help="placements per scenario and capture")
    inj.add_argument("--seed", type=int, default=0)
    inj.add_argument("--tune", action="store_true", help="also grid-search band settings on train runs")
    sub.add_parser("ml", help="train, tune and benchmark ML detectors against the rules")
    sub.add_parser("incidents", help="group events into diagnosed incidents with evidence")
    sub.add_parser("kb", help="build the knowledge index and evaluate retrieval on the incidents")
    sub.add_parser("scorecard", help="score normal / eclipse-related / anomaly verdicts per 5-min window")
    lv = sub.add_parser("live", help="replay held-out test runs as live data and measure time-to-alarm")
    lv.add_argument("--step", type=float, default=60, help="seconds of new data per update")
    sub.add_parser("report", help="per-model run/window metrics, ablation and per-rule results")
    adv = sub.add_parser("advise", help="generate a suggested fix for incidents")
    adv.add_argument("--incident", help="incident id, e.g. INC0002 (default: all normal warning+ incidents)")
    adv.add_argument("--all", action="store_true", help="every incident, including suspect/ground-test/info")
    adv.add_argument("--mode", choices=["auto", "llm", "gemini", "offline"], default="auto",
                     help="llm = Claude; gemini = Google AI Studio; auto = whichever key is set, else offline")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    t0 = time.time()
    if args.cmd == "build":
        _print_build(build(cfg), cfg, t0)
    elif args.cmd == "detect":
        _print_detect(detect(cfg), cfg, t0)
    elif args.cmd == "evaluate":
        from .evaluate import false_alarm_report, known_fault_report, summary, sweep
        from .rules import run_rules

        tel, _ = load_processed(cfg)
        res = run_rules(tel, cfg)
        with pd.option_context("display.width", 200, "display.max_colwidth", 90, "display.max_columns", 20):
            print("Known faults (weak labels):")
            print(known_fault_report(tel, res.events, cfg).to_string(index=False))
            fa = false_alarm_report(tel, res.events, cfg)
            print("\nEvents on normal captures outside known-fault channels:")
            print(fa[["orbit_id", "rule_id", "channel", "severity", "duration_s", "message"]].to_string(index=False))
            print("\nSummary:", summary(tel, res.events, cfg))
            if args.sweep:
                table = sweep(tel, cfg)
                out = cfg.processed_dir / "rules_sweep.csv"
                table.to_csv(out, index=False)
                print(f"\nBand-rule sweep ({len(table)} settings) -> {out}")
                print(table.to_string(index=False))
    elif args.cmd == "inject":
        from .pipeline import benchmark_rules, tune_band

        r = benchmark_rules(cfg, per_capture=args.per_capture, seed=args.seed)
        n = r.truth.groupby("split").size().to_dict()
        print(f"Injected {n} runs into {len(r.split['test'])} test / {len(r.split['train'])} train captures "
              f"in {time.time() - t0:.0f}s -> {cfg.processed_dir / 'injected'}")
        with pd.option_context("display.width", 200, "display.max_columns", 20):
            print("Rule engine on held-out test runs:", r.summary)
            print(r.by_scenario.to_string(index=False))
            if args.tune:
                print("\nBand tuning on train runs:")
                print(tune_band(cfg).to_string(index=False))
    elif args.cmd == "ml":
        from .ml_benchmark import run

        b = run(cfg)
        cols = ["detector", "mode", "q", "min_duration_s", "recall", "recall_subtle", "attribution_acc",
                "precision", "benign_false_alarm_rate", "median_delay_min"]
        with pd.option_context("display.width", 200, "display.max_columns", 20):
            print("\nHeld-out test runs:")
            print(b.comparison[cols].to_string(index=False))
            print("\nRecall per scenario:")
            print(b.scenario_recall.to_string())
            print("\nReal captures:")
            print(b.real.to_string(index=False))
        res = detect(cfg)
        n_ml = int(res.events["rule_id"].str.startswith("ml_").sum())
        print(f"\nRe-ran detection with ML enabled={cfg.get('ml', {}).get('enabled')}: {n_ml} ML events added")
    elif args.cmd == "incidents":
        import json

        from .pipeline import build_incident_files

        incs = build_incident_files(cfg)
        print(f"{len(incs)} incidents -> {cfg.processed_dir / 'incidents'}")
        for i in incs:
            if i.capture_status == "normal" and i.severity != "info":
                print(f"  {i.incident_id} [{i.severity}] {i.summary}")
        v = cfg.processed_dir / "incidents" / "diagnosis_validation.json"
        if v.exists():
            print("Diagnosis vs injected ground truth (test runs):", json.loads(v.read_text()))
    elif args.cmd == "kb":
        import json
        from collections import Counter

        from .advisor import load_incidents
        from .kb import build_index, retrieval_eval

        r = build_index(cfg)
        print(f"{len(r.passages)} passages: {dict(Counter(p.kind for p in r.passages))}")
        ev = retrieval_eval(r, load_incidents(cfg))
        (cfg.processed_dir / "kb" / "retrieval_eval.json").write_text(json.dumps(ev, indent=2))
        print({k: v for k, v in ev.items() if k != "rows"})
    elif args.cmd == "scorecard":
        from .verdict import build_scorecard

        sc = build_scorecard(cfg)
        print(f"{sc['test_runs']} held-out test runs, {sc['window_s'] // 60}-minute windows")
        for mode, m in sc["modes"].items():
            print(f"\n[{mode}] windows {m['windows']:,}  accuracy {m['accuracy']:.1%}  "
                  f"(clear faults {m['clear_faults_only']['accuracy']:.1%})")
            print(f"  eclipse windows flagged as anomaly: {m['eclipse_flagged_as_anomaly']:.2%}")
            print(f"  normal windows flagged as anomaly:  {m['normal_flagged_as_anomaly']:.2%}")
            print(f"  anomaly verdicts that were real:    {m['per_class']['anomaly']['precision']:.1%}")
            print(f"  anomaly windows caught:             {m['per_class']['anomaly']['recall']:.1%} "
                  f"(clear faults {m['clear_faults_only']['anomaly_recall']:.1%})")
            print("  confusion (rows = truth, columns = verdict):")
            print(pd.DataFrame(m["confusion"]).T.to_string().replace("\n", "\n    ").join(["    ", ""]))
    elif args.cmd == "live":
        from .live import latency_benchmark

        def _p(i, n):
            if i % 25 == 0 or i == n:
                print(f"  {i}/{n} runs replayed", flush=True)

        latency_benchmark(cfg, step_s=args.step, progress=_p)
        d = cfg.processed_dir / "live"
        print((d / "latency_summary.json").read_text())
        print(pd.read_csv(d / "latency_by_scenario.csv").to_string(index=False))
    elif args.cmd == "report":
        from .report import build_report

        out = build_report(cfg)
        for k, v in out.items():
            print(f"== {k} ({len(v)} rows) -> {cfg.processed_dir / 'report' / (k + '.csv')}")
    elif args.cmd == "advise":
        from .advisor import advise, auto_writer, gemini_status, llm_status, load_incidents
        from .kb import build_index

        ok, why = llm_status()
        g_ok, g_why = gemini_status()
        print(f"Claude available: {ok} ({why})")
        print(f"Gemini available: {g_ok} ({g_why})")
        print(f"auto uses: {auto_writer(cfg)[0]}")
        r = build_index(cfg)
        incs = load_incidents(cfg)
        if args.incident:
            incs = [i for i in incs if i["incident_id"] == args.incident]
        elif not args.all:
            incs = [i for i in incs if i["capture_status"] == "normal" and i["severity"] != "info"]
        for inc in incs:
            try:
                out = advise(inc, cfg, mode=args.mode, retriever=r)
            except RuntimeError as e:
                print(f"{inc['incident_id']}: failed - {e}")
                continue
            sol = out["solution"]
            print(f"\n[{out['mode']}] {inc['incident_id']} {sol['headline']}")
            for c in sol["root_causes"][:2]:
                print(f"   cause ({c['likelihood']}): {c['cause']}  {' '.join('[' + x + ']' for x in c['citations'])}")
            for a in sol["immediate_actions"][:3]:
                print(f"   action ({a['risk']} risk): {a['action']}")
            if out["citation_check"]["unknown_citations_removed"]:
                print("   removed unknown citations:", out["citation_check"]["unknown_citations_removed"])
        print(f"\nSaved to {cfg.processed_dir / 'solutions'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
