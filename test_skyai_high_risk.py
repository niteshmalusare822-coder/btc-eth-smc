"""SKYAI 19th symbol: HIGH RISK, unvalidated, observation only."""
from pathlib import Path

import app as A
import collect
import data as D
import risk as R
from services.live_signal import _entry_quality, OBSERVATION_ONLY_SYMBOLS

ROOT = Path(__file__).parent


def test_skyai_is_19th_symbol_everywhere():
    assert A.SYMBOLS[-1] == "SKYAI" and len(A.SYMBOLS) == 19
    assert D.PAIR_MAP["SKYAI"] == "B-SKYAI_USDT"
    assert D.CCXT_MAP["SKYAI"] == "B-SKYAI_USDT"
    assert A.PAIR_WS["SKYAI"] == "B-SKYAI_USDT"  # live price + delta stream
    js = (ROOT / "script.js").read_text()
    html = (ROOT / "index.html").read_text()
    assert '"SKYAI"' in js and 'id="skyai-content"' in html
    assert "SKYAI/USDT" in html and "HIGH RISK" in html
    assert "HIGH RISK" in js and "observation only" in js
    assert "script.js?v=31" in html
    # audit generators union with PAIR_MAP, so SKYAI is included even
    # when the workflow passes a stale explicit symbol list
    assert "SKYAI" in collect.resolve_symbols(["BTC", "ETH"])
    assert len(collect.resolve_symbols()) == 19


def test_skyai_costs_and_leverage_cap():
    cfg = R.get_symbol_config("SKYAI")
    assert cfg["maker"] == 0.000236 and cfg["taker"] == 0.00059
    assert cfg["slippage"] >= 0.001  # conservative for pump-dump volatility
    assert cfg["min_notional_inr"] >= 650  # venue min 6 USDT
    assert R.allowed_leverage("SKYAI") == 1.0


def test_skyai_never_best():
    # Perfect-looking candidate: aligned, score 4, tier 1, cheap, near,
    # structure+retest present, TP reachable, expiry far -> would be BEST.
    q = _entry_quality("SELL", "BEARISH", 4, 1, 0.1, 0.1, [],
                       tp1_reachable=True, minutes_to_expiry=180,
                       symbol="SKYAI")
    assert q["quality_label"] == "WATCH"
    assert any("HIGH RISK" in r for r in q["quality_cap_reasons"])
    # Same candidate on a normal symbol stays BEST (no other-symbol change).
    q2 = _entry_quality("SELL", "BEARISH", 4, 1, 0.1, 0.1, [],
                        tp1_reachable=True, minutes_to_expiry=180,
                        symbol="BTC")
    assert q2["quality_label"] == "BEST"
    assert "SKYAI" in OBSERVATION_ONLY_SYMBOLS


def test_skyai_excluded_from_paper_actionable_counts():
    served = 1_800_000_000
    rows = [
        {"symbol": "SKYAI", "paper_actionable": False,
         "freshness_state": "FRESH_SIGNAL", "observation_only": True,
         "watch_candidate": {"distance_pct": 0.1, "quality_label": "WATCH"}},
        {"symbol": "BTC", "paper_actionable": True,
         "freshness_state": "FRESH_SIGNAL",
         "watch_candidate": {"distance_pct": 0.1, "quality_label": "BEST"}},
    ]
    b = A.actionable_breakdown(rows, served)
    assert b["paper_actionable_now"] == 1 and b["paper_actionable_other"] == 0
    # observation-only rows never arm the paper manager
    assert A._observe_paper({"symbol": "SKYAI", "observation_only": True,
                             "action": "PAPER_SELL"})["observation_only"]
