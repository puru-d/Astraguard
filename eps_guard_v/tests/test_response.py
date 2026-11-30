"""Response after an alarm: the fix simulation and the outcome states of the live replay."""

import numpy as np
import pandas as pd
import pytest

from eps_guard.assumptions import ASSUMPTIONS, STAGES, STATUS, by_stage, to_markdown
from eps_guard.config import load_config
from eps_guard.response import RESPONDER_BY_FAULT, RESPONSES, apply_fix

cfg = load_config()


def _pair(n=100):
    t = np.arange(n) * 6.0
    orig = pd.DataFrame({"sample_idx": np.arange(n), "t_rel_s": t, "t_min": t / 60,
                         "panel_t": 20.0, "battery_temp_c": 20.0})
    orig = orig.rename(columns={"panel_t": "py_temp_c"})
    faulty = orig.copy()
    faulty.loc[40:, "battery_temp_c"] = 45.0
    return faulty, orig


def test_immediate_fix_restores_original_after_fix_time_only():
    faulty, orig = _pair()
    out = apply_fix(faulty, orig, fix_t_min=6.0)
    after = out["t_min"] >= 6.0
    assert np.allclose(out.loc[after, "battery_temp_c"], 20.0)
    assert np.allclose(out.loc[~after, "battery_temp_c"], faulty.loc[~after, "battery_temp_c"])


def test_gradual_fix_decays_towards_original():
    faulty, orig = _pair()
    out = apply_fix(faulty, orig, fix_t_min=5.0, recovery="gradual", tau_min=2.0)
    v = out.loc[out["t_min"] >= 5.0, "battery_temp_c"].to_numpy()
    assert v[0] == pytest.approx(45.0)
    assert np.all(np.diff(v) <= 1e-9) and v[-1] < 23.0  # ~9 % left after 2.45 time constants


def test_missing_original_values_keep_faulty_data():
    faulty, orig = _pair()
    orig.loc[50, "battery_temp_c"] = np.nan
    out = apply_fix(faulty, orig, fix_t_min=0.0)
    assert out.loc[50, "battery_temp_c"] == 45.0


def test_response_table_is_consistent():
    for name, r in RESPONSES.items():
        assert r.default in ("onboard", "operator"), name
        assert r.outcome in ("resolved", "mitigated"), name
        assert (r.onboard if r.default == "onboard" else r.operator), name
        assert r.recovery == "immediate" or r.tau_min > 0, name
    assert all(who and action for who, action in RESPONDER_BY_FAULT.values())


def test_assumption_catalogue_is_complete():
    ids = [a.id for a in ASSUMPTIONS]
    assert len(ids) == len(set(ids))
    groups = by_stage()
    assert set(groups) == {s.code for s in STAGES} and all(groups.values())
    for a in ASSUMPTIONS:
        assert a.status in STATUS and a.text and a.why and a.if_wrong, a.id
    md = to_markdown()
    assert all(f" {a.id}. " in md for a in ASSUMPTIONS)


# ---- end to end on real healthy recordings (needs the pipeline outputs)
needs_data = pytest.mark.skipif(not (cfg.processed_dir / "injected" / "thresholds_train.csv").exists(),
                                reason="needs build + inject outputs")


@pytest.fixture(scope="module")
def setup():
    from eps_guard.demo import demo_recordings
    from eps_guard.pipeline import load_processed

    tel, _ = load_processed(cfg)
    thr = pd.read_csv(cfg.processed_dir / "injected" / "thresholds_train.csv")
    return tel, thr, demo_recordings(cfg)[0]


def _run(setup, scenario, **kw):
    from eps_guard.inject import make_run
    from eps_guard.live import respond_and_replay

    tel, thr, rec = setup
    made = make_run(tel, rec, scenario, np.random.default_rng(0), cfg, f"{rec}__t_{scenario}")
    assert made is not None
    frame, tr = made
    truth = {"fault_type": tr.fault_type, "accepted": tr.accepted, "channels": tr.channels,
             "start_t_min": float(frame["t_min"].iat[tr.start_idx]), "end_t_min": float(frame["t_min"].iat[tr.end_idx])}
    res, _ = respond_and_replay(cfg, frame, tel[tel["orbit_id"] == rec], scenario, thr, truth, **kw)
    return res


@needs_data
def test_onboard_fix_resolves_overcurrent(setup):
    res = _run(setup, "overcurrent_pulses")
    assert res.fix["who"] == "on board, automatic" and res.fix["mode"] == "resolved"
    assert res.summary["resolved_min"] is not None and not res.summary["cleared_by_itself"]
    assert res.summary["fix_min"] > res.summary["first_alarm_min"]
    assert (res.steps["status"] == "resolved").any()


@needs_data
def test_dead_panel_is_mitigated_not_resolved(setup):
    res = _run(setup, "open_circuit", who="operator", delay_min=5)
    assert res.fix["mode"] == "mitigated"
    assert (res.steps["status"] == "mitigated").any() and not (res.steps["status"] == "resolved").any()


@needs_data
def test_failed_fix_is_never_called_resolved(setup):
    res = _run(setup, "stuck_sensor", who="operator", delay_min=5, works=False)
    assert res.fix["mode"] == "failed"
    after = res.steps[res.steps["t_min"] > res.fix["t_min"]]["status"]
    assert not (after == "resolved").any()
    assert (after == "escalate").any() or (after == "cleared").any()


@needs_data
def test_no_response_has_no_fix(setup):
    res = _run(setup, "overcurrent_pulses", who="none")
    assert res.fix is None


@needs_data
def test_fix_after_the_problem_ended_gets_no_credit(setup):
    from eps_guard.inject import make_run
    from eps_guard.live import replay, replay_with_fix

    tel, thr, rec = setup
    frame, tr = make_run(tel, rec, "panel_overheat", np.random.default_rng(0), cfg, f"{rec}__late")
    truth = {"fault_type": tr.fault_type, "accepted": tr.accepted, "channels": tr.channels,
             "start_t_min": float(frame["t_min"].iat[tr.start_idx]), "end_t_min": float(frame["t_min"].iat[tr.end_idx])}
    plain = replay(cfg, frame, thr, truth=truth, latch=True)
    late = replay_with_fix(cfg, frame, tel[tel["orbit_id"] == rec], "panel_overheat", thr, truth,
                           t_fix=truth["end_t_min"] + 2, latch=True, resume=plain)
    assert late.fix["mode"] == "late"
    assert late.summary["cleared_by_itself"] and not (late.steps["status"] == "resolved").any()
    on_time = replay_with_fix(cfg, frame, tel[tel["orbit_id"] == rec], "panel_overheat", thr, truth,
                              t_fix=float(plain.steps["t_min"].iat[plain.steps.index[plain.steps["status"] == "alarm"][0]]) + 1,
                              latch=True, resume=plain)
    assert on_time.fix["mode"] == "resolved" and (on_time.steps["status"] == "resolved").any()
