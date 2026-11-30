"""The app's "Try a fault" demo, end to end on the real processed data (skipped if absent)."""

import pytest

from eps_guard.config import load_config

cfg = load_config()
pytestmark = pytest.mark.skipif(not (cfg.processed_dir / "injected" / "split.json").exists(),
                                reason="needs `eps-guard build/detect/inject` outputs")


@pytest.fixture(scope="module")
def ctx():
    from eps_guard.demo import demo_recordings
    from eps_guard.kb import build_index
    from eps_guard.pipeline import load_events, load_processed

    tel, orbits = load_processed(cfg)
    return {"tel": tel, "orbits": orbits, "rec": demo_recordings(cfg)[1], "retriever": build_index(cfg),
            "events": load_events(cfg)}


def _run(ctx, **kw):
    from eps_guard.demo import run_demo

    return run_demo(cfg, ctx["tel"], ctx["orbits"], retriever=ctx["retriever"], advisor_mode="offline",
                    models=None, **kw)


def test_inserted_dead_panel_is_detected_diagnosed_and_fixed(ctx):
    d = _run(ctx, orbit_id=ctx["rec"], scenario="open_circuit", seed=0)
    assert d.verdict["detected"] and d.verdict["attributed"]
    assert d.incidents[0].fault_type == "panel_open_circuit"
    assert d.solution and d.solution["solution"]["immediate_actions"]
    assert d.original is not None and len(d.original) == len(d.telemetry)


def test_harmless_change_raises_no_alarm(ctx):
    for scen in ("control", "partial_solar_eclipse"):
        d = _run(ctx, orbit_id=ctx["rec"], scenario=scen, seed=0)
        assert not d.verdict["is_fault"]
        assert (d.events["severity"] != "info").sum() == 0
        assert d.solution is None


def test_real_recording_finds_raavana_dead_panel(ctx):
    d = _run(ctx, orbit_id="RAAVANA_2021-02-13", scenario=None, history=ctx["events"])
    assert d.truth is None and d.verdict == {}
    assert d.incidents[0].fault_type == "panel_open_circuit" and "py" in d.incidents[0].channel
