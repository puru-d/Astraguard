"""'How we built it' (steps 1-8) and the Results summary / test results pages.

Every step page follows the same template: what we did (numbered), why, evidence (charts and
metrics), output, and the assumptions made in that step (taken from eps_guard.assumptions).
"""

from __future__ import annotations

import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import ui
from eps_guard.assumptions import ASSUMPTIONS, STATUS

cfg = ui.cfg
P = cfg.processed_dir
RED, GREEN, GREY = "#D62728", "#1D9E75", "#888780"

SCEN = {k: v[0] for k, v in __import__("eps_guard.demo", fromlist=["SCENARIO_INFO"]).SCENARIO_INFO.items()}


# --------------------------------------------------------------------------- template pieces


def _header(n: int | None, title: str, goal: str) -> None:
    ui._load()
    st.subheader(f"Step {n} · {title}" if n else title)
    st.caption(goal)


def _did(items: list[str], why: str | None = None) -> None:
    st.markdown("#### What we did")
    st.markdown("\n".join(f"{i}. {s}" for i, s in enumerate(items, 1)))
    if why:
        st.markdown(f"**Why:** {why}")


def _output(rows: list[tuple[str, str]]) -> None:
    st.markdown("#### Output")
    st.dataframe(pd.DataFrame(rows, columns=["file or table", "what it holds"]), hide_index=True, width="stretch")


def _assumptions(stages: tuple[str, ...] = (), ids: tuple[str, ...] = ()) -> None:
    items = [a for a in ASSUMPTIONS if a.stage in stages or a.id in ids]
    st.markdown(f"#### Assumptions for this step ({len(items)})")
    counts = " · ".join(f"{STATUS[k][0]} {sum(a.status == k for a in items)} {STATUS[k][1].lower()}" for k in STATUS)
    st.caption(f"{counts}. ✅ checked against the data or the dataset paper · 🟡 our judgement · ⚠️ a real risk. "
               "All 74 are on the Assumptions page.")
    with st.container(border=True):
        for a in items:
            icon = STATUS[a.status][0]
            line = f"{icon} **{a.id}. {a.text}**  \n*Why:* {a.why}"
            if a.if_wrong and a.if_wrong != "-":
                line += f"  \n*If wrong:* {a.if_wrong}"
            st.markdown(line)


def _link(key: str, label: str) -> None:
    refs = getattr(ui, "PAGE_REFS", None)
    if refs and key in refs:
        st.page_link(refs[key], label=label, icon="➡️")


def _hist(values: pd.Series, lines: list[tuple[float, str]], title: str, xlab: str, key: str,
          nbins: int = 80, sample: int = 40000) -> None:
    v = values.dropna()
    if len(v) > sample:
        v = v.sample(sample, random_state=0)
    fig = px.histogram(v.to_frame("x"), x="x", nbins=nbins, color_discrete_sequence=["#378ADD"])
    for x, lab in lines:
        fig.add_vline(x=x, line=dict(color=RED, width=2, dash="dash"), annotation_text=lab,
                      annotation_position="top right")
    fig.update_layout(height=250, margin=dict(l=40, r=20, t=40, b=40), title=dict(text=title, font=dict(size=13)),
                      xaxis_title=xlab, yaxis_title="readings", bargap=0.02, showlegend=False)
    st.plotly_chart(fig, width="stretch", key=key)


def _csv(path) -> pd.DataFrame | None:
    return pd.read_csv(path) if path.exists() else None


@st.cache_data(show_spinner=False)
def _evidence() -> dict:
    from eps_guard.rule_docs import evidence

    ui._load()
    return evidence(ui.tel, ui.orbits, cfg)


def _need_report() -> bool:
    if not (P / "report" / "model_runs.csv").exists():
        st.info("Run `.venv/bin/eps-guard report` to compute these metrics, then reload.")
        return False
    return True


# --------------------------------------------------------------------------- overview

GLOSSARY = [
    ("Recording (orbit)", "One spreadsheet sheet: about one 92.6-minute orbit of telemetry"),
    ("Sunlit / eclipse", "Satellite in sunlight / in Earth's shadow (no eclipse flag in the data; we infer it)"),
    ("Regime", "Sunlit or eclipse; normal ranges are learned separately for each"),
    ("Channel", "One measurement, e.g. +Y panel voltage; 18 in total"),
    ("Normal range (band)", "The usual values of a channel, learned from healthy recordings"),
    ("MAD", "Median absolute deviation: a robust measure of spread, not fooled by outliers"),
    ("Inserted fault", "A realistic fault we add to a healthy recording, so the right answer is known"),
    ("Recall", "Of all real faults, the share the system caught"),
    ("Precision", "Of all alarms the system raised, the share that were real faults"),
    ("F1", "One number combining precision and recall (their harmonic mean)"),
    ("Accuracy", "Share of all cases judged correctly; misleading when one class dominates"),
    ("False-alarm rate", "Share of harmless runs where the system raised an alarm anyway"),
    ("Confirmation", "Live mode waits until a problem has lasted the rule's minimum time and 2 readings"),
    ("Incident", "Related alarms grouped into one problem, with evidence and a likely cause"),
    ("RAG", "Retrieval-augmented generation: find the relevant passages first, then write the suggestion from them"),
]


MAP_FILE = __import__("pathlib").Path(__file__).parent / "assets" / "system_map.html"


