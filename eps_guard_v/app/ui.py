"""EPS Guard app pages. Each `page_*` function renders one entry of the side menu.

streamlit_app.py builds the menu; this module holds the content.
"""
from __future__ import annotations

import json as _json
import time

import numpy as np
import pandas as pd
import streamlit as st

from eps_guard import build, load_config, load_processed, viz
from eps_guard.faults import load_catalogue
from eps_guard.pipeline import detect, load_events
from eps_guard.schema import CHANNELS, channel_label
from eps_guard.stats import robust_thresholds

cfg = load_config()
SEV_ICON = {"critical": "🔴", "warning": "🟠", "info": "⚪"}


@st.cache_data(show_spinner="Loading processed telemetry…")
def get_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if not (cfg.processed_dir / "telemetry.parquet").exists():
        build(cfg)
    tel, orbits = load_processed(cfg)
    events = load_events(cfg)
    if events is None:
        events = detect(cfg).events
    return tel, orbits, events


@st.cache_data
def get_thresholds(k: float) -> pd.DataFrame:
    tel, _, _ = get_data()
    return robust_thresholds(tel, cfg, k=k)


def fault_card(fault_type: str) -> None:
    f = load_catalogue(cfg).get(fault_type)
    if not f:
        return
    st.markdown(f"**{f['title']}** · {f['subsystem']}")
    st.caption(f["description"])
    c1, c2, c3 = st.columns(3)
    for col, key, label in ((c1, "likely_causes", "Likely causes"), (c2, "first_checks", "First checks"),
                            (c3, "operator_actions", "Operator actions")):
        col.markdown(f"*{label}*\n" + "\n".join(f"- {x}" for x in f.get(key, [])))



def _orbit_glance_fig(g: pd.DataFrame) -> "go.Figure":
    """Two lines that tell the orbit story: panel power and battery current, eclipse shaded."""
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
                        subplot_titles=["Power from all solar panels (mW)",
                                        "Battery current (mA): below 0 = charging, above 0 = discharging"])
    fig.add_trace(go.Scatter(x=g["t_min"], y=g["total_panel_power_mw"], mode="lines", name="Panel power",
                             line=dict(color="#EF9F27", width=1.3)), row=1, col=1)
    fig.add_trace(go.Scatter(x=g["t_min"], y=g["battery_current_ma"], mode="lines", name="Battery current",
                             line=dict(color="#17BECF", width=1.3)), row=2, col=1)
    fig.add_hline(y=0, line=dict(color="#888780", width=1, dash="dot"), row=2, col=1)
    for a, b in viz._eclipse_spans(g):
        fig.add_vrect(x0=a, x1=b, fillcolor="rgba(80, 90, 120, 0.22)", line_width=0, layer="below")
    fig.update_layout(height=420, showlegend=False, margin=dict(l=60, r=20, t=40, b=40), hovermode="x unified")
    fig.update_xaxes(title_text="Minutes since recording start", row=2, col=1)
    return fig


@st.cache_data(show_spinner="Loading incidents…")
def get_incidents() -> list[dict]:
    import json
    p = cfg.processed_dir / "incidents" / "incidents.jsonl"
    if not p.exists():
        from eps_guard.pipeline import build_incident_files
        build_incident_files(cfg)
    return [json.loads(line) for line in p.read_text().splitlines()]


VERDICT_ICON = {"supports": "✅", "contradicts": "⚠️", "neutral": "ℹ️"}
RISK_ICON = {"low": "🟢", "medium": "🟠", "high": "🔴"}


@st.cache_resource(show_spinner="Indexing knowledge base…")
def get_retriever():
    from eps_guard.kb import build_index
    return build_index(cfg)


def show_writer_error(e: BaseException, writer: str = "") -> None:
    """A writer failure as a proper message: what happened, what to do, and the provider's details."""
    from eps_guard.advisor import explain_error

    we = explain_error(e, writer)
    st.error(f"**{we.title}.** {we.fix}")
    if we.details:
        st.caption(f"Details: {we.details}")


def writer_fallback_notice(out: dict | None, compact: bool = False) -> None:
    """When Claude or Gemini failed and the offline generator stepped in, say so clearly."""
    from eps_guard.advisor import WRITER_LABELS

    m = (out or {}).get("meta") or {}
    if not m.get("error_title"):
        return
    name = WRITER_LABELS.get(m.get("fallback_from"), "The writer").split(" (")[0]
    st.warning(f"⚠️ **{name} couldn't write this suggestion: {m['error_title']}.** "
               + ("" if compact else f"{m['error_fix']} ") + "The offline suggestion is shown instead.")
    if m.get("error_details") and not compact:
        st.caption(f"Details: {m['error_details']}")
    elif compact:
        st.caption(f"How to fix: {m['error_fix']}")


def writer_status_sidebar() -> None:
    """One line in the sidebar: who writes suggestions, and any key problem."""
    from eps_guard.advisor import WRITER_LABELS, auto_writer, gemini_key, gemini_status

    try:
        mode, _ = auto_writer(cfg)
        g_ok, g_why = gemini_status()
    except Exception as e:  # noqa: BLE001
        st.caption(f"✍️ Suggestion writer: unknown ({type(e).__name__})")
        return
    st.caption(f"✍️ Suggestions written by: **{WRITER_LABELS[mode].split(' (')[0]}**")
    if gemini_key() and not g_ok:
        st.warning("⚠️ The Gemini key looks wrong (curly quotes or spaces from copy-paste). Set it again: "
                   '`export GEMINI_API_KEY="your-key"`, then restart.')


def _bg_submit(key: str, writer: str, fn, *args, **kwargs) -> None:
    """Run a Claude/Gemini call in a background thread; the page keeps working meanwhile."""
    st.session_state.setdefault("ai_jobs", {})[key] = {
        "state": "writing", "writer": writer, "started": time.time(), "job": _AI_POOL.submit(fn, *args, **kwargs)}


def _bg_check(key: str) -> dict | None:
    j = st.session_state.get("ai_jobs", {}).get(key)
    if j and j["state"] == "writing" and j["job"].done():
        try:
            j["result"], j["state"] = j["job"].result(), "done"
        except Exception as e:  # noqa: BLE001
            j["error"], j["state"] = e, "failed"
        j["job"] = None
    return j


def _bg_watch(keys: list[str]) -> None:
    """While a background suggestion is being written, check every 2 s and refresh when it's ready."""
    jobs = st.session_state.get("ai_jobs", {})
    if not any((jobs.get(k) or {}).get("state") == "writing" for k in keys):
        return

    def _watch() -> None:
        if any((_bg_check(k) or {}).get("state") in ("done", "failed") for k in keys):
            st.rerun(scope="app")

    st.fragment(run_every=2.0)(_watch)()


def _bg_writing_note(j: dict, offline_shown: bool = True) -> None:
    st.info(f"✍️ {_writer_name(j['writer'])} is writing a tailored suggestion in the background (started "
            f"{time.time() - j['started']:.0f} s ago; retried automatically if needed). You can keep using the app"
            + ("; the offline suggestion is shown meanwhile." if offline_shown else "."))


def render_solution(inc: dict) -> None:
    """Suggested fix: retrieved sources + Claude (if credentials) or the offline generator."""
    import json as _json
    from eps_guard.advisor import WRITER_LABELS, advise, gemini_status, llm_status

    st.markdown("#### 🛠️ Suggested solution")
    ok, why = llm_status()
    g_ok, g_why = gemini_status()
    sol_dir = cfg.processed_dir / "solutions"
    modes = (["llm"] if ok else []) + (["gemini"] if g_ok else []) + ["offline"]
    c1, c2 = st.columns([3, 1])
    mode = c1.radio("Generator", modes, format_func=WRITER_LABELS.get, horizontal=True,
                    key=f"mode_{inc['incident_id']}")
    if not ok:
        c1.caption(f"Claude unavailable: {why}.")
    if not g_ok:
        c1.caption(f"Gemini unavailable: {g_why}.")
    path = sol_dir / f"{inc['incident_id']}__{mode}.json"
    jkey = f"inc_{inc['incident_id']}_{mode}"
    if c2.button("Generate" if not path.exists() else "Regenerate", key=f"gen_{inc['incident_id']}"):
        if mode == "offline":                       # instant, no need for the background
            try:
                advise(inc, cfg, mode=mode, retriever=get_retriever())
            except Exception as e:  # noqa: BLE001
                show_writer_error(e, mode)
        else:
            _bg_submit(jkey, mode, advise, inc, cfg, mode=mode, retriever=get_retriever())
    j = _bg_check(jkey)
    if j and j["state"] == "writing":
        _bg_writing_note(j, offline_shown=False)
        _bg_watch([jkey])
    elif j and j["state"] == "failed" and not j.get("shown"):
        show_writer_error(j["error"], mode)
        j["shown"] = True
    if not path.exists():
        if not (j and j["state"] == "writing"):
            st.info("No recommendation yet. Press Generate.")
        return
    show_solution(_json.loads(path.read_text()), key=inc["incident_id"], rag_query=inc["rag_query"])


def show_solution(out: dict, key: str, rag_query: str | None = None) -> None:
    """Display one saved/returned recommendation (shared by Incidents and Try a fault)."""
    import json as _json

    from eps_guard.advisor import WRITER_LABELS as labels

    writer_fallback_notice(out)
    sol = out["solution"]

    def cites(ids):
        return " ".join(f"`[{i}]`" for i in ids)

    st.markdown(f"**{sol['headline']}**")
    st.write(sol["assessment"])
    if not sol["evidence_sufficient"]:
        st.warning("The generator judged the evidence insufficient for a firm conclusion.")
    st.markdown("**Most likely causes**")
    for c in sol["root_causes"]:
        st.markdown(f"- **{c['cause']}** ({c['likelihood']}) — {c['reasoning']} {cites(c['citations'])}")
    st.markdown("**Immediate actions** (lowest risk first)")
    for a in sol["immediate_actions"]:
        st.markdown(f"- {RISK_ICON[a['risk']]} {a['action']} — *{a['rationale']}* {cites(a['citations'])}")
    st.markdown("**Investigation steps**")
    for x in sol["investigation_steps"]:
        st.markdown(f"- {x['step']} → {x['expected_outcome']} {cites(x['citations'])}")
    st.markdown("**Monitoring**")
    for m in sol["monitoring"]:
        st.markdown(f"- {m['what']} — trigger: {m['trigger']}")
    st.markdown(f"**Operational impact:** {sol['operational_impact']}")
    if out.get("orbit_context", {}).get("facts"):
        st.markdown("**Orbit context:** " + " ".join(out["orbit_context"]["facts"]))
    for cav in sol["caveats"]:
        st.caption(f"⚠️ {cav}")
    chk = out["citation_check"]
    meta = out.get("meta", {})
    st.caption(f"Generated {out['generated_at']} · {labels[out['mode']]}"
               + (f" · {meta.get('model')} · {meta.get('input_tokens')} in / {meta.get('output_tokens')} out tokens"
                  if out["mode"] in ("llm", "gemini") else "")

               + (f" · removed unknown citations {chk['unknown_citations_removed']}"
                  if chk["unknown_citations_removed"] else ""))
    with st.expander(f"Sources given to the generator ({len(out['sources'])})"):
        for x in out["sources"]:
            st.markdown(f"**[{x['sid']}] {x['title']}**  \n*{x['source']}* · score {x['score']}")
            st.caption(x["text"][:900] + ("…" if len(x["text"]) > 900 else ""))
    if rag_query:
        with st.expander("Retrieval query"):
            st.code(rag_query, language=None)
    st.download_button("Download recommendation (JSON)", _json.dumps(out, indent=2, default=float),
                       file_name=f"{out['incident_id']}_solution_{out['mode']}.json", mime="application/json",
                       key=f"dl_sol_{key}")


@st.cache_data(show_spinner="Loading the scorecard…")
def get_scorecard():
    import json as _json
    d = cfg.processed_dir / "scorecard"
    if not (d / "scorecard.json").exists():
        if not (cfg.processed_dir / "injected" / "truth.parquet").exists():
            return None, None
        from eps_guard.verdict import build_scorecard
        build_scorecard(cfg)
    return _json.loads((d / "scorecard.json").read_text()), pd.read_parquet(d / "windows.parquet")


def _confusion_fig(conf: dict) -> "go.Figure":
    import plotly.graph_objects as go
    from eps_guard.verdict import CLASSES, LABELS

    z = [[conf[t][p] for p in CLASSES] for t in CLASSES]
    tot = [sum(r) or 1 for r in z]
    text = [[f"{z[i][j]:,}<br>{z[i][j] / tot[i]:.0%}" for j in range(3)] for i in range(3)]
    pct = [[z[i][j] / tot[i] for j in range(3)] for i in range(3)]
    fig = go.Figure(go.Heatmap(z=pct, x=[LABELS[c] for c in CLASSES], y=[LABELS[c] for c in CLASSES],
                               text=text, texttemplate="%{text}", colorscale="Blues", zmin=0, zmax=1,
                               showscale=False, hovertemplate="Truth: %{y}<br>Verdict: %{x}<br>%{text}<extra></extra>"))
    fig.update_layout(height=360, margin=dict(l=170, r=20, t=40, b=60),
                      xaxis=dict(title="System's verdict", side="bottom"),
                      yaxis=dict(title="True situation", autorange="reversed"),
                      title="Every 5-minute window of the held-out test recordings")
    return fig


