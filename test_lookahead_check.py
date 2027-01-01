"""Tests for the research-only lookahead-shift sanity check."""
import numpy as np
import pandas as pd
import pytest

import lookahead_check as lc
import mtf_engine as mtf


def _setup(confirmed="2026-12-01 10:00"):
    ts = pd.Timestamp(confirmed)
    return mtf.Setup(
        ts=ts, side="bull", zone_top=101.0, zone_bottom=100.0,
        ote_low=100.2, ote_high=100.8, stop_level=99.5,
        entry_level=100.5, entry_mode="mid", imbalance=True,
        confirmed_ts=ts, armed_ts=ts,
        expires_ts=ts + pd.Timedelta(hours=3), has_fvg=True,
        swept=True, dead_ts=None, retest_ts=None)


def _ctx():
    return {
        "bias": np.array(["BULLISH", "BULLISH", "BEARISH"], dtype=object),
        "regime": np.array(["TREND", "TREND", "RANGE"], dtype=object),
        "trigger": np.array(["", "bull", ""], dtype=object),
        "quality": np.array([False, True, False]),
        "setups": [_setup()],
        "df15": "shared-frame",
        "params": {"x": 1},
    }


def _trade(ts="2026-12-01 10:05", side="BUY", entry=100.5, net=25.0):
    return {"signal_ts": ts, "side": side, "entry": entry,
            "net_inr": net}


def test_delay_array_bool_and_object():
    assert list(lc.delay_array([False, True, False], 1)) == \
        [False, False, True]
    assert list(lc.delay_array(["", "bull", ""], 1)) == ["", "", "bull"]
    assert list(lc.delay_array([1.0, 2.0], 0)) == [1.0, 2.0]
    with pytest.raises(ValueError):
        lc.delay_array([1.0], -1)


def test_shifted_context_delays_inputs_without_mutating_original():
    ctx = _ctx()
    out = lc.shifted_context(ctx, bars=1)
    # Arrays delayed one bar.
    assert list(out["quality"]) == [False, False, True]
    assert list(out["trigger"]) == ["", "", "bull"]
    assert list(out["bias"]) == ["", "BULLISH", "BULLISH"]
    # Setup knowable one 5M bar later; expiry moves with it.
    assert out["setups"][0].confirmed_ts == \
        pd.Timestamp("2026-12-01 10:05")
    assert out["setups"][0].expires_ts == \
        pd.Timestamp("2026-12-01 13:05")
    # Original untouched, price frame shared.
    assert ctx["setups"][0].confirmed_ts == \
        pd.Timestamp("2026-12-01 10:00")
    assert list(ctx["quality"]) == [False, True, False]
    assert out["df15"] == "shared-frame"


def test_shifted_context_rejects_advancing_inputs():
    with pytest.raises(ValueError):
        lc.shifted_context(_ctx(), bars=-1)


def test_compare_identical_after_shift_is_suspect():
    trades = [_trade(), _trade("2026-12-01 11:00", net=-50.0)]
    result = lc.compare_trade_sets(trades, [dict(t) for t in trades])
    assert result["verdict"] == "SUSPECT_IDENTICAL_AFTER_SHIFT"
    assert result["baseline_trades"] == 2
    assert result["identical_signal_keys"] == 2


def test_compare_changed_result_is_expected():
    baseline = [_trade(), _trade("2026-12-01 11:00", net=-50.0)]
    shifted = [_trade("2026-12-01 10:10")]
    result = lc.compare_trade_sets(baseline, shifted)
    assert result["verdict"] == "CHANGED_AS_EXPECTED"
    assert result["shifted_trades"] == 1
    assert result["baseline_net_inr"] == -25.0


def test_compare_no_baseline_trades_is_inconclusive():
    result = lc.compare_trade_sets([], [_trade()])
    assert result["verdict"] == "INCONCLUSIVE_NO_BASELINE_TRADES"


def test_module_is_research_only_not_wired_into_live_path():
    # The live/dashboard/audit entry points must not import this check:
    # it challenges backtests, it never changes a live decision.
    import pathlib
    root = pathlib.Path(__file__).parent
    for name in ("app.py", "collect.py", "audit_missed.py",
                 "services/live_signal.py"):
        text = (root / name).read_text()
        assert "lookahead_check" not in text, name