def page_overview() -> None:
    import streamlit.components.v1 as components

    _header(None, "System map", "The whole project on one page: how we got here (13 steps), how the system works "
            "(lettered A–Q), how we test it, the live response, results and limits. Links to each step and a "
            "glossary are below the map.")
    if not MAP_FILE.exists():
        st.info("Generate the map first: `.venv/bin/python docs/system_map/build_map.py`, then reload.")
    else:
        html = MAP_FILE.read_text()
        theme = getattr(getattr(st.context, "theme", None), "type", None)      # match the app's light/dark theme
        attr = f' data-theme="{theme}"' if theme in ("light", "dark") else ""
        doc = (f'<!doctype html><html{attr}><head><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width, initial-scale=1"></head>'
               f"<body>{html}</body></html>")
        components.html(doc, height=950, scrolling=True)
        st.download_button("⬇️ Download the system map (HTML)", doc, file_name="eps_guard_system_map.html",
                           mime="text/html", key="map_download")
    st.markdown("#### The steps")
    for key, label in [("step1", "1 · Data: columns, processing, created columns"),
                       ("step2", "2 · Normal behaviour: what healthy data looks like"),
                       ("step3", "3 · Training & testing split"),
                       ("step4", "4 · Detection rules: conditions and the evidence behind them"),
                       ("step5", "5 · ML models: what we tried and how well they did"),
                       ("step6", "6 · Diagnosis & evidence checks"),
                       ("step7", "7 · Knowledge base & suggested solutions"),
                       ("step8", "8 · Live detection & response"),
                       ("assumptions", "All assumptions (74)")]:
        _link(key, label)
    st.markdown("#### Glossary")
    st.dataframe(pd.DataFrame(GLOSSARY, columns=["term", "meaning"]), hide_index=True, width="stretch")


# --------------------------------------------------------------------------- step 1


def page_step1() -> None:
    from eps_guard.columns import orbits_table, telemetry_table

    _header(1, "Data", "From four Excel workbooks to one clean table with 52 columns, every reading labelled "
            "sunlit or eclipse.")
    o = ui.orbits
    _did([
        f"**Loaded** 4 workbooks ({', '.join(sorted(o['satellite'].unique()))}): {len(o)} sheets = {len(o) - 2} "
        "on-orbit recordings + 2 ground tests, 39 raw columns (raw hex code and converted value per sensor).",
        "**Trusted the raw hex code** over the converted value: a blank raw cell means *missing*, even where the "
        "spreadsheet shows 0.",
        "**Checked quality**: masked sensor error codes (FF/00), physically impossible values and single-reading "
        "glitches; rebuilt 734 broken timestamps from the sample counter.",
        "**Renamed** every sensor to a standard name with its unit (e.g. `py_voltage_v`).",
        "**Labelled sun or shadow** for every reading (≥ 2 panels above 2 V = sunlit) and found each eclipse.",
        "**Added 34 created columns**: time, quality, sun/shadow context, power and battery state.",
        "**Summarised each recording** in a second table (33 columns, one row per recording).",
    ], why="The detectors need clean numbers with units and the sun/shadow context; without it every eclipse "
           "would look like a power failure.")
    t1, t2, t3, t4 = st.tabs(["Raw data", "Column dictionary", "Processing", "One orbit"])
    with t1:
        ui._dt_data()
    with t2:
        st.markdown("#### Processed telemetry: 52 columns")
        tt = telemetry_table()
        n_sensor = 18
        st.caption(f"{n_sensor} sensor columns come from the workbooks ({len(tt[tt['source'] == 'raw'])} rows below, "
                   "{face} = py, px, mz, mx, pz); the rest are created by us. One row per reading.")
        src = st.radio("Show", ["All", "From the workbooks", "Created by us"], horizontal=True, key="col_src")
        if src != "All":
            tt = tt[tt["source"] == ("raw" if src.startswith("From") else "created")]
        st.dataframe(tt, hide_index=True, width="stretch", height=min(40 + 35 * len(tt), 640))
        st.markdown("#### Per-recording table: 33 columns")
        st.dataframe(orbits_table(), hide_index=True, width="stretch")
    with t3:
        ui._dt_proc()
        st.markdown("#### Data-quality flags per satellite")
        st.dataframe(pd.crosstab(ui.tel["satellite"], ui.tel["quality_flag"]), width="stretch")
    with t4:
        ui._dt_orbit()
    _output([("data/processed/raw.parquet", "Raw hex codes as read (source of truth)"),
             ("data/processed/telemetry.parquet / .csv", f"{len(ui.tel):,} readings × 52 columns"),
             ("data/processed/orbits.parquet / .csv", f"{len(o)} recordings × 33 columns")])
    _assumptions(stages=("P",))
    _link("step2", "Next: 2 · Normal behaviour")


# --------------------------------------------------------------------------- step 2


def page_step2() -> None:
    _header(2, "Normal behaviour", "Exploring the healthy data (EDA) to learn what normal looks like, per satellite "
            "and per sunlit/eclipse.")
    _did([
        "**Explored** every channel in sunlight and in shadow across the healthy recordings.",
        "**Checked the sun/shadow rule**: dark panels sit at ~1.3 V, lit ones at 4.5–5.7 V, so 2 V separates them; "
        "the battery charges in 99.75 % of readings labelled sunlit.",
        "**Learned normal ranges** for every satellite × sunlit/eclipse × channel: 0.1–99.9 % spread (+5 % margin) "
        "for stepped channels, median ± 4 MAD for temperatures.",
        "**Kept known faults out**: the faulty +Y panels and 4 suspect recordings don't teach 'normal'.",
    ], why="Fixed limits from a datasheet don't fit four different satellites; learned ranges do, and they also "
           "set the numbers for the rules in step 4.")
    ev = _evidence()
    c1, c2 = st.columns(2)
    with c1:
        _hist(ev["panel_voltage"]["value"], [(2.0, "2 V: sunlit above")],
              "Panel voltage, healthy panels: two clear groups", "panel voltage (V)", "s2_pv")
    with c2:
        _hist(ev["battery_current_eclipse"]["value"], [], "Battery current in eclipse (discharging)",
              "battery current (mA)", "s2_ib")
    ui._dt_normal()
    st.markdown("#### Learned normal ranges")
    thr = _csv(P / "thresholds.csv")
    if thr is not None:
        st.caption(f"{len(thr)} ranges (satellite * = fleet-wide fallback when a group has too few readings).")
        st.dataframe(thr, hide_index=True, width="stretch", height=320)
    _output([("data/processed/thresholds.csv", "Normal ranges per satellite × sun/shadow × channel"),
             ("notebooks/01_eda.ipynb", "Exploratory analysis")])
    _assumptions(stages=("L",))
    _link("step3", "Next: 3 · Training & testing split")