@st.cache_resource(show_spinner="Loading the ML model…")
def get_models():
    from eps_guard.ml_benchmark import load_models
    try:
        return load_models(cfg)
    except FileNotFoundError:
        return None


def _before_after(d) -> "go.Figure | None":
    import plotly.graph_objects as go

    ch = next((c for c in (d.truth or {}).get("channels", []) if c in CHANNELS), None)
    if ch is None or d.original is None:
        return None
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d.original["t_min"], y=d.original[ch], name="Before (healthy)", mode="lines",
                             line=dict(color="#888780", width=1.4)))
    fig.add_trace(go.Scatter(x=d.telemetry["t_min"], y=d.telemetry[ch], name="After (fault inserted)", mode="lines",
                             line=dict(color="#D85A30", width=1.6)))
    t = d.telemetry["t_min"].to_numpy()
    fig.add_vrect(x0=t[d.truth["start_idx"]], x1=t[d.truth["end_idx"]], fillcolor="rgba(44,160,44,0.10)",
                  line=dict(color="#2CA02C", width=1.5, dash="dash"), layer="below")
    fig.update_layout(height=300, title=f"What changed: {channel_label(ch)}", margin=dict(l=60, r=20, t=50, b=40),
                      legend=dict(orientation="h", y=1.12, x=1, xanchor="right"),
                      xaxis_title="Minutes since recording start")
    return fig


STATUS_STYLE = {"alarm": ("🚨", "ALARM"), "watching": ("👀", "Watching"), "eclipse": ("🌑", "Normal: in Earth's shadow"),
                "normal": ("✅", "Normal"), "recovering": ("🔄", "Recovering"), "resolved": ("✅", "RESOLVED"),
                "cleared": ("☑️", "Alarm cleared"), "mitigated": ("🟦", "MITIGATED"), "escalate": ("⛔", "ESCALATE")}


def _live_status(row, res) -> None:
    icon, label = STATUS_STYLE[row["status"]]
    t = f"minute {row['t_min']:.1f}"
    fx = getattr(res, "fix", None)
    if row["status"] == "alarm":
        st.error(f"{icon} **{label}** at {t}: {row['active']}")
    elif row["status"] == "watching":
        st.warning(f"{icon} **{label}** at {t}: possible problem, waiting for confirmation. {row['watching']}")
    elif row["status"] == "recovering":
        clear = row.get("clear") or 0
        st.warning(f"{icon} **{label}** at {t}. Response applied at minute {fx['t_min']:.1f} by the {fx['who']}: "
                   f"{fx['action']}. Checking that the readings stay normal: {int(clear)} of 3 updates"
                   + ("." if clear else " (alarm still present)."))
    elif row["status"] == "resolved":
        st.success(f"{icon} **{label}** (now {t}): the fix worked. The {fx['who']} acted at minute "
                   f"{fx['t_min']:.1f}, and readings were normal for 3 updates in a row after that.")
    elif row["status"] == "cleared":
        st.info(f"{icon} **{label}** at {t}, but not by the fix: the fault stopped by itself. The response did not "
                "work and should be reviewed.")
    elif row["status"] == "mitigated":
        st.info(f"{icon} **{label}** at {t}: a hardware fault that can't be repaired in orbit. Alarm acknowledged; "
                f"{fx['action'].lower()}. It stays under monitoring.")
    elif row["status"] == "escalate":
        st.error(f"{icon} **{label}** at {t}: the response at minute {fx['t_min']:.1f} did not clear the alarm after "
                 "3 updates. Hand over to the engineering team.")
    elif row["status"] == "eclipse":
        st.info(f"{icon} **{label}** at {t}. Panels dark and battery discharging, as expected.")
    else:
        st.success(f"{icon} **{label}** at {t}.")


def _live_chart(res, k: int):
    from eps_guard.live import prefix_frame

    row = res.steps.iloc[k]
    g = prefix_frame(res.base, int(row["n"]), cfg)
    # Fixed title: the chart is updated in place and Plotly does not redraw a changed title text;
    # the mission clock above the chart shows the minute.
    fig = viz.add_events(viz.orbit_timeseries(g, title=f"{res.run_id} · data received so far",
                                              height=860), g, res.events_by_step[k])
    tr = res.truth
    if tr and tr.get("fault_type") and row["t_min"] >= tr["start_t_min"]:
        fig = viz.add_truth(fig, tr["start_t_min"], min(row["t_min"], tr["end_t_min"]), "inserted fault")
    fx = getattr(res, "fix", None)
    if fx and row["t_min"] >= fx["t_min"]:
        fig.add_vline(x=fx["t_min"], line=dict(color="#7F77DD", width=2, dash="dot"))
    fig.update_xaxes(range=[0, float(res.base["t_rel_s"].max()) / 60])
    fig.update_layout(uirevision="live", transition={"duration": 0})   # keep zoom/hover across updates
    return fig


def _event_log(res, upto_min: float, notes: list[dict] | None = None) -> pd.DataFrame:
    """Everything that happened so far: watching, alarms, the response, and how it ended."""
    rows = [n for n in (notes or []) if n["minute"] <= upto_min]
    s = res.steps[res.steps["t_min"] <= upto_min]
    first = lambda status: s.loc[s["status"] == status, "t_min"].min()  # noqa: E731
    w = first("watching")
    if pd.notna(w):
        rows.append({"minute": w, "what": "👀 Watching", "detail": s.loc[s["t_min"] == w, "watching"].iat[0]})
    a = res.alarms[res.alarms["raised_min"] <= upto_min] if len(res.alarms) else res.alarms
    for r in a.itertuples():
        if r.fault_type == "response":
            rows.append({"minute": r.started_min, "what": f"🛠️ {r.fault}", "detail": r.message})
        else:
            rows.append({"minute": r.raised_min, "what": f"🚨 Alarm: {r.fault}",
                         "detail": f"{r.channel}; problem first seen at minute {r.started_min:.1f}"})
    for status, text in (("resolved", "✅ Resolved: fix confirmed"), ("cleared", "☑️ Cleared, but not by the fix"),
                         ("mitigated", "🟦 Mitigated: acknowledged, still monitored"),
                         ("escalate", "⛔ Escalated: response did not work")):
        m = first(status)
        if pd.notna(m):
            rows.append({"minute": m, "what": text, "detail": ""})
    out = pd.DataFrame(rows, columns=["minute", "what", "detail"])
    return out.sort_values("minute", kind="stable").reset_index(drop=True)


def _live_render(res, k: int, ph_status, ph_strip, ph_chart, ph_log, notes: list[dict] | None = None) -> None:
    row = res.steps.iloc[k]
    with ph_status.container():
        _live_status(row, res)
    from live_plot import live_plot

    # Charts that stay on the page and get new data in place (st.plotly_chart would rebuild them
    # every second, which flickers).
    with ph_strip:
        live_plot(viz.phase_strip(res.steps.iloc[: k + 1], float(res.base["t_rel_s"].max()) / 60), key="live_strip")
    with ph_chart:
        live_plot(_live_chart(res, k), key="live_chart")
    with ph_log.container():
        st.markdown("**What happened so far**")
        log = _event_log(res, row["t_min"], notes)
        if len(log):
            tr = res.truth
            if tr and tr.get("fault_type"):
                log["minutes after fault started"] = (log["minute"] - tr["start_t_min"]).round(1)
            st.dataframe(log, hide_index=True, width="stretch")
        else:
            st.caption("Nothing unusual so far.")


EVIDENCE_CHECKS = [
    ("Face still illuminated", "Dead / weak panel",
     "Does the panel's temperature still rise and fall with sunlight like the other faces?",
     "Yes: the face is lit, so the missing power is an electrical fault, not the satellite's attitude. "
     "No: it may be shadowed or its sensor may also be affected."),
    ("Panel current reading", "Dead / weak panel",
     "Does the panel's current stay flat in sunlight?",
     "Flat: no power is delivered. A constant non-zero value is most likely the sensor's offset."),
    ("Voltage cap level", "Weak panel",
     "How high does the panel's voltage peak compared with the other panels?",
     "About 40–70 %: fits the loss of one of the panel's two series cells."),
    ("Same panel's other reading", "Frozen sensor",
     "If the voltage froze, does the same panel's current still move (or the other way round)?",
     "Still moving: the panel works and only the sensor froze."),
    ("Raw telemetry code", "Frozen sensor",
     "Is the raw code sent by the satellite exactly the same all the time?",
     "Yes: the measurement chain (ADC / multiplexer) is frozen."),
    ("Number of pulses / Pulse regularity", "Battery current spike",
     "How many spikes, and do they repeat at a regular interval?",
     "Regular: typical of a scheduled load such as a radio transmission. Irregular: unplanned load or latch-up."),
    ("Battery voltage response / Recovery", "Current spike, low battery voltage",
     "Does the battery voltage dip during the event and come back afterwards?",
     "Dips and recovers: a real but temporary load. No spike at all: low charge or capacity fade."),
    ("Battery state of charge", "Battery not charging",
     "Is the battery already at its 4.2 V charge limit?",
     "Yes: the charger is simply tapering on a full battery, which argues against a fault."),
    ("Face lit / Other faces / Eclipse fraction", "Panel overheating",
     "Was the hot face in the Sun, are other faces also hot, was this a short-eclipse season?",
     "One face far hotter while lit less than half the time: localized heating or a sensor fault. "
     "Short eclipse season: the satellite simply spent longer in the Sun."),
    ("Battery cycle / Season", "Eclipse too long, no eclipse",
     "Is there a normal charge/discharge cycle, and could the season explain the eclipse length?",
     "No eclipse can be normal near maximum beta angle; an eclipse far too long points at a panel or sensing failure."),
    ("Outside learned range / Model disagreement", "Generic anomaly",
     "Which reading is outside its normal range, or can't be explained by the other readings?",
     "Points at the reading to investigate first (e.g. a sensor gain error)."),
    ("Recurrence / Orbital phase", "All faults",
     "Does the same fault appear in other recordings, and at the same point of the orbit?",
     "In every recording: a persistent hardware fault. Same orbit point each time: a scheduled operation."),
]

@st.cache_data(show_spinner="Loading injection benchmark…")
def get_injection():
    d = cfg.processed_dir / "injected"
    if not (d / "truth.parquet").exists():
        return None
    import json
    return {
        "tel": pd.read_parquet(d / "telemetry.parquet"),
        "truth": pd.read_parquet(d / "truth.parquet"),
        "events": pd.read_parquet(d / "rule_events.parquet"),
        "results": pd.read_csv(d / "rule_results.csv"),
        "by_scenario": pd.read_csv(d / "rule_by_scenario.csv"),
        "summary": json.loads((d / "rule_summary.json").read_text()),
        "tuning": pd.read_csv(d / "band_tuning.csv") if (d / "band_tuning.csv").exists() else None,
    }


def _load() -> None:
    """Refresh the shared data (after a rebuild the cache is cleared)."""
    global tel, orbits, events, ev_count
    tel, orbits, events = get_data()
    ev_count = events.groupby("orbit_id").size()


def _dt_data() -> None:
    # ---- 1. The data
    st.markdown("### The data")
    st.markdown("Power-system telemetry from four 1U CubeSats (10 cm cubes) of the Kyushu Institute of Technology "
                "BIRDS programme, in a ~400 km orbit. Public dataset: *Data in Brief* 45 (2022) 108697.")
    faulty = {f["satellite"]: f["fault_type"] for f in cfg.get("known_faults", [])}
    health = {"panel_open_circuit": "+Y panel dead", "panel_degradation": "+Y panel weak"}
    sats = []
    for sat_name, g in orbits.groupby("satellite"):
        on = g[~g["is_ground_test"]]
        sats.append({
            "Satellite": sat_name.capitalize() if sat_name != "NEPALISAT" else "NepaliSat",
            "Mission": g["mission"].iat[0],
            "Recordings": f"{len(on)}" + (f" + {int(g['is_ground_test'].sum())} ground tests"
                                          if g["is_ground_test"].any() else ""),
            "Period": f"{on['date'].min():%b %Y} – {on['date'].max():%b %Y}",
            "One reading every": f"{on['sample_period_s'].median():.0f} s",
            "Minutes of data": int(on["duration_min"].sum()),
            "Health": health.get(faulty.get(sat_name), "Healthy"),
        })
    st.dataframe(pd.DataFrame(sats), hide_index=True, width="stretch")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Recordings", f"{len(orbits)}", f"{int((~orbits['is_ground_test']).sum())} in orbit", delta_color="off")
    m2.metric("Readings (rows)", f"{len(tel):,}")
    on_min = orbits.loc[~orbits["is_ground_test"], "duration_min"].sum()
    m3.metric("Orbits of data", f"≈ {on_min / 92.6:.0f}", f"{on_min / 60:.0f} hours", delta_color="off")
    m4.metric("Measurements per reading", "18")
    st.markdown("**The 18 measurements in every reading:** voltage, current and temperature of each of the 5 solar "
                "panels (faces +Y, +X, −Z, −X, +Z; the −Y face carries the antenna) and of the battery.")


