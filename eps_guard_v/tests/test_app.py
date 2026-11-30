"""Run the Streamlit app headless: the menu and every page must render without an exception.

Each page is a function in app/ui.py; a tiny script calls one page at a time, so a failure
points straight at the page. This catches errors (e.g. duplicate element IDs) that otherwise
only show up in the browser.
"""

import pytest

from eps_guard.config import load_config

cfg = load_config()
pytestmark = pytest.mark.skipif(not (cfg.processed_dir / "scorecard" / "scorecard.json").exists(),
                                reason="needs the full pipeline outputs (build, detect, inject, ml, scorecard)")

APP_DIR = cfg.root / "app"
PAGES = ["ui.page_whole_orbit", "ui.page_instant", "ui.page_operator", "ui.page_scorecard", "ui.page_recordings",
         "ui.page_incidents", "ui.page_assumptions", "steps.page_summary", "steps.page_test_results",
         "steps.page_overview", "steps.page_step1", "steps.page_step2", "steps.page_step3", "steps.page_step4",
         "steps.page_step5", "steps.page_step6", "steps.page_step7", "steps.page_step8"]


def _page_app(page: str):
    from streamlit.testing.v1 import AppTest

    mod = page.split(".")[0] if "." in page else "ui"
    fn = page if "." in page else f"ui.{page}"
    script = f"import sys\nsys.path.insert(0, {str(APP_DIR)!r})\nimport ui\nimport {mod}\n{fn}()\n"
    return AppTest.from_string(script, default_timeout=300)


def _exceptions(at):
    return [e.value for e in at.exception]


def test_menu_loads_default_page():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(APP_DIR / "streamlit_app.py"), default_timeout=300).run()
    assert _exceptions(at) == []
    assert any(h.value == "Instant detection" for h in at.subheader)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(page):
    at = _page_app(page).run()
    assert _exceptions(at) == []
    assert [e.value for e in at.error] == []


def test_whole_orbit_demo_runs_end_to_end():
    at = _page_app("page_whole_orbit").run()
    next(b for b in at.button if b.label.startswith("Run: insert")).click().run()
    assert _exceptions(at) == []
    assert any("Suggested solution" in m.value for m in at.markdown)
    at.radio(key="demo_source").set_value("Analyse a real recording").run()
    next(b for b in at.button if b.label.startswith("Run: insert")).click().run()
    assert _exceptions(at) == []


def _jump(at, minute: float) -> None:
    """Move the mission clock to ``minute`` (1 s = 1 min) instead of waiting in real time."""
    import time

    live = at.session_state["live"]
    live["mission"]["start"] = time.time() - minute
    at.session_state["live"] = live


def _start(at, scenario: str | None = None):
    if scenario:
        at.selectbox(key="live_scen").set_value(scenario).run()
    next(b for b in at.button if b.label.startswith("▶ Start")).click().run()
    assert _exceptions(at) == []
    return at


def test_instant_detection_mission_runs_to_review():
    at = _start(_page_app("page_instant").run())
    assert at.session_state["live"]["mission"]["ended"] is False
    _jump(at, 500)
    at.run()
    assert _exceptions(at) == []
    assert any(m.value == "#### Mission review" for m in at.markdown)
    assert any(m.label == "Alarm" for m in at.metric)


def test_no_responder_choice_only_a_note():
    at = _page_app("page_instant").run()
    at.selectbox(key="live_scen").set_value("overcurrent_pulses").run()
    assert not any(r.key == "live_who" for r in at.radio)
    assert any("on board, automatically" in c.value for c in at.caption)


def test_onboard_fault_fixed_automatically_with_fyi_ticket():
    at = _start(_page_app("page_instant").run(), "overcurrent_pulses")
    _jump(at, 500)
    at.run()
    t = at.session_state["tickets"][-1]
    assert t["kind"] == "onboard" and t["status"] == "resolved"
    assert any(m.label == "Response" for m in at.metric)


def test_assumptions_page_has_a_tab_per_stage():
    from eps_guard.assumptions import STAGES

    at = _page_app("page_assumptions").run()
    assert len(at.tabs) == len(STAGES)
    assert _exceptions(at) == []


def _flow_app():
    """Instant detection and Ground operator in one session (they share session state)."""
    from streamlit.testing.v1 import AppTest

    script = (f"import sys\nsys.path.insert(0, {str(APP_DIR)!r})\nimport streamlit as st\nimport ui\n"
              "page = st.session_state.get('_page', 'instant')\n"
              "ui.page_operator() if page == 'operator' else ui.page_instant()\n")
    return AppTest.from_string(script, default_timeout=600)


