"""BOS FORMING shadow + TP-passed hide (display only, all 19 symbols)."""
import os

from services.live_candles import FormingCandles, bos_forming

ROOT = os.path.dirname(os.path.abspath(__file__))


def candle(o, c, closed=False, source="coindcx_candlestick_ws"):
    return {"open": o, "high": max(o, c), "low": min(o, c), "close": c,
            "open_time": 1798693200, "is_closed": closed, "source": source}


def test_bos_forming_buy_and_sell_shadow_only():
    buy = bos_forming(candle(100, 105), swing_high=104, swing_low=90)
    assert buy["forming"] and buy["direction"] == "BUY"
    assert buy["shadow_only"] and "not confirmed" in buy["label"]
    sell = bos_forming(candle(100, 95), swing_high=110, swing_low=96)
    assert sell["forming"] and sell["direction"] == "SELL"


def test_bos_forming_repaint_and_closed_never_forming():
    # close back inside level (repaint) -> not forming
    assert not bos_forming(candle(100, 103), 104, 90)["forming"]
    # wrong body direction -> not forming
    assert not bos_forming(candle(106, 105), 104, 90)["forming"]
    # closed candle is confirmation territory, never shadow forming
    assert not bos_forming(candle(100, 105, closed=True), 104, 90)["forming"]
    assert not bos_forming(None, 104, 90)["forming"]


def test_candlestick_record_and_trades_fallback():
    store = FormingCandles()
    row = {"open": "100", "high": "105", "low": "99", "close": "104",
           "volume": "10", "open_time": 1798693200, "is_closed": False}
    assert store.record_candlestick("BTC", "15m", row)
    assert store.snapshot("BTC")["15m"]["source"] == "coindcx_candlestick_ws"
    assert not store.record_candlestick("BTC", "15m", {"open": "x"})
    # fallback fills other symbols/timeframes, labelled
    assert store.record_trade("XAU", 3579.0, now=1798693300)
    snap = store.snapshot("XAU")
    assert set(snap) == {"5m", "15m", "1h"}
    assert snap["15m"]["source"] == "trades_fallback"
    # official candle wins over fallback in same bucket
    store.record_trade("BTC", 999.0, now=1798693300)
    assert store.snapshot("BTC")["15m"]["close"] == 104


def test_forward_log_dedupe_and_conversion():
    store = FormingCandles()
    bos = bos_forming(candle(100, 105), 104, 90)
    assert store.log_forming("BTC", bos)
    assert not store.log_forming("BTC", bos)  # dedupe same bucket
    assert store.log_summary()["forming_seen"] == 1
    assert store.mark_converted("BTC", "SELL") == 0
    assert store.mark_converted("BTC", "BUY") == 1
    summary = store.log_summary()
    assert summary["converted"] == 1 and summary["shadow_only"]


def test_noise_guard_poke_tiny_body_and_far_stale_level():
    # 1-tick poke beyond level with tiny body -> no warning
    assert not bos_forming(candle(104.0, 104.01), 104, 90)["forming"]
    # body too small even though close beyond level
    assert not bos_forming(candle(104.02, 104.05), 104, 90)["forming"]
    # price far past a stale level -> chase, not a warning
    assert not bos_forming(candle(100, 110), 104, 90)["forming"]
    # genuine forming break carries distance for top-5 sorting
    ok = bos_forming(candle(100, 105), 104, 90)
    assert ok["forming"] and ok["distance_pct"] > 0


def test_level_retires_after_first_candle():
    store = FormingCandles()
    bos = bos_forming(candle(100, 105), 104, 90)
    assert store.register_forming("BTC", bos, now=1798693300) == "new"
    # same forming candle, later poll -> still show
    assert store.register_forming("BTC", bos, now=1798693400) == "active"
    # next 15m candle, same level -> retired, no recount
    later = dict(bos, candle_open_time=bos["candle_open_time"] + 900)
    assert store.register_forming("BTC", later, now=1798694200) == "retired"
    assert store.log_summary()["forming_seen"] == 1
    # a new swing level warns again
    bos2 = bos_forming(candle(105, 108), 107, 90)
    assert store.register_forming("BTC", bos2, now=1798694200) == "new"
    assert store.log_summary()["forming_seen"] == 2


def test_conversion_only_within_3h_window():
    store = FormingCandles()
    bos = bos_forming(candle(100, 105), 104, 90)
    t0 = 1798693300
    assert store.register_forming("BTC", bos, now=t0) == "new"
    # candidate 4h later must not convert the stale warning
    assert store.mark_converted("BTC", "BUY", now=t0 + 4 * 3600) == 0
    assert store.log_summary()["converted"] == 0
    # within 3h it converts
    assert store.mark_converted("BTC", "BUY", now=t0 + 2 * 3600) == 1


def test_top5_display_wiring():
    js = open(os.path.join(ROOT, "script.js")).read()
    assert "slice(0, 5)" in js and "distance_pct" in js
    assert "more BOS forming" in js
    app = open(os.path.join(ROOT, "app.py")).read()
    assert "register_forming" in app and "retired" in app


def test_all_19_symbols_channels_and_display_wiring():
    app = open(os.path.join(ROOT, "app.py")).read()
    assert 'f"{pair}_{tf}-futures"' in app
    assert '"candlestick"' in app and "record_candlestick" in app
    assert "tp1_passed_hidden" in app and "bos_forming_log" in app
    js = open(os.path.join(ROOT, "script.js")).read()
    html = open(os.path.join(ROOT, "index.html")).read()
    assert "BOS FORMING" in js and "not confirmed (shadow)" in js
    assert 'id="bos-forming"' in html and "script.js?v=37" in html
    # TP-passed card hides actionable rows
    assert "removed from the actionable display" in js
