"""Safe technical fixes from the post-deployment diagnostic.

Covers: stale-while-revalidate cache (report + signals), report 202
pending + frontend polling, frontend live-prices/status guards,
script cache-bust bump, and output-identical optimisations
(active_setups_at memoisation, shared full_report). No strategy,
gate, threshold or risk behaviour is changed.
"""
import pathlib
import threading
import time
from types import SimpleNamespace

import pandas as pd

import mtf_engine as M

ROOT = pathlib.Path(__file__).parent
JS = (ROOT / "script.js").read_text()
HTML = (ROOT / "index.html").read_text()


def _wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


# --- SWR cache ---------------------------------------------------------------

def test_swr_fresh_hit_no_refresh():
    import app as A
    key = ("test-swr-fresh", time.time_ns())
    A._cache[key] = (time.time(), {"v": 1})
    val, info = A.cached_swr(key, 60, lambda: {"v": 2})
    assert val == {"v": 1}
    assert info["stale"] is False and info["pending"] is False
    assert key not in A._inflight


def test_swr_stale_served_immediately_and_refreshed_once():
    import app as A
    key = ("test-swr-stale", time.time_ns())
    A._cache[key] = (time.time() - 1000, {"v": 1})
    calls = []
    release = threading.Event()

    def slow():
        calls.append(1)
        release.wait(timeout=5)
        return {"v": 2}

    t0 = time.time()
    val, info = A.cached_swr(key, 60, slow)
    assert time.time() - t0 < 0.5          # did not wait for refresh
    assert val == {"v": 1}                  # stale value served
    assert info["stale"] is True and info["refreshing"] is True
    assert info["age_sec"] >= 1000

    # Second stale caller must not start a duplicate refresh.
    val2, info2 = A.cached_swr(key, 60, slow)
    assert val2 == {"v": 1} and info2["refreshing"] is True
    assert _wait_for(lambda: len(calls) == 1)

    release.set()
    assert _wait_for(lambda: A._cache[key][1] == {"v": 2})
    val3, info3 = A.cached_swr(key, 60, slow)
    assert val3 == {"v": 2} and info3["stale"] is False
    assert len(calls) == 1


def test_swr_missing_pending_then_ready():
    import app as A
    key = ("test-swr-pending", time.time_ns())
    release = threading.Event()

    def slow():
        release.wait(timeout=5)
        return {"v": 9}

    val, info = A.cached_swr(key, 60, slow, wait_if_missing=False)
    assert val is None and info["pending"] is True
    # Polling while computing stays pending, no duplicate computation.
    val, info = A.cached_swr(key, 60, slow, wait_if_missing=False)
    assert val is None and info["pending"] is True
    release.set()
    assert _wait_for(lambda: key in A._cache)
    val, info = A.cached_swr(key, 60, slow, wait_if_missing=False)
    assert val == {"v": 9} and info["pending"] is False


def test_swr_failed_refresh_keeps_stale_value():
    import app as A
    key = ("test-swr-fail", time.time_ns())
    A._cache[key] = (time.time() - 1000, {"v": 1})

    def boom():
        raise RuntimeError("refresh failed")

    val, info = A.cached_swr(key, 60, boom)
    assert val == {"v": 1} and info["stale"] is True
    assert _wait_for(lambda: key in A._refresh_errors)
    assert A._cache[key][1] == {"v": 1}     # stale retained, not poisoned
    assert key not in A._inflight


def test_swr_missing_wait_computes_synchronously():
    import app as A
    key = ("test-swr-wait", time.time_ns())
    val, info = A.cached_swr(key, 60, lambda: {"v": 3})
    assert val == {"v": 3} and info["pending"] is False


# --- report endpoint -----------------------------------------------------------