def test_ground_operator_flow_alarm_ticket_fix_resolved():
    at = _start(_flow_app().run(), "panel_overheat")
    live = at.session_state["live"]
    alarm_min = float(live["res"].steps["t_min"].iat[live["alarm_k"]])
    _jump(at, alarm_min + 1)                        # the satellite flies on past the alarm
    at.run()
    tickets = at.session_state["tickets"]
    assert len(tickets) == 1 and tickets[0]["status"] == "new" and tickets[0]["kind"] == "action"
    assert tickets[0]["incident"] and tickets[0]["solution"]
    assert at.session_state["live"]["mission"]["ended"] is False

    at.session_state["_page"] = "operator"
    _jump(at, alarm_min + 3)                        # the operator took 3 minutes
    at.run()
    assert _exceptions(at) == []
    next(b for b in at.button if b.label == "📡 Send fix command").click().run()
    t = at.session_state["tickets"][0]
    assert t["status"] == "fix_sent"
    fix_min = at.session_state["live"]["res"].fix["t_min"]
    assert alarm_min + 3 + 5 - 0.1 <= fix_min <= alarm_min + 3 + 5 + 0.6   # now + next pass (5 min)

    at.session_state["_page"] = "instant"
    _jump(at, 500)
    at.run()
    assert _exceptions(at) == []
    t = at.session_state["tickets"][0]
    assert t["status"] == "resolved" and t["unread"]
    assert any("Fixed" in s.value for s in at.success)

    at.session_state["_page"] = "operator"
    at.run()
    assert _exceptions(at) == []
    assert any("Fixed" in s.value for s in at.success)


def test_no_operator_response_means_not_resolved():
    at = _start(_flow_app().run(), "panel_overheat")
    _jump(at, 500)                                  # nobody answered before the recording ended
    at.run()
    assert _exceptions(at) == []
    t = at.session_state["tickets"][0]
    assert t["status"] == "unresolved"
    assert any("Not resolved" in e.value for e in at.error)


def test_step_pages_show_their_assumptions():
    at = _page_app("steps.page_step4").run()
    assert _exceptions(at) == []
    assert any(m.value.startswith("#### Assumptions for this step") for m in at.markdown)
    assert any("Step 4" in h.value for h in at.subheader)


def test_menu_has_the_new_sections():
    src = (APP_DIR / "streamlit_app.py").read_text()
    assert '"How we built it"' in src and '"Results"' in src
    assert "page_technical" not in src


def _gemini_mission(monkeypatch, gemini):
    from eps_guard import advisor

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-tests")
    monkeypatch.setattr(advisor, "llm_status", lambda: (False, "no Claude"))
    monkeypatch.setattr(advisor, "generate_gemini", gemini)
    at = _start(_flow_app().run(), "panel_overheat")
    live = at.session_state["live"]
    _jump(at, float(live["res"].steps["t_min"].iat[live["alarm_k"]]) + 1)
    at.run()
    assert _exceptions(at) == []
    return at


def test_ticket_arrives_at_once_while_gemini_writes_in_the_background(monkeypatch):
    import threading

    from eps_guard import advisor

    release = threading.Event()
    good = {"headline": "Gemini: rotate the face away from the Sun", "assessment": "a", "evidence_sufficient": True,
            "root_causes": [], "immediate_actions": [], "investigation_steps": [], "monitoring": [],
            "operational_impact": "x", "caveats": []}

    def slow_gemini(*a, **k):
        release.wait(30)                         # Gemini is still "thinking" while the mission goes on
        return good, {"model": "gemini-test", "input_tokens": 1, "output_tokens": 1}

    at = _gemini_mission(monkeypatch, slow_gemini)
    t = at.session_state["tickets"][0]
    assert t["status"] == "new" and t["solution"]["mode"] == "offline"     # ticket did not wait
    assert t["ai"]["state"] == "writing"
    at.session_state["_page"] = "operator"
    at.run()
    assert any("is writing a tailored suggestion" in i.value for i in at.info)
    release.set()
    t["ai"]["job"].result(timeout=30)
    at.run()
    t = at.session_state["tickets"][0]
    assert t["ai"]["state"] == "done" and t["solution"]["mode"] == "gemini"
    assert t["solution"]["solution"]["headline"].startswith("Gemini:")
    assert advisor.WRITER_LABELS["gemini"]


def test_live_mission_survives_a_failing_gemini_and_explains_it(monkeypatch):
    from eps_guard import advisor

    def fail(*a, **k):
        raise advisor.WriterError("Gemini quota or rate limit reached", "Wait a minute and try again.", "", "gemini")

    at = _gemini_mission(monkeypatch, fail)
    t = at.session_state["tickets"][0]
    try:
        t["ai"]["job"].result(timeout=30)
    except Exception:  # noqa: BLE001
        pass
    at.session_state["_page"] = "operator"
    at.run()
    assert _exceptions(at) == []
    t = at.session_state["tickets"][0]
    assert t["ai"]["state"] == "failed" and t["solution"]["mode"] == "offline"
    assert any("couldn't write a tailored suggestion" in w.value for w in at.warning)
    assert any(b.label == "🔁 Retry" for b in at.button)