def _dt_orbit() -> None:
    # ---- 2. One orbit
    st.markdown("### What one orbit looks like")
    demo_orbit = "NEPALISAT_2021-04-10" if "NEPALISAT_2021-04-10" in set(orbits["orbit_id"]) else orbits["orbit_id"].iat[0]
    st.plotly_chart(_orbit_glance_fig(tel[tel["orbit_id"] == demo_orbit]), width="stretch", key="data_orbit")
    st.caption(f"{demo_orbit}. One orbit takes ~92 minutes. In sunlight the panels produce power and the battery "
               "charges; in Earth's shadow (grey) the panels produce nothing and the battery runs the satellite. "
               "Every rule and every 'normal' range is therefore set separately for sunlight and shadow.")


def _dt_proc() -> None:
    # ---- 3. Processing
    st.markdown("### How we prepared it")
    q = tel["quality_flag"].value_counts()
    ill = tel["illumination"].astype(str).value_counts()
    steps = [
        ("Load", f"Read the 4 Excel files ({int(orbits['n_source_rows'].sum()):,} rows in 50 sheets) into one table; "
                 f"dropped {int(orbits['n_empty_rows_dropped'].sum()):,} completely empty rows and rebuilt "
                 f"{int(orbits['n_ts_reconstructed'].sum())} missing timestamps."),
        ("Clean", f"Turned {int(orbits['n_values_blanked'].sum()):,} fake zero values (empty sensor cells the "
                  f"spreadsheet showed as 0) back into 'missing' (most sat in those empty rows), flagged "
                  f"{int(q.get('sensor_sentinel', 0)):,} sensor error codes (mostly the 2 lab tests) and "
                  f"{int(q.get('out_of_range', 0)) + int(q.get('spike', 0))} impossible values. "
                  f"{q.get('ok', 0) / len(tel):.1%} of readings were fine as received."),
        ("Label", "Renamed every column with its unit (e.g. Vpy (mV) → py_voltage_v, in volts)."),
        ("Add context", f"Marked each reading sunlit or eclipse ({ill.get('sunlit', 0):,} sunlit, "
                        f"{ill.get('eclipse', 0):,} eclipse), plus eclipse entry/exit, battery charging or "
                        f"discharging, and panel power."),
        ("Summarise", "One summary line per recording: duration, % in eclipse, battery highs and lows, data "
                      f"quality. {len(cfg.get('suspect_orbits', {}))} recordings marked suspect, 2 as ground tests."),
        ("Learn normal", "Using healthy data only, the usual range of every measurement, separately for sunlight "
                         "and shadow, per satellite."),
    ]
    for i, (title, text) in enumerate(steps, 1):
        st.markdown(f"**{i}. {title}.** {text}")
    files = pd.DataFrame([
        {"File": "telemetry", "One row per": "reading", "Rows": f"{len(tel):,}", "Holds": "the clean data, 52 columns"},
        {"File": "raw", "One row per": "reading", "Rows": f"{len(tel):,}", "Holds": "original sensor codes, for proof"},
        {"File": "orbits", "One row per": "recording", "Rows": f"{len(orbits)}", "Holds": "the summary of each recording"},
        {"File": "thresholds_eda", "One row per": "measurement × sunlit/eclipse", "Rows": "36",
         "Holds": "what normal looks like"},
    ])
    st.markdown("**Output** (in `data/processed/`, as `.parquet` for the code and `.csv` for people):")
    st.dataframe(files, hide_index=True, width="stretch")


def _dt_normal() -> None:
    # ---- 4. Normal
    st.markdown("### What normal looks like")
    eda_path = cfg.processed_dir / "thresholds_eda.csv"
    if eda_path.exists():
        eda = pd.read_csv(eda_path)
        unit = {"battery_voltage_v": ("Battery voltage", "V", 2), "battery_current_ma": ("Battery current", "mA", 0),
                "battery_temp_c": ("Battery temperature", "°C", 1), "px_voltage_v": ("Panel voltage (+X)", "V", 2),
                "px_current_ma": ("Panel current (+X)", "mA", 0), "px_temp_c": ("Panel temperature (+X)", "°C", 0)}
        rows = []
        for ch, (name, u, dp) in unit.items():
            r = {"Measurement": name}
            for reg, col in (("sunlit", "In sunlight"), ("eclipse", "In shadow")):
                e = eda[(eda["channel"] == ch) & (eda["illumination"] == reg)]
                if len(e):
                    e = e.iloc[0]
                    r[col] = f"typically {e['median']:.{dp}f} {u} (range {e['q0.001']:.{dp}f} to {e['q0.999']:.{dp}f})"
            rows.append(r)
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.caption("Learned from healthy recordings only (0.1 % – 99.9 % range). Readings far outside these ranges, "
                   "or panels behaving unlike their neighbours, are what the detectors look for.")
    st.plotly_chart(viz.fleet_eclipse(orbits), width="stretch", key="data_eclipse")
    st.caption("Normal also changes with the season: the share of each orbit spent in shadow varies from about 12 % "
               "to 48 %. That is why we need many recordings, not one.")


def page_split_body() -> None:
    split_p = cfg.processed_dir / "injected" / "split.json"
    if split_p.exists():
        split = _json.loads(split_p.read_text())
        train_ids, test_ids = set(split["train"]), set(split["test"])
        known = {f["satellite"]: f for f in cfg.get("known_faults", [])}
        suspect = cfg.get("suspect_orbits", {}) or {}
        alarms = (events[(events["capture_status"] == "normal") & events["severity"].isin(["warning", "critical"])]
                  .groupby("orbit_id")["fault_title"].agg(lambda x: ", ".join(sorted(set(x)))))

        def _role(r) -> tuple[str, str]:
            if r.orbit_id in train_ids:
                return "Training", "Healthy: used to learn normal ranges and to train the ML model"
            if r.orbit_id in test_ids:
                return "Testing", "Healthy, never used for learning: faults and harmless events are inserted here"
            if r.satellite in known:
                return "Real-fault check", f"Real fault: {known[r.satellite]['note']}"
            if r.is_ground_test:
                return "Kept out", "Ground test in the lab, not in orbit"
            if r.orbit_id in suspect:
                return "Kept out", f"Suspect: {suspect[r.orbit_id]}"
            if r.orbit_id in alarms.index:
                return "Kept out", f"Has a real alarm, so not clean: {alarms[r.orbit_id]}"
            return "Kept out", "Not in the clean pool"

        roles = orbits[["orbit_id", "satellite", "date", "duration_min"]].copy()
        roles[["Used for", "Why"]] = [list(_role(r)) for r in orbits.itertuples()]
        order = ["Training", "Testing", "Real-fault check", "Kept out"]
        what = {
            "Training": "Learn what normal looks like (normal ranges per satellite, sunlit and shadow) and train "
                        "the ML model. Faults are also inserted here to tune alarm sensitivity.",
            "Testing": "Never used for learning. Known faults and harmless events are inserted and the system is "
                       "scored on them: this is where the scorecard numbers come from.",
            "Real-fault check": "Satellites with real broken panels: the system must find these faults on its own.",
            "Kept out": "Not used as 'normal' data, because they are lab tests, look abnormal, or contain real alarms.",
        }
        counts = roles["Used for"].value_counts()
        icons = {"Training": "🔵", "Testing": "🟠", "Real-fault check": "🔴", "Kept out": "⚪"}
        st.markdown("\n".join(f"- {icons[g]} **{g}: {int(counts.get(g, 0))} recordings.** {what[g]}"
                              for g in order))
        st.caption(f"All {len(roles)} recordings are accounted for. Training and testing are split by whole "
                   f"recording (randomly, from the {len(train_ids) + len(test_ids)} clean ones), so the test score "
                   "comes from orbits the system has never seen.")

        import plotly.express as px
        plot = roles[roles["date"].notna()].assign(
            Satellite=lambda d: d["satellite"].map(lambda x: "NepaliSat" if x == "NEPALISAT" else x.capitalize()),
            Minutes=lambda d: d["duration_min"].round(0))
        fig_roles = px.scatter(
            plot, x="date", y="Satellite", color="Used for", symbol="Used for", category_orders={"Used for": order},
            color_discrete_map={"Training": "#378ADD", "Testing": "#EF9F27", "Real-fault check": "#D62728",
                                "Kept out": "#888780"},
            hover_data={"orbit_id": True, "Why": True, "Minutes": True, "date": "|%d %b %Y", "Satellite": False})
        fig_roles.update_traces(marker=dict(size=13, line=dict(width=1, color="rgba(255,255,255,0.7)")))
        fig_roles.update_layout(height=300, margin=dict(l=60, r=20, t=30, b=40), xaxis_title="Recording date",
                                yaxis_title="", legend=dict(orientation="h", y=1.15, x=0, title=""))
        st.plotly_chart(fig_roles, width="stretch", key="data_roles")
        st.caption("Each dot is one recording (the 2 lab tests have no date and are not shown). Hover for details.")

        st.markdown("**Every recording and its role**")
        pick = st.multiselect("Show", order, default=["Training", "Testing"], key="roles_filter")
        table = roles[roles["Used for"].isin(pick)].assign(
            Date=lambda d: d["date"].dt.strftime("%d %b %Y").fillna("lab test"),
            Minutes=lambda d: d["duration_min"].round(0).astype(int))
        table["_o"] = table["Used for"].map(order.index)
        st.dataframe(table.sort_values(["_o", "satellite", "date"])
                     [["orbit_id", "satellite", "Date", "Minutes", "Used for", "Why"]]
                     .rename(columns={"orbit_id": "Recording", "satellite": "Satellite"}),
                     hide_index=True, width="stretch", height=min(38 + 35 * len(table), 420))


def page_assumptions() -> None:
    _load()
    from eps_guard.assumptions import ASSUMPTIONS, STAGES, STATUS, by_stage, to_markdown

    st.subheader("Assumptions")
    st.caption("Everything the project assumes, from reading the raw spreadsheets to simulating the fix. Each "
               "assumption says why we believe it and what would go wrong if it is false.")
    counts = {k: sum(a.status == k for a in ASSUMPTIONS) for k in STATUS}
    c = st.columns(4)
    c[0].metric("Assumptions", len(ASSUMPTIONS), help=f"Across {len(STAGES)} stages of the pipeline")
    for col, k in zip(c[1:], STATUS):
        col.metric(f"{STATUS[k][0]} {STATUS[k][1]}", counts[k])
    st.caption("✅ **Checked**: verified against the data or the dataset paper · 🟡 **Judgement**: a reasonable "
               "engineering choice, not verified · ⚠️ **Risk**: a known weakness that limits the results")

    groups = by_stage()
    stage_title = {s.code: s.title for s in STAGES}
    st.dataframe(pd.DataFrame([{"Stage": f"{s.code}. {s.title}", "What it covers": s.question,
                                **{f"{STATUS[k][0]} {STATUS[k][1]}": sum(a.status == k for a in groups[s.code]) for k in STATUS}}
                               for s in STAGES]), hide_index=True, width="stretch")

    risks = [a for a in ASSUMPTIONS if a.status == "risk"]
    with st.container(border=True):
        st.markdown(f"**⚠️ Biggest risks ({len(risks)})**")
        st.markdown("\n".join(f"- **{a.id}** ({stage_title[a.stage]}): {a.text} *If wrong:* {a.if_wrong}"
                               for a in risks))

    f1, f2 = st.columns([3, 1])
    show = f1.multiselect("Show", list(STATUS), default=list(STATUS), key="asm_filter",
                          format_func=lambda k: f"{STATUS[k][0]} {STATUS[k][1]}")
    f2.download_button("⬇️ Download all (Markdown)", to_markdown(), file_name="eps_guard_assumptions.md",
                       mime="text/markdown", key="asm_download")
    tabs = st.tabs([f"{s.code}. {s.title}" for s in STAGES])
    for tab, s in zip(tabs, STAGES):
        with tab:
            st.caption(s.question)
            items = [a for a in groups[s.code] if a.status in show]
            if not items:
                st.caption("No assumptions with the selected status here.")
            for a in items:
                icon, label = STATUS[a.status]
                with st.container(border=True):
                    st.markdown(f"**{icon} {a.id}. {a.text}**")
                    w1, w2 = st.columns(2)
                    w1.markdown(f"*Why we assume it*  \n{a.why}")
                    if a.if_wrong and a.if_wrong != "-":
                        w2.markdown(f"*If it is wrong*  \n{a.if_wrong}")
                    else:
                        w2.markdown("*If it is wrong*  \nNo real impact: this is how the method is designed.")


