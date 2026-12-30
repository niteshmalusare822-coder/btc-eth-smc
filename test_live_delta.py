"""Live delta: mock trades, alignment context only, never a gate."""
import pathlib

from services.live_delta import DeltaTracker, delta_alignment

ROOT = pathlib.Path(__file__).parent
T0 = 1798431000  # aligned-ish epoch; bucket math uses floor


def test_delta_buy_sell_buckets_and_strength():
    t = DeltaTracker()
    base = (T0 // 300) * 300
    t.record("BTC", 2.0, 0, ts=base + 10)   # market buy +2
    t.record("BTC", 1.0, 1, ts=base + 20)   # market sell -1
    t.record("BTC", 0.5, "0", ts=base + 30)
    snap = t.snapshot("BTC", now=base + 60)
    assert snap["available"] and snap["delta_5m"] == 1.5
    assert snap["buy_qty_5m"] == 2.5 and snap["sell_qty_5m"] == 1.0
    assert snap["strength"] == "buyers strong"
    assert snap["cumulative_delta"] == 1.5 and snap["unvalidated"]


def test_delta_unavailable_and_bad_trades_fail_safe():
    t = DeltaTracker()
    assert t.snapshot("ETH")["available"] is False
    assert t.record("ETH", None, 0) is False
    assert t.record("ETH", 1.0, None) is False
    assert t.record("ETH", -1, 0) is False
    base = (T0 // 300) * 300
    t.record("ETH", 1.0, 1, ts=base)
    stale = t.snapshot("ETH", now=base + 1000)
    assert stale["available"] is False
    assert stale["label"] == "delta unavailable"


def test_delta_alignment_context_only():
    buy = {"available": True, "imbalance_ratio": 0.4}
    sell = {"available": True, "imbalance_ratio": -0.4}
    flat = {"available": True, "imbalance_ratio": 0.05}
    assert delta_alignment("BUY", buy) == 1
    assert delta_alignment("BUY", sell) == -1
    assert delta_alignment("SELL", sell) == 1
    assert delta_alignment("SELL", buy) == -1
    assert delta_alignment("BUY", flat) == 0
    assert delta_alignment("BUY", {"available": False}) == 0
    assert delta_alignment("BUY", None) == 0


def test_app_wires_delta_without_gate_and_frontend_shows_it():
    app = (ROOT / "app.py").read_text()
    js = (ROOT / "script.js").read_text()
    html = (ROOT / "index.html").read_text()
    assert "DELTA.record" in app and "delta_alignment" in app
    assert "quality_cap_reasons" in app  # caps still respected
    assert "deltaLine" in js and "unvalidated" in js
    assert "buyers strong" in (ROOT / "services/live_delta.py").read_text()
    assert "script.js?v=32" in html
