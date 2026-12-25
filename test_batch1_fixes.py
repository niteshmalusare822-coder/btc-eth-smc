"""Batch 1 regression tests: A12 sizing, A13 data validation, A15 funnel."""
import math

import pandas as pd
import pytest

import backtest as B
import data as D
import mtf_engine as M
import risk as R


# --- A12: NaN/invalid sizing protection ------------------------------------

@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, 0.0, -100.0])
def test_size_position_rejects_invalid_entry(bad):
    s = R.size_position("BTC", "BUY", bad, 99000.0)
    assert s.ok is False


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, 0.0, -100.0])
def test_size_position_rejects_invalid_stop(bad):
    s = R.size_position("BTC", "BUY", 100000.0, bad)
    assert s.ok is False


@pytest.mark.parametrize("kw", [
    {"atr": math.nan}, {"atr": math.inf}, {"atr": 0.0}, {"atr": -1.0},
    {"structure_limit": math.nan}, {"structure_limit": math.inf},
    {"structure_limit": 0.0}, {"structure_limit": -5.0},
])
def test_size_position_rejects_invalid_atr_or_limit(kw):
    s = R.size_position("BTC", "BUY", 100000.0, 99000.0, **kw)
    assert s.ok is False


def test_size_position_valid_fixture_unchanged():
    s = R.size_position("BTC", "BUY", 100000.0, 99000.0, atr=250.0,
                        structure_limit=103000.0)
    assert s.ok is True
    assert math.isfinite(s.qty) and s.qty > 0
    assert math.isfinite(s.cost_in_r)


# --- A13: OHLCV hard-failure validation ------------------------------------

def _clean(n=10):
    ts = pd.date_range("2026-10-06 10:00", periods=n, freq="5min")
    return pd.DataFrame({
        "ts": ts, "open": 100.0, "high": 101.0, "low": 99.0,
        "close": 100.5, "volume": 10.0,
    })


def test_clean_frame_has_no_hard_failures():
    assert D.ohlcv_hard_failures(_clean(), "5m") == []
    assert D.validate_ohlcv(_clean(), "5m") == []


@pytest.mark.parametrize("mutate", [
    lambda df: df.assign(ts=[df["ts"].iat[0]] * len(df)),          # dup ts
    lambda df: df.iloc[::-1].reset_index(drop=True),               # order
    lambda df: df.assign(close=[math.nan] * len(df)),              # NaN
    lambda df: df.assign(high=[math.inf] * len(df)),               # inf
    lambda df: df.assign(low=[-1.0] * len(df)),                    # <= 0
    lambda df: df.assign(high=98.0),                               # impossible
])
def test_corrupt_frames_are_hard_failures(mutate):
    bad = mutate(_clean())
    assert D.ohlcv_hard_failures(bad, "5m") != []


def test_empty_frame_is_hard_failure():
    assert D.ohlcv_hard_failures(None, "5m") != []
    assert D.ohlcv_hard_failures(_clean(0), "5m") != []


def test_finish_quarantines_corrupt_frame_as_no_data():
    frames = {"5m": _clean().assign(high=98.0),
              "15m": _clean(), "1h": _clean()}
    metas = {tf: {"short_by": 0, "requested_bars": 10, "actual_bars": 10}
             for tf in frames}
    need = {"5m": 10, "15m": 10, "1h": 10}
    result, meta = D._finish("BTC", frames, metas, "test", need,
                             mixed=False, warnings=[],
                             requested_evaluation_bars=10)
    assert result is None
    assert meta["status"] == "NO_DATA"
    assert meta["hard_failures"]


# --- A15: funnel mirrors decide() gates -------------------------------------

def _setup():
    ts = pd.Timestamp("2026-10-06 10:00")
    return M.Setup(
        ts=ts, side="bull", zone_top=101.0, zone_bottom=100.0,
        ote_low=100.2, ote_high=100.8, stop_level=99.5,
        entry_level=100.5, entry_mode="50", imbalance=True,
        confirmed_ts=ts, armed_ts=ts,
        expires_ts=ts + pd.Timedelta(hours=6),
        has_fvg=True, swept=True, state="RETESTED", poi_quality="OB+FVG",
    )


def test_decide_aligned_without_trigger():
    # decide() ignores the trigger: bias + setup + quality is enough.
    ts = pd.Timestamp("2026-10-06 11:00")
    action, *_ = M.decide("BULLISH", None, [_setup()], ts, quality=True)
    assert action == "BUY"
    # Opposite-direction trigger also does not block decide().
    action, *_ = M.decide("BULLISH", "bear", [_setup()], ts, quality=True)
    assert action == "BUY"
    # Quality failure does block.
    action, _, _, _, code = M.decide("BULLISH", "bull", [_setup()], ts,
                                     quality=False)
    assert action == "NO_TRADE" and code == "WEAK_5M_CONFIRMATION"


def test_funnel_stages_mirror_decide_gates():
    gates = {"total_5m_bars": 100, "valid_1h_bias": 80,
             "matching_15m_setup": 40, "quality_5m_pass": 25,
             "all_three_aligned": 25, "matching_5m_trigger": 7,
             "signals_generated": 20, "rejected_by_cost_gate": 5,
             "entries_filled": 9}
    out = B._funnel({"all": gates})["all"]
    stages = {r["stage"]: r["count"] for r in out["stages"]}
    assert stages["valid 1H bias"] == 80
    assert stages["15M setup live"] == 40
    assert stages["5M quality pass"] == 25
    assert stages["all three aligned"] == 25
    assert stages["cost gate pass"] == 15
    # Trigger is informational only, never a funnel stage.
    assert "5M trigger" not in stages
    assert out["matching_5m_trigger_informational"] == 7