# --------------------------------------------------------------------------- step 3


def page_step3() -> None:
    _header(3, "Training & testing split", "Which recordings teach the system and which ones test it, and why "
            "they are kept apart.")
    _did([
        "**Built a clean pool** of 34 recordings: in orbit, not suspect, no real alarm, and not from Raavana or "
        "Uguisu (their +Y panel is faulty).",
        "**Split it at random** (fixed seed): 20 recordings to learn from, 14 held back for testing (40 %).",
        "**Learned and tuned only on the 20**: normal ranges, ML training, alarm thresholds and margins.",
        "**Inserted faults into the 14 test recordings** (10 fault types + 2 harmless situations, at random times "
        "and places): 308 test runs where the right answer is known.",
        "**Kept the real faults separate**: Raavana and Uguisu are used to check that the system finds real faults.",
    ], why="Scores measured on data the system has learned from would be too optimistic; splitting by whole "
           "recording stops near-identical neighbouring readings leaking between learning and testing.")
    ui.page_split_body()
    st.markdown("#### Try it yourself")
    st.caption("The Whole-orbit test inserts a problem into one of the 14 test recordings and runs the whole "
               "pipeline on it.")
    _link("whole_orbit", "Open the Whole-orbit test")
    _output([("data/processed/injected/split.json", "The 20 learning and 14 test recordings"),
             ("data/processed/injected/truth.parquet", "Every inserted fault: type, channels, start, end")])
    _assumptions(ids=("T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8", "L2", "L3", "M1", "P9"))
    _link("step4", "Next: 4 · Detection rules")


# --------------------------------------------------------------------------- step 4


