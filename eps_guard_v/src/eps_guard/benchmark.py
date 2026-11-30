"""Score any detector's events against injected ground truth.

A detector is anything that turns telemetry into an events table with at least
``orbit_id`` (= run_id here), ``start_idx``, ``end_idx``, ``severity``, ``channel``,
``channels`` and optionally ``fault_type``. Rules produce this today; ML detectors in
Phase 4 will produce the same shape so both are scored identically.

Per injected fault (one run):
  detected      a warning/critical event overlaps the fault window (plus a lag allowance)
                and, when ``match_type`` is on, has an accepted fault type
  attributed    the first such event names one of the injected channels
  delay_min     event start - fault start (minutes; negative never happens by design)
False alarms: warning/critical events in a run that do not match its fault (all events
in benign runs). Precision = matched events / all warning+ events.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .rules import SEVERITY_RANK

LAG_ALLOWANCE_MIN = 20.0  # window rules need ~10-15 min of sunlight before they can fire


def _alarm(events: pd.DataFrame) -> pd.DataFrame:
    return events[events["severity"].map(SEVERITY_RANK) >= SEVERITY_RANK["warning"]]


def score(events: pd.DataFrame, truth: pd.DataFrame, telemetry: pd.DataFrame,
          match_type: bool = True) -> tuple[pd.DataFrame, dict]:
    """Return (per-run results, summary dict)."""
    ev = _alarm(events)
    t_of = {rid: g["t_min"].to_numpy() for rid, g in telemetry.groupby("run_id", sort=False)}
    rows, matched_ids, supporting_ids = [], set(), set()
    for tr in truth.itertuples():
        e = ev[ev["orbit_id"] == tr.run_id]
        t = t_of[tr.run_id]
        is_fault = isinstance(tr.fault_type, str) and tr.fault_type != ""
        row = {"run_id": tr.run_id, "scenario": tr.scenario, "split": tr.split, "is_fault": is_fault,
               "detected": False, "attributed": False, "delay_min": np.nan, "detected_as": None,
               "supporting_events": 0, "false_alarms": 0}
        if is_fault:
            accepted = set(tr.accepted.split(",")) if tr.accepted else set()
            chans = set(tr.channels.split(",")) if tr.channels else set()
            t_end = t[tr.end_idx] + LAG_ALLOWANCE_MIN
            hit = e[(e["start_t_min"] <= t_end) & (e["end_t_min"] >= t[tr.start_idx])]
            if match_type and "fault_type" in hit:
                hit = hit[hit["fault_type"].isin(accepted)]
            if len(hit):
                first = hit.sort_values(["start_t_min", "severity"]).iloc[0]
                row.update(detected=True, delay_min=round(max(0.0, first["start_t_min"] - t[tr.start_idx]), 2),
                           attributed=bool(chans & set(str(first["channels"]).split(","))) or first["channel"] in chans,
                           detected_as=",".join(sorted(set(hit.get("fault_type", pd.Series(["anomaly"]))))))
                matched_ids |= set(hit["event_id"])
            # Other events on the injected channels inside the fault window are symptoms of
            # the same fault (e.g. a band violation on a dead panel in eclipse), not false alarms.
            in_win = (e["start_t_min"] <= t_end) & (e["end_t_min"] >= t[tr.start_idx])
            supporting = e[in_win & e["channel"].isin(chans) & ~e["event_id"].isin(matched_ids)]
            supporting_ids |= set(supporting["event_id"])
            row["supporting_events"] = len(supporting)
            row["false_alarms"] = int((~e["event_id"].isin(matched_ids | supporting_ids)).sum())
        else:
            row["false_alarms"] = len(e)
        rows.append(row)
    res = pd.DataFrame(rows)
    faults = res[res["is_fault"]]
    benign = res[~res["is_fault"]]
    n_alarm = len(ev[ev["orbit_id"].isin(set(truth["run_id"]))])
    summary = {
        "fault_runs": len(faults),
        "recall": round(float(faults["detected"].mean()), 3) if len(faults) else np.nan,
        "attribution_acc": round(float(faults.loc[faults["detected"], "attributed"].mean()), 3)
        if faults["detected"].any() else np.nan,
        "median_delay_min": round(float(faults["delay_min"].median()), 2) if faults["detected"].any() else np.nan,
        # an alarm is correct if it detects the fault or is a symptom of it
        "precision": round(len(matched_ids | supporting_ids) / n_alarm, 3) if n_alarm else np.nan,
        "benign_runs": len(benign),
        "benign_false_alarm_rate": round(float((benign["false_alarms"] > 0).mean()), 3) if len(benign) else np.nan,
        "false_alarms_per_run": round(float(res["false_alarms"].mean()), 3),
    }
    return res, summary


def by_scenario(results: pd.DataFrame) -> pd.DataFrame:
    """Recall / attribution / delay / false alarms per scenario."""
    g = results.groupby("scenario")
    out = pd.DataFrame({
        "runs": g.size(),
        "recall": g["detected"].mean().where(g["is_fault"].first()),
        "attribution_acc": g.apply(lambda d: d.loc[d["detected"], "attributed"].mean() if d["detected"].any()
                                   else np.nan, include_groups=False),
        "median_delay_min": g["delay_min"].median(),
        "runs_with_false_alarm": g.apply(lambda d: (d["false_alarms"] > 0).mean(), include_groups=False),
        "detected_as": g["detected_as"].agg(lambda s: ",".join(sorted({x for v in s.dropna() for x in v.split(",")}))),
    })
    return out.round(3).reset_index()