def page_scorecard() -> None:
    _load()
    from eps_guard.inject import SUBTLE
    from eps_guard.demo import SCENARIO_INFO as _SI
    from eps_guard.verdict import LABELS as VLABELS, predict_windows

    st.subheader("Detection scorecard")
    st.caption("Every recording is cut into 5-minute windows and each window gets one verdict. The scores below "
               "come from the 14 held-out test recordings, with known faults and harmless events inserted, so the "
               "true answer is known for every window.")
    lg = st.columns(3)
    lg[0].markdown("🟩 **Normal**  \nEverything as expected")
    lg[1].markdown("🟦 **Normal: eclipse-related**  \nLooks unusual, explained by shadow or dimming (not a fault)")
    lg[2].markdown("🟥 **Anomaly**  \nA real problem")
    sc, wins = get_scorecard()
    if sc is None:
        st.info("Run `.venv/bin/eps-guard inject` and `.venv/bin/eps-guard scorecard` first.")
    else:
        modes = list(sc["modes"])
        mode = st.radio("Detector", modes, index=len(modes) - 1, horizontal=True, key="sc_mode",
                        format_func={"rules": "Rules only", "rules+ml": "Rules + ML (default)"}.get)
        s = sc["modes"][mode]
        k = st.columns(3) + st.columns(3)
        k[0].metric("Eclipse windows wrongly flagged", f"{s['eclipse_flagged_as_anomaly']:.1%}",
                    help="Shadow or dimming windows that the system called an anomaly (false alarm)")
        k[1].metric("Normal windows wrongly flagged", f"{s['normal_flagged_as_anomaly']:.1%}")
        k[2].metric("'Anomaly' verdicts that were real", f"{s['per_class']['anomaly']['precision']:.1%}")
        k[3].metric("Windows with the right verdict", f"{s['accuracy']:.1%}",
                    help=f"Clear faults only: {s['clear_faults_only']['accuracy']:.1%}")
        k[4].metric("Anomaly windows caught (all faults)", f"{s['per_class']['anomaly']['recall']:.1%}")
        k[5].metric("Anomaly windows caught (clear faults)", f"{s['clear_faults_only']['anomaly_recall']:.1%}",
                    help="Excluding the two subtle faults (sensor gain error, battery temperature drift)")
        left, right = st.columns([3, 2])
        with left:
            st.plotly_chart(_confusion_fig(s["confusion"]), width="stretch", key="score_confusion")
        with right:
            st.markdown("**How to read it**")
            st.markdown(
                f"- Each row is the true situation; each column the system's verdict.\n"
                f"- The diagonal is correct. Off-diagonal cells are mistakes.\n"
                f"- **Eclipse → Anomaly** is the false-alarm cell for shadow: "
                f"{s['confusion']['eclipse']['anomaly']} of {s['per_class']['eclipse']['support']:,} windows.\n"
                f"- **Anomaly → Normal/Eclipse** are missed windows: mostly the two subtle faults, and the first "
                f"minutes of a fault before enough evidence builds up (a dead panel needs ~10 min of sunlight).\n"
                f"- **Eclipse → Normal** are mostly shallow partial solar eclipses that look like ordinary sunlight, "
                f"and windows on the edge of shadow.")
        per = pd.DataFrame(s["per_scenario"])
        per.insert(1, "inserted", per["scenario"].map(lambda x: _SI.get(x, (x,))[0]))
        per["type"] = per["scenario"].map(lambda x: "harmless" if not _SI.get(x, ("", "", True))[2]
                                          else "subtle fault" if x in SUBTLE else "fault")
        st.markdown("**Per inserted situation**")
        st.dataframe(per[["inserted", "type", "windows", "accuracy", "eclipse_misflag", "normal_misflag"]]
                     .rename(columns={"accuracy": "windows right", "eclipse_misflag": "eclipse windows flagged",
                                      "normal_misflag": "normal windows flagged"}),
                     width="stretch", hide_index=True,
                     column_config={"windows right": st.column_config.ProgressColumn(min_value=0, max_value=1,
                                                                                     format="%.2f")})
        st.markdown("**Timeline of one test recording**")
        w = wins[wins["mode"] == mode]
        c1, c2 = st.columns([2, 3])
        scen_pick = c1.selectbox("Inserted situation", sorted(w["scenario"].unique()),
                                 format_func=lambda x: _SI.get(x, (x,))[0], key="sc_scen")
        run_pick = c2.selectbox("Run", sorted(w.loc[w["scenario"] == scen_pick, "run_id"].unique()), key="sc_run")
        rw = w[w["run_id"] == run_pick].sort_values("window")
        st.plotly_chart(viz.verdict_strip(rw, rw), width="stretch", key="score_test_strip")
        ok = (rw["truth"] == rw["pred"]).mean()
        st.caption(f"{ok:.0%} of this recording's windows got the right verdict. Hover a block for the reason.")

    st.divider()
    st.markdown("**Verdicts on a real recording**")
    st.caption("No ground truth here; this shows how a real orbit is read: normal in sunlight, eclipse-related in "
               "shadow, anomaly where a problem is detected.")
    real_ids = orbits.loc[~orbits["is_ground_test"], "orbit_id"].tolist()
    rid = st.selectbox("Recording", real_ids, index=real_ids.index("TSURU_2022-01-24")
                       if "TSURU_2022-01-24" in real_ids else 0, key="sc_real",
                       help="Tsuru 24 Jan 2022 shows all three verdicts; Raavana is anomaly throughout "
                            "because its +Y panel is dead for the whole recording.")
    g_real = tel[tel["orbit_id"] == rid]
    pw = predict_windows(g_real, events[events["orbit_id"] == rid])
    st.plotly_chart(viz.verdict_strip(pw), width="stretch", key="score_real_strip")
    vc = pw["pred"].value_counts()
    st.caption(" · ".join(f"{VLABELS[c]}: {int(vc.get(c, 0))} windows" for c in ["normal", "eclipse", "anomaly"]))


def page_whole_orbit() -> None:
    _load()
    from eps_guard.advisor import auto_writer
    from eps_guard.demo import SCENARIO_INFO, demo_recordings, run_demo

    st.subheader("Whole-orbit test")
    st.caption("A test on a complete recording (about one orbit) at once, after the fact: pick a problem, insert "
               "it into a healthy recording the system has never learned from, then see it detected, diagnosed "
               "and given a suggested fix. Or run the same steps on a real recording. For detection as the data "
               "arrives, use Instant detection.")
    source = st.radio("Data", ["Insert a fault into a healthy recording", "Analyse a real recording"],
                      horizontal=True, key="demo_source")
    c1, c2, c3 = st.columns([2, 2, 1])
    if source.startswith("Insert"):
        scen = c1.selectbox("Problem to insert", list(SCENARIO_INFO), format_func=lambda k: SCENARIO_INFO[k][0],
                            key="demo_scen")
        rec = c2.selectbox("Healthy recording (never used for learning)", demo_recordings(cfg), key="demo_rec")
        seed = int(c3.number_input("Placement", 0, 99, 0, key="demo_seed",
                                   help="Change this number to put the fault at a different place"))
        st.info(f"**What gets inserted:** {SCENARIO_INFO[scen][1]}")
    else:
        scen, seed = None, 0
        real = orbits.loc[~orbits["is_ground_test"], "orbit_id"].tolist()
        rec = c1.selectbox("Recording", real, index=real.index("RAAVANA_2021-02-13")
                           if "RAAVANA_2021-02-13" in real else 0, key="demo_real")
    gen_mode, why = auto_writer(cfg)
    st.caption("Suggested fix written by " + {"llm": "Claude.", "gemini": "Gemini (Google AI Studio)."}.get(
        gen_mode, f"the offline generator ({why})."))
    choice = (rec, scen, seed)
    if st.button("Run: insert, detect, diagnose, suggest", type="primary", key="demo_run"):
        with st.spinner("Running the pipeline…"):
            try:
                st.session_state["demo"] = (choice, run_demo(
                    cfg, tel, orbits, orbit_id=rec, scenario=scen, seed=seed, models=get_models(),
                    retriever=get_retriever(), advisor_mode="offline", history=events))
                d0 = st.session_state["demo"][1]
                if gen_mode != "offline" and d0.incidents:
                    from eps_guard.ground import suggest

                    _bg_submit("demo_ai", gen_mode, suggest, cfg, d0.incidents[0].to_dict(), orbits,
                               d0.source_orbit_id, mode=gen_mode, retriever=get_retriever())
                else:
                    st.session_state.get("ai_jobs", {}).pop("demo_ai", None)
            except ValueError as e:                     # the problem doesn't fit this recording
                st.session_state.pop("demo", None)
                st.error(str(e))
            except Exception as e:  # noqa: BLE001
                st.session_state.pop("demo", None)
                show_writer_error(e)
    saved = st.session_state.get("demo")
    if not saved or saved[0] != choice:
        st.caption("Choose the options above and press Run.")
    else:
        d = saved[1]
        # Step 1
        st.markdown("### 1 · Data fed in")
        if d.truth:
            label = SCENARIO_INFO[d.scenario][0]
            t = d.telemetry["t_min"].to_numpy()
            where = ", ".join(channel_label(c) for c in d.truth["channels"] if c in CHANNELS) or "battery / eclipse"
            st.write(f"**{label}** inserted into **{d.source_orbit_id}** "
                     + (f"on {where}, from minute {t[d.truth['start_idx']]:.1f} to {t[d.truth['end_idx']]:.1f}."
                        if d.truth["fault_type"] else "(harmless change)." if d.scenario != "control" else "(no change)."))
            fig_ba = _before_after(d)
            if fig_ba is not None:
                st.plotly_chart(fig_ba, width="stretch", key="demo_before_after")
        else:
            st.write(f"Real recording **{d.source_orbit_id}**, analysed as it was received.")
        # Step 2
        st.markdown("### 2 · Detect")
        alarms = d.events[d.events["severity"] != "info"]
        if d.verdict:
            v = d.verdict
            m = st.columns(4)
            if v["is_fault"]:
                m[0].metric("Fault caught?", "Yes" if v["detected"] else "No")
                m[1].metric("Right part named?", ("Yes" if v["attributed"] else "No") if v["detected"] else "–")
                m[2].metric("Time to detect", f"{v['delay_min']:.1f} min" if v["delay_min"] is not None else "–")
            else:
                m[0].metric("Harmless change", "No alarm ✓" if not len(alarms) else "Alarm raised")
            m[3].metric("Alarms raised", len(alarms))
        else:
            st.metric("Alarms raised", len(alarms))
        from eps_guard.verdict import predict_windows, truth_windows
        pw_d = predict_windows(d.telemetry, d.events)
        tw_d = truth_windows(d.telemetry, d.original, {**d.truth, "scenario": d.scenario}) if d.truth else None
        if tw_d is not None:
            tw_d = pw_d[["window", "start_min", "end_min"]].merge(tw_d, on="window")
        st.markdown("**Verdict for every 5-minute window**")
        st.plotly_chart(viz.verdict_strip(pw_d, tw_d), width="stretch", key="demo_strip")
        fig = viz.add_events(viz.orbit_timeseries(d.telemetry, title=d.run_id), d.telemetry, d.events)
        if d.truth and d.truth["fault_type"]:
            fig = viz.add_truth(fig, d.telemetry["t_min"].iat[d.truth["start_idx"]],
                                d.telemetry["t_min"].iat[d.truth["end_idx"]], "inserted fault")
        st.plotly_chart(fig, width="stretch", key="demo_ts")
        st.caption("Grey = eclipse. Green dashed box = where the fault was inserted. Coloured bands and ◆ = alarms.")
        if len(alarms):
            st.dataframe(alarms[["fault_title", "severity", "channel", "start_t_min", "duration_s", "message"]],
                         width="stretch", hide_index=True)
        # Step 3
        st.markdown("### 3 · Diagnose")
        top = d.incidents[0] if d.incidents else None
        if top is None or top.severity == "info":
            if d.verdict and not d.verdict.get("is_fault", True):
                st.success("No problem found. Correct: this change is harmless.")
            elif d.verdict.get("is_fault"):
                st.warning("No problem found. This fault was missed (subtle faults are caught only part of the time).")
            else:
                st.success("No problem found in this recording.")
        else:
            st.markdown(f"**{SEV_ICON[top.severity]} {top.fault_title}**")
            st.write(top.summary)
            a, b = st.columns([3, 2])
            with a:
                for e in top.evidence:
                    st.markdown(f"{VERDICT_ICON[e.verdict]} **{e.check}**: {e.detail}")
            with b:
                st.metric(f"Confidence ({top.confidence_label})", f"{top.confidence:.2f}")
                st.caption(f"Likely cause: {top.likely_cause or 'unknown'}")
            if len(d.incidents) > 1:
                st.caption("Other incidents: " + "; ".join(f"{i.fault_title} ({i.severity})" for i in d.incidents[1:]))
        # Step 4
        st.markdown("### 4 · Suggested solution")
        j = _bg_check("demo_ai")
        if j and j["state"] == "writing":
            _bg_writing_note(j)
            _bg_watch(["demo_ai"])
        elif j and j["state"] == "done" and j.get("result"):
            d.solution = j["result"]
        elif j and j["state"] == "failed":
            from eps_guard.advisor import explain_error

            we = explain_error(j["error"], j["writer"])
            st.warning(f"⚠️ **{_writer_name(j['writer'])} couldn't write a tailored suggestion: {we.title}.** "
                       f"{we.fix} The offline suggestion is shown.")
        if d.solution:
            show_solution(d.solution, key="demo")
        else:
            st.caption("Nothing to fix.")


MISSION_SPEED = 1.0     # mission minutes per real second: a ~90-minute orbit plays in ~90 s


def mission_minute(live: dict | None) -> float | None:
    """Current mission time in minutes (wall clock since start, compressed 60×)."""
    if not isinstance(live, dict) or not live.get("mission"):
        return None
    m = live["mission"]
    if m.get("stopped_at") is not None:
        return float(m["stopped_at"])
    return float(min((time.time() - m["start"]) * MISSION_SPEED, live["end_min"]))


def mission_running(live: dict | None) -> bool:
    m = mission_minute(live)
    return m is not None and not live["mission"].get("ended") and live["mission"].get("stopped_at") is None \
        and m < live["end_min"]


