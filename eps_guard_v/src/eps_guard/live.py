"""Live detection: replay a recording as if it were arriving now.

At every step (default one minute of new data) the detectors see only the readings received
so far: data cleaning, sunlit/eclipse labelling and the rules are all re-run on that prefix,
so nothing can peek into the future.

A problem goes through two states:

* **watching**  the condition is present but has not yet lasted the rule's minimum time
                ("possible problem, waiting for confirmation"),
* **alarm**     the condition has been confirmed: it lasted the rule's minimum time *and* at
                least ``confirm_samples`` consecutive readings, so a single glitch never alarms.

Live mode uses the rules only. The normal ranges were learned beforehand from training
recordings and are passed in fixed.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import Config
from .faults import annotate
from .features import add_features
from .inject import META
from .quality import assess_quality
from .rules import SEVERITY_RANK, run_rules
from .schema import CHANNELS

CONFIRM_SAMPLES = 2
CLEAR_STEPS = 3          # updates without the alarm before a fix counts as confirmed


@dataclass
class LiveResult:
    run_id: str
    base: pd.DataFrame                  # channels only, as they would arrive
    step_s: float
    steps: pd.DataFrame                 # one row per update: time, status, what is active / watched
    alarms: pd.DataFrame                # alarm log: when each alarm was raised
    events_by_step: list[pd.DataFrame]  # confirmed events visible at each step (for charts)
    truth: dict | None = None
    summary: dict = field(default_factory=dict)
    fix: dict | None = None


def _base(frame: pd.DataFrame) -> pd.DataFrame:
    cols = [c for c in META + CHANNELS if c in frame.columns]
    base = frame.sort_values("sample_idx")[cols].reset_index(drop=True)
    if "t_min" not in base:
        base["t_min"] = base["t_rel_s"] / 60
    return base


def _no_wait_cfg(cfg: Config) -> Config:
    """Same rules with every minimum duration set to zero: shows conditions before confirmation."""
    data = copy.deepcopy(cfg.data)
    for r in data["rules"].values():
        if isinstance(r, dict) and "min_duration_s" in r:
            r["min_duration_s"] = 0
    return Config(data, cfg.root)


def prefix_frame(base: pd.DataFrame, n: int, cfg: Config) -> pd.DataFrame:
    """Process the first ``n`` readings exactly as the batch pipeline would, without future data."""
    return add_features(assess_quality(base.iloc[:n].copy(), cfg), cfg)


def _needed_s(cfg: Config, rule_id: str) -> float:
    r = cfg["rules"].get(rule_id, {})
    return float(r.get("min_duration_s", 0)) if isinstance(r, dict) else 0.0


def replay(cfg: Config, frame: pd.DataFrame, thresholds: pd.DataFrame, *, step_s: float = 60,
           confirm_samples: int = CONFIRM_SAMPLES, watch: bool = True, truth: dict | None = None,
           stop_after_alarm_from_min: float | None = None, fix: dict | None = None,
           clear_steps: int = CLEAR_STEPS, latch: bool = False, resume: LiveResult | None = None,
           resume_before_min: float | None = None) -> LiveResult:
    """Replay ``frame`` step by step. ``truth`` (inserted fault) is only used for the summary.

    ``stop_after_alarm_from_min``: stop early once an alarm is raised at or after this time
    (used by the benchmark, which only needs the first alarm after the fault starts).

    ``fix``: a response applied at ``fix["t_min"]`` (the data in ``frame`` must already include
    its effect, see ``response.apply_fix``). ``fix["mode"]`` is ``resolved`` (the fix should
    work), ``failed`` (it does not) or ``mitigated`` (hardware fault, cannot be repaired). After
    the fix the state is *recovering* until the alarm has been absent for ``clear_steps``
    updates (*resolved*); an alarm still present after that many updates means *escalate*.

    ``latch``: a raised alarm stays up until a response (or for good when there is none), as in
    a control room where an alarm must be handled. With a ``fix`` it always stays up until then.

    ``resume`` / ``resume_before_min``: reuse the updates of an earlier replay of the same data
    before that minute (the data before a fix is unchanged), so only the rest is computed.
    """
    base = _base(frame)
    run_id = str(base["orbit_id"].iat[0])
    t = base["t_rel_s"].to_numpy(float)
    period = float(np.nanmedian(np.diff(t))) if len(t) > 1 else 10.0
    nowait = _no_wait_cfg(cfg) if watch else None
    ends = list(np.arange(step_s, t.max() + step_s, step_s))
    rows, alarm_log, ev_steps = [], [], []
    active_prev: set = set()
    fix_logged, after_fix, clear_run = False, 0, 0
    resolved_min = escalated_min = None
    last_alarm_txt = ""
    skip_until = -1.0
    if resume is not None and resume_before_min is not None and len(resume.steps) and "t_end" in resume.steps:
        keep = resume.steps[resume.steps["t_end"] / 60 < resume_before_min]
        if len(keep):
            rows = keep.to_dict("records")
            ev_steps = list(resume.events_by_step[: len(keep)])
            last_t = float(keep["t_min"].iat[-1])
            if len(resume.alarms):
                alarm_log = resume.alarms[(resume.alarms["raised_min"] <= last_t)
                                          & (resume.alarms["fault_type"] != "response")].to_dict("records")
            active_prev = set(map(tuple, keep["keys"].iat[-1]))
            raw = [r for r in keep["active_raw"] if r]
            last_alarm_txt = raw[-1] if raw else ""
            skip_until = float(keep["t_end"].iat[-1])
    for t_end in ends:
        if t_end <= skip_until:
            continue
        n = int(np.searchsorted(t, t_end, side="right"))
        if n < 3:
            continue
        g = prefix_frame(base, n, cfg)
        now_min = float(g["t_min"].iat[-1])
        ev = run_rules(g, cfg, thresholds=thresholds).events
        ev = annotate(ev, cfg) if len(ev) else ev
        alarms_ev = ev[(ev["severity"].map(SEVERITY_RANK) >= SEVERITY_RANK["warning"])
                       & (ev["n_samples"] >= confirm_samples)] if len(ev) else ev
        ev_steps.append(alarms_ev)
        recent = step_s / 60 + period / 60 + 0.01
        active = alarms_ev[alarms_ev["end_t_min"] >= now_min - recent] if len(alarms_ev) else alarms_ev
        keys = {(r.fault_type, r.channel) for r in active.itertuples()} if len(active) else set()
        for r in (active.itertuples() if len(active) else []):
            if (r.fault_type, r.channel) not in active_prev:
                alarm_log.append({"raised_min": round(now_min, 2), "fault": r.fault_title, "fault_type": r.fault_type,
                                  "channel": r.channel, "severity": r.severity, "started_min": r.start_t_min,
                                  "message": r.message})
        active_prev = keys

        watching = []
        if watch:
            cand = run_rules(g, nowait, thresholds=thresholds).events
            if len(cand):
                cand = annotate(cand, cfg)
                cand = cand[(cand["severity"].map(SEVERITY_RANK) >= SEVERITY_RANK["warning"])
                            & (cand["end_t_min"] >= now_min - recent)]
                for r in cand.itertuples():
                    if (r.fault_type, r.channel) in keys:
                        continue
                    seen = (now_min - r.start_t_min) * 60 + period
                    need = max(_needed_s(cfg, r.rule_id), confirm_samples * period)
                    watching.append(f"{r.fault_title} on {r.channel} ({seen:.0f} s of {need:.0f} s)")
        ill = str(g["illumination"].iat[-1])
        status = ("alarm" if keys else "watching" if watching else "eclipse" if ill == "eclipse" else "normal")
        active_txt = "; ".join(sorted({f"{r.fault_title} ({r.channel})" for r in active.itertuples()})) \
            if len(active) else ""
        if active_txt:
            last_alarm_txt = active_txt
        # A raised alarm stays up until someone responds, even if the symptom is not visible right
        # now (e.g. the overheating face has rotated out of the Sun).
        raw_txt = active_txt
        if (fix is not None or latch) and not keys and last_alarm_txt and (fix is None or now_min < fix["t_min"]):
            status = "alarm"
            active_txt = f"{last_alarm_txt}, not visible right now but still unhandled"
        clear = None
        if fix is not None and now_min >= fix["t_min"]:
            if not fix_logged:
                alarm_log.append({"raised_min": round(now_min, 2), "fault": f"Response applied ({fix['who']})",
                                  "fault_type": "response", "channel": "", "severity": "info",
                                  "started_min": round(fix["t_min"], 2), "message": fix["action"]})
                fix_logged = True
            after_fix += 1
            if fix["mode"] == "mitigated":
                status = "mitigated"                     # acknowledged hardware fault: stays mitigated
            elif keys:
                clear_run = 0
                status = "escalate" if after_fix > clear_steps else "recovering"
            else:
                clear_run += 1
                done = "resolved" if fix["mode"] == "resolved" else "cleared"   # cleared = stopped by itself
                status = done if clear_run >= clear_steps else "recovering"
            clear = clear_run
            if status in ("resolved", "cleared") and resolved_min is None:
                resolved_min = now_min
            if status == "escalate" and escalated_min is None:
                escalated_min = now_min
        rows.append({"step": len(rows), "n": n, "t_min": round(now_min, 2), "t_end": float(t_end), "status": status,
                     "clear": clear, "active": active_txt, "active_raw": raw_txt, "keys": sorted(keys),
                     "watching": "; ".join(watching)})
        if (stop_after_alarm_from_min is not None and alarm_log
                and alarm_log[-1]["raised_min"] >= stop_after_alarm_from_min):
            break
    res = LiveResult(run_id, base, step_s, pd.DataFrame(rows), pd.DataFrame(alarm_log), ev_steps, truth)
    res.fix = fix
    res.summary = summarize_run(res)
    if fix is not None:
        first = res.summary.get("first_alarm_min")
        res.summary.update({
            "fix_min": round(fix["t_min"], 2), "fix_who": fix["who"], "fix_mode": fix["mode"],
            "resolved_min": round(resolved_min, 2) if resolved_min is not None else None,
            "cleared_by_itself": fix["mode"] in ("failed", "late") and resolved_min is not None,
            "escalated_min": round(escalated_min, 2) if escalated_min is not None else None,
            "fix_to_resolved_min": round(resolved_min - fix["t_min"], 2) if resolved_min is not None else None,
            "alarm_to_resolved_min": round(resolved_min - first, 2) if resolved_min is not None and first is not None
            else None,
        })
    return res


def summarize_run(res: LiveResult) -> dict:
    a = res.alarms
    if len(a):
        a = a[a["fault_type"] != "response"]
    out = {"alarms": len(a), "first_alarm_min": float(a["raised_min"].min()) if len(a) else None}
    tr = res.truth
    if tr and tr.get("fault_type"):
        t0 = float(tr["start_t_min"])
        accepted = set(tr.get("accepted", []))
        chans = set(tr.get("channels", []))
        after = a[a["raised_min"] >= t0] if len(a) else a
        hit = after[after["fault_type"].isin(accepted) | after["channel"].isin(chans)] if len(after) else after
        out.update({
            "fault_start_min": t0,
            "caught": bool(len(hit)),
            "time_to_alarm_min": round(float(hit["raised_min"].min()) - t0, 2) if len(hit) else None,
            "alarms_before_fault": int((a["raised_min"] < t0).sum()) if len(a) else 0,
        })
    elif tr:
        out.update({"caught": None, "false_alarms": len(a)})
    return out


def latency_benchmark(cfg: Config, step_s: float = 60, write: bool = True, progress=None) -> pd.DataFrame:
    """Time-to-alarm on every held-out test run (rules, live replay)."""
    import json

    d = cfg.processed_dir / "injected"
    truth = pd.read_parquet(d / "truth.parquet")
    test = truth[truth["split"] == "test"]
    inj = pd.read_parquet(d / "telemetry.parquet")
    thr = pd.read_csv(d / "thresholds_train.csv")
    rows = []
    for k, tr in enumerate(test.itertuples()):
        g = inj[inj["run_id"] == tr.run_id].assign(orbit_id=tr.run_id)
        is_fault = isinstance(tr.fault_type, str) and tr.fault_type != ""
        tdict = {"fault_type": tr.fault_type if is_fault else None, "start_t_min": tr.start_t_min,
                 "accepted": str(tr.accepted).split(",") if is_fault else [],
                 "channels": str(tr.channels).split(",") if is_fault else []}
        res = replay(cfg, g, thr, step_s=step_s, watch=False, truth=tdict,
                     stop_after_alarm_from_min=tr.start_t_min if is_fault else None)
        rows.append({"run_id": tr.run_id, "scenario": tr.scenario, "is_fault": is_fault, **res.summary})
        if progress:
            progress(k + 1, len(test))
    out = pd.DataFrame(rows)
    if write:
        ld = cfg.processed_dir / "live"
        ld.mkdir(parents=True, exist_ok=True)
        out.to_csv(ld / "latency_runs.csv", index=False)
        f = out[out["is_fault"]]
        per = (f.groupby("scenario")
               .agg(runs=("run_id", "size"), caught_live=("caught", "mean"),
                    median_min=("time_to_alarm_min", "median"),
                    p90_min=("time_to_alarm_min", lambda x: x.quantile(0.9)))
               .round(2).reset_index())
        per.to_csv(ld / "latency_by_scenario.csv", index=False)
        b = out[~out["is_fault"]]
        (ld / "latency_summary.json").write_text(json.dumps({
            "step_s": step_s, "fault_runs": int(len(f)),
            "caught_live": round(float(f["caught"].mean()), 3),
            "median_time_to_alarm_min": float(f["time_to_alarm_min"].median()),
            "benign_runs": int(len(b)),
            "benign_runs_with_alarm": round(float((b["false_alarms"] > 0).mean()), 3) if len(b) else None,
        }, indent=2))
    return out


def respond_and_replay(cfg: Config, faulty: pd.DataFrame, original: pd.DataFrame, scenario: str,
                       thresholds: pd.DataFrame, truth: dict, *, who: str = "default", delay_min: float = 10.0,
                       works: bool = True, step_s: float = 60) -> tuple[LiveResult, LiveResult | None]:
    """Replay without a response to find the alarm, then replay again with the response applied.

    ``who``: "onboard" (acts at the update after the alarm is confirmed), "operator" (acts
    ``delay_min`` after the alarm), "none", or "default" (the realistic responder for this fault).
    Returns (replay with response or the plain replay, plain replay used to find the alarm).
    """
    from .response import RESPONSES, apply_fix

    first = replay(cfg, faulty, thresholds, step_s=step_s, watch=False, truth=truth,
                   stop_after_alarm_from_min=truth["start_t_min"])
    resp = RESPONSES.get(scenario)
    alarm = first.summary.get("first_alarm_min") if first.summary.get("caught") else None
    if resp is None or who == "none" or alarm is None:
        return replay(cfg, faulty, thresholds, step_s=step_s, truth=truth), first
    who = resp.default if who == "default" else who
    if who == "onboard" and resp.onboard is None:
        who = "operator"
    t_fix = alarm + (step_s / 60 if who == "onboard" else delay_min)
    return replay_with_fix(cfg, faulty, original, scenario, thresholds, truth, t_fix=t_fix, who=who,
                           works=works, step_s=step_s), first


def replay_with_fix(cfg: Config, faulty: pd.DataFrame, original: pd.DataFrame, scenario: str,
                    thresholds: pd.DataFrame, truth: dict | None, *, t_fix: float, who: str = "operator",
                    works: bool = True, mitigate: bool = False, action: str | None = None,
                    step_s: float = 60, latch: bool = False, resume: LiveResult | None = None) -> LiveResult:
    """Replay an inserted fault with a response applied at minute ``t_fix``.

    ``who``: "onboard" or "operator". ``mitigate`` forces the hardware outcome (data stays faulty,
    alarm acknowledged); hardware faults are always mitigated. ``works=False`` simulates a fix
    that does not take effect. ``action`` overrides the action text shown in the log.
    """
    from .response import RESPONSES, apply_fix

    resp = RESPONSES[scenario]
    mode = "mitigated" if (mitigate or resp.outcome == "mitigated") else ("resolved" if works else "failed")
    if mode == "resolved" and truth and truth.get("end_t_min") is not None and t_fix >= truth["end_t_min"]:
        mode = "late"           # the inserted problem had already stopped: the command changes nothing
    data = faulty if mode != "resolved" else apply_fix(faulty, original, t_fix, resp.recovery, resp.tau_min)
    default_action = resp.onboard if who == "onboard" else (resp.operator if mode != "mitigated" or not mitigate
                                                            else "Acknowledge and re-plan the power budget")
    fix = {"t_min": t_fix, "who": "on board, automatic" if who == "onboard" else "ground operator",
           "mode": mode, "action": action or default_action}
    return replay(cfg, data, thresholds, step_s=step_s, truth=truth, fix=fix, latch=latch, resume=resume,
                  resume_before_min=t_fix if resume is not None else None)
