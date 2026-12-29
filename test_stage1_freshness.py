"""Stage 1 dashboard freshness: serve-time classification, bounded SWR,
hung/failed refresh surfacing, header/count truthfulness."""
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import app as A

ROOT = Path(__file__).parent
JS = (ROOT / "script.js").read_text()
NOW = datetime(2026, 12, 27, 15, 0, tzinfo=timezone.utc)


def row(**kw):
    base = {"symbol": "BTC", "action": "PAPER_BUY", "paper_actionable": True,
            "entry": 100.0, "sl": 99.0,
            "signal_generated_at": NOW.isoformat(),
            "last_closed": (NOW - timedelta(minutes=5)).isoformat(),
            "expires_at": (NOW + timedelta(hours=2)).isoformat()}
    base.update(kw)
    return base


def info(**kw):
    base = {"stale": False, "age_sec": 10.0, "refreshing": False,
            "refresh_error": None, "refresh_error_at": None,
            "unavailable": False, "from_cache": True, "pending": False}
    base.update(kw)
    return base


def test_fresh_signal_counted():
    out = A.classify_freshness(row(), info(), now=NOW)
    assert out["freshness_state"] == "FRESH_SIGNAL"
    assert out["paper_actionable"] is True


def test_fresh_no_trade_has_age_fields():
    out = A.classify_freshness(row(action="NO_TRADE", paper_actionable=False),
                               info(), now=NOW)
    assert out["freshness_state"] == "FRESH_NO_TRADE"
    assert out["data_age_sec"] == 10.0 and out["bar_age_sec"] is not None


def test_stale_not_counted_header_not_green():
    out = A.classify_freshness(row(), info(stale=True, age_sec=300.0), now=NOW)
    assert out["freshness_state"] == "STALE"
    assert out["paper_actionable"] is False
    assert "allFresh" in JS and "🟠 Stale" in JS


def test_expired_paper_buy_excluded():
    out = A.classify_freshness(
        row(expires_at=(NOW - timedelta(minutes=1)).isoformat()),
        info(), now=NOW)
    assert out["freshness_state"] == "EXPIRED"
    assert out["paper_actionable"] is False
    assert "EXPIRED SETUP — not actionable" in JS


def test_beyond_900s_unavailable_never_no_trade():
    out = A.classify_freshness(row(action="NO_TRADE", paper_actionable=False),
                               info(stale=True, age_sec=901.0,
                                    unavailable=True), now=NOW)
    assert out["freshness_state"] == "DATA_UNAVAILABLE"
    assert "not a NO TRADE decision" in JS
    out2 = A.classify_freshness(row(action="NO_DATA", paper_actionable=False),
                                info(), now=NOW)
    assert out2["freshness_state"] == "DATA_UNAVAILABLE"


def test_refresh_error_exposed_and_clears():
    key = ("stage1-err",)
    A._cache[key] = (time.time() - 300, {"v": 1})
    val, inf = A.cached_swr(key, 60, lambda: (_ for _ in ()).throw(RuntimeError("boom")),
                            max_stale_sec=900)
    time.sleep(0.3)
    assert val == {"v": 1}
    _, inf2 = A.cached_swr(key, 60, lambda: {"v": 2}, max_stale_sec=900)
    assert inf2["refresh_error"] and "boom" in inf2["refresh_error"]
    time.sleep(0.3)
    val3, inf3 = A.cached_swr(key, 60, lambda: {"v": 3}, max_stale_sec=900)
    assert val3 == {"v": 2} and inf3["refresh_error"] is None


def test_hung_refresh_marked_and_retry_allowed(monkeypatch):
    key = ("stage1-hung",)
    A._cache[key] = (time.time() - 300, {"v": 1})
    import threading
    A._inflight[key] = threading.Event()
    A._inflight_started[key] = time.time() - (A.HUNG_REFRESH_SEC + 10)
    gate = threading.Event()
    def slow():
        gate.wait(2)
        return {"v": 2}
    started = A._refresh_in_background(key, slow)
    assert started is True
    assert "hung" in A._refresh_errors[key][1]
    gate.set()
    time.sleep(0.3)
    assert A._cache[key][1] == {"v": 2}


def test_precedence_expired_over_stale_unavailable_over_expired():
    expired = row(expires_at=(NOW - timedelta(minutes=5)).isoformat())
    assert A.classify_freshness(expired, info(stale=True, age_sec=300.0),
                                now=NOW)["freshness_state"] == "EXPIRED"
    assert A.classify_freshness(expired, info(stale=True, age_sec=2000.0,
                                              unavailable=True),
                                now=NOW)["freshness_state"] == "DATA_UNAVAILABLE"


def test_live_price_labelled_not_overwriting_stale():
    assert "live_price_at" in (ROOT / "app.py").read_text()
    assert "Live price" in JS and "data-freshness" in JS
    assert '["FRESH_SIGNAL","FRESH_NO_TRADE",""].includes(sig.dataset.freshness' in JS


def test_served_at_alias_and_ist_expiry():
    src = (ROOT / "app.py").read_text()
    assert '"served_at": served' in src
    assert '"generated_at": served' in src  # deprecated alias
    assert "distanceExpiryLine(entryDistancePct(s, entry), s.expires_at" in JS  # simple mode expiry line, IST via fmtIST inside
    assert "setupAgeMin(s)" in JS


def test_signal_parity(monkeypatch):
    monkeypatch.setattr(A, "PROACTIVE_REFRESH", False)
    monkeypatch.setattr(A, "build_signal",
                        lambda s, profile=None: row(symbol=s))
    A._cache.clear()
    client = A.app.test_client()
    one = client.get("/api/signal/BTC").get_json()
    # classify uses real now; fixture times are fixed 2026-12-27 15:00 UTC,
    # so both routes must agree whatever state that yields.
    many = client.get("/api/signals").get_json()
    btc = [r for r in many["results"] if r["symbol"] == "BTC"][0]
    assert one["freshness_state"] == btc["freshness_state"]
    assert one["paper_actionable"] == btc["paper_actionable"]


def test_cached_object_not_mutated():
    cached = row(expires_at=(NOW - timedelta(minutes=1)).isoformat())
    out = A.classify_freshness(cached, info(), now=NOW)
    assert out["paper_actionable"] is False
    assert cached["paper_actionable"] is True  # original untouched


def test_header_states_and_fast_repoll():
    assert "🟢 Live" in JS and "🔴 Data unavailable" in JS
    assert "freshCount === results.length" in JS
    assert "setTimeout(loadSignals, 7000)" in JS
    assert "script.js?v=30" in (ROOT / "index.html").read_text()


def test_proactive_timer_and_bounds():
    src = (ROOT / "app.py").read_text()
    assert "_proactive_refresh_loop" in src
    assert "MAX_STALE_SEC" in src and "900" in src
    assert "max_stale_sec=MAX_STALE_SEC" in src