def mission_step(live: dict, minute: float) -> int:
    """Index of the last live update received by ``minute`` (0 before the first one)."""
    t = live["res"].steps["t_min"].to_numpy()
    return max(0, int(np.searchsorted(t, minute + 1e-9, side="right")) - 1)


def _end_tickets(live: dict, stopped: bool) -> None:
    from eps_guard.ground import log

    t = _ticket(live.get("ticket"))
    if not t:
        return
    m = mission_minute(live)
    if stopped and t["status"] in ("new", "acknowledged", "fix_sent", "onboard"):
        t["status"] = "closed"
        log(t, m, "Closed: the mission was stopped")
    elif t["kind"] == "action" and t["status"] in ("new", "acknowledged"):
        t["status"] = "unresolved"
        log(t, m, "Not resolved: no operator response before the end of the recording", unread=True)
        st.session_state["toast"] = (f"Ticket {t['id']} not resolved: no response before the recording ended",
                                     "⛔")
    elif t["status"] == "fix_sent":
        t["status"] = "unconfirmed"
        log(t, m, "Recording ended before the fix could be confirmed", unread=True)


def mission_tick() -> bool:
    """Advance the mission: send the ticket when the alarm is reached, close it when the outcome is
    reached or the recording ends. Safe to call on every page and every second. True if anything changed."""
    polled = _poll_ai()
    live = st.session_state.get("live")
    if not isinstance(live, dict) or not live.get("mission") or live["mission"].get("ended"):
        return polled
    m = mission_minute(live)
    k = mission_step(live, m)
    changed = polled
    if live["notify"] and live.get("ticket") is None and live["alarm_k"] is not None and k >= live["alarm_k"]:
        _send_ticket(live, live["alarm_k"])
        changed = True
    changed = _update_ticket(live, k) or changed
    stopped = live["mission"].get("stopped_at") is not None
    if stopped or m >= live["end_min"]:
        live["mission"]["ended"] = True
        _end_tickets(live, stopped)
        changed = True
    return changed


def mission_clock() -> None:
    """Small clock for the sidebar."""
    live = st.session_state.get("live")
    m = mission_minute(live)
    if m is None:
        return
    end = live["end_min"]
    state = "running" if mission_running(live) else ("stopped" if live["mission"].get("stopped_at") is not None
                                                      else "ended")
    st.markdown(f"**⏱ Mission minute {m:.0f} of {end:.0f}** · {state}")
    st.progress(min(m / end, 1.0) if end else 0.0)
    t = _ticket(live.get("ticket"))
    if t and t["status"] in ("new", "acknowledged") and t["kind"] == "action":
        st.caption(f"🔴 {t['id']} waiting {m - t['minute']:.0f} min for the operator")


def _ticket_notes(live: dict) -> list[dict]:
    """Ticket history as extra rows for the live event log."""
    t = _ticket(live.get("ticket"))
    if not t:
        return []
    icon = {"Alarm confirmed; ticket sent to the ground operator": "📨"}
    return [{"minute": h["minute"], "what": f"{icon.get(h['event'], '🧑‍🚀')} {h['event']}", "detail": ""}
            for h in t["history"]]


def _ticket(tid):
    return next((t for t in st.session_state.get("tickets", []) if t["id"] == tid), None)


from concurrent.futures import ThreadPoolExecutor  # noqa: E402

# Claude / Gemini write the tailored suggestion in the background, so a slow answer never freezes the app.
_AI_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="eps-writer")


def _writer_name(mode: str) -> str:
    from eps_guard.advisor import WRITER_LABELS

    return WRITER_LABELS.get(mode, mode).split(" (")[0]


def _start_ai(t: dict) -> None:
    """Ask Claude or Gemini for a tailored suggestion for this ticket, in the background."""
    from eps_guard.advisor import auto_writer
    from eps_guard.ground import suggest

    mode, _ = auto_writer(cfg)
    if mode == "offline" or not t.get("incident"):
        return
    job = _AI_POOL.submit(suggest, cfg, t["incident"], orbits, t["source"], mode=mode, retriever=get_retriever())
    t["ai"] = {"state": "writing", "writer": mode, "started": time.time(), "job": job}


def _poll_ai() -> bool:
    """Pick up finished background suggestions. True if a ticket changed."""
    from eps_guard.advisor import explain_error
    from eps_guard.ground import log

    changed = False
    live = st.session_state.get("live")
    for t in st.session_state.get("tickets", []):
        ai = t.get("ai") or {}
        if ai.get("state") != "writing" or not ai["job"].done():
            continue
        minute = (mission_minute(live) if isinstance(live, dict) and live.get("ticket") == t["id"] else None) \
            or t["minute"]
        name = _writer_name(ai["writer"])
        try:
            t["solution"] = ai["job"].result()
            ai["state"] = "done"
            log(t, minute, f"{name} wrote a tailored suggestion ({time.time() - ai['started']:.0f} s)", unread=True)
            st.session_state["toast"] = (f"✍️ {name}'s suggestion for ticket {t['id']} is ready", "✍️")
        except Exception as e:  # noqa: BLE001
            we = explain_error(e, ai["writer"])
            ai.update(state="failed", error={"title": we.title, "fix": we.fix, "details": we.details})
            log(t, minute, f"{name} couldn't write a tailored suggestion: {we.title}", unread=True)
        ai["job"] = None
        changed = True
    return changed


def _ai_pending() -> bool:
    return any((t.get("ai") or {}).get("state") == "writing" for t in st.session_state.get("tickets", []))


def _retry_ai(tid: str) -> None:
    t = _ticket(tid)
    if t:
        _start_ai(t)


def _send_ticket(live: dict, k: int) -> None:
    """Create the ground-operator ticket for the alarm at live update ``k``."""
    from eps_guard.ground import diagnose, log, new_ticket
    from eps_guard.response import RESPONDER_BY_FAULT, RESPONSES

    res = live["res"]
    row = res.steps.iloc[k]
    raised = res.alarms[(res.alarms["raised_min"] <= row["t_min"]) & (res.alarms["fault_type"] != "response")]
    alarms = raised.tail(3)[["fault", "fault_type", "channel", "raised_min", "message"]].to_dict("records")
    diag_err = None
    with st.spinner("Building the diagnosis for the operator…"):
        try:
            # Offline suggestion first (instant); Claude/Gemini then write theirs in the background.
            inc, sol = diagnose(cfg, res, k, orbits, live["source"], retriever=get_retriever(),
                                advisor_mode="offline")
        except Exception as e:  # noqa: BLE001  the alarm must reach the operator even without a diagnosis
            from eps_guard.advisor import explain_error

            inc, sol = None, None
            we = explain_error(e)
            diag_err = {"title": we.title, "fix": we.fix, "details": we.details}
    resp = RESPONSES.get(live["scenario"]) if live["scenario"] else None
    if live["mode"] == "onboard":
        responder = {"who": "On board (automatic)", "action": resp.onboard}
    elif resp is not None:
        responder = {"who": "Ground operator (you)", "action": resp.operator, "outcome": resp.outcome}
    else:
        ft = (inc or {}).get("fault_type") or (alarms[0]["fault_type"] if alarms else "")
        who, act = RESPONDER_BY_FAULT.get(ft, ("Operator", "Investigate the reading"))
        responder = {"who": who, "action": act}
    tickets = st.session_state.setdefault("tickets", [])
    t = new_ticket(f"T{len(tickets) + 1:03d}", live["key"], live["label"], row["t_min"],
                   {"interactive": "action", "onboard": "onboard", "ack": "ack"}[live["mode"]],
                   alarms, inc, sol, responder)
    t["diagnosis_error"] = diag_err
    t["source"] = live["source"]
    _start_ai(t)
    if live["mode"] == "onboard" and res.fix:
        log(t, res.fix["t_min"], f"On board, automatic: {res.fix['action']}")
    tickets.append(t)
    live["ticket"] = t["id"]
    st.session_state["toast"] = (f"🔔 Alarm sent to the Ground operator: {t['title']} at minute {row['t_min']:.1f}",
                                 "🔴")


def _update_ticket(live: dict, k: int) -> bool:
    """Close the ticket once the replay has reached the confirmed outcome. True if it changed."""
    from eps_guard.ground import log, outcome_after_fix

    t = _ticket(live.get("ticket"))
    if not t or t["status"] not in ("fix_sent", "onboard") or not live["res"].fix:
        return False
    out = outcome_after_fix(live["res"])
    if not out or live["res"].steps["t_min"].iat[k] < out[1]:
        return False
    status, minute = out
    late = live["res"].fix.get("mode") == "late"
    text = {"resolved": "Fixed: readings normal for 3 updates in a row",
            "cleared": ("Alarm cleared, but the problem had already stopped by itself before the command arrived"
                        if late else "Alarm cleared, but by itself: the fix did not work"),
            "escalated": "Fix did not clear the alarm: escalated to engineering",
            "mitigated": "Mitigated and acknowledged"}[status]
    if t["status"] == "onboard":
        t["decision"] = t["decision"] or "on board"
    t["status"] = status
    log(t, minute, text, unread=True)
    st.session_state["toast"] = (f"Ticket {t['id']}: {text.lower()} (minute {minute:.1f})",
                                 "✅" if status == "resolved" else "⚠️")
    return True


LIVE_KEYS = ["live_src", "live_scen", "live_rec", "live_seed", "live_real", "live_step"]


def _restore_widgets(keys: list[str]) -> None:
    """Streamlit forgets a page's widget values when another page is shown; put them back."""
    for k in keys:
        if k not in st.session_state and f"_keep_{k}" in st.session_state:
            st.session_state[k] = st.session_state[f"_keep_{k}"]


def _remember_widgets(keys: list[str]) -> None:
    for k in keys:
        if k in st.session_state:
            st.session_state[f"_keep_{k}"] = st.session_state[k]


def _start_mission(lchoice, lrec, lscen, lseed, lstep) -> None:
    """Prepare the replay (all updates computed up front) and start the mission clock."""
    from eps_guard.demo import SCENARIO_INFO as _LSI
    from eps_guard.ground import alarm_step
    from eps_guard.inject import make_run
    from eps_guard.live import replay, respond_and_replay
    from eps_guard.response import RESPONSES

    for t in st.session_state.get("tickets", []):     # a new mission closes the previous run's tickets
        if t["status"] in ("new", "acknowledged", "fix_sent", "onboard"):
            t["status"], t["unread"] = "closed", False
            t["history"].append({"minute": t["minute"], "event": "Closed: a new mission was started"})
    live = None
    with st.spinner("Preparing the replay…"):
        if lscen:
            made = make_run(tel, lrec, lscen, np.random.default_rng(lseed), cfg, f"{lrec}__live_{lscen}_{lseed}",
                            persist=True)
            if made is None:
                st.error("This problem does not fit that recording. Pick another recording or placement.")
            else:
                frame, tr = made
                tdict = {"fault_type": tr.fault_type, "accepted": tr.accepted, "channels": tr.channels,
                         "start_t_min": float(frame["t_min"].iat[tr.start_idx]),
                         "end_t_min": float(frame["t_min"].iat[tr.end_idx])}
                thr = pd.read_csv(cfg.processed_dir / "injected" / "thresholds_train.csv")
                original = tel[tel["orbit_id"] == lrec]
                resp = RESPONSES.get(lscen)
                if resp is not None and resp.default == "onboard":
                    res, _ = respond_and_replay(cfg, frame, original, lscen, thr, tdict, who="onboard", step_s=lstep)
                    mode = "onboard"
                else:
                    res = replay(cfg, frame, thr, step_s=lstep, truth=tdict, latch=resp is not None)
                    mode = "interactive" if resp is not None else "none"
                live = {"res": res, "mode": mode, "scenario": lscen, "alarm_k": alarm_step(res, tdict["start_t_min"]),
                        "inputs": {"frame": frame, "original": original, "thr": thr, "truth": tdict}}
        else:
            thr = pd.read_csv(cfg.processed_dir / "thresholds.csv")
            res = replay(cfg, tel[tel["orbit_id"] == lrec], thr, step_s=lstep)
            live = {"res": res, "mode": "ack", "scenario": None, "inputs": None, "alarm_k": alarm_step(res)}
    if live is None:
        st.session_state.pop("live", None)
        return
    live.update({"choice": lchoice, "key": f"{lrec}|{lscen}|{lseed}|{lstep}",
                 "label": f"{lrec}" + (f" + {_LSI[lscen][0].lower()}" if lscen else ""), "source": lrec,
                 "ticket": None, "notify": live["mode"] in ("interactive", "onboard", "ack"),
                 "end_min": float(live["res"].steps["t_min"].iat[-1]),
                 "mission": {"start": time.time(), "stopped_at": None, "ended": False}})
    st.session_state["live"] = live


def _stop_mission() -> None:
    live = st.session_state.get("live")
    if isinstance(live, dict) and live.get("mission") and live["mission"].get("stopped_at") is None:
        live["mission"]["stopped_at"] = mission_minute(live)