def test_report_endpoint_pending_then_served(monkeypatch):
    import app as A
    key = ("rep", "ETH", A.REPORT_BARS_5M, "paper_measurable")
    A._cache.pop(key, None)
    release = threading.Event()

    def slow_report(symbol, bars, profile=None):
        release.wait(timeout=5)
        return {"symbol": symbol, "verdict": {"profitable": False,
                                              "statement": "no edge"}}

    monkeypatch.setattr(A, "build_report", slow_report)
    client = A.app.test_client()
    r = client.get("/api/report/ETH")
    assert r.status_code == 202
    body = r.get_json()
    assert body["pending"] is True and body["status"] == "computing"
    release.set()
    assert _wait_for(lambda: key in A._cache)
    r = client.get("/api/report/ETH")
    assert r.status_code == 200
    body = r.get_json()
    assert body["verdict"]["statement"] == "no edge"
    assert body["pending"] is False and body["stale"] is False


def test_report_endpoint_serves_stale_with_age(monkeypatch):
    import app as A
    key = ("rep", "BTC", A.REPORT_BARS_5M, "paper_measurable")
    A._cache[key] = (time.time() - 7200,
                     {"symbol": "BTC", "verdict": {"profitable": False,
                                                   "statement": "old"}})
    release = threading.Event()

    def slow_report(symbol, bars, profile=None):
        release.wait(timeout=5)
        return {"symbol": symbol, "verdict": {"profitable": False,
                                              "statement": "new"}}

    monkeypatch.setattr(A, "build_report", slow_report)
    client = A.app.test_client()
    t0 = time.time()
    r = client.get("/api/report/BTC")
    assert time.time() - t0 < 2             # stale served, not blocked
    body = r.get_json()
    assert body["verdict"]["statement"] == "old"
    assert body["stale"] is True and body["cache_age_sec"] >= 7200
    release.set()
    assert _wait_for(
        lambda: A._cache[key][1]["verdict"]["statement"] == "new")


def test_signals_endpoint_labels_stale_results(monkeypatch):
    import app as A
    for s in A.SYMBOLS:
        A._cache[("sig", s, "paper_measurable")] = (time.time() - 1000,
                                {"symbol": s, "action": "NO_TRADE",
                                 "tradeable": False})
    release = threading.Event()

    def slow_signal(symbol, profile=None):
        release.wait(timeout=5)
        return {"symbol": symbol, "action": "NO_TRADE", "tradeable": False}

    monkeypatch.setattr(A, "build_signal", slow_signal)
    client = A.app.test_client()
    t0 = time.time()
    r = client.get("/api/signals")
    assert time.time() - t0 < 2             # SWR: no 24-45s poll
    body = r.get_json()
    assert body["stale_results"] == len(A.SYMBOLS)
    assert all(row["cache_stale"] for row in body["results"])
    assert body["actionable"] == 0          # no artificial signals
    release.set()


# --- shared full_report ---------------------------------------------------------

def test_shared_full_report_computes_once(monkeypatch):
    from services import report_service as RS
    RS._report_cache.clear()
    calls = {"load": 0, "report": 0}

    def fake_load(symbol, bars):
        calls["load"] += 1
        return {"5m": "a", "15m": "b", "1h": "c"}, {"source": "coindcx"}

    def fake_report(symbol, df5, df15, df1h, profile=None):
        calls["report"] += 1
        return {"symbol": symbol, "trade_log": [{"arm": "smc"}],
                "trade_log_total": 1}

    monkeypatch.setattr(RS.D, "load_mtf", fake_load)
    monkeypatch.setattr(RS.B, "full_report", fake_report)
    rep1 = RS.build_report("ETH", 2000)
    log = RS.build_trade_log("ETH", limit=10, bars=2000)
    rep2 = RS.build_report("ETH", 2000)
    assert calls == {"load": 1, "report": 1}
    assert rep1["source"] == "coindcx" and "data_quality" in rep1
    assert log["total"] == 1 and len(log["trades"]) == 1
    # Per-caller annotation must not leak into the shared cached report.
    assert "source" not in RS._report_cache[("ETH", 2000, None)][1]
    assert rep2["trade_log"] == rep1["trade_log"]