def page_step4() -> None:
    from eps_guard.rule_docs import rule_table

    _header(4, "Detection rules", "Eleven rules, each describing how a healthy power system behaves; every limit "
            "comes from the healthy data or from battery practice.")
    _did([
        "**Listed the failure modes** a 1U CubeSat power system can have (dead or weak panel, frozen sensor, "
        "overheating, current spikes, broken charge path, low or hot battery, abnormal eclipse).",
        "**Wrote one physics rule per failure mode**, checked only in the regime where it makes sense (e.g. a dark "
        "panel is only suspicious in sunlight).",
        "**Set each limit from the healthy data** (step 2) with a safety margin, or from NiMH battery practice.",
        "**Added a minimum duration** to each rule so single noisy readings never alarm, and merged nearby alarms.",
        "**Added a general 'outside normal range' rule** for anything the specific rules don't cover, and tuned "
        "its margin on the learning recordings until no harmless run alarmed.",
        "**Checked on the real faults**: the dead (Raavana) and weak (Uguisu) +Y panels are found in every "
        "recording of those satellites.",
    ], why="Rules are explainable: an operator can see exactly why an alarm was raised, and each limit can be "
           "traced to evidence.")
    st.markdown("#### The 11 rules")
    st.caption("Conditions are read from config/eps.yaml, so this table always matches the code.")
    st.dataframe(rule_table(cfg), hide_index=True, width="stretch", height=430,
                 column_config={"condition": st.column_config.TextColumn(width="large"),
                                "why these numbers": st.column_config.TextColumn(width="large")})

    st.markdown("#### Evidence behind the limits (healthy recordings)")
    ev = _evidence()
    c1, c2 = st.columns(2)
    with c1:
        pr = ev["peak_ratio"]
        fig = px.strip(pr, x="ratio", y="kind", color="kind",
                       color_discrete_map={"healthy panel": "#378ADD", "RAAVANA +Y (known fault)": RED,
                                           "UGUISU +Y (known fault)": "#EF9F27"})
        fig.add_vline(x=cfg["rules"]["degraded_panel"]["ratio"], line=dict(color=RED, dash="dash"),
                      annotation_text="weak-panel limit 80 %")
        fig.update_layout(height=250, margin=dict(l=40, r=20, t=40, b=40), showlegend=False, yaxis_title="",
                          xaxis_title="panel peak voltage ÷ other panels' peak",
                          title=dict(text="Dead and weak panels separate clearly", font=dict(size=13)))
        st.plotly_chart(fig, width="stretch", key="s4_ratio")
        st.caption("Healthy panels: 0.97–1.04. Uguisu +Y: 0.56 (weak). Raavana +Y: 0 (dead).")
    with c2:
        _hist(ev["battery_current_eclipse"]["value"],
              [(cfg["rules"]["battery_overcurrent"]["discharge_limit_ma"], "spike limit 700 mA")],
              "Battery discharge in eclipse vs the spike limit", "battery current (mA)", "s4_ib")
    c3, c4 = st.columns(2)
    with c3:
        _hist(ev["panel_temp"]["value"], [(cfg["rules"]["panel_over_temperature"]["warning_c"], "55 °C")],
              "Panel temperature vs the overheating limit", "panel temperature (°C)", "s4_pt")
    with c4:
        _hist(ev["battery_voltage"]["value"], [(cfg["rules"]["battery_undervoltage"]["warning_v"], "3.85 V")],
              "Battery voltage vs the low-voltage limit", "battery voltage (V)", "s4_vb")
    el = ev["eclipse_length"]
    fig = px.histogram(el, x="longest_eclipse_segment_min", nbins=30, color_discrete_sequence=["#378ADD"])
    fig.add_vline(x=cfg["rules"]["eclipse_duration"]["max_eclipse_min"], line=dict(color=RED, dash="dash"),
                  annotation_text="38 min limit")
    fig.update_layout(height=230, margin=dict(l=40, r=20, t=40, b=40), xaxis_title="longest eclipse (min)",
                      yaxis_title="recordings", title=dict(text="Eclipse length per recording", font=dict(size=13)))
    st.plotly_chart(fig, width="stretch", key="s4_ecl")

    st.markdown("#### How each rule performed on the 308 test runs")
    rr = _csv(P / "report" / "rules.csv")
    if rr is not None:
        st.dataframe(rr.rename(columns={"rule_id": "rule", "inside_a_fault": "alarms inside a real fault",
                                        "share_inside_fault": "share inside a fault",
                                        "on_harmless_runs": "alarms on harmless runs"}),
                     hide_index=True, width="stretch")
        st.caption("Every rule alarm fell inside an inserted fault; none fired on a harmless run.")
    rs = _csv(P / "injected" / "rule_by_scenario.csv")
    if rs is not None:
        rs = rs.assign(problem=rs["scenario"].map(lambda s: SCEN.get(s, s)))
        st.markdown("**Per fault type (rules only)**")
        st.dataframe(rs[["problem", "runs", "recall", "attribution_acc", "median_delay_min", "runs_with_false_alarm",
                         "detected_as"]].rename(columns={"recall": "caught", "attribution_acc": "right channel",
                                                         "median_delay_min": "median delay (min)",
                                                         "runs_with_false_alarm": "runs with a false alarm"}),
                     hide_index=True, width="stretch",
                     column_config={"caught": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f")})
    bt = _csv(P / "injected" / "band_tuning.csv")
    if bt is not None:
        st.markdown("**Tuning the 'outside normal range' rule (learning recordings only)**")
        fig = px.scatter(bt, x="benign_false_alarm_rate", y="train_recall", color=bt["quantile_margin"].astype(str),
                         symbol=bt["k"].astype(str), hover_data=["k", "quantile_margin", "min_duration_s"],
                         labels={"benign_false_alarm_rate": "harmless runs with an alarm",
                                 "train_recall": "faults caught (learning runs)", "color": "margin"})
        b = cfg["rules"]["band"]
        pick = bt[(bt["k"] == b["k"]) & (bt["quantile_margin"] == b["quantile_margin"])
                  & (bt["min_duration_s"] == b["min_duration_s"])]
        if len(pick):
            fig.add_trace(go.Scatter(x=pick["benign_false_alarm_rate"], y=pick["train_recall"], mode="markers",
                                     marker=dict(size=18, color="rgba(0,0,0,0)", line=dict(color=RED, width=2)),
                                     name="chosen"))
        fig.update_layout(height=300, margin=dict(l=40, r=20, t=30, b=40))
        st.plotly_chart(fig, width="stretch", key="s4_tune")
        st.caption("Each point is one setting (k, margin, minimum duration). We chose the most sensitive setting "
                   "with no alarms on harmless runs (red circle).")
    _output([("config/eps.yaml", "Every rule limit and duration"), ("data/processed/events.*", "Alarms on the 50 "
             "real recordings"), ("data/processed/report/rules.csv", "Per-rule test results")])
    _assumptions(stages=("D",))
    _link("step5", "Next: 5 · ML models")


# --------------------------------------------------------------------------- step 5

MODELS = [
    ("Isolation Forest", "Isolates unusual combinations of readings with random splits; rare points are isolated "
     "fast", "Physics-aware features per reading (power, ratios, rates, sun/shadow)", "Healthy learning recordings",
     "Score above a quantile of the healthy scores"),
    ("PCA reconstruction", "Learns the main patterns of healthy data; a reading the patterns can't rebuild is "
     "unusual", "Same features", "Healthy learning recordings", "Reconstruction error above a quantile"),
    ("Virtual sensors (gradient boosting)", "One model per channel predicts it from all the other channels; a big "
     "gap between predicted and measured means that channel no longer fits", "Same features; one model per channel",
     "Healthy learning recordings (out-of-fold errors for calibration)",
     "Smoothed error above a per-channel limit; names the channel"),
]


def page_step5() -> None:
    _header(5, "ML models", "Three unsupervised models learn healthy behaviour; we measured each on its own and "
            "together with the rules, and kept the best combination.")
    _did([
        "**Built features** per reading: panel and battery power, ratios between panels, rates of change, sun/shadow.",
        "**Trained three models** on the 20 healthy learning recordings only (no fault labels needed).",
        "**Set each model's alarm threshold on the learning runs** with inserted faults: most sensitive setting "
        "with ≤ 5 % harmless runs alarmed and ≥ 90 % precision.",
        "**Measured on the 14 test recordings** (308 runs), each model alone and as *rules + ML* (ML alarms only "
        "where no rule fired).",
        "**Chose rules + virtual sensors**: the highest recall and F1 with almost no false alarms.",
    ], why="Rules only catch what we thought of. ML catches readings that stop fitting together, such as a slowly "
           "drifting sensor.")
    st.markdown("#### The three models")
    st.dataframe(pd.DataFrame(MODELS, columns=["model", "idea", "inputs", "trained on", "alarm when"]),
                 hide_index=True, width="stretch")
    if not _need_report():
        return
    runs = pd.read_csv(P / "report" / "model_runs.csv")
    st.markdown("#### Performance per test run (308 runs: 266 with a fault, 42 harmless)")
    st.caption("**Recall** = faults caught. **Precision** = alarms that were real. **F1** combines both. "
               "**Accuracy** = runs judged right (fault caught, or harmless run left quiet); with 266 of 308 runs "
               "being faults, a detector that always says 'fault' would already reach 86 %, so read it together "
               "with the false-alarm rate.")
    show = runs[["label", "recall", "precision", "f1", "accuracy", "false_alarm_rate_harmless", "correct_channel",
                 "median_delay_min"]].rename(columns={
                     "label": "detector", "false_alarm_rate_harmless": "harmless runs alarmed",
                     "correct_channel": "right channel", "median_delay_min": "median delay (min)"})
    st.dataframe(show.style.highlight_max(subset=["recall", "f1", "accuracy"], color="#2CA02C55")
                 .format(precision=3, na_rep="–"), hide_index=True, width="stretch")
    fig = go.Figure()
    for col, name in (("recall", "recall"), ("precision", "precision"), ("f1", "F1")):
        fig.add_bar(x=runs["label"], y=runs[col], name=name)
    fig.update_layout(barmode="group", height=320, margin=dict(l=40, r=20, t=30, b=120), yaxis_range=[0, 1.05],
                      legend=dict(orientation="h", y=1.12, x=0))
    st.plotly_chart(fig, width="stretch", key="s5_bars")

    win = pd.read_csv(P / "report" / "model_windows.csv")
    st.markdown("#### Performance per 5-minute window (6,410 windows: normal / eclipse / anomaly)")
    st.caption("Each window gets a verdict; the table shows accuracy, F1 per class and macro F1 (the average F1 "
               "of the three classes). 'Eclipse called anomaly' is the false-alarm rate on shadow.")
    st.dataframe(win[["label", "accuracy", "normal_f1", "eclipse_f1", "anomaly_precision", "anomaly_recall",
                      "anomaly_f1", "macro_f1", "eclipse_called_anomaly"]]
                 .rename(columns={"label": "detector"}).style.highlight_max(
                     subset=["accuracy", "anomaly_f1", "macro_f1"], color="#2CA02C55").format(precision=3),
                 hide_index=True, width="stretch")

    sr = _csv(P / "ml" / "scenario_recall.csv")
    if sr is not None:
        sr = sr.rename(columns={sr.columns[0]: "scenario"}).dropna(subset=["rules"])
        sr["scenario"] = sr["scenario"].map(lambda s: SCEN.get(s, s))
        m = sr.set_index("scenario")
        fig = px.imshow(m, text_auto=".2f", color_continuous_scale="Blues", zmin=0, zmax=1, aspect="auto")
        fig.update_layout(height=420, margin=dict(l=40, r=20, t=30, b=40), coloraxis_showscale=False,
                          title=dict(text="Faults caught, per fault type and detector", font=dict(size=13)))
        st.plotly_chart(fig, width="stretch", key="s5_heat")
        st.caption("ML alone misses most dead panels and spikes but helps with the subtle faults; combined with the "
                   "rules, virtual sensors lift the subtle faults without losing anything else.")
    tu = _csv(P / "ml" / "tuning.csv")
    if tu is not None:
        st.markdown("**Choosing each model's threshold (learning runs)**")
        tu = tu.assign(model=tu["detector"].map({"iforest": "Isolation Forest", "pca": "PCA", "virtual":
                                                 "Virtual sensors"}) + " · " + tu["mode"])
        fig = px.line(tu.sort_values("benign_false_alarm_rate"), x="benign_false_alarm_rate", y="recall",
                      color="model", markers=True, hover_data=["q", "min_duration_s", "precision"],
                      labels={"benign_false_alarm_rate": "harmless runs alarmed", "recall": "faults caught"})
        fig.add_vline(x=0.05, line=dict(color=RED, dash="dash"), annotation_text="5 % limit")
        fig.update_layout(height=320, margin=dict(l=40, r=20, t=30, b=40))
        st.plotly_chart(fig, width="stretch", key="s5_tune")
        st.caption("Each point is one threshold setting. More sensitive settings catch more faults but alarm on "
                   "harmless runs; we picked the best setting left of the 5 % line.")
    rc = _csv(P / "ml" / "real_check.csv")
    if rc is not None:
        st.markdown("**On the real recordings**")
        st.dataframe(rc, hide_index=True, width="stretch")
    _output([("data/processed/ml/models.pkl", "The three trained models and their thresholds"),
             ("data/processed/report/model_runs.csv, model_windows.csv", "The metrics above")])
    _assumptions(stages=("M",))
    _link("step6", "Next: 6 · Diagnosis & evidence")


# --------------------------------------------------------------------------- step 6


def page_step6() -> None:
    _header(6, "Diagnosis & evidence", "Turning alarms into one explained problem: grouped, checked against the "
            "physics, with a likely cause and a confidence.")
    _did([
        "**Grouped related alarms** into incidents (e.g. a current spike and the voltage sag it causes).",
        "**Ran automatic evidence checks** on the telemetry for each incident: is the dead panel's face lit? are "
        "the pulses regular? does it repeat in other recordings?",
        "**Picked the likely cause** from the most specific check that supports it.",
        "**Scored confidence** with a transparent formula (specific rule, checks for and against, recurrence).",
    ], why="An operator needs one problem with reasons, not a list of alarms.")
    dv = P / "incidents" / "diagnosis_validation.json"
    if dv.exists():
        d = json.loads(dv.read_text())
        c = st.columns(4)
        c[0].metric("Faults turned into an incident", f"{d['incident_found']:.1%}")
        c[1].metric("Right diagnosis when found", f"{d['diagnosis_correct_given_found']:.0%}")
        c[2].metric("Incidents per fault", f"{d['incidents_per_fault_run']:.2f}")
        c[3].metric("Harmless runs with an incident", f"{d['benign_runs_with_incident']:.0%}")
        st.caption("Measured on the 308 test runs. The right diagnosis is partly by construction, because the cause "
                   "rules know the shapes of the faults we insert (assumption G5).")
    ui._sol_evidence()
    _output([("data/processed/incidents/incidents.jsonl", "23 incidents on the real data, with evidence")])
    _assumptions(stages=("G",))
    _link("step7", "Next: 7 · Knowledge base & solutions")


# --------------------------------------------------------------------------- step 7

KB_INVENTORY = [
    ("Fault handbook", "knowledge/authored/eps_fault_handbook.md", "Written by us",
     "Per fault: what it means, causes, checks, operator actions (general small-satellite practice)"),
    ("BIRDS EPS system facts", "knowledge/authored/birds_eps_system.md", "Written by us",
     "The satellites, panels, battery and sensing, summarised from the dataset paper (Data in Brief 45, 2022)"),
    ("Eclipse & orbit notes", "knowledge/authored/eclipse_and_orbit.md", "Written by us",
     "Earth-shadow eclipses, solar eclipses by the Moon, why lunar eclipses don't matter"),
    ("Fleet baseline", "knowledge/generated/fleet_baseline.md", "Generated from our data",
     "Recordings, eclipse statistics, known faults and reviewed events"),
    ("Fault catalogue", "config/faults.yaml", "Project config",
     "One structured entry per fault type: description, causes, first checks, actions"),
    ("External documents", "knowledge/external/", "Your files",
     "Empty, ready for datasheets and procedures (.md, .txt, .pdf)"),
]


def page_step7() -> None:
    _header(7, "Knowledge base & solutions", "Every suggested fix is written from passages in this knowledge base "
            "and must cite them.")
    _did([
        "**Wrote three knowledge documents** (fault handbook, satellite facts, eclipse notes) and a fault catalogue.",
        "**Generated a fleet baseline** from our own data.",
        "**Split everything into short passages** (33) and indexed them for search by words (BM25) and by fault type.",
        "**For each incident, retrieved the best 6 passages** plus orbit context.",
        "**Generated the suggestion** with Claude (Anthropic key) or Gemini (Google AI Studio key), or an offline "
        "generator without a key, citing a passage for every point; uncited claims are removed.",
    ], why="Suggestions must be traceable and grounded, not invented.")
    st.markdown("#### What is in the knowledge base")
    retr = ui.get_retriever()
    counts = {}
    for ps in retr.passages:
        counts[ps.path] = counts.get(ps.path, 0) + 1

    def n_for(path: str) -> int:
        return sum(v for k, v in counts.items() if str(k).endswith(path.rstrip("/")) or path.rstrip("/") in str(k))

    inv = pd.DataFrame([{"source": a, "file": b, "type": c, "content": d, "passages": n_for(b)}
                        for a, b, c, d in KB_INVENTORY])
    st.dataframe(inv, hide_index=True, width="stretch")
    st.caption(f"{len(retr.passages)} passages in total.")
    re_p = P / "kb" / "retrieval_eval.json"
    if re_p.exists():
        r = json.loads(re_p.read_text())
        st.metric("Incidents with the right playbook passage in the top 6", f"{r['hit@6']:.0%}",
                  help=f"Measured on the {r['incidents']} real incidents")
    t1, t2, t3 = st.tabs(["Fault playbook", "Search the knowledge base", "How a solution is built"])
    with t1:
        ui._sol_playbook()
    with t2:
        ui._sol_kb()
    with t3:
        ui._sol_build()
    _output([("data/processed/kb/passages.jsonl", "The 33 indexed passages"),
             ("data/processed/solutions/", "Suggested fixes per incident")])
    _assumptions(stages=("S",))
    _link("step8", "Next: 8 · Live detection & response")


# --------------------------------------------------------------------------- step 8


def page_step8() -> None:
    from eps_guard.response import RESPONSES

    _header(8, "Live detection & response", "Running the same rules on data as it arrives, then handing the alarm "
            "to whoever responds.")
    _did([
        "**Replayed recordings update by update** (one update per minute of data), using only the data received "
        "so far.",
        "**Added confirmation**: a problem is *watched* first and becomes an alarm only after the rule's minimum "
        "time and 2 consecutive readings.",
        "**Measured time to alarm** on all 308 test runs.",
        "**Assigned a responder per fault**: on board (automatic) or the ground operator.",
        "**Simulated the response** for inserted faults: the fault is removed from the response time on, at once "
        "or gradually; the system confirms the fix after 3 clean updates.",
        "**Built the mission clock and the ground-operator tickets** (diagnosis + suggestion at the alarm).",
    ], why="In operations nobody waits for a whole orbit; the alarm has to come while the problem is happening.")
    lat = P / "live" / "latency_summary.json"
    if lat.exists():
        s = json.loads(lat.read_text())
        c = st.columns(3)
        c[0].metric("Faults caught live", f"{s['caught_live']:.0%}")
        c[1].metric("Median time to alarm", f"{s['median_time_to_alarm_min']:.1f} min")
        c[2].metric("Harmless runs with an alarm", f"{s['benign_runs_with_alarm']:.0%}")
    st.graphviz_chart("""
    digraph G { rankdir=LR; bgcolor="transparent"; node [shape=box style="rounded,filled" fontname="Helvetica"
      fontsize=11 penwidth=0.6]; edge [color="#888780" arrowsize=0.6];
      n [label="Normal /\\neclipse" fillcolor="#E1F5EE"]; w [label="Watching" fillcolor="#FAEEDA"];
      a [label="ALARM\\n(ticket sent)" fillcolor="#FCEBEB"]; r [label="Response\\non board / operator" fillcolor="#F1EFE8"];
      rc [label="Recovering" fillcolor="#FAECE7"]; ok [label="Resolved" fillcolor="#E1F5EE"];
      mi [label="Mitigated" fillcolor="#E6F1FB"]; es [label="Escalate /\\nnot resolved" fillcolor="#FCEBEB"];
      n -> w [label="looks off"]; w -> n [label="blip ended"]; w -> a [label="confirmed"]; a -> r; r -> rc;
      rc -> ok [label="3 clean updates"]; r -> mi [label="hardware"]; rc -> es [label="still alarming"];
      a -> es [label="no response"]; }""", width="stretch")
    st.markdown("#### Who responds to each problem")
    st.dataframe(pd.DataFrame([{
        "problem": SCEN.get(k, k), "responder": "On board (automatic)" if r.default == "onboard" else "Ground operator",
        "action": r.onboard if r.default == "onboard" else r.operator,
        "outcome": "Fixed" if r.outcome == "resolved" else "Mitigated (can't be repaired)",
        "recovery": r.recovery if r.outcome == "resolved" else "–"} for k, r in RESPONSES.items()]),
        hide_index=True, width="stretch")
    _output([("data/processed/live/latency_runs.csv", "Time to alarm for each of the 308 test runs")])
    _assumptions(stages=("I", "R"))


# --------------------------------------------------------------------------- results


def _kpis() -> dict:
    out = {}
    runs = _csv(P / "report" / "model_runs.csv")
    if runs is not None:
        h = runs[(runs["detector"] == "virtual") & (runs["mode"] == "hybrid")].iloc[0]
        r = runs[runs["detector"] == "rules"].iloc[0]
        out["recall"], out["precision"], out["f1"] = h["recall"], h["precision"], h["f1"]
        out["fa_rules"], out["fa_hybrid"] = r["false_alarm_rate_harmless"], h["false_alarm_rate_harmless"]
    sc = P / "scorecard" / "scorecard.json"
    if sc.exists():
        m = json.loads(sc.read_text())["modes"]
        s = m.get("rules+ml", m["rules"])
        out["eclipse_fa"] = s["eclipse_flagged_as_anomaly"]
        out["anom_prec"] = s["per_class"]["anomaly"]["precision"]
    lat = P / "live" / "latency_summary.json"
    if lat.exists():
        s = json.loads(lat.read_text())
        out["live_caught"], out["live_median"] = s["caught_live"], s["median_time_to_alarm_min"]
    re_p = P / "kb" / "retrieval_eval.json"
    if re_p.exists():
        out["retrieval"] = json.loads(re_p.read_text())["hit@6"]
    ev, o = ui.events, ui.orbits
    sats = {k["satellite"] for k in cfg.get("known_faults", [])}
    recs = o[o["satellite"].isin(sats) & ~o["is_ground_test"]]["orbit_id"]
    found = ev[ev["orbit_id"].isin(set(recs)) & ev["fault_type"].isin(["panel_open_circuit", "panel_degradation"])]
    out["real_found"] = (found["orbit_id"].nunique(), len(recs))
    return out


def page_summary() -> None:
    _header(None, "Summary", "The key numbers, for the opening slide. All scores come from the 14 held-out test "
            "recordings with inserted faults (308 runs), unless marked 'real'.")
    k = _kpis()
    rows = [
        ("Faults caught", f"{k.get('recall', 0):.1%}", "rules + ML, 266 fault runs"),
        ("Alarms that were real", f"{k.get('precision', 0):.1%}", "precision, rules + ML"),
        ("F1 score", f"{k.get('f1', 0):.3f}", "precision and recall combined"),
        ("Harmless runs alarmed", f"{k.get('fa_hybrid', 0):.1%}", f"rules alone: {k.get('fa_rules', 0):.0%}"),
        ("Shadow windows called a fault", f"{k.get('eclipse_fa', 0):.1%}", "5-minute verdicts"),
        ("'Anomaly' verdicts that were real", f"{k.get('anom_prec', 0):.1%}", "5-minute verdicts"),
        ("Median time to a live alarm", f"{k.get('live_median', 0):.1f} min", f"{k.get('live_caught', 0):.0%} caught live"),
        ("Real faults found", f"{k['real_found'][0]} of {k['real_found'][1]}", "real recordings of Raavana and Uguisu"),
    ]
    cols = st.columns(4)
    for i, (label, value, note) in enumerate(rows):
        with cols[i % 4]:
            st.metric(label, value)
            st.caption(note)
    st.markdown("#### What each part adds (ablation)")
    ab = _csv(P / "report" / "ablation.csv")
    if ab is not None:
        st.dataframe(ab.rename(columns={"benign_false_alarm_rate": "harmless runs alarmed",
                                        "median_delay_min": "median delay (min)"}),
                     hide_index=True, width="stretch",
                     column_config={"recall": st.column_config.ProgressColumn("faults caught", min_value=0,
                                                                              max_value=1, format="%.3f")})
        fig = px.bar(ab, x="step", y="recall", text=ab["recall"].map(lambda v: f"{v:.1%}"),
                     color_discrete_sequence=["#378ADD"])
        fig.update_layout(height=280, margin=dict(l=40, r=20, t=20, b=40), yaxis_range=[0, 1.05],
                          yaxis_title="faults caught", xaxis_title="")
        st.plotly_chart(fig, width="stretch", key="sum_ablation")
        st.caption("Physics rules alone catch most faults; the learned normal ranges add the out-of-range ones; ML "
                   "adds the subtle drifts. Live detection uses the rules on data received so far.")
    st.markdown("#### Limitations")
    st.markdown("- Only **2 real faults** exist (both +Y panels), so most scores come from inserted faults, which we "
                "designed ourselves: they are likely optimistic.\n"
                "- All **14 test recordings are Tsuru**; BIRDS-3 performance is less certain.\n"
                "- Battery and current limits follow NiMH practice, **not the mission's official values**.\n"
                "- Suggested fixes come from **project-written notes**; Claude or Gemini write them only when a key is set.\n"
                "- The **response is simulated** (best case) and time is compressed in the live demo.")
    st.markdown("#### Next steps")
    st.markdown("- Validate on more real faults (other BIRDS satellites, other missions).\n"
                "- Replace assumed limits with the mission's official ones; add operations procedures to the "
                "knowledge base.\n"
                "- Cross-validate the split (several random splits) to put error bars on the scores.\n"
                "- Run live detection on board or on each ground-station download.")


def page_test_results() -> None:
    _header(None, "Test results", "How the final system (rules + virtual-sensor ML) did on the 308 test runs, the "
            "real recordings and the knowledge-base search. The comparison of all detectors is in step 5.")
    t1, t2, t3, t4, t5 = st.tabs(["Per fault type", "5-minute verdicts", "Live time to alarm",
                                  "Diagnosis & search", "Real faults"])
    with t1:
        rs, sr = _csv(P / "injected" / "rule_by_scenario.csv"), _csv(P / "ml" / "scenario_recall.csv")
        if rs is not None:
            rs = rs.assign(problem=rs["scenario"].map(lambda s: SCEN.get(s, s)))
            if sr is not None:
                sr = sr.rename(columns={sr.columns[0]: "scenario"})
                rs = rs.merge(sr[["scenario", "virtual/hybrid"]], on="scenario", how="left")
            st.dataframe(rs[["problem", "runs", "recall"] + (["virtual/hybrid"] if sr is not None else [])
                            + ["attribution_acc", "median_delay_min", "runs_with_false_alarm"]].rename(columns={
                                "recall": "caught (rules)", "virtual/hybrid": "caught (rules + ML)",
                                "attribution_acc": "right channel", "median_delay_min": "median delay (min)",
                                "runs_with_false_alarm": "runs with a false alarm"}),
                         hide_index=True, width="stretch",
                         column_config={c: st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f")
                                        for c in ("caught (rules)", "caught (rules + ML)")})
            st.caption("Harmless situations (partial solar eclipse, no change) have no fault to catch: they count "
                       "only for false alarms. Subtle faults (gain error, battery temperature drift) are the "
                       "hardest.")
    with t2:
        sc = P / "scorecard" / "scorecard.json"
        if sc.exists():
            m = json.loads(sc.read_text())["modes"]
            s = m.get("rules+ml", m["rules"])
            c = st.columns(4)
            c[0].metric("Windows with the right verdict", f"{s['accuracy']:.1%}")
            c[1].metric("Shadow windows called a fault", f"{s['eclipse_flagged_as_anomaly']:.1%}")
            c[2].metric("'Anomaly' verdicts that were real", f"{s['per_class']['anomaly']['precision']:.1%}")
            c[3].metric("Fault windows caught (clear faults)", f"{s['clear_faults_only']['anomaly_recall']:.1%}")
            st.dataframe(pd.DataFrame(s["per_class"]).T.rename_axis("class").reset_index(), hide_index=True,
                         width="stretch")
            st.caption("Fault windows are missed mostly at the start of a fault, before the alarm is confirmed, "
                       "and in the two subtle faults.")
            _link("scorecard", "Full scorecard with the confusion matrix")
    with t3:
        lr = _csv(P / "live" / "latency_runs.csv")
        if lr is not None:
            f = lr[lr["is_fault"] & lr["caught"]].assign(problem=lambda d: d["scenario"].map(lambda s: SCEN.get(s, s)))
            fig = px.box(f, x="time_to_alarm_min", y="problem", points="all",
                         labels={"time_to_alarm_min": "minutes from fault start to confirmed alarm", "problem": ""})
            fig.update_layout(height=420, margin=dict(l=40, r=20, t=20, b=40))
            st.plotly_chart(fig, width="stretch", key="tr_latency")
            st.caption("Spikes and dead panels are confirmed within a minute or two; slow drifts take longer. Each "
                       "dot is one test run (update every 60 s).")
    with t4:
        dv = P / "incidents" / "diagnosis_validation.json"
        if dv.exists():
            d = json.loads(dv.read_text())
            c = st.columns(3)
            c[0].metric("Faults turned into an incident", f"{d['incident_found']:.1%}")
            c[1].metric("Right diagnosis when found", f"{d['diagnosis_correct_given_found']:.0%}")
            c[2].metric("Harmless runs with an incident", f"{d['benign_runs_with_incident']:.0%}")
        re_p = P / "kb" / "retrieval_eval.json"
        if re_p.exists():
            r = json.loads(re_p.read_text())
            st.metric("Real incidents with the right passage in the top 6", f"{r['hit@6']:.0%}",
                      help=f"{r['incidents']} incidents")
    with t5:
        k = _kpis()
        st.metric("Recordings of the faulty satellites where the fault was found",
                  f"{k['real_found'][0]} of {k['real_found'][1]}")
        ev = ui.events
        normal = ev[(ev["capture_status"] == "normal") & ev["severity"].isin(["warning", "critical"])]
        st.markdown("**Alarms on the real recordings by type**")
        st.dataframe(pd.crosstab(normal["satellite"], normal["fault_title"]), width="stretch")
        st.caption("Raavana and Uguisu: the known +Y panel faults. Tsuru panel over-temperature alarms are reviewed "
                   "candidates (real data has no labels).")
        _link("recordings", "Look at any real recording")
    st.markdown("---")
    _assumptions(stages=("T", "V"))
