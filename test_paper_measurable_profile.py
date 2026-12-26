import os
import pandas as pd
import mtf_engine as mtf
import risk as R
from services.paper_risk import PaperConfig, PaperRiskManager


def _setup(tier=1, side="bull", actionable=True):
    ts = pd.Timestamp("2026-12-26 00:00")
    return mtf.Setup(ts=ts, side=side, zone_top=110, zone_bottom=100,
                     ote_low=105, ote_high=105, stop_level=95,
                     entry_level=105, entry_mode="50", imbalance=False,
                     confirmed_ts=ts, armed_ts=ts,
                     expires_ts=ts + pd.Timedelta(hours=6), has_fvg=tier != 2,
                     swept=True, poi_tier=tier, actionable_poi=actionable,
                     poi_quality={1: "OB+FVG", 2: "OB", 3: "FVG"}[tier],
                     context_score=3.0)


def test_fvg_only_never_actionable():
    ts = pd.Timestamp("2026-12-26 01:00")
    live = mtf.active_setups_at([_setup(3, actionable=False)], ts, "bull")
    assert live == []
    action, *_rest, code = mtf.decide("BULLISH", "bull",
                                      [_setup(3, actionable=False)], ts,
                                      quality=True)
    assert action == "NO_TRADE"


def test_ob_priority_over_fvg_tier_and_bias_mandatory():
    ts = pd.Timestamp("2026-12-26 01:00")
    live = mtf.active_setups_at([_setup(2), _setup(1)], ts, "bull")
    assert live[0].poi_tier == 1
    # 1H bias is context only in scalping/paper: neutral does not block
    # a score-3 POI; strict profile still blocks.
    action, *_r, code = mtf.decide("NEUTRAL", "bull", [_setup(1)], ts,
                                   quality=True)
    assert (action, code) == ("BUY", "OK")
    action, *_r, code = mtf.decide("NEUTRAL", "bull", [_setup(1)], ts,
                                   quality=True,
                                   p=mtf.profile_params("strict"))
    assert (action, code) == ("NO_TRADE", "HTF_NEUTRAL")
    action, s, side, level, code = mtf.decide(
        "BULLISH", "bull", [_setup(2)], ts, quality=True)
    assert (action, code) == ("BUY", "OK")  # engine side; live labels PAPER_


def test_quality_lookback_causal():
    n = 60
    df = pd.DataFrame({
        "ts": pd.date_range("2026-12-26", periods=n, freq="5min"),
        "open": [100.0] * n, "high": [101.0] * n, "low": [99.0] * n,
        "close": [100.0 + i * 0.1 for i in range(n)],
        "volume": [100.0] * n})
    df.loc[40, "volume"] = 1000.0
    bias = ["BULLISH"] * n
    strict = mtf.entry_quality_series(df, mtf.profile_params("strict"), bias)
    paper = mtf.entry_quality_series(df, mtf.profile_params(), bias)
    assert paper[41] and paper[42]          # lookback covers prior bars
    assert not paper[43] or strict[43]      # no indefinite carry
    assert not paper[39]                    # never future


def test_tp_ladder_and_half_percent_risk():
    s = R.size_position("BTC", "BUY", 50000, 49500, atr=100,
                        tp_r_ladder=[1.0, 1.5, 2.0],
                        max_risk_inr=0.005 * R.CAPITAL_INR)
    assert s.ok and s.risk_inr <= 50.01
    assert [t["r_multiple"] for t in s.tps] == [1.0, 1.5, 2.0]


def test_paper_manager_profile_defaults_and_paper_action():
    cfg = PaperConfig.from_env({})
    assert cfg.enabled is True and cfg.daily_loss_limit_inr == 200.0
    assert PaperConfig.from_env({"STRATEGY_PROFILE": "strict"}).enabled is False
    assert PaperConfig.from_env(
        {"PAPER_TRADING_ENABLED": "false"}).enabled is False
    mgr = PaperRiskManager(cfg)
    sig = {"action": "PAPER_BUY", "tradeable": False, "symbol": "BTC",
           "setup_side": "bull", "entry": 100.0, "sl": 95.0,
           "position_size_qty": 0.01, "risk_inr": 50.0, "notional_inr": 88000.0,
           "order_status": "PENDING_LIMIT", "entry_touched": False,
           "price": 105.0, "tp1": {"price": 105.0, "reachable": True},
           "setup_expires_ts": "2999-01-01T00:00:00+00:00",
           "fees_inr": 1.0, "slippage_inr": 1.0, "cost_in_r": 0.1,
           "setup_confirmed_ts": "2026-12-26T00:00:00+00:00",
           "last_closed": "2026-12-26T00:00:00+00:00"}
    out = mgr.observe_signal(sig)
    assert out["accepted"] is True
    assert mgr.status()["live_orders"] is False


def test_nearest_poi_shown_with_missing_when_no_trade():
    s = _setup(3, actionable=False)
    n = mtf.nearest_poi([s], pd.Timestamp("2026-12-26 01:00"), "bull", 100.0)
    assert n["poi_quality"] == "FVG" and n["distance_pct"] == 5.0
    assert any("FVG-only" in m for m in n["missing"])
    assert n["actionable_poi"] is False


def test_low_context_score_blocks_paper_decision():
    s = _setup(2)
    s.context_score = 0.5
    action, *_ , code = mtf.decide("BULLISH", "bull", [s],
                                   pd.Timestamp("2026-12-26 01:00"), quality=True,
                                   p=mtf.profile_params("paper_measurable"))
    assert (action, code) == ("NO_TRADE", "LOW_CONTEXT_SCORE")