def _mission_metrics(live: dict, upto: float) -> None:
    """Key numbers, only as far as the mission has got."""
    res = live["res"]
    sm = res.summary
    tr = res.truth
    t = _ticket(live.get("ticket"))
    first = sm.get("first_alarm_min")
    if tr and tr.get("fault_type"):
        a = live["alarm_k"]
        alarm_min = float(res.steps["t_min"].iat[a]) if a is not None else None
    else:
        alarm_min = first
    seen = alarm_min is not None and upto >= alarm_min
    c = st.columns(4)
    c[0].metric("Alarm", f"minute {alarm_min:.1f}" if seen else ("none yet" if upto < live["end_min"] else "none"))
    if tr and tr.get("fault_type") and seen:
        c[1].metric("Time to alarm", f"{alarm_min - tr['start_t_min']:.1f} min",
                    help="From the moment the fault started to the confirmed alarm")
    fx = res.fix
    if fx and upto >= fx["t_min"]:
        c[2].metric("Response", "On board" if fx["who"].startswith("on board") else "Operator")
        c[2].caption(f"at minute {fx['t_min']:.1f}")
    elif t and t["kind"] == "action" and t["status"] in ("new", "acknowledged"):
        c[2].metric("Response", "waiting")
        c[2].caption(f"{upto - t['minute']:.0f} min since the alarm")
    if t:
        from eps_guard.ground import STATUS

        icon, label = STATUS[t["status"]]
        c[3].metric("Ticket", f"{icon} {label.split(':')[0]}", help=label)
        c[3].caption(t["id"])


def _mission_view() -> None:
    """Live view at the current mission minute (re-run every second while the mission runs)."""
    live = st.session_state.get("live")
    if not isinstance(live, dict) or not live.get("mission"):
        return
    m = mission_minute(live)
    k = mission_step(live, m)
    res = live["res"]
    st.markdown(f"#### ⏱ Mission minute {m:.0f} of {live['end_min']:.0f}")
    st.progress(min(m / live["end_min"], 1.0))
    _mission_metrics(live, m)
    t = _ticket(live.get("ticket"))
    if t and t["kind"] == "action" and t["status"] in ("new", "acknowledged"):
        st.warning(f"🔔 Ticket {t['id']} ({t['title']}) was sent to the **Ground operator** at minute "
                   f"{t['minute']:.1f}. The satellite keeps flying: respond before the recording ends (minute "
                   f"{live['end_min']:.0f}), or the problem stays unresolved.")
    elif t and t["status"] == "fix_sent" and res.fix and m < res.fix["t_min"]:
        st.info(f"📡 Command approved. It reaches the satellite at the next ground pass, minute {res.fix['t_min']:.1f}.")
    if m < float(res.steps["t_min"].iat[0]):
        st.caption("Waiting for the first data…")
        return
    _live_render(res, k, st.container(), st.container(), st.container(), st.container(), notes=_ticket_notes(live))


