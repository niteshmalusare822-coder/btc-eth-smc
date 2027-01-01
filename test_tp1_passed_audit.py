import os
from datetime import datetime, timedelta, timezone
import collect
from services.live_signal import _entry_quality, tp1_already_passed

ROOT = os.path.dirname(os.path.abspath(__file__))

def test_tp1_passed_direction_aware():
    assert tp1_already_passed("BUY", 101, 100)
    assert tp1_already_passed("BUY", 100, 100)
    assert not tp1_already_passed("BUY", 99, 100)
    assert tp1_already_passed("SELL", 99, 100)
    assert not tp1_already_passed("SELL", 101, 100)
    assert not tp1_already_passed("BUY", None, 100)

def test_tp1_passed_caps_best():
    q = _entry_quality("SELL", "BEARISH", 4, 1, 0.1, 0.1, [],
                       tp1_passed=True)
    assert q["quality_label"] == "WATCH" and q["tp1_passed"]
    assert any("TP1 already passed" in r for r in q["quality_cap_reasons"])
    q2 = _entry_quality("SELL", "BEARISH", 4, 1, 0.1, 0.1, [])
    assert q2["quality_label"] == "BEST" and not q2["tp1_passed"]

def test_badge_and_cache_bust():
    js = open(os.path.join(ROOT, "script.js")).read()
    html = open(os.path.join(ROOT, "index.html")).read()
    assert "TP1 already passed — do not chase" in js
    assert "script.js?v=37" in html

def _row(sym, net):
    yesterday = (datetime.now(collect.IST) - timedelta(days=1)).date()
    exit_ts = datetime(yesterday.year, yesterday.month, yesterday.day,
                       12, tzinfo=collect.IST).isoformat()
    return {"symbol": sym, "trades": 10, "expectancy_inr": 5.0,
            "random_mean_expectancy": -40.0, "random_std_expectancy": 5.0,
            "_trades": [{"exit_ts": exit_ts, "net_inr": net, "side": "BUY"}]}

def test_audit_excludes_observation_from_pooled():
    pool = collect.pooled([_row("BTC", 60), _row("SKYAI", -50),
                           _row("XAU", -50)])
    assert pool["total_trades"] == 1
    assert pool["pooled_net_inr"] == 60
    assert pool["observation_t1"]["trades"] == 2
    assert pool["observation_t1"]["net_inr"] == -100
    assert "PROFITABLE" not in pool["verdict"]
    assert "one day does not prove profitability" in pool["verdict"]
