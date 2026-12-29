from pathlib import Path
from services import live_signal as LS

ROOT = Path(__file__).parent

def test_best_aligned():
    q = LS._entry_quality("BUY", "BULLISH", 4.0, 1, 0.2, 0.1, [])
    assert q["quality_label"] == "BEST" and q["bias_aligned"] and q["zone_near"]
    assert not q["bias_warning"]

def test_weak_against_bias():
    q = LS._entry_quality("SELL", "BULLISH", 2.0, 2, 0.6, 1.3,
                          ["structure confirmation", "retest"])
    assert q["quality_label"] == "WEAK" and q["bias_warning"] and not q["zone_near"]

def test_watch_middle_and_neutral():
    q = LS._entry_quality("BUY", "NEUTRAL", 3.0, 2, 0.4, 0.8,
                          ["retest"])
    assert q["quality_label"] == "WATCH" and not q["bias_warning"]

def test_frontend_and_sort():
    js = (ROOT / "script.js").read_text()
    app = (ROOT / "app.py").read_text()
    html = (ROOT / "index.html").read_text()
    assert "script.js?v=30" in html
    assert "quality_label" in js and "bias viruddha" in js and "zone jawal" in js
    assert "zone-near" in js and "setHtmlIfChanged(el" in js
    assert 'w.get("quality_score")' in app

def test_pepe_like_tp_unreachable_never_best():
    # PEPE-like: high score, aligned, tier 1, zone near — but every TP
    # unreachable. Score unchanged, label capped at WATCH + warning.
    q = LS._entry_quality("SELL", "BEARISH", 4.0, 1, 0.2, 0.1,
                          ["retest", "WEAK_5M_CONFIRMATION"],
                          tp1_reachable=False, minutes_to_expiry=18)
    assert q["quality_score"] >= 6
    assert q["quality_label"] == "WATCH" and q["tp_warning"]
    assert q["quality_cap_reasons"]

def test_retest_and_5m_both_missing_caps_best():
    q = LS._entry_quality("BUY", "BULLISH", 4.0, 1, 0.2, 0.1,
                          ["retest", "WEAK_5M_CONFIRMATION"],
                          tp1_reachable=True, minutes_to_expiry=120)
    assert q["quality_label"] == "WATCH" and not q["tp_warning"]

def test_expiry_under_30m_caps_best():
    q = LS._entry_quality("BUY", "BULLISH", 4.0, 1, 0.2, 0.1, [],
                          tp1_reachable=True, minutes_to_expiry=29)
    assert q["quality_label"] == "WATCH"
    q2 = LS._entry_quality("BUY", "BULLISH", 4.0, 1, 0.2, 0.1, [],
                           tp1_reachable=True, minutes_to_expiry=30)
    assert q2["quality_label"] == "BEST"

def test_tp_warning_frontend_and_ranking():
    js = (ROOT / "script.js").read_text()
    app = (ROOT / "app.py").read_text()
    assert "TP reachable nahi" in js and "tp_warning" in js
    assert "_label_rank" in app


def test_cost_at_or_above_025_caps_best():
    # ADA/HBAR-like live case: high score but cost 0.40R/0.48R showed
    # BEST; research: cost >=0.4R loses per trade, <0.25R break-even.
    for cost in (0.25, 0.40, 0.48):
        q = LS._entry_quality("SELL", "BEARISH", 4.0, 1, cost, 0.1, [],
                              tp1_reachable=True, minutes_to_expiry=120)
        assert q["quality_score"] >= 6  # score unchanged
        assert q["quality_label"] == "WATCH"
        assert any("cost jast" in r for r in q["quality_cap_reasons"])
    q = LS._entry_quality("SELL", "BEARISH", 4.0, 1, 0.24, 0.1, [],
                          tp1_reachable=True, minutes_to_expiry=120)
    assert q["quality_label"] == "BEST"

def test_blocked_card_tp_fallback_and_cost_badge_frontend():
    js = (ROOT / "script.js").read_text()
    assert "wcTps.tp1" in js and "wcTps.tp3" in js  # blocked TP rows
    assert "cost jast" in js