def page_instant() -> None:
    _load()
    from eps_guard.demo import SCENARIO_INFO as _LSI, demo_recordings as _drecs
    from eps_guard.response import RESPONDER_BY_FAULT, RESPONSES

    if mission_tick():
        st.rerun()
    _restore_widgets(LIVE_KEYS + [k[6:] for k in st.session_state if str(k).startswith("_keep_live_k_")])
    st.session_state.setdefault("live_seed", 0)
    st.session_state.setdefault("live_step", 60)
    st.subheader("Instant detection")
    st.caption(f"The recording plays as a live mission: 1 second = {MISSION_SPEED:.0f} minute, so a ~90-minute "
               "orbit takes about 90 seconds. At every update the system sees only the data received so far. A "
               "problem is watched first and becomes an alarm only once confirmed (the rule's minimum time and at "
               "least 2 consecutive readings). The alarm goes to the **Ground operator** with a diagnosis and a "
               "suggested fix; the satellite does not wait for the answer.")
    lsrc = st.radio("Data", ["Insert a fault into a healthy recording", "Replay a real recording"], horizontal=True,
                    key="live_src")
    l1, l2, l3, l4 = st.columns([2, 2, 1, 1])
    if lsrc.startswith("Insert"):
        lscen = l1.selectbox("Problem to insert", list(_LSI), format_func=lambda k: _LSI[k][0], key="live_scen")
        lrec = l2.selectbox("Healthy recording (never used for learning)", _drecs(cfg), key="live_rec")
        lseed = int(l3.number_input("Placement", 0, 99, key="live_seed",
                                    help="Changes when, where and how strongly the fault is inserted"))
        resp = RESPONSES.get(lscen)
        if resp is None:
            st.caption("**Who responds:** nobody needs to. This change is harmless, so the system should stay quiet.")
        elif resp.default == "onboard":
            st.caption(f"**Who responds:** 🤖 on board, automatically: {resp.onboard.lower()}. The ground operator "
                       "gets a notification for information.")
        else:
            st.caption(f"**Who responds:** 🧑‍🚀 the ground operator (you), on the Ground operator page. Typical fix: "
                       f"{resp.operator.lower()}."
                       + (" Hardware can't be repaired in orbit, only mitigated." if resp.outcome == "mitigated" else ""))
    else:
        lscen, lseed = None, 0
        _real = orbits.loc[~orbits["is_ground_test"], "orbit_id"].tolist()
        if "TSURU_2022-01-24" in _real:
            st.session_state.setdefault("live_real", "TSURU_2022-01-24")
        lrec = l1.selectbox("Recording", _real, key="live_real")
        st.caption("**Who responds:** the first confirmed alarm goes to the Ground operator, who can only "
                   "acknowledge it: we can't know how a real fix would have changed the data.")
    lstep = l4.selectbox("Update every", [30, 60, 120], format_func=lambda v: f"{v} s of data", key="live_step")
    lchoice = (lrec, lscen, lseed, lstep)
    _remember_widgets(LIVE_KEYS)

    live = st.session_state.get("live")
    mine = isinstance(live, dict) and live.get("choice") == lchoice
    running = mine and mission_running(live)
    b1, b2, _ = st.columns([1, 1, 3])
    if b1.button("▶ Start mission" if not mine else "▶ Start again", type="primary", key="live_start",
                 disabled=running):
        _start_mission(lchoice, lrec, lscen, lseed, lstep)
        st.rerun()
    if running:
        b2.button("■ Stop mission", key="live_stop", on_click=_stop_mission)
    if not mine:
        st.caption("Choose the options above and press ▶ Start mission.")
    elif running:
        st.fragment(run_every=1.0)(_mission_view)()
    else:
        res = live["res"]
        nsteps = len(res.steps)
        st.markdown("#### Mission review")
        tr = res.truth
        if tr and tr.get("fault_type"):
            st.caption(f"Inserted: {_LSI[lscen][0]} from minute {tr['start_t_min']:.1f}.")
        elif lscen:
            st.caption(f"Inserted: {_LSI[lscen][0]} (harmless or unchanged; the system should stay quiet).")
        _mission_metrics(live, mission_minute(live))
        sm = res.summary
        t = _ticket(live.get("ticket"))
        if res.fix and t and t["status"] in ("resolved",) and sm.get("alarm_to_resolved_min") is not None:
            st.success(f"✅ Fixed: confirmed at minute {sm['resolved_min']:.1f}, {sm['fix_to_resolved_min']:.0f} min "
                       f"after the response and {sm['alarm_to_resolved_min']:.0f} min after the alarm.")
        elif t and t["status"] == "unresolved":
            st.error("⛔ Not resolved: the ground operator did not respond before the recording ended, so the alarm "
                     "stayed up for the rest of the orbit.")
        elif t and t["status"] == "unconfirmed":
            st.warning("⏳ The fix was sent but the recording ended before it could be confirmed.")
        elif live["mode"] in ("interactive", "onboard") and live["alarm_k"] is None:
            st.caption("No alarm was raised after the fault started, so nothing was sent to the operator.")
        if not lscen and len(res.alarms):
            st.markdown("**Who would respond to these alarms**")
            seen = res.alarms.drop_duplicates("fault_type")
            st.dataframe(pd.DataFrame([{"alarm": r.fault, "responder": RESPONDER_BY_FAULT.get(r.fault_type, ("Operator", ""))[0],
                                        "action": RESPONDER_BY_FAULT.get(r.fault_type, ("", "Investigate"))[1]}
                                       for r in seen.itertuples() if r.fault_type != "response"]),
                         hide_index=True, width="stretch")
        last = mission_step(live, mission_minute(live))
        skey = f"live_k_{hash(lchoice)}_{live['mission']['start']}"
        if skey not in st.session_state:
            st.session_state[skey] = last
        k = st.slider("Review the mission (minutes of data received)", 0, max(last, 1), key=skey,
                      format=f"step %d of {nsteps - 1}")
        _live_render(res, min(k, last), st.container(), st.container(), st.container(), st.container(), notes=_ticket_notes(live))
        st.caption("Purple dotted line = response applied. Green dashed box = where the fault was inserted.")

    with st.expander("Who responds to each problem (on board vs ground operator)"):
        st.markdown("Real spacecraft handle faults in two layers. **On board**: simple, reversible actions that must "
                    "happen within seconds (current limiters, load shedding, heater thermostats). **Ground "
                    "operators**: anything that needs judgement, approval or a command at the next ground-station "
                    "pass. Hardware that breaks can't be repaired in orbit, only worked around (mitigated).")
        st.dataframe(pd.DataFrame([{
            "Problem": _LSI[k][0], "Realistic responder": "On board" if r.default == "onboard" else "Ground operator",
            "On-board action": r.onboard or "–", "Operator action": r.operator or "–",
            "Outcome": {"resolved": "Fixed", "mitigated": "Mitigated (can't be repaired)"}[r.outcome],
            "Recovery": "gradual" if r.recovery == "gradual" else ("–" if r.outcome == "mitigated" else "immediate"),
        } for k, r in RESPONSES.items()]), hide_index=True, width="stretch")

    lat_dir = cfg.processed_dir / "live"
    st.divider()
    st.markdown("### Time to alarm on all test recordings")
    if (lat_dir / "latency_by_scenario.csv").exists():
        import json as _json
        lsum = _json.loads((lat_dir / "latency_summary.json").read_text())
        lat = pd.read_csv(lat_dir / "latency_by_scenario.csv")
        lat.insert(0, "problem", lat["scenario"].map(lambda x: _LSI.get(x, (x,))[0]))
        z = st.columns(3)
        z[0].metric("Faults caught live", f"{lsum['caught_live']:.0%}", f"{lsum['fault_runs']} runs", delta_color="off")
        z[1].metric("Median time to alarm", f"{lsum['median_time_to_alarm_min']:.1f} min")
        if lsum.get("benign_runs_with_alarm") is not None:
            z[2].metric("Harmless runs with an alarm", f"{lsum['benign_runs_with_alarm']:.0%}",
                        f"{lsum['benign_runs']} runs", delta_color="off")
        st.dataframe(lat[["problem", "runs", "caught_live", "median_min", "p90_min"]].rename(columns={
            "caught_live": "caught live", "median_min": "median minutes to alarm",
            "p90_min": "90 % of alarms within (min)"}), hide_index=True, width="stretch",
            column_config={"caught live": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f")})
        st.caption(f"Replayed with an update every {lsum['step_s']:.0f} s, so times are rounded up to the next "
                   "update. Measured from the moment the fault started to the confirmed alarm.")
    else:
        st.caption("Run `.venv/bin/eps-guard live` to measure time to alarm on all test recordings.")


def _decide(tid: str, decision: str) -> None:
    """Button callback: apply the operator's decision. The command reaches the satellite at the next
    ground pass after *now* (the current mission minute); the satellite never waited for it."""
    from eps_guard.ground import log
    from eps_guard.live import replay_with_fix

    t, live = _ticket(tid), st.session_state.get("live")
    if (not t or not isinstance(live, dict) or live.get("ticket") != tid or t["status"] not in ("new", "acknowledged")
            or not mission_running(live)):
        return
    now = mission_minute(live)
    cmd = st.session_state.get(f"op_cmd_{tid}") or ""
    fail = bool(st.session_state.get(f"op_fail_{tid}"))
    if decision == "escalate":
        t["status"] = "escalated"
        log(t, now, "Escalated to the engineering team; no command sent")
    else:
        delay = int(st.session_state.get(f"op_pass_{tid}") or 5)
        t_fix = now + delay
        inp = live["inputs"]
        res2 = replay_with_fix(cfg, inp["frame"], inp["original"], live["scenario"], inp["thr"], inp["truth"],
                               t_fix=t_fix, who="operator", works=not fail, mitigate=decision == "mitigate",
                               action=cmd, step_s=live["res"].step_s, latch=True, resume=live["res"])
        live["res"] = res2
        log(t, now, f"Operator approved: {cmd} ({now - t['minute']:.0f} min after the alarm)")
        if res2.fix["mode"] == "mitigated":
            t["status"] = "mitigated"
            log(t, t_fix, "Mitigated: acknowledged, power budget re-planned; the panel stays monitored")
        else:
            t["status"] = "fix_sent"
            log(t, t_fix, f"Command reaches the satellite at the next ground pass ({delay} min later)")
    t["decision"] = decision
    t["response_min"] = now
    st.session_state["toast"] = ("Decision sent. The satellite keeps flying: watch it on Instant detection.", "📡")


def _ack(tid: str, close: bool) -> None:
    """Button callback: the operator acknowledges a ticket."""
    from eps_guard.ground import log

    t = _ticket(tid)
    if not t:
        return
    if close:
        t["status"] = "closed"
    elif t["kind"] == "onboard":
        t["acked"] = True
    else:
        t["status"] = "acknowledged"
    log(t, t["minute"], "Acknowledged by the operator")


def res_mode(live: dict) -> str | None:
    fx = live["res"].fix if isinstance(live, dict) and live.get("res") is not None else None
    return fx.get("mode") if fx else None


def _fix_chart(t: dict, live: dict):
    import plotly.graph_objects as go
    from eps_guard.schema import channel_label

    res, faulty = live["res"], live["inputs"]["frame"].sort_values("t_min")
    ch = t["channel"] if t["channel"] in res.base.columns else None
    if ch is None:
        ch = next((c for c in (t["incident"] or {}).get("channels", []) if c in res.base.columns), None)
    if ch is None:
        return None
    base = res.base.sort_values("t_min")
    fig = go.Figure()
    fig.add_scatter(x=faulty["t_min"], y=faulty[ch], name="Without a fix", mode="lines",
                    line=dict(color="#888780", dash="dot", width=1.5))
    fig.add_scatter(x=base["t_min"], y=base[ch], name="With the response", mode="lines",
                    line=dict(color="#1D9E75", width=2))
    fig.add_vline(x=res.fix["t_min"], line=dict(color="#7F77DD", width=2, dash="dot"),
                  annotation_text="response", annotation_position="top left")
    fig.add_vline(x=t["minute"], line=dict(color="#D62728", width=1, dash="dash"),
                  annotation_text="alarm", annotation_position="top right")
    fig.update_layout(height=320, margin=dict(l=50, r=20, t=30, b=40), yaxis_title=channel_label(ch),
                      xaxis_title="Minutes since capture start", legend=dict(orientation="h", y=1.15, x=0))
    return fig


def _ticket_card(t: dict, live: dict | None) -> None:
    from eps_guard.ground import OPEN, STATUS, command_options, log
    from eps_guard.response import RESPONSES

    icon, label = STATUS[t["status"]]
    current = bool(live) and isinstance(live, dict) and live.get("ticket") == t["id"]
    with st.container(border=True):
        h1, h2 = st.columns([4, 1])
        h1.markdown(f"#### {icon} {t['id']} · {t['title']}")
        h1.caption(f"{t['run_label']} · alarm confirmed at minute {t['minute']:.1f}"

                   + (f" · channel `{t['channel']}`" if t["channel"] else ""))
        h2.markdown(f"**{label}**")
        if t["kind"] == "onboard":
            st.info(f"🤖 **Handled on board:** {t['responder']['action']}. No action needed; this notification is "
                    "for your information.")
        elif t["kind"] == "ack":
            st.caption(f"Recommended responder: {t['responder']['who']}: {t['responder']['action']}. This is a real "
                       "recording, so it can only be acknowledged.")
        if t.get("diagnosis_error"):
            d = t["diagnosis_error"]
            st.warning(f"⚠️ **The diagnosis couldn't be built: {d['title']}.** {d['fix']} The alarm itself is real "
                       "and still needs a decision.")
            if d.get("details"):
                st.caption(f"Details: {d['details']}")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Diagnosis**")
            inc = t["incident"]
            if inc:
                st.markdown(f"Likely cause: **{inc.get('likely_cause') or 'unknown'}**  \n"
                            f"Confidence: **{inc.get('confidence_label')}** ({inc.get('confidence', 0):.2f}) · "
                            f"severity {inc.get('severity')}")
                vicon = {"supports": "✅", "contradicts": "❌", "neutral": "➖"}
                ev = inc.get("evidence") or []
                if ev:
                    st.markdown("\n".join(f"- {vicon.get(e['verdict'], '➖')} **{e['check']}**: {e['detail']}"
                                           for e in ev[:6]))
            for a in t["alarms"]:
                st.caption(f"🚨 {a['fault']} on {a['channel']} (raised at minute {a['raised_min']:.1f})")
        with c2:
            st.markdown("**Suggested solution**")
            ai = t.get("ai") or {}
            if ai.get("state") == "writing":
                st.info(f"✍️ {_writer_name(ai['writer'])} is writing a tailored suggestion (started "
                        f"{time.time() - ai['started']:.0f} s ago; retried automatically if needed). The offline "
                        "suggestion is shown meanwhile.")
            elif ai.get("state") == "failed":
                e = ai["error"]
                st.warning(f"⚠️ **{_writer_name(ai['writer'])} couldn't write a tailored suggestion: {e['title']}.** "
                           f"{e['fix']} The offline suggestion is shown.")
                if e.get("details"):
                    st.caption(f"Details: {e['details']}")
                st.button("🔁 Retry", key=f"op_retry_{t['id']}", on_click=_retry_ai, args=(t["id"],))
            elif ai.get("state") == "done":
                st.caption(f"✍️ Written by {_writer_name(ai['writer'])}")
            sol = t["solution"]
            if sol:
                writer_fallback_notice(sol, compact=True)
                st.markdown(f"*{sol['solution']['headline']}*")
                st.markdown("\n".join(f"- {RISK_ICON.get(a['risk'], '')} {a['action']}"
                                       for a in sol["solution"]["immediate_actions"][:3]))
                with st.expander("Full suggested solution with sources"):
                    show_solution(sol, key=f"op_sol_{t['id']}")
            else:
                st.caption("No suggestion could be built from the data received so far.")

        if t["kind"] == "action" and t["status"] in ("new", "acknowledged"):
            if not current or not live.get("inputs") or not mission_running(live):
                st.caption("This mission is no longer running, so no command can be sent.")
            else:
                resp = RESPONSES[live["scenario"]]
                st.markdown("**Your decision**")
                d1, d2 = st.columns([3, 1])
                opts = command_options(t["solution"], resp.operator)
                d1.radio("Command to send", opts, key=f"op_cmd_{t['id']}",
                               format_func=lambda o: o + ("  (recommended)" if o == opts[0] else ""))
                st.session_state.setdefault(f"op_pass_{t['id']}", 5)
                d2.selectbox("Next ground-station pass in", [2, 5, 10, 20], key=f"op_pass_{t['id']}",
                             format_func=lambda v: f"{v} min",
                             help="The command reaches the satellite at the next pass, counted from now. Real "
                                  "passes are hours apart; compressed here to fit one recording.")
                d2.caption("⏱ Time left is shown by the mission clock in the sidebar")
                d2.checkbox("Simulate the fix failing", key=f"op_fail_{t['id']}",
                                   help="Demo option: the command has no effect")
                b1, b2, b3 = st.columns(3)
                hardware = resp.outcome == "mitigated"
                b1.button("🟦 Mitigate: re-plan the power budget" if hardware else "📡 Send fix command",
                          type="primary", key=f"op_send_{t['id']}", on_click=_decide,
                          args=(t["id"], "mitigate" if hardware else "fix"))
                if t["status"] == "new":
                    b2.button("👁️ Acknowledge", key=f"op_ack_{t['id']}", on_click=_ack, args=(t["id"], False))
                b3.button("⛔ Escalate to engineering", key=f"op_esc_{t['id']}", on_click=_decide,
                          args=(t["id"], "escalate"))
                if hardware:
                    st.caption("🟦 A hardware fault like this can't be repaired in orbit: the response is to work "
                               "around it.")
        elif t["kind"] == "ack" and t["status"] == "new":
            st.button("✔️ Acknowledge", key=f"op_ack_{t['id']}", on_click=_ack, args=(t["id"], True))
        elif t["kind"] == "onboard" and t["status"] == "onboard" and not t.get("acked"):
            st.button("✔️ Acknowledge", key=f"op_ack_{t['id']}", on_click=_ack, args=(t["id"], False))

        if t["status"] == "fix_sent":
            st.info("📡 Command sent. Watch it on **Instant detection**: the system checks that the readings return "
                    "to normal (3 clean updates in a row).")
        elif t["status"] == "unresolved":
            st.error("⛔ Not resolved: no response before the recording ended. The alarm stayed up for the rest of "
                     "the orbit.")
        elif t["status"] == "unconfirmed":
            st.warning("⏳ The command was sent, but the recording ended before the fix could be confirmed.")
        elif t["status"] == "escalated" and t["decision"] == "escalate":
            st.error("⛔ Escalated: no command was sent, so the alarm stays up while engineering investigates.")
        final = t["status"] in ("resolved", "cleared", "escalated", "mitigated")
        if final and current and live.get("inputs") and live["res"].fix:
            took = (f" You responded {t['response_min'] - t['minute']:.0f} min after the alarm."
                    if t.get("response_min") is not None else "")
            msg = {"resolved": ("success", "✅ **Fixed.** The readings are back to normal; the graph below shows "
                                           "the channel with and without the response." + took),
                   "cleared": ("warning", ("☑️ The alarm cleared, but the problem had already stopped by itself "
                                           "before your command reached the satellite, so the fix gets no credit. "
                                           "Respond faster next time." + took)
                               if res_mode(live) == "late" else
                               ("☑️ The alarm cleared, but the fault stopped by itself: the command did not work. "
                                "Review the procedure.")),
                   "escalated": ("error", "⛔ The command did not clear the alarm. Escalated to engineering."),
                   "mitigated": ("info", "🟦 Mitigated: the hardware fault is worked around and stays monitored.")}
            kind, text = msg[t["status"]]
            getattr(st, kind)(text)
            fig = _fix_chart(t, live) if res_mode(live) != "late" else None
            if fig is not None:
                st.plotly_chart(fig, width="stretch", key=f"op_fix_{t['id']}")
        with st.expander("Ticket history"):
            st.dataframe(pd.DataFrame(t["history"]).rename(columns={"minute": "minute", "event": "what happened"}),
                         hide_index=True, width="stretch")


def page_operator() -> None:
    _load()
    from eps_guard.ground import OPEN, STATUS

    if mission_tick():
        st.rerun()
    st.subheader("Ground operator")
    st.caption("Notifications from Instant detection. Each confirmed alarm arrives here with a diagnosis and a "
               "suggested fix, built only from the data received up to the alarm. You decide what is sent to "
               "the satellite; the system then checks whether it worked. Nothing is commanded without you.")
    tickets = st.session_state.get("tickets", [])
    if any(t.get("unread") for t in tickets):
        for t in tickets:
            t["unread"] = False
        st.rerun()
    if not tickets:
        st.info("No notifications yet. Start a replay in **Instant detection** with a problem inserted; when the "
                "alarm is confirmed, it lands here.")
        return
    m = st.columns(4)
    m[0].metric("Waiting for you", sum(t["status"] in ("new", "acknowledged") and t["kind"] != "onboard"
                                       for t in tickets))
    m[1].metric("Fix being checked", sum(t["status"] == "fix_sent" for t in tickets))
    m[2].metric("Fixed", sum(t["status"] == "resolved" for t in tickets))
    m[3].metric("Not fixed", sum(t["status"] in ("mitigated", "escalated", "unresolved", "unconfirmed")
                                 for t in tickets), help="Mitigated, escalated, or not resolved in time")
    if _ai_pending():
        def _watch_ai() -> None:
            if _poll_ai():
                st.rerun(scope="app")

        st.fragment(run_every=2.0)(_watch_ai)()
    live = st.session_state.get("live")
    if mission_running(live):
        st.caption(f"⏱ Mission minute {mission_minute(live):.0f} of {live['end_min']:.0f}: the satellite keeps "
                   "flying while you decide.")
    for t in reversed(tickets):
        _ticket_card(t, live if isinstance(live, dict) else None)


def page_recordings() -> None:
    _load()
    st.subheader("Real recordings")
    pc1, pc2 = st.columns([1, 2])
    sat = pc1.selectbox("Satellite", sorted(orbits["satellite"].unique()), key="cap_sat")
    sat_orbits = orbits[orbits["satellite"] == sat]

    def _label(r) -> str:
        flag = " ⚠" if (r.suspect_reason or r.is_ground_test) else ""
        n = int(ev_count.get(r.orbit_id, 0))
        return f"{r.orbit_id}{flag}" + (f"  · {n} event{'s' * (n != 1)}" if n else "")

    labels = {r.orbit_id: _label(r) for r in sat_orbits.itertuples()}
    orbit_id = pc2.selectbox("Recording", list(labels), format_func=labels.get, key="cap_rec")
    o = orbits.set_index("orbit_id").loc[orbit_id]
    g = tel[tel["orbit_id"] == orbit_id].reset_index(drop=True)
    ev = events[events["orbit_id"] == orbit_id]
    c = st.columns(3) + st.columns(3)
    c[0].metric(f"Samples (every {o.sample_period_s:g} s)", f"{int(o.n_samples):,}")
    c[1].metric("Duration", f"{o.duration_min:.0f} min")
    c[2].metric(f"In eclipse ({o.eclipse_min:.0f} min)", f"{o.eclipse_frac:.0%}")
    c[3].metric("Battery voltage", f"{o.vbat_min:.2f}–{o.vbat_max:.2f} V")
    c[4].metric("Net charge", f"{o.net_charge_mah:+.0f} mAh")
    sev = ev["severity"].value_counts()
    sev_txt = " ".join(f"{SEV_ICON[s]}{n}" for s, n in sev.items())
    c[5].metric(f"Rule events {sev_txt}".strip(), len(ev))
    if o.is_ground_test:
        st.warning("Ground test capture: not on-orbit data, excluded from baselines.")
    if o.suspect_reason:
        st.warning(f"Suspect capture: {o.suspect_reason}")
    fig = viz.add_events(viz.orbit_timeseries(g), g, ev)
    st.plotly_chart(fig, width="stretch", key="capture_ts")
    st.caption("Grey = eclipse. Coloured bands and ◆ markers = rule events (hover for details; "
               "red critical, orange warning). Red dotted lines = samples failing data-quality checks.")
    if len(ev):
        st.subheader("Events in this capture")
        for e in ev.itertuples():
            with st.expander(f"{SEV_ICON[e.severity]} {e.fault_title} · {channel_label(e.channel) if e.channel in CHANNELS else e.channel}"
                             f" · {e.start_t_min:.1f}–{e.end_t_min:.1f} min"):
                st.write(e.message)
                st.caption(f"{e.event_id} · rule `{e.rule_id}` · channels {e.channels} · {e.illumination}")
                fault_card(e.fault_type)
    with st.expander("Processed rows"):
        st.dataframe(g, width="stretch", height=320)


def page_incidents() -> None:
    _load()
    incs = get_incidents()
    st.subheader("Diagnosed incidents")
    st.caption("Related events are grouped into one incident (e.g. a current spike and the voltage sag it causes). "
               "Each incident gets automated evidence checks, a transparent confidence score, a most-likely cause "
               "and its fleet history. This evidence package is what the RAG step will use.")
    f1, f2, f3 = st.columns(3)
    st_sel = f1.multiselect("Capture status", ["normal", "suspect", "ground_test"], default=["normal"], key="inc_st")
    sev_sel = f2.multiselect("Severity", ["critical", "warning", "info"], default=["critical", "warning"], key="inc_sev")
    sat_sel = f3.multiselect("Satellite", sorted({i["satellite"] for i in incs}), key="inc_sat")
    shown = [i for i in incs if i["capture_status"] in st_sel and i["severity"] in sev_sel
             and (not sat_sel or i["satellite"] in sat_sel)]
    table = pd.DataFrame([{
        "id": i["incident_id"], "severity": f"{SEV_ICON[i['severity']]} {i['severity']}",
        "capture": i["orbit_id"], "fault": i["fault_title"],
        "channel": channel_label(i["channel"]) if i["channel"] in CHANNELS else i["channel"],
        "confidence": i["confidence"], "likely cause": i["likely_cause"], "events": len(i["event_ids"]),
    } for i in shown])
    if table.empty:
        st.info("No incidents match the filters.")
    else:
        st.dataframe(table, width="stretch", hide_index=True,
                     column_config={"confidence": st.column_config.ProgressColumn(min_value=0, max_value=1,
                                                                                   format="%.2f")})
        pick = st.selectbox("Open incident", [i["incident_id"] for i in shown],
                            format_func=lambda k: next(f"{k} · {i['fault_title']} · {i['orbit_id']}"
                                                       for i in shown if i["incident_id"] == k))
        inc = next(i for i in shown if i["incident_id"] == pick)
        st.markdown(f"### {SEV_ICON[inc['severity']]} {inc['fault_title']}")
        st.write(inc["summary"])
        c1, c2, c3 = st.columns(3)
        c1.metric(f"Confidence ({inc['confidence_label']})", f"{inc['confidence']:.2f}")
        c2.metric("Likely cause", "")
        c2.caption(inc["likely_cause"] or "unknown")
        rec = inc.get("recurrence") or {}
        c3.metric("Seen in captures", f"{rec.get('captures_with_same_fault', '–')} / "
                                      f"{rec.get('captures_of_satellite', '–')}")
        left, right = st.columns([3, 2])
        with left:
            st.markdown("**Evidence checks**")
            for e in inc["evidence"]:
                st.markdown(f"{VERDICT_ICON[e['verdict']]} **{e['check']}**: {e['detail']}")
        with right:
            st.markdown("**Confidence breakdown**")
            bd = pd.DataFrame(list(inc["confidence_breakdown"].items()), columns=["component", "value"])
            st.dataframe(bd, width="stretch", hide_index=True)
            st.caption("Capped to 0.05–0.95. Rule-based heuristic, not a calibrated probability.")
        g_inc = tel[tel["orbit_id"] == inc["orbit_id"]].reset_index(drop=True)
        ev_inc = events[events["event_id"].isin(inc["event_ids"]) & (events["orbit_id"] == inc["orbit_id"])]
        fig = viz.add_events(viz.orbit_timeseries(g_inc, title=f"{inc['incident_id']} · {inc['orbit_id']}"),
                             g_inc, ev_inc)
        fig = viz.add_truth(fig, inc["start_t_min"], inc["end_t_min"], "incident window")
        st.plotly_chart(fig, width="stretch", key="inc_ts")
        st.caption("Dashed box = incident window. Coloured bands / ◆ = the incident's events.")
        with st.expander("Related events"):
            st.dataframe(ev_inc[["event_id", "rule_id", "fault_type", "severity", "channel", "start_t_min",
                                 "duration_s", "message"]], width="stretch", hide_index=True)
        render_solution(inc)
        with st.expander("Fault catalogue entry"):
            fault_card(inc["fault_type"])
        import json as _json
        st.download_button("Download evidence package (JSON)", _json.dumps(inc, indent=2, default=float),
                           file_name=f"{inc['incident_id']}_{inc['orbit_id']}.json", mime="application/json")

    v = cfg.processed_dir / "incidents" / "diagnosis_validation.json"
    if v.exists():
        import json as _json
        vs = _json.loads(v.read_text())
        st.caption(f"Validation on injected test runs: an incident was found for {vs['incident_found']:.0%} of "
                   f"faults; when found, fault type and channel were right {vs['diagnosis_correct_given_found']:.0%} of "
                   f"the time ({vs['events_per_fault_run']} events → {vs['incidents_per_fault_run']} incidents per "
                   f"fault). Benign runs with an incident: {vs['benign_runs_with_incident']:.0%}.")


def _sol_playbook() -> None:
    import json as _json
    from collections import Counter  # noqa: F401

    cat = load_catalogue(cfg)  # noqa: F841
    st.markdown("### Fault playbook")
    st.caption("One entry per fault type the system can diagnose: what it means, the likely causes, what to check "
               "first and what the operator can do. Source: config/faults.yaml (project-written engineering "
               "notes; treat causes as hypotheses until confirmed).")
    overview = pd.DataFrame([{"Fault": f["title"], "Subsystem": f["subsystem"],
                              "Default severity": f.get("default_severity", ""),
                              "Causes": len(f.get("likely_causes", [])), "Checks": len(f.get("first_checks", [])),
                              "Actions": len(f.get("operator_actions", []))} for f in cat.values()])
    st.dataframe(overview, hide_index=True, width="stretch")
    ft = st.selectbox("Open a fault type", list(cat), format_func=lambda k: cat[k]["title"], key="play_pick")
    f = cat[ft]
    st.markdown(f"#### {f['title']}")
    st.caption(f"{f['subsystem']} · default severity: {f.get('default_severity', '–')}")
    st.write(f["description"])
    c1, c2, c3 = st.columns(3)
    c1.markdown("**Likely causes**\n" + "\n".join(f"- {x}" for x in f.get("likely_causes", [])))
    c2.markdown("**First checks**\n" + "\n".join(f"- {x}" for x in f.get("first_checks", [])))
    c3.markdown("**Operator actions**\n" + "\n".join(f"- {x}" for x in f.get("operator_actions", [])))


def _sol_evidence() -> None:
    import json as _json
    from collections import Counter  # noqa: F401

    cat = load_catalogue(cfg)  # noqa: F841
    st.markdown("### Evidence checks")
    st.caption("After alarms are grouped into an incident, these checks run automatically on the telemetry. Each "
               "one either supports the diagnosis (✅), argues against it (⚠️) or adds context (ℹ️), with the "
               "actual numbers. They decide the likely cause and the confidence score.")
    for name, used_for, question, meaning in EVIDENCE_CHECKS:
        st.markdown(f"**{name}** · *{used_for}*  \n{question}  \n→ {meaning}")
    incs_all = get_incidents()
    real = [i for i in incs_all if i["capture_status"] == "normal" and i["severity"] != "info"]
    cnt = Counter((e["check"], e["verdict"]) for i in real for e in i["evidence"])
    if cnt:
        used = (pd.DataFrame([{"Check": k[0], "Result": k[1], "Times": v} for k, v in cnt.items()])
                .pivot_table(index="Check", columns="Result", values="Times", fill_value=0).reset_index())
        st.markdown(f"**How often each check fired on the {len(real)} real incidents**")
        st.dataframe(used, hide_index=True, width="stretch")
    st.markdown("**Confidence score** = rule specificity (0.6 for a specific rule, 0.45 for 'outside normal "
                "range', 0.4 for ML) + 0.1 per supporting check − 0.15 per contradicting check + 0.1 if it "
                "recurs in other recordings + up to 0.1 for related alarms + 0.05 if critical, capped to "
                "0.05–0.95. It is a transparent rule of thumb, not a probability.")
    ex = next((i for i in real if i["fault_type"] == "panel_degradation"), real[0] if real else None)
    if ex:
        st.markdown(f"**Example: {ex['fault_title']} ({ex['orbit_id']})**")
        for e in ex["evidence"]:
            st.markdown(f"{VERDICT_ICON[e['verdict']]} **{e['check']}**: {e['detail']}")
        st.caption(f"Likely cause: {ex['likely_cause']} · confidence {ex['confidence']:.2f} "
                   f"({ex['confidence_label']})")


def _sol_kb() -> None:
    import json as _json
    from collections import Counter  # noqa: F401

    cat = load_catalogue(cfg)  # noqa: F841
    st.markdown("### Knowledge base")
    st.caption("The documents the suggested fixes cite. Each is split into short passages; for every incident "
               "the best-matching passages are retrieved and numbered [S1], [S2], ... so each recommendation "
               "can be traced to its source.")
    retr = get_retriever()
    docs = {}
    for ps in retr.passages:
        d = docs.setdefault(ps.path, {"Document": ps.title.split(" › ")[0], "Type": ps.kind,
                                      "Passages": 0, "Source": ps.source.split(" §")[0]})
        d["Passages"] += 1
    kind_name = {"authored": "Project notes", "catalogue": "Fault catalogue", "generated": "From our data",
                 "external": "Added document"}
    dtab = pd.DataFrame(docs.values())
    dtab["Type"] = dtab["Type"].map(kind_name)
    st.dataframe(dtab, hide_index=True, width="stretch")
    st.caption("Add datasheets, procedures or handbooks (.md, .txt, .pdf) to knowledge/external/ and run "
               "`eps-guard kb` to include them.")
    st.markdown("**Try the search**")
    q1, q2 = st.columns([3, 2])
    query = q1.text_input("Question or symptom", "solar panel produces no power while the face is lit",
                          key="kb_query")
    ft_opts = ["(none)"] + list(cat)
    qft = q2.selectbox("Fault type (boosts tagged passages)", ft_opts,
                       index=ft_opts.index("panel_open_circuit") if "panel_open_circuit" in ft_opts else 0,
                       format_func=lambda k: k if k == "(none)" else cat[k]["title"], key="kb_ft")
    hits = retr.search(query, None if qft == "(none)" else qft, k=5)
    for n, (ps, sc_) in enumerate(hits, 1):
        st.markdown(f"**[S{n}] {ps.title}** · score {sc_:.2f}  \n*{ps.source}*")
        st.caption(ps.text[:600] + ("…" if len(ps.text) > 600 else ""))


def _sol_build() -> None:
    import json as _json
    from collections import Counter  # noqa: F401

    cat = load_catalogue(cfg)  # noqa: F841
    st.markdown("### How a solution is built")
    st.markdown(
        "1. **Incident evidence**: the diagnosis, the evidence checks with their numbers, and how often the "
        "fault recurs.\n"
        "2. **Retrieved sources**: the best-matching knowledge-base passages, always including the fault's "
        "playbook entry.\n"
        "3. **Orbit context**: was this capture in a short-eclipse season, or near a solar eclipse? (Lunar "
        "eclipses have no effect on the power system.)\n"
        "4. **Generator**: Claude when an API key is set, otherwise an offline generator built from the playbook "
        "and the evidence. Both produce the same structure: likely causes, immediate actions, investigation "
        "steps, monitoring, operational impact and caveats.\n"
        "5. **Checks on the output**: every point must cite the sources it was given; unknown citations are "
        "removed and reported.")
    st.markdown("**Safety rules**")
    st.markdown("- Actions are ordered from lowest to highest risk; observation and planning come first.\n"
                "- Anything that commands the satellite (power cycling, load changes, safe mode) is marked "
                "medium or high risk and *needs the mission's procedure and team approval*.\n"
                "- Numbers are never invented: only values from the evidence are quoted.\n"
                "- If the evidence is weak, the solution says so instead of guessing.")
    real_inc = [i for i in get_incidents() if i["capture_status"] == "normal" and i["severity"] != "info"]
    if real_inc:
        st.markdown("**A real example**")
        pick = st.selectbox("Incident", [i["incident_id"] for i in real_inc], key="sol_example",
                            format_func=lambda k: next(f"{i['fault_title']} · {i['orbit_id']}"
                                                       for i in real_inc if i["incident_id"] == k))
        sol_files = sorted((cfg.processed_dir / "solutions").glob(f"{pick}__*.json"))
        if sol_files:
            show_solution(_json.loads(sol_files[-1].read_text()), key=f"example_{pick}")
        else:
            st.info("No saved recommendation for this incident yet. Generate one in the Incidents tab.")
