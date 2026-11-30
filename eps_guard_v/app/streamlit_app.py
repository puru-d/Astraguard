"""EPS Guard web app: side menu with Live demo, Results and How we built it (steps 1-8).

Run:  .venv/bin/python -m streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="EPS Guard", page_icon="🛰️", layout="wide")
sys.path.insert(0, str(Path(__file__).parent))

import ui  # noqa: E402  (after set_page_config, which must be the first Streamlit call)

# Streamlit fades content while it refreshes. The live mission refreshes every second, so that fade
# made the page flicker; keep everything fully visible and let values change in place.
st.markdown("""<style>
[data-stale="true"] { opacity: 1 !important; transition: none !important; }
</style>""", unsafe_allow_html=True)

# Unread ground-operator notifications show as a badge on the menu entry.
_unread = sum(bool(t.get("unread")) for t in st.session_state.get("tickets", []))
_op_title = "Ground operator" + (f" 🔴 {_unread}" if _unread else "")

import steps  # noqa: E402

REFS = {
    "instant": st.Page(ui.page_instant, title="Instant detection", icon="⚡", url_path="instant", default=True),
    "operator": st.Page(ui.page_operator, title=_op_title, icon="🧑‍🚀", url_path="ground-operator"),
    "summary": st.Page(steps.page_summary, title="Summary", icon="⭐", url_path="summary"),
    "test_results": st.Page(steps.page_test_results, title="Test results", icon="🧾", url_path="test-results"),
    "scorecard": st.Page(ui.page_scorecard, title="Detection scorecard", icon="🎯", url_path="scorecard"),
    "recordings": st.Page(ui.page_recordings, title="Real recordings", icon="📈", url_path="recordings"),
    "incidents": st.Page(ui.page_incidents, title="Incidents & fixes", icon="🩺", url_path="incidents"),
    "overview": st.Page(steps.page_overview, title="System map", icon="🗺️", url_path="how-we-built-it"),
    "step1": st.Page(steps.page_step1, title="1 · Data", icon="🗂️", url_path="step-1-data"),
    "step2": st.Page(steps.page_step2, title="2 · Normal behaviour", icon="📊", url_path="step-2-normal"),
    "step3": st.Page(steps.page_step3, title="3 · Training & testing split", icon="🧪", url_path="step-3-split"),
    "whole_orbit": st.Page(ui.page_whole_orbit, title="↳ Whole-orbit test", icon="🛰️", url_path="whole-orbit"),
    "step4": st.Page(steps.page_step4, title="4 · Detection rules", icon="📏", url_path="step-4-rules"),
    "step5": st.Page(steps.page_step5, title="5 · ML models", icon="🤖", url_path="step-5-ml"),
    "step6": st.Page(steps.page_step6, title="6 · Diagnosis & evidence", icon="🔎", url_path="step-6-diagnosis"),
    "step7": st.Page(steps.page_step7, title="7 · Knowledge base & solutions", icon="📚", url_path="step-7-knowledge"),
    "step8": st.Page(steps.page_step8, title="8 · Live detection & response", icon="📡", url_path="step-8-live"),
    "assumptions": st.Page(ui.page_assumptions, title="Assumptions (all)", icon="📝", url_path="assumptions"),
}
ui.PAGE_REFS = REFS          # lets pages link to each other ("Next step", "Open the scorecard", …)

PAGES = {
    "Live demo": [REFS["instant"], REFS["operator"]],
    "Results": [REFS[k] for k in ("summary", "test_results", "scorecard", "recordings", "incidents")],
    "How we built it": [REFS[k] for k in ("overview", "step1", "step2", "step3", "whole_orbit", "step4", "step5",
                                          "step6", "step7", "step8", "assumptions")],
}

nav = st.navigation(PAGES, position="sidebar", expanded=True)


def _mission_clock() -> None:
    """Runs every second while a mission is live, on every page: moves the mission on (ticket sent,
    fix confirmed, recording ended) and refreshes the whole app when something changed."""
    try:
        changed = ui.mission_tick()
    except Exception as e:  # noqa: BLE001  a problem here must never take the app down
        st.error(f"⚠️ The live mission hit a problem: {type(e).__name__}. Press ▶ Start again on Instant detection.")
        st.caption(str(e)[:200])
        return
    if changed:
        st.rerun(scope="app")
    ui.mission_clock()


with st.sidebar:
    st.fragment(run_every=1.0 if ui.mission_running(st.session_state.get("live")) else None)(_mission_clock)()
    st.divider()
    st.caption("🛰️ **EPS Guard** · anomaly detection for CubeSat power-system telemetry")
    ui.writer_status_sidebar()
    st.caption("**Live demo**: detection as the data arrives, and the ground operator who handles the alarms. "
               "**Results**: how well it works. **How we built it**: the eight steps, each with its evidence and "
               "assumptions.")
    if st.button("Rebuild from raw data", help="Re-runs processing, detection and diagnosis (about a minute). "
                                               "Only needed when the data or config change."):
        with st.spinner("Rebuilding…"):
            ui.build(ui.cfg)
            ui.detect(ui.cfg)
        st.cache_data.clear()
        st.rerun()

_toast = st.session_state.pop("toast", None)
if _toast:
    st.toast(_toast[0], icon=_toast[1])

nav.run()