def test_shared_full_report_no_data_not_cached(monkeypatch):
    from services import report_service as RS
    RS._report_cache.clear()
    calls = []

    def fake_load(symbol, bars):
        calls.append(1)
        return None, {"error": "no data"}

    monkeypatch.setattr(RS.D, "load_mtf", fake_load)
    assert RS.build_report("ETH", 2000)["error"] == "no data"
    assert RS.build_report("ETH", 2000)["error"] == "no data"
    assert len(calls) == 2                  # retried, not pinned


# --- active_setups_at memoisation equivalence -----------------------------------

def _setup(confirmed_h, expires_h, dead_h=None, retest_h=None,
           state="READY", side="bull"):
    base = pd.Timestamp("2026-01-01", tz="UTC")
    h = pd.Timedelta(hours=1)
    return SimpleNamespace(
        confirmed_ts=base + confirmed_h * h,
        expires_ts=base + expires_h * h,
        dead_ts=(base + dead_h * h) if dead_h is not None else None,
        retest_ts=(base + retest_h * h) if retest_h is not None else None,
        state=state, side=side)


def _reference_active(setups, ts, side=None):
    out = []
    for s in setups:
        if s.confirmed_ts > ts or s.expires_ts <= ts:
            continue
        if s.dead_ts is not None and s.dead_ts <= ts:
            continue
        if s.state == "WAITING_FOR_RETEST":
            continue
        if s.retest_ts is not None and s.retest_ts > ts:
            continue
        if side and s.side != side:
            continue
        out.append(s)
    out.sort(key=lambda s: (s.confirmed_ts, s.retest_ts or s.confirmed_ts),
             reverse=True)
    return out


def test_active_setups_memoised_output_identical():
    setups = [
        _setup(0, 24, retest_h=2),
        _setup(1, 25, retest_h=3, side="bear"),
        _setup(2, 26, state="WAITING_FOR_RETEST"),
        _setup(3, 10, dead_h=5, retest_h=4),
        _setup(4, 28, retest_h=20),
        _setup(30, 54, retest_h=31),
    ]
    base = pd.Timestamp("2026-01-01", tz="UTC")
    for hour in range(0, 60, 3):
        ts = base + pd.Timedelta(hours=hour)
        for side in (None, "bull", "bear"):
            expected = _reference_active(setups, ts, side)
            first = M.active_setups_at(setups, ts, side)
            second = M.active_setups_at(setups, ts, side)  # memoised
            assert first == expected
            assert second == expected
            assert second is not first      # copy, cache cannot be mutated


def test_active_setups_memo_invalidated_by_mutation():
    setups = [_setup(0, 24, retest_h=1)]
    ts = pd.Timestamp("2026-01-01 05:00", tz="UTC")
    assert M.active_setups_at(setups, ts, "bull") == setups
    setups[0].dead_ts = pd.Timestamp("2026-01-01 04:00", tz="UTC")
    assert M.active_setups_at(setups, ts, "bull") == []


# --- frontend guards --------------------------------------------------------------

def test_frontend_live_prices_guards():
    assert "livePricesLoading" in JS
    assert "livePricesAppliedSeq" in JS
    assert "seq < livePricesAppliedSeq" in JS
    assert "AbortController" in JS.split("loadLivePrices")[1][:600]


def test_frontend_signals_status_during_attempt_one():
    assert "Refreshing signals" in JS
    assert "Loading signals — server may be waking" in JS
    assert "stale_results" in JS


def test_frontend_viability_polls_pending_report():
    assert "d.pending" in JS
    assert "MAX_POLLS" in JS
    assert "retry_after_sec" in JS
    # No longer a single 120s one-shot.
    assert "120000" not in JS
    assert "timed out after 120s" not in JS


def test_script_cache_bust_bumped():
    assert "script.js?v=19" in HTML
    assert "script.js?v=17" not in HTML
