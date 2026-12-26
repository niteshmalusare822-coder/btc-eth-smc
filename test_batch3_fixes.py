"""Batch 3 A8: blocker codes + WAITING_FOR_RETEST visibility.

Labelling/payload only: every case must remain NO_TRADE / not tradeable,
and a genuinely live setup must still decide exactly as before.
"""
import pandas as pd
import pytest

import mtf_engine as M
from services.live_signal import _base, _blocked_setup_payload

T0 = pd.Timestamp("2026-01-01 00:00")


def make_setup(side="bull", state="RETESTED", confirmed_h=0, expires_h=6,
               retest_h=1, dead_h=None):
    return M.Setup(
        ts=T0, side=side, zone_top=104.0, zone_bottom=102.0,
        ote_low=103.0, ote_high=103.0, stop_level=101.0,
        entry_level=103.0, entry_mode="50", imbalance=True,
        confirmed_ts=T0 + pd.Timedelta(hours=confirmed_h),
        armed_ts=T0 + pd.Timedelta(hours=confirmed_h),
        expires_ts=T0 + pd.Timedelta(hours=expires_h),
        has_fvg=True, swept=True,
        dead_ts=(T0 + pd.Timedelta(hours=dead_h)) if dead_h is not None else None,
        retest_ts=(T0 + pd.Timedelta(hours=retest_h)) if retest_h is not None else None,
        state=state, poi_quality="OB+FVG",
    )


def decide(setups, at_h=2, bias="BULLISH", quality=True):
    # Batch 3 semantics are the strict profile, preserved selectable.
    return M.decide(bias, "bull", setups, T0 + pd.Timedelta(hours=at_h),
                    quality=quality, p=M.profile_params("strict"))


# --- blocker states -------------------------------------------------------

def test_no_setup_at_all():
    action, setup, *_ , code = decide([])
    assert (action, setup, code) == ("NO_TRADE", None, "NO_SETUP")


def test_waiting_for_retest_blocker():
    s = make_setup(state="WAITING_FOR_RETEST", retest_h=None)
    action, setup, *_ , code = decide([s])
    assert (action, setup, code) == ("NO_TRADE", None, "AWAITING_RETEST")
    assert s not in M.active_setups_at([s], T0 + pd.Timedelta(hours=2), "bull")


def test_retest_in_future_is_waiting_at_decision_time():
    s = make_setup(state="RETESTED", retest_h=4)
    action, *_ , code = decide([s], at_h=2)
    assert (action, code) == ("NO_TRADE", "AWAITING_RETEST")


def test_expired_blocker():
    s = make_setup(expires_h=1)
    action, *_ , code = decide([s], at_h=2)
    assert (action, code) == ("NO_TRADE", "SETUP_EXPIRED")


def test_mitigated_blocker():
    s = make_setup(dead_h=1)
    action, *_ , code = decide([s], at_h=2)
    assert (action, code) == ("NO_TRADE", "SETUP_MITIGATED")


def test_mitigated_before_expiry_wins_over_expired():
    s = make_setup(dead_h=1, expires_h=2)
    *_ , code = decide([s], at_h=3)
    assert code == "SETUP_MITIGATED"


def test_most_recent_terminal_event_wins():
    old = make_setup(expires_h=1)
    newer = make_setup(confirmed_h=1, dead_h=2, expires_h=7)
    *_ , code = decide([old, newer], at_h=3)
    assert code == "SETUP_MITIGATED"


def test_waiting_wins_over_terminal_history():
    dead = make_setup(dead_h=1)
    waiting = make_setup(state="WAITING_FOR_RETEST", retest_h=None,
                         confirmed_h=1, expires_h=7)
    *_ , code = decide([dead, waiting], at_h=2)
    assert code == "AWAITING_RETEST"


def test_wrong_way_live_setup_unchanged():
    bear = make_setup(side="bear")
    action, *_ , code = decide([bear])
    assert (action, code) == ("NO_TRADE", "SETUP_WRONG_WAY")


def test_future_setup_not_classified():
    s = make_setup(state="WAITING_FOR_RETEST", retest_h=None, confirmed_h=5,
                   expires_h=11)
    *_ , code = decide([s], at_h=2)
    assert code == "NO_SETUP"
    assert M.setup_state_at(s, T0 + pd.Timedelta(hours=2)) is None


def test_live_setup_decision_unchanged():
    s = make_setup()
    action, setup, side, level, code = decide([s])
    assert (action, setup, side, level, code) == ("BUY", s, "bull", 103.0, "OK")


def test_weak_quality_blocker_unchanged():
    s = make_setup()
    action, *_ , code = decide([s], quality=False)
    assert (action, code) == ("NO_TRADE", "WEAK_5M_CONFIRMATION")


# --- payload visibility ---------------------------------------------------

def payload(setups, blocker, at_h=2):
    base = _base("BTC", "NO_TRADE", M.BLOCKERS[blocker], blocker=blocker)
    return _blocked_setup_payload(base, setups, T0 + pd.Timedelta(hours=at_h),
                                  "BULLISH", blocker)


def test_waiting_setup_visible_not_actionable():
    s = make_setup(state="WAITING_FOR_RETEST", retest_h=None)
    out = payload([s], "AWAITING_RETEST")
    assert out["action"] == "NO_TRADE"
    assert out["tradeable"] is False
    assert out["setup_15m"] is True
    assert out["setup_state"] == "WAITING_FOR_RETEST"
    assert out["setup_blocked"] is True
    assert out["zone"]["top"] == 104.0


@pytest.mark.parametrize("setup,blocker,state", [
    (make_setup(expires_h=1), "SETUP_EXPIRED", "SETUP_EXPIRED"),
    (make_setup(dead_h=1), "SETUP_MITIGATED", "SETUP_MITIGATED"),
])
def test_terminal_setup_not_shown_active(setup, blocker, state):
    out = payload([setup], blocker)
    assert out["action"] == "NO_TRADE"
    assert out["tradeable"] is False
    assert out["setup_15m"] is False
    assert out["setup_state"] == state
    assert out["blocker"] == blocker


def test_no_setup_payload_unchanged():
    out = payload([], "NO_SETUP")
    assert out["setup_15m"] is False
    assert out["setup_state"] is None
    assert out["zone"] is None


def test_gate_state_reports_waiting():
    s = make_setup(state="WAITING_FOR_RETEST", retest_h=None)
    gate = M.gate_state("BULLISH", "bull", [s], T0 + pd.Timedelta(hours=2))
    assert gate["action"] == "NO_TRADE"
    assert gate["blocker"] == "AWAITING_RETEST"
    assert gate["setup_15m"] is False
    assert gate["setup_15m_waiting"] is True
    assert gate["setup_state"] == "WAITING_FOR_RETEST"
