"""Stage 3a / Batch 3b: A9 swept labelling, A10 TP look-ahead,
A11 half-open boundary convention. A6 documented only (value pinned
unchanged); A7 deferred (lifecycle decision, see PR description).

No defaults, gates, thresholds or risk settings are changed: A9 only
records the sweep event the gate already used, A10 only delays a TP
target until it is knowable, A11 only removes the single bar opening
exactly at expiry/death that live already treated as expired.
"""
from types import SimpleNamespace

import pandas as pd

import backtest as B
import mtf_engine as M
import poi_factors as poi

T0 = pd.Timestamp("2026-01-01 00:00")


def make_setup(side="bull", confirmed_h=0, expires_h=6, dead_h=None,
               state="RETESTED", retest_h=0):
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


# --- A9: swept is the sweep-before-BOS gate event ---------------------------

def test_a9_swept_reflects_gate_event_not_ob_candle(frames):
    _, df15, _ = frames
    on, _ = M.find_setups(
        df15, {**M.PARAMS, "require_liquidity_sweep": True})
    assert on, "fixture produced no setups"
    # Every kept break passed the sweep gate, so every setup must
    # report the sweep. Before A9 one fixture setup reported
    # swept=False because its OB candle had not taken the prior
    # candle's extreme (swept_previous), which is a different fact.
    assert all(s.swept for s in on)
    assert any(not s.ob_swept_previous for s in on), (
        "fixture no longer contains the swept/ob_swept_previous "
        "mismatch this regression exists for")


def test_a9_unswept_breaks_report_no_sweep_when_gate_off(frames):
    _, df15, _ = frames
    on, _ = M.find_setups(
        df15, {**M.PARAMS, "require_liquidity_sweep": True})
    off, _ = M.find_setups(
        df15, {**M.PARAMS, "require_liquidity_sweep": False})
    assert len(off) > len(on), "gate-off fixture adds no unswept setup"
    # The extra setups came from breaks with no sweep event; they must
    # not inherit a liquidity_sweep label from their OB candle.
    assert sum(s.swept for s in off) == len(on)
    assert any(not s.swept for s in off)


# --- A10: TP target available only at confirmation bar close ----------------

def _df15():
    return pd.DataFrame({"ts": pd.date_range(T0, periods=6, freq="15min")})


def test_a10_bull_target_not_usable_before_confirmation_close():
    swing = poi.Swing(idx=0, price=110.0, kind="high", confirmed_idx=2)
    bar_open = T0 + pd.Timedelta(minutes=30)
    for ts in (bar_open, bar_open + pd.Timedelta(minutes=14)):
        assert 110.0 not in M.structure_targets_at(
            _df15(), [swing], ts, "bull", 100.0)
    at_close = M.structure_targets_at(
        _df15(), [swing], bar_open + pd.Timedelta(minutes=15),
        "bull", 100.0)
    assert at_close[0] == 110.0


def test_a10_bear_target_not_usable_before_confirmation_close():
    swing = poi.Swing(idx=0, price=90.0, kind="low", confirmed_idx=2)
    bar_open = T0 + pd.Timedelta(minutes=30)
    for ts in (bar_open, bar_open + pd.Timedelta(minutes=14)):
        assert 90.0 not in M.structure_targets_at(
            _df15(), [swing], ts, "bear", 100.0)
    at_close = M.structure_targets_at(
        _df15(), [swing], bar_open + pd.Timedelta(minutes=15),
        "bear", 100.0)
    assert at_close[0] == 90.0


# --- A11: half-open [confirmed, min(expires, dead)) --------------------------

def test_a11_live_at_confirmation_and_before_expiry_dead_at_equality():
    for side in ("bull", "bear"):
        s = make_setup(side=side, expires_h=6)
        assert s in M.active_setups_at([s], s.confirmed_ts, side)
        just_before = s.expires_ts - pd.Timedelta(minutes=5)
        assert s in M.active_setups_at([s], just_before, side)
        assert M.setup_state_at(s, just_before) == "READY"
        # Bar opening exactly at expiry: already expired.
        assert s not in M.active_setups_at([s], s.expires_ts, side)
        assert M.setup_state_at(s, s.expires_ts) == "SETUP_EXPIRED"


def test_a11_dead_at_equality_is_mitigated_not_live():
    for side in ("bull", "bear"):
        s = make_setup(side=side, expires_h=6, dead_h=2)
        just_before = s.dead_ts - pd.Timedelta(minutes=5)
        assert s in M.active_setups_at([s], just_before, side)
        assert s not in M.active_setups_at([s], s.dead_ts, side)
        assert M.setup_state_at(s, s.dead_ts) == "SETUP_MITIGATED"


def test_a11_dead_at_confirmation_never_live():
    # A zone killed on its confirmation bar has dead_ts == confirmed_ts;
    # under the half-open convention it is mitigated from the first
    # eligible instant, never offered as live. (Whether such a zone
    # should instead be protected is A7, deferred for owner decision.)
    s = make_setup(expires_h=6, dead_h=0)
    assert s.dead_ts == s.confirmed_ts
    assert s not in M.active_setups_at([s], s.confirmed_ts, "bull")
    assert M.setup_state_at(s, s.confirmed_ts) == "SETUP_MITIGATED"
    action, setup, *_ , code = M.decide(
        "BULLISH", "bull", [s], s.confirmed_ts, quality=True)
    assert (action, setup, code) == ("NO_TRADE", None, "SETUP_MITIGATED")


def test_a11_decide_at_expiry_reports_expired():
    s = make_setup(expires_h=6)
    action, setup, *_ , code = M.decide(
        "BULLISH", "bull", [s], s.expires_ts, quality=True)
    assert (action, setup, code) == ("NO_TRADE", None, "SETUP_EXPIRED")


def _fill_frame():
    return pd.DataFrame({
        "ts": pd.date_range(T0, periods=6, freq="5min"),
        "open": [105.0] * 6, "high": [106.0] * 6,
        # Only bar 3 (opening T0+15m) touches the 100.0 limit.
        "low": [104.0, 104.0, 104.0, 99.0, 104.0, 104.0],
        "close": [105.0] * 6, "volume": [1.0] * 6,
    })


def test_a11_backtest_fill_cannot_open_at_expiry_or_death():
    df = _fill_frame()
    cfg = {"entry_model": "limit_ote", "max_wait": 10}
    touch_open = T0 + pd.Timedelta(minutes=15)
    # Expiry/death exactly at the touching bar's open: no fill.
    for setup in (
            SimpleNamespace(expires_ts=touch_open, dead_ts=None),
            SimpleNamespace(expires_ts=T0 + pd.Timedelta(hours=6),
                            dead_ts=touch_open)):
        fill_i, fill_px = B._find_fill(
            df, "bull", 100.0, 1, cfg, setup=setup)
        assert (fill_i, fill_px) == (None, None)
    # Expiry one bar later: the touching bar opens strictly before
    # expiry and fills as before.
    setup = SimpleNamespace(
        expires_ts=touch_open + pd.Timedelta(minutes=5), dead_ts=None)
    fill_i, fill_px = B._find_fill(df, "bull", 100.0, 1, cfg, setup=setup)
    assert (fill_i, fill_px) == (3, 100.0)


# --- A6: documented only, value and gate untouched ---------------------------

def test_a6_close_ratio_min_documented_not_removed_or_changed():
    assert M.PARAMS["close_ratio_min"] == 0.5
