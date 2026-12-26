"""Dashboard disconnect / log-spam fixes.

Root causes covered:
1. Per-candidate prints in risk sizing + backtest cost gate emitted
   thousands of log lines per /api/report scan (now SMC_DEBUG_LOG-gated,
   return values unchanged).
2. app.cached() had no single-flight, so concurrent polls during a cold
   computation each started a duplicate scan/report in the one worker.
3. script.js aborted /api/signals at 25s (below Render cold start),
   blanked every card on error, and fired the expensive viability
   report in parallel with the first signals load.
No strategy default, gate, risk or signal logic is changed.
"""
import pathlib
import threading
import time

import pandas as pd
import pytest

import backtest as B
import risk as R

ROOT = pathlib.Path(__file__).parent
JS = (ROOT / "script.js").read_text()


# --- 1. bounded log lines ---------------------------------------------------

def test_repeated_sizing_emits_no_log_spam(capsys, monkeypatch):
    monkeypatch.setattr(R, "_DEBUG_LOG", False)
    for _ in range(200):
        # structure target at 0.1R -> [TARGET_MIN_R_REJECT] path, then the
        # R-ladder fallback beyond structure_limit -> [TARGET_UNREACHABLE].
        s = R.size_position("BTC", "BUY", 100000.0, 99000.0, atr=250.0,
                            structure_limit=100500.0,
                            structure_targets=[100100.0])
        assert s.ok
    assert capsys.readouterr().out == ""
    # Return-value information is preserved, not just silenced.
    assert s.tps and all(t["reachable"] is False for t in s.tps)
    assert all(t["note"] for t in s.tps)


def test_sizing_debug_log_opt_in(capsys, monkeypatch):
    monkeypatch.setattr(R, "_DEBUG_LOG", True)
    R.size_position("BTC", "BUY", 100000.0, 99000.0, atr=250.0,
                    structure_limit=100500.0, structure_targets=[100100.0])
    out = capsys.readouterr().out
    assert "[TARGET_MIN_R_REJECT]" in out
    assert "[TARGET_UNREACHABLE]" in out


def _flat_df(n=80):
    return pd.DataFrame({
        "ts": pd.date_range("2026-01-01", periods=n, freq="5min"),
        "open": [100.0] * n, "high": [100.0] * n,
        "low": [100.0] * n, "close": [100.0] * n, "volume": [1.0] * n})


def test_repeated_cost_gate_reject_emits_no_log_spam(capsys, monkeypatch):
    monkeypatch.setattr(B, "_DEBUG_LOG", False)
    monkeypatch.setattr(R, "_DEBUG_LOG", False)
    cfg = {**B.DEFAULT_CFG, "entry_model": "next_open"}
    for _ in range(100):
        # 0.1% stop vs ~0.14% round-trip cost -> cost_in_r > 0.75 limit.
        tr, why = B._open_trade("ETH", _flat_df(), 0, "bull", 100.0, 99.9,
                                2.0, cfg, 5)
        assert tr is None and why == "cost above max_cost_in_r limit"
    assert capsys.readouterr().out == ""


def test_repeated_no_reachable_targets_emits_no_log_spam(capsys, monkeypatch):
    monkeypatch.setattr(B, "_DEBUG_LOG", False)
    tps = [{"level": "TP1", "price": 110.0, "reachable": False}]
    for _ in range(100):
        legs, hit, outcome, ex = B.simulate(_flat_df(), "bull", 100.0, 90.0,
                                            tps, 1, 2)
        assert outcome == "TIMEOUT" and hit == []
    assert capsys.readouterr().out == ""


# --- 2. single-flight cache -------------------------------------------------

def test_cached_single_flight_concurrent_same_key():
    import app as A
    key = ("test-single-flight", time.time_ns())
    calls = []
    lock = threading.Lock()

    def fn():
        with lock:
            calls.append(1)
        time.sleep(0.25)
        return {"v": 42}

    results = []
    threads = [threading.Thread(
        target=lambda: results.append(A.cached(key, 60, fn)))
        for _ in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=10)
    assert len(results) == 8
    assert len(calls) == 1  # one computation shared by all pollers
    assert all(v == {"v": 42} for v, _ in results)
    assert sum(1 for _, hit in results if not hit) == 1  # one leader
    assert sum(1 for _, hit in results if hit) == 7


def test_cached_different_keys_still_parallel():
    import app as A
    stamp = time.time_ns()

    def slow():
        time.sleep(0.3)
        return 1

    t0 = time.time()
    threads = [threading.Thread(
        target=lambda k=k: A.cached(("test-parallel", stamp, k), 60, slow))
        for k in range(3)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=10)
    assert time.time() - t0 < 0.75  # not serialised across keys


def test_cached_leader_failure_does_not_poison_cache():
    import app as A
    key = ("test-failure", time.time_ns())
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("boom")
        return "ok"

    with pytest.raises(RuntimeError):
        A.cached(key, 60, flaky)
    assert key not in A._inflight
    assert A.cached(key, 60, flaky) == ("ok", False)
    assert A.cached(key, 60, flaky) == ("ok", True)  # TTL hit after


def test_health_and_version_do_no_heavy_work(monkeypatch):
    import app as A

    def boom(*a, **k):
        raise AssertionError("heavy work triggered")

    monkeypatch.setattr(A, "build_signal", boom)
    monkeypatch.setattr(A, "build_report", boom)
    client = A.app.test_client()
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/version").status_code == 200


# --- 3. frontend ------------------------------------------------------------

def test_signals_timeout_is_cold_start_appropriate_with_retry():
    assert "SIGNALS_TIMEOUT_MS = 90000" in JS
    assert "25000" not in JS
    seg = JS.split("async function loadSignals")[1].split(
        "async function loadViability")[0]
    assert "AbortController" in seg and "ctrl.abort()" in seg
    assert "SIGNALS_MAX_ATTEMPTS" in seg
    assert "SIGNALS_BACKOFF_MS" in seg


def test_error_path_keeps_stale_cards():
    seg = JS.split("async function loadSignals")[1].split(
        "async function loadViability")[0]
    # Cards that rendered once are marked and never blanked on error.
    assert 'el.dataset.loaded = "1"' in seg
    assert 'el.dataset.loaded !== "1"' in seg
    assert "showing last known signals" in seg
    assert "Server waking" in seg


def test_viability_deferred_until_first_signals_success():
    init = JS.split('document.addEventListener("DOMContentLoaded"')[1]
    assert "loadViability()" not in init
    seg = JS.split("async function loadSignals")[1].split(
        "async function loadViability")[0]
    assert "loadViability()" in seg  # started after signals succeed
    assert "viabilityStarted" in seg
