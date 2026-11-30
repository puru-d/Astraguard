"""Ground-operator tickets for the live demo.

When a live replay confirms an alarm, a ticket is sent to the Ground operator page. It carries
the diagnosis (incident with evidence checks, likely cause, confidence) and the suggested
solution, both built only from the data received up to the alarm. The operator then sends a
fix, mitigates or escalates; the live replay continues with that decision and the ticket is
closed once the system has confirmed the outcome.

Tickets are plain dicts so they can live in Streamlit's session state.
"""

from __future__ import annotations

import pandas as pd

from .config import Config
from .incidents import build_incidents

# status -> (icon, label)
STATUS = {
    "new": ("🔴", "New: action needed"),
    "acknowledged": ("👁️", "Acknowledged"),
    "fix_sent": ("📡", "Fix sent, checking"),
    "resolved": ("✅", "Fixed"),
    "mitigated": ("🟦", "Mitigated"),
    "escalated": ("⛔", "Escalated"),
    "cleared": ("☑️", "Cleared by itself"),
    "onboard": ("🤖", "Handled on board"),
    "closed": ("✔️", "Closed"),
    "unresolved": ("⛔", "Not resolved: no response"),
    "unconfirmed": ("⏳", "Fix sent, not confirmed"),
}
OPEN = {"new", "acknowledged", "fix_sent"}

# kind: "action" = the operator must decide; "onboard" = for information, the satellite acted;
# "ack" = real recording, can only be acknowledged (no fix can be simulated).
KINDS = ("action", "onboard", "ack")


def alarm_step(res, after_min: float | None = None) -> int | None:
    """Index of the first live update with a confirmed alarm (after ``after_min`` if given)."""
    s = res.steps
    m = s["status"] == "alarm"
    if after_min is not None:
        m &= s["t_min"] >= after_min
    return int(s.index[m][0]) if m.any() else None


def diagnose(cfg: Config, res, k: int, orbits: pd.DataFrame, source_orbit_id: str, *, retriever=None,
             advisor_mode: str = "auto") -> tuple[dict | None, dict | None]:
    """Incident and suggested solution from the data received up to live update ``k``."""
    from .advisor import advise
    from .live import prefix_frame

    row = res.steps.iloc[k]
    ev = res.events_by_step[k]
    if ev is None or not len(ev):
        return None, None
    g = prefix_frame(res.base, int(row["n"]), cfg)
    ev = ev.copy().reset_index(drop=True)
    ev["event_id"] = [f"L{i:03d}" for i in range(len(ev))]
    run = str(g["orbit_id"].iat[0])
    src = orbits[orbits["orbit_id"] == source_orbit_id].copy()
    src["orbit_id"] = run
    orb = pd.concat([orbits[orbits["orbit_id"] != run], src], ignore_index=True)
    incs = build_incidents(ev, g, cfg, orbits=orb)
    incs = [i for i in incs if i.severity != "info"] or incs
    if not incs:
        return None, None
    # The incident behind the alarm raised at this update, else the most confident one.
    raised = res.alarms[(res.alarms["raised_min"] == row["t_min"]) & (res.alarms["fault_type"] != "response")] \
        if len(res.alarms) else res.alarms
    keys = {(r.fault_type, r.channel) for r in raised.itertuples()} if len(raised) else set()
    hit = [i for i in incs if any(ft in i.fault_types and ch in i.channels for ft, ch in keys)]
    inc = max(hit or incs, key=lambda i: (i.confidence, i.end_t_min))
    sol = advise(inc.to_dict(), cfg, mode=advisor_mode, retriever=retriever, orbits=orb, write=False)
    return inc.to_dict(), sol


def suggest(cfg: Config, inc: dict, orbits: pd.DataFrame, source_orbit_id: str, *, mode: str, retriever=None) -> dict:
    """The suggested fix for an incident from ``diagnose`` with a chosen writer (e.g. Gemini). Raises on failure,
    so the caller can show the reason; safe to run in a background thread (no Streamlit calls)."""
    from .advisor import advise

    run = inc["orbit_id"]
    src = orbits[orbits["orbit_id"] == source_orbit_id].copy()
    src["orbit_id"] = run
    orb = pd.concat([orbits[orbits["orbit_id"] != run], src], ignore_index=True)
    return advise(inc, cfg, mode=mode, retriever=retriever, orbits=orb, write=False)


def new_ticket(tid: str, run_key: str, run_label: str, minute: float, kind: str, alarms: list[dict],
               incident: dict | None, solution: dict | None, responder: dict) -> dict:
    status = {"action": "new", "onboard": "onboard", "ack": "new"}[kind]
    first = alarms[0] if alarms else {}
    return {
        "id": tid, "run_key": run_key, "run_label": run_label, "minute": float(minute), "kind": kind,
        "status": status, "unread": True,
        "title": (incident or {}).get("fault_title") or first.get("fault", "Alarm"),
        "channel": (incident or {}).get("channel") or first.get("channel", ""),
        "alarms": alarms, "incident": incident, "solution": solution, "responder": responder,
        "history": [{"minute": float(minute), "event": "Alarm confirmed; ticket sent to the ground operator"}],
        "decision": None,
    }


def log(ticket: dict, minute: float, event: str, *, unread: bool = False) -> None:
    ticket["history"].append({"minute": float(minute), "event": event})
    if unread:
        ticket["unread"] = True


def unread_count(tickets: list[dict]) -> int:
    return sum(bool(t.get("unread")) for t in tickets)


def command_options(solution: dict | None, recommended: str | None) -> list[str]:
    """Commands the operator can pick: the recommended response first, then the suggested actions."""
    opts = [recommended] if recommended else []
    for a in ((solution or {}).get("solution") or {}).get("immediate_actions", []):
        txt = a.get("action", "").strip()
        if txt and txt.lower() not in {o.lower() for o in opts}:
            opts.append(txt)
    return opts or ["Investigate and power-cycle the affected unit"]


def outcome_after_fix(res) -> tuple[str, float] | None:
    """Final ticket status once the replay shows it: (status, minute), or None while still checking."""
    sm = res.summary
    if sm.get("fix_mode") == "mitigated":
        return "mitigated", sm["fix_min"]
    if sm.get("resolved_min") is not None:
        return ("cleared" if sm.get("cleared_by_itself") else "resolved"), sm["resolved_min"]
    if sm.get("escalated_min") is not None:
        return "escalated", sm["escalated_min"]
    return None
