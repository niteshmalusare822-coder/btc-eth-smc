#!/usr/bin/env python3
"""
app.py — the only process that runs on Render.

GET /api/health                       includes deployed commit
GET /api/version                      deployed commit (RENDER_GIT_COMMIT)
GET /api/config                       account, costs, leverage, parameters
GET /api/live-prices                  CoinDCX websocket prices, REST fallback
GET /api/live-status                  websocket health
GET /api/signal/<symbol>              BUY / SELL / NO_TRADE / MANAGE + full ticket
GET /api/signals                      all symbols
GET /api/report/<symbol>              3-arm measurement: RANDOM vs SMC vs SMC_MTF

Every signal returns the complete ticket the spec asked for: entry, SL,
TP1/2/3, position size, allowed leverage, risk in rupees, potential profit,
R:R, fees, slippage, 1H bias, 15M setup, 5M trigger and the reason.

A NO_TRADE is returned with the reason, not as an empty payload. Knowing which
timeframe disagreed is the useful part.

LIVE PRICE
----------
A background thread listens to the CoinDCX futures trades websocket and keeps
the last traded price per symbol in LIVE_PRICE. /api/live-prices serves it.
Any symbol with no fresh websocket price falls back to the CoinDCX public REST
endpoint. Signal logic in services/ is not touched; /api/signal and
/api/signals only gain an extra `live_price` field.
"""
import json
import os
import re
import pandas as pd
import threading
import time
import traceback
from datetime import datetime, timezone

import requests
import socketio
from flask import Flask, jsonify, request
from flask_cors import CORS

import data as D
import diagnostics as DG
import mtf_engine as mtf
import risk as R

# Use the actual MTF signal engine, not the old temporary NO_TRADE stub in
# services.signal_service (that file is the historical data collector CLI).
from services.live_signal import build_signal, tp1_already_passed
from services.live_delta import DELTA, delta_alignment
from services.live_candles import (FORMING, TIMEFRAMES as FORMING_TFS,
                                  bos_forming, market_shock)
from services.paper_risk import PaperRiskManager
from services.report_service import (
    build_report,
    build_trade_log,
    build_diagnostic,
    build_entry_quality,
    probe_data,
)


# Batch 6 paper-only risk layer: OFF unless PAPER_TRADING_ENABLED is set.
# Observing a WATCHING setup can only arm hypothetical paper state; it
# never creates an actionable/live order and never alters the signal.
PAPER = PaperRiskManager.from_env()


def _observe_paper(res):
    if isinstance(res, dict) and res.get("observation_only"):
        return res  # HIGH RISK observation-only symbols never arm paper
    if PAPER.enabled:
        try:
            PAPER.observe_signal(res)
        except Exception:
            traceback.print_exc()  # paper bookkeeping must not break signals
    return res

app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": "*"}})

SYMBOLS = ["BTC", "ETH", "DEXE", "SOL", "XRP", "AVAX", "LINK", "DOGE", "ADA", "BNB", "BANK", "SUI", "HBAR", "LTC", "BCH", "DOT", "1000PEPE", "XAU", "SKYAI"]
SIGNAL_TTL = int(os.environ.get("SIGNAL_TTL", 120))
# Stage 1 freshness (owner-approved): stale beyond 900s is DATA
# UNAVAILABLE, never a fresh NO TRADE / PAPER BUY. Bar-age cap mirrors
# live_signal MAX_SIGNAL_BAR_AGE_SECONDS default (600s = 2 x 5m bars).
MAX_STALE_SEC = float(os.environ.get("MAX_STALE_SEC", 900))
MAX_BAR_AGE_SEC = float(os.environ.get("MAX_BAR_AGE_SEC", 600))
HUNG_REFRESH_SEC = float(os.environ.get("HUNG_REFRESH_SEC", 120))
PROACTIVE_REFRESH = os.environ.get("SIGNAL_PROACTIVE_REFRESH", "1") != "0"
REPORT_TTL = int(os.environ.get("REPORT_TTL", 3600))
LIVE_BARS_5M = int(os.environ.get("LIVE_BARS_5M", 1200))
# FIX 5: a 4000-bar default was about two weeks of 5m data. 10000 is the new
# floor and the caller may ask for more, bounded by data.MAX_BACKTEST_BARS.
REPORT_BARS_5M = D.clamp_bars(os.environ.get("REPORT_BARS_5M",
                                             D.DEFAULT_BACKTEST_BARS))

_cache, _lock = {}, threading.Lock()
_inflight = {}  # key -> threading.Event, set when the leader finishes


def cached(key, ttl, fn):
    """TTL cache with per-key single-flight.

    Concurrent callers for the same key share ONE computation: the first
    caller (leader) runs fn(); the rest wait on its event and then read
    the cached value. Without this, every dashboard poll that arrived
    during a cold/expired computation started its own duplicate multi-symbol
    scan or report backtest in the same single Render worker, and the
    pile-up starved even /api/health. Different keys still compute in
    parallel. If the leader raises, waiters loop and one becomes the new
    leader, so each caller still sees its own success/failure rather
    than a cached exception. TTL runs from completion, not from the
    start of a long computation.
    """
    while True:
        now = time.time()
        with _lock:
            hit = _cache.get(key)
            if hit and now - hit[0] < ttl:
                return hit[1], True
            event = _inflight.get(key)
            if event is None:
                event = threading.Event()
                _inflight[key] = event
                _inflight_started[key] = now
                break  # leader
        event.wait()
    try:
        val = fn()
    except BaseException:
        with _lock:
            if _inflight.get(key) is event:
                _inflight.pop(key, None)
                _inflight_started.pop(key, None)
        event.set()
        raise
    with _lock:
        if _inflight.get(key) is event:
            _cache[key] = (time.time(), val)
            _inflight.pop(key, None)
            _inflight_started.pop(key, None)
    event.set()
    return val, False


_refresh_errors = {}
_inflight_started = {}
_proactive_started = False


def _refresh_in_background(key, fn):
    """Start one background refresh for key; True if this call started it.

    Shares _inflight with cached(), so a background refresh and a
    synchronous caller for the same key never compute twice. A failed
    refresh keeps the previous cached value and records the error
    (exposed via cached_swr info) instead of poisoning the cache.
    A refresh running longer than HUNG_REFRESH_SEC is marked failed
    and a new attempt is allowed; the hung thread's late result is
    discarded by event-identity check so it cannot overwrite newer data.
    """
    now = time.time()
    with _lock:
        if key in _inflight:
            started = _inflight_started.get(key, now)
            if now - started <= HUNG_REFRESH_SEC:
                return False
            _refresh_errors[key] = (now, f"refresh hung >{HUNG_REFRESH_SEC:.0f}s; retrying")
            _inflight.pop(key, None)
            _inflight_started.pop(key, None)
        event = threading.Event()
        _inflight[key] = event
        _inflight_started[key] = now

    def run():
        try:
            val = fn()
        except BaseException as e:  # keep serving the stale value
            with _lock:
                if _inflight.get(key) is event:
                    _refresh_errors[key] = (time.time(), str(e))
                    _inflight.pop(key, None)
                    _inflight_started.pop(key, None)
            event.set()
            return
        with _lock:
            if _inflight.get(key) is event:
                _cache[key] = (time.time(), val)
                _refresh_errors.pop(key, None)
                _inflight.pop(key, None)
                _inflight_started.pop(key, None)
        event.set()

    threading.Thread(target=run, daemon=True,
                     name=f"swr-refresh-{key!r}").start()
    return True


def _refresh_meta(key):
    with _lock:
        err = _refresh_errors.get(key)
        refreshing = key in _inflight
    return {"refreshing": refreshing,
            "refresh_error": err[1] if err else None,
            "refresh_error_at": int(err[0]) if err else None}


def cached_swr(key, ttl, fn, wait_if_missing=True, max_stale_sec=None):
    """Stale-while-revalidate variant of cached().

    Returns (value, info); info carries from_cache / stale / age_sec /
    refreshing / pending / refresh_error / refresh_error_at /
    unavailable. Beyond max_stale_sec (when set) the value is still
    returned for greyed historical display but info["unavailable"] is
    True so callers must not present it as a fresh decision.
    """
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        inflight = key in _inflight
    if hit is not None:
        age = now - hit[0]
        unavailable = max_stale_sec is not None and age > max_stale_sec
        if age < ttl and not unavailable:
            return hit[1], {"from_cache": True, "stale": False,
                            "age_sec": round(age, 1), "pending": False,
                            "unavailable": False, **_refresh_meta(key)}
        meta = _refresh_meta(key)  # prior error, before retry may clear it
        started = _refresh_in_background(key, fn)
        return hit[1], {"from_cache": True, "stale": True,
                        "age_sec": round(age, 1), "pending": False,
                        "unavailable": unavailable,
                        **meta, "refreshing": started or meta["refreshing"]}
    if not wait_if_missing:
        started = _refresh_in_background(key, fn)
        return None, {"from_cache": False, "stale": False, "age_sec": None,
                      "pending": True, "unavailable": False,
                      "refresh_started": started, **_refresh_meta(key),
                      "refreshing": True}
    val, from_cache = cached(key, ttl, fn)
    return val, {"from_cache": from_cache, "stale": False, "age_sec": 0.0,
                 "pending": False, "unavailable": False,
                 **_refresh_meta(key), "refreshing": False}


def _parse_ts(value):
    """Parse ISO/epoch timestamps as aware UTC; naive means UTC."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def classify_freshness(row, info, now=None):
    """Serve-time freshness classification on a COPY of the cached row.

    Precedence: DATA_UNAVAILABLE > EXPIRED > STALE > FRESH_SIGNAL /
    FRESH_NO_TRADE. Expired/stale/unavailable rows are never
    paper_actionable. Cached objects are never mutated.
    """
    now = now or datetime.now(timezone.utc)
    out = dict(row or {})
    age = info.get("age_sec")
    generated = _parse_ts(out.get("signal_generated_at"))
    last_closed = _parse_ts(out.get("last_closed_bar_open_utc") or out.get("last_closed"))
    expires = _parse_ts(out.get("expires_at") or out.get("setup_expires_ts"))
    signal_age = (now - generated).total_seconds() if generated else age
    bar_age = (now - last_closed).total_seconds() - 300 if last_closed else None
    is_signal = bool(out.get("paper_actionable")) or out.get("action") in ("PAPER_BUY", "PAPER_SELL", "BUY", "SELL")
    if out.get("error") or out.get("action") == "NO_DATA" or info.get("unavailable") or (age is not None and age > MAX_STALE_SEC):
        state, reason = "DATA_UNAVAILABLE", "data unavailable or older than max stale cap; not a NO TRADE decision"
    elif expires is not None and expires <= now:
        state, reason = "EXPIRED", "setup expired; levels are historical only"
    elif info.get("stale") or (age is not None and age > SIGNAL_TTL) or (bar_age is not None and bar_age > MAX_BAR_AGE_SEC) or (info.get("refresh_error") and age):
        state, reason = "STALE", "signal data is stale; refreshing or refresh failed"
    elif is_signal:
        state, reason = "FRESH_SIGNAL", "fresh signal"
    else:
        state, reason = "FRESH_NO_TRADE", "fresh data; no trade setup"
    out["freshness_state"] = state
    out["freshness_reason"] = reason
    out["data_age_sec"] = round(age, 1) if age is not None else (round(signal_age, 1) if signal_age is not None else None)
    out["signal_age_sec"] = round(signal_age, 1) if signal_age is not None else None
    out["bar_age_sec"] = round(bar_age, 1) if bar_age is not None else None
    out["cache_stale"] = state in ("STALE", "DATA_UNAVAILABLE")
    out["cache_age_sec"] = round(age, 1) if age is not None else None
    out["refreshing"] = bool(info.get("refreshing"))
    out["refresh_error"] = info.get("refresh_error")
    out["refresh_error_at"] = info.get("refresh_error_at")
    out["served_at"] = int(now.timestamp())
    out["data_asof"] = out.get("signal_generated_at") or out.get("last_closed")
    if state != "FRESH_SIGNAL":
        out["paper_actionable"] = False
    return out


def actionable_breakdown(rows, served_at):
    """Split fresh paper-actionable count: now vs expiring/distant/weak.

    Display only -- no gate/strategy change. A candidate is "other"
    when expiry <30m, entry distance >0.5%, or quality WEAK, so a
    headline count never implies all are takeable now.
    """
    now = expiring = distant = weak = other = 0
    for r in rows:
        if not r.get("paper_actionable") or r.get("freshness_state") != "FRESH_SIGNAL":
            continue
        wc = r.get("watch_candidate") or {}
        exp = _parse_ts(r.get("expires_at") or wc.get("expires_at"))
        is_expiring = bool(exp and exp.timestamp() - served_at < 1800)
        dist = wc.get("distance_pct")
        is_distant = bool(dist is not None and dist > 0.5)
        is_weak = wc.get("quality_label") == "WEAK" or bool(wc.get("tp1_passed"))
        expiring += is_expiring; distant += is_distant; weak += is_weak
        if is_expiring or is_distant or is_weak:
            other += 1
        else:
            now += 1
    return {"paper_actionable_now": now, "paper_actionable_other": other,
            "paper_actionable_expiring": expiring,
            "paper_actionable_distant": distant,
            "paper_actionable_weak": weak}


def _proactive_refresh_loop():
    """Backend timer: refresh signal caches before they go stale.

    Single-flight per key (existing _inflight) caps concurrency;
    BTC/ETH first. Only keys already computed are refreshed, so an
    idle server with no dashboard use does no strategy work beyond
    keeping warm what was already requested.
    """
    while True:
        time.sleep(60)
        try:
            profile = mtf.profile_name()
            for s in SYMBOLS:
                key = ("sig", s, profile)
                with _lock:
                    hit = _cache.get(key)
                if hit and time.time() - hit[0] > max(30, SIGNAL_TTL - 60):
                    _refresh_in_background(key, lambda s=s: build_signal(s, profile))
        except Exception:
            traceback.print_exc()


def start_proactive_refresh_once():
    global _proactive_started
    if not PROACTIVE_REFRESH:
        return
    with _lock:
        if _proactive_started:
            return
        _proactive_started = True
    threading.Thread(target=_proactive_refresh_loop, daemon=True,
                     name="signal-proactive-refresh").start()


# A16: entry-touch logic lives only in services/live_signal.py
# (_find_entry_touch, open-eligibility semantics). The dead duplicate
# that used to sit here (close-eligibility) and its unused near-miss
# helper were removed so tests cover the actual live path.

# ---------------------------------------------------------------------------
# LIVE PRICE  (CoinDCX websocket + REST fallback)
# ---------------------------------------------------------------------------
PAIR_WS = {s: f"B-{s}_USDT" for s in SYMBOLS}

LIVE_PRICE = {}        # symbol -> {"price": float, "updated_at": epoch}
LIVE_1M_BARS = {}      # symbol -> [{"ts","open","high","low","close","volume"}]
LIVE_WS_LOCK = threading.Lock()
LIVE_WS_STARTED = False
LIVE_WS_CONNECTED = False
LIVE_WS_LAST_ERROR = None

# a websocket price older than this is stale; REST is used for that symbol
LIVE_PRICE_MAX_AGE = float(os.environ.get("LIVE_PRICE_MAX_AGE", 10))
COINDCX_REST_PRICES_URL = (
    "https://public.coindcx.com/market_data/v3/current_prices/futures/rt"
)


def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and v not in (float("inf"), float("-inf")) else None


def _live_ws_worker():
    global LIVE_WS_LAST_ERROR, LIVE_WS_CONNECTED
    sio = socketio.Client(logger=False, engineio_logger=False)

    @sio.event
    def connect():
        global LIVE_WS_CONNECTED
        LIVE_WS_CONNECTED = True
        print(">>> LIVE_WS connected, joining channels", flush=True)
        for pair in PAIR_WS.values():
            sio.emit("join", {"channelName": f"{pair}@trades-futures"})
            # Forming candles (shadow display only; probe-verified
            # 31 Dec 2026: {pair}_{tf}-futures, is_closed=false).
            for tf in FORMING_TFS:
                sio.emit("join", {"channelName": f"{pair}_{tf}-futures"})

    @sio.event
    def disconnect():
        global LIVE_WS_CONNECTED
        LIVE_WS_CONNECTED = False
        print(">>> LIVE_WS disconnected", flush=True)

    @sio.on("new-trade")
    def on_new_trade(response):
        try:
            payload = json.loads(response["data"])
        except Exception as e:
            print(">>> TRADE PARSE ERROR:", repr(e), flush=True)
            return

        raw = payload.get("data", payload) if isinstance(payload, dict) else payload
        trade = raw[0] if isinstance(raw, list) and raw else raw

        if not isinstance(trade, dict):
            return

        pair = (
            trade.get("s")
            or trade.get("pair")
            or trade.get("symbol")
            or trade.get("market")
        )

        sym = next((s for s, p in PAIR_WS.items() if p == pair), None)

        if sym is None:
            print(">>> TRADE SYM MISMATCH:", repr(pair), flush=True)
            return

        try:
            price = float(
                trade.get("p")
                or trade.get("price")
                or trade.get("last_price")
            )
        except (TypeError, ValueError):
            print(">>> TRADE PRICE ERROR:", repr(trade), flush=True)
            return

        now = time.time()
        # Live delta (observation only): m=0 market buy +q, m=1 market
        # sell -q. Fail-safe: bad/missing fields never block price.
        try:
            DELTA.record(sym, trade.get("q") or trade.get("quantity"),
                         trade.get("m", trade.get("is_maker")), ts=now)
        except Exception:
            pass
        try:
            FORMING.record_trade(sym, price, now=now)
        except Exception:
            pass

        with LIVE_WS_LOCK:
            # LIVE PRICE
            LIVE_PRICE[sym] = {"price": price, "updated_at": now}

            # DEVELOPING 1M CANDLE
            minute_start = int(now // 60) * 60
            bars = LIVE_1M_BARS.setdefault(sym, [])

            if not bars or bars[-1]["ts"] != minute_start:
                bars.append({
                    "ts": minute_start,
                    "open": price,
                    "high": price,
                    "low": price,
                    "close": price,
                    "volume": 0.0,
                })
            else:
                candle = bars[-1]
                candle["high"] = max(candle["high"], price)
                candle["low"] = min(candle["low"], price)
                candle["close"] = price

            if len(bars) > 20:
                del bars[:-20]

    @sio.on("candlestick")
    def on_candlestick(response):
        # Shadow only: forming candle never feeds gates/BEST/paper.
        try:
            payload = json.loads(response["data"])
            rows = payload.get("data") or []
            tf = payload.get("i")
            for row in rows if isinstance(rows, list) else []:
                pair = row.get("pair")
                sym = next((x for x, pp in PAIR_WS.items() if pp == pair), None)
                if sym:
                    FORMING.record_candlestick(sym, tf or row.get("duration"), row)
        except Exception:
            pass  # fail-safe: shadow degrades, signals unaffected

    print(">>> LIVE_WS worker thread starting", flush=True)
    backoff = 5
    while True:
        try:
            print(">>> LIVE_WS attempting connection...", flush=True)
            sio.connect("wss://stream.coindcx.com", transports=["websocket"])
            backoff = 5
            sio.wait()
        except Exception as e:
            LIVE_WS_LAST_ERROR = repr(e)
            print(f">>> LIVE_WS ERROR: {e!r}", flush=True)
        # reconnect with capped exponential backoff; signals never
        # depend on this thread (delta/price degrade to unavailable)
        time.sleep(backoff)
        backoff = min(backoff * 2, 60)


def start_live_ws_once():
    global LIVE_WS_STARTED
    with LIVE_WS_LOCK:
        if LIVE_WS_STARTED:
            return
        LIVE_WS_STARTED = True
    threading.Thread(target=_live_ws_worker, daemon=True).start()


def post_worker_init(worker):
    """gunicorn hook, kept so a gunicorn.conf.py that imports it still works."""
    start_live_ws_once()


def live_price_fresh(symbol, max_age=LIVE_PRICE_MAX_AGE):
    with LIVE_WS_LOCK:
        entry = LIVE_PRICE.get(symbol)
    if not entry:
        return None
    if time.time() - entry["updated_at"] > max_age:
        return None
    return entry["price"]


def _coindcx_rest_prices():
    """One CoinDCX public REST call for every futures pair."""
    r = requests.get(COINDCX_REST_PRICES_URL, timeout=5)
    r.raise_for_status()
    body = r.json()
    table = body.get("prices") or {}
    out = {}
    for sym, pair in PAIR_WS.items():
        row = table.get(pair)
        if not isinstance(row, dict):
            continue
        px = _f(row.get("ls"))
        if px is not None and px > 0:
            out[sym] = px
    return {"prices": out, "ts": body.get("ts")}


def _with_live_price(res, symbol):
    """Copy a cached ticket and attach labelled live price, if any.

    Live price is a separate field with timestamp/source; it never
    overwrites the signal's own price/levels (frontend enforces too).
    """
    res = dict(res)
    with LIVE_WS_LOCK:
        entry = LIVE_PRICE.get(symbol)
    if entry and time.time() - entry["updated_at"] <= LIVE_PRICE_MAX_AGE:
        res["live_price"] = entry["price"]
        res["live_price_at"] = int(entry["updated_at"])
        res["live_price_source"] = "coindcx_ws"
    # Live delta context (unvalidated observation, never a gate).
    # Attached at serve time because it changes faster than the
    # cached signal; cached objects are never mutated.
    try:
        snap = DELTA.snapshot(symbol)
    except Exception:
        snap = {"available": False, "label": "delta unavailable",
                "unvalidated": True}
    res["delta"] = snap
    wc = res.get("watch_candidate")
    if isinstance(wc, dict):
        wc = dict(wc)
        adj = delta_alignment(wc.get("direction"), snap)
        base = wc.get("quality_score") or 0
        wc["base_quality_score"] = base
        wc["delta"] = snap
        wc["delta_alignment"] = adj
        # TP1 already passed (live price if fresh, else signal price):
        # missed setup, cap BEST and warn — never a chase.
        _px = res.get("live_price", wc.get("price"))
        _tp1 = (wc.get("tp1") or {}).get("price")
        if tp1_already_passed(wc.get("direction"), _px, _tp1):
            wc["tp1_passed"] = True
            reasons = list(wc.get("quality_cap_reasons") or [])
            if not any("TP1 already passed" in str(r) for r in reasons):
                reasons.append("TP1 already passed — do not chase")
            wc["quality_cap_reasons"] = reasons
            if wc.get("quality_label") == "BEST":
                wc["quality_label"] = "WATCH"
        if adj:
            score = base + adj
            wc["quality_score"] = score
            label = "BEST" if score >= 6 else "WATCH" if score >= 3 else "WEAK"
            if wc.get("quality_cap_reasons") and label == "BEST":
                label = "WATCH"
            wc["quality_label"] = label
            wc["quality_notes"] = list(wc.get("quality_notes") or []) + [
                "with delta (unvalidated)" if adj > 0
                else "against delta (unvalidated)"]
        res["watch_candidate"] = wc
    # BOS FORMING shadow (display only, repaint risk): forming 15m
    # candle beyond last confirmed swing level. Never BEST/paper.
    try:
        forming = FORMING.snapshot(symbol)
        levels = res.get("bos_levels") or {}
        bos = bos_forming(forming.get("15m"), levels.get("swing_high"),
                          levels.get("swing_low"))
        res["forming_candles"] = forming
        if bos.get("forming") and \
                FORMING.register_forming(symbol, bos) == "retired":
            # Same level already warned in an earlier candle: retire
            # it so the bell rings once per level, not every 15 min.
            bos = {"forming": False, "shadow_only": True,
                   "retired_level": bos.get("level"),
                   "direction": bos.get("direction")}
        res["bos_forming"] = bos
        wc2 = res.get("watch_candidate")
        if isinstance(wc2, dict) and wc2.get("direction"):
            FORMING.mark_converted(symbol, wc2["direction"])
    except Exception:
        res["bos_forming"] = {"forming": False, "shadow_only": True}
    return res


# ---------------------------------------------------------------------------
def deployed_commit():
    """Deployed git commit from Render's RENDER_GIT_COMMIT env var.

    Only a hex SHA-shaped value is ever echoed; anything else (unset,
    blank, or unexpected content) reports "unknown" rather than leaking
    arbitrary environment content.
    """
    val = (os.environ.get("RENDER_GIT_COMMIT") or "").strip()
    return val if re.fullmatch(r"[0-9a-fA-F]{7,64}", val) else "unknown"


@app.route("/api/health")
def health():
    commit = deployed_commit()
    return jsonify({"status": "ok", "service": "smc-mtf-scanner",
                    "commit": commit, "version": commit,
                    "symbols": SYMBOLS, "cached": len(_cache),
                    "default_report_bars": REPORT_BARS_5M,
                    "strategy_profile": mtf.profile_name(),
                    "profile_label": (mtf.PROFILE_LABEL
                                      if mtf.profile_name() == "paper_measurable"
                                      else "STRICT PROFILE"),
                    "min_report_bars": D.MIN_BACKTEST_BARS,
                    "max_report_bars": D.MAX_BACKTEST_BARS,
                    "time": int(time.time())})


@app.route("/api/version")
def version():
    commit = deployed_commit()
    return jsonify({"service": "smc-mtf-scanner",
                    "commit": commit, "version": commit})


@app.route("/api/config")
def config():
    return jsonify({"costs": R.cost_summary(),
                    "strategy_profile": mtf.profile_name(),
                    "params": mtf.profile_params(),
                    "profiles": {k: {"poi_mode": v.get("poi_mode"),
                                     "tp_r_ladder": v.get("tp_r_ladder"),
                                     "risk_pct": v.get("risk_pct"),
                                     "paper_only": v.get("paper_only")}
                                 for k, v in mtf.PROFILES.items()},
                    "leverage": {s: {"venue_max": R.MAX_LEVERAGE_BY_SYMBOL.get(s),
                                     "allowed": R.allowed_leverage(s)}
                                 for s in SYMBOLS}})


@app.route("/api/live-status")
def live_status():
    start_live_ws_once()
    now = time.time()
    with LIVE_WS_LOCK:
        ages = {s: round(now - v["updated_at"], 1)
                for s, v in LIVE_PRICE.items()}
    return jsonify({"started": LIVE_WS_STARTED,
                    "connected": LIVE_WS_CONNECTED,
                    "symbols_with_price": len(ages),
                    "age_sec": ages,
                    "delta_available": [s for s in SYMBOLS
                                        if DELTA.snapshot(s).get("available")],
                    "last_error": LIVE_WS_LAST_ERROR})


@app.route("/api/live-prices")
def live_prices():
    """WebSocket price first; REST fills symbols without a fresh WS price."""
    start_live_ws_once()
    now = time.time()
    out = {}

    with LIVE_WS_LOCK:
        for s, v in LIVE_PRICE.items():
            age = now - v["updated_at"]
            if age <= LIVE_PRICE_MAX_AGE:
                out[s] = {"live_price": _f(v["price"]),
                          "age_sec": round(age, 1),
                          "source": "ws"}

    ws_count = len(out)
    rest_error = None
    need_rest = [s for s in SYMBOLS if s not in out]

    if need_rest:
        try:
            rest, _ = cached(("coindcx_rest_prices",), 2,
                             _coindcx_rest_prices)
            rest_age = 0.0
            if rest.get("ts"):
                rest_age = max(0.0, now - float(rest["ts"]) / 1000.0)
            for s in need_rest:
                px = rest["prices"].get(s)
                if px is not None:
                    out[s] = {"live_price": _f(px),
                              "age_sec": round(rest_age, 1),
                              "source": "rest"}
        except Exception as e:
            rest_error = repr(e)
            print(f">>> LIVE_PRICES REST ERROR: {rest_error}", flush=True)

    return jsonify({"prices": out,
                    "ws_symbols": ws_count,
                    "rest_symbols": len(out) - ws_count,
                    "missing": [s for s in SYMBOLS if s not in out],
                    "rest_error": rest_error,
                    "time": int(time.time())})


@app.route("/api/signal/<symbol>")
def signal_one(symbol):
    symbol = symbol.upper()
    if symbol not in SYMBOLS:
        return jsonify({"error": f"symbol must be one of {SYMBOLS}"}), 400
    try:
        start_live_ws_once()
        start_proactive_refresh_once()
        profile = mtf.profile_name(request.args.get("profile"))
        res, info = cached_swr(("sig", symbol, profile), SIGNAL_TTL,
                               lambda: build_signal(symbol, profile),
                               max_stale_sec=MAX_STALE_SEC)
        row = classify_freshness(_with_live_price(res, symbol), info)
        if row["freshness_state"] in ("FRESH_SIGNAL", "FRESH_NO_TRADE"):
            _observe_paper(res)
        return jsonify({**row, "from_cache": info["from_cache"]})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"symbol": symbol, "action": "NO_TRADE",
                        "freshness_state": "DATA_UNAVAILABLE",
                        "paper_actionable": False, "error": str(e)}), 500


def _market_shock_payload():
    """MARKET SHOCK banner data (shadow/display only).

    Computed from live CoinDCX data already in this process:
    trailing 1m bars from the trades websocket, falling back to
    forming candlestick-websocket candles. Never feeds signals.
    """
    try:
        with LIVE_WS_LOCK:
            bars = {s: [dict(b) for b in LIVE_1M_BARS.get(s, [])]
                    for s in ("BTC", "ETH")}
        forming = {s: FORMING.snapshot(s) for s in ("BTC", "ETH")}
        return market_shock(forming, bars)
    except Exception:
        return {"active": False, "available": False,
                "shadow_only": True}


@app.route("/api/signals")
def signals():
    start_live_ws_once()
    start_proactive_refresh_once()
    profile = mtf.profile_name(request.args.get("profile"))
    out = []
    for s in SYMBOLS:
        try:
            res, info = cached_swr(("sig", s, profile), SIGNAL_TTL,
                                   lambda s=s: build_signal(s, profile),
                                   max_stale_sec=MAX_STALE_SEC)
            row = classify_freshness(_with_live_price(res, s), info)
            if row["freshness_state"] in ("FRESH_SIGNAL", "FRESH_NO_TRADE"):
                _observe_paper(res)
            out.append(row)
        except Exception as e:
            traceback.print_exc()
            out.append({"symbol": s, "action": "NO_TRADE", "error": str(e),
                        "freshness_state": "DATA_UNAVAILABLE",
                        "paper_actionable": False,
                        "freshness_reason": "signal computation failed; not a NO TRADE decision"})
    watch_candidates = []
    tp1_passed_hidden = 0
    for r in out:
        wc = r.get("watch_candidate")
        if wc and wc.get("tp1_passed"):
            # Missed setup: removed from actionable Early WATCH display
            # (card keeps the do-not-chase warning). Display only.
            tp1_passed_hidden += 1
            continue
        if wc and r.get("freshness_state") in ("FRESH_SIGNAL", "FRESH_NO_TRADE"):
            watch_candidates.append({**wc, "freshness_state": r.get("freshness_state"),
                "paper_actionable": bool(r.get("paper_actionable")),
                "action": r.get("action"), "source": r.get("source")})
    _label_rank = {"BEST": 0, "WATCH": 1, "WEAK": 2}
    watch_candidates.sort(key=lambda w: (_label_rank.get(w.get("quality_label"), 1),
                                         -(w.get("quality_score") or 0),
                                         -(w.get("context_score") or 0),
                                         w.get("distance_pct") if w.get("distance_pct") is not None else 999))
    served = int(time.time())
    counts = {k: sum(1 for r in out if r.get("freshness_state") == k)
              for k in ("FRESH_SIGNAL", "FRESH_NO_TRADE", "STALE",
                        "EXPIRED", "DATA_UNAVAILABLE")}
    asofs = sorted(r["data_asof"] for r in out if r.get("data_asof"))
    return jsonify({"served_at": served,
                    "generated_at": served,  # deprecated alias of served_at
                    "data_asof_oldest": asofs[0] if asofs else None,
                    "data_asof_newest": asofs[-1] if asofs else None,
                    "results": out,
                    "watch_candidates": watch_candidates,
                    "tp1_passed_hidden": tp1_passed_hidden,
                    "bos_forming": [r["symbol"] for r in out
                                    if (r.get("bos_forming") or {}).get("forming")],
                    "bos_forming_log": FORMING.log_summary(),
                    "market_shock": _market_shock_payload(),
                    "fresh_count": counts["FRESH_SIGNAL"] + counts["FRESH_NO_TRADE"],
                    "stale_count": counts["STALE"],
                    "expired_count": counts["EXPIRED"],
                    "unavailable_count": counts["DATA_UNAVAILABLE"],
                    "stale_results": counts["STALE"] + counts["EXPIRED"] + counts["DATA_UNAVAILABLE"],
                    "strategy_profile": profile,
                    "profile_label": (mtf.PROFILE_LABEL
                                      if profile == "paper_measurable"
                                      else "STRICT PROFILE"),
                    "paper_only": profile == "paper_measurable",
                    "live_orders": False,
                    "paper_actionable": sum(
                        1 for r in out if r.get("paper_actionable")
                        and r.get("freshness_state") == "FRESH_SIGNAL"),
                    **actionable_breakdown(out, served),
                    "actionable": sum(1 for r in out
                                      if r.get("action") in ("BUY", "SELL")
                                      and r.get("tradeable")
                                      and r.get("freshness_state") == "FRESH_SIGNAL")})


@app.route("/api/paper-status")
def paper_status():
    """Read-only paper state. Paper only; no live orders exist here."""
    return jsonify(PAPER.status())


@app.route("/api/report/<symbol>")
def report(symbol):
    symbol = symbol.upper()
    if symbol not in SYMBOLS:
        return jsonify({"error": f"symbol must be one of {SYMBOLS}"}), 400
    try:
        bars = D.clamp_bars(request.args.get("bars", REPORT_BARS_5M))
        # SWR: never hold this request open for a multi-minute report.
        # A previous report is served immediately (labelled stale with
        # its age past REPORT_TTL) while one background refresh runs;
        # with nothing cached yet, computation starts in the background
        # and the caller gets 202 pending to poll/retry against.
        profile = mtf.profile_name(request.args.get("profile"))
        res, info = cached_swr(("rep", symbol, bars, profile), REPORT_TTL,
                               lambda: build_report(symbol, bars, profile),
                               wait_if_missing=False)
        if info["pending"]:
            return jsonify({"symbol": symbol, "status": "computing",
                            "pending": True, "retry_after_sec": 15,
                            "from_cache": False, "stale": False}), 202
        hit = info["from_cache"]
        want = request.args.get("trades") in ("1", "true", "yes")
        payload = dict(res)
        if not want:
            payload.pop("trade_log", None)
        else:
            try:
                lim = max(0, min(int(request.args.get("limit", 200)), 1000))
            except ValueError:
                lim = 200
            payload["trade_log"] = (payload.get("trade_log") or [])[:lim]
        return jsonify({**payload, "from_cache": hit,
                        "stale": info["stale"],
                        "cache_age_sec": info["age_sec"],
                        "refreshing": info["refreshing"],
                        "refresh_error": info.get("refresh_error"),
                        "refresh_error_at": info.get("refresh_error_at"),
                        "pending": False})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/diagnostic/<symbol>")
def diagnostic(symbol):
    symbol = symbol.upper()
    if symbol not in SYMBOLS:
        return jsonify({"error": f"symbol must be one of {SYMBOLS}"}), 400
    bars = D.clamp_bars(request.args.get("bars", REPORT_BARS_5M))
    try:
        res, hit = cached(("diag", symbol, bars), REPORT_TTL,
                          lambda: build_diagnostic(symbol, bars))
        payload = {k: v for k, v in res.items() if k != "_trades"}
        return jsonify({**payload, "from_cache": hit})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"symbol": symbol, "error": str(e)}), 500


@app.route("/api/portfolio")
def portfolio():
    """All symbols plus pooled trade diagnostics."""
    bars = D.clamp_bars(request.args.get("bars", REPORT_BARS_5M))
    per_asset, all_trades, diags = [], [], []
    for s in SYMBOLS:
        try:
            res, _ = cached(("diag", s, bars), REPORT_TTL,
                            lambda s=s: build_diagnostic(s, bars))
            if res.get("error"):
                per_asset.append({"symbol": s, "error": res["error"]})
                continue
            per_asset.append(res["per_asset"]["SMC"])
            all_trades.extend(res.get("_trades") or [])
            diags.append({k: v for k, v in res.items()
                          if k in ("symbol", "significant_moves", "true_missed_signals",
                                   "valid_no_trades", "capture_rate_pct",
                                   "true_miss_rate_pct", "blockers")})
        except Exception as e:
            traceback.print_exc()
            per_asset.append({"symbol": s, "error": str(e)})

    merged = {}
    for d in diags:
        for k, v in (d.get("blockers") or {}).items():
            merged[k] = merged.get(k, 0) + v

    return jsonify({
        "per_asset": per_asset,
        "portfolio": DG.portfolio_from_trades(all_trades),
        "market_wide_diagnostic": {
            "symbols_analysed": len(diags),
            "total_significant_moves": sum(d["significant_moves"] for d in diags),
            "true_missed_signals": sum(d["true_missed_signals"] for d in diags),
            "valid_no_trades": sum(d["valid_no_trades"] for d in diags),
            "blockers": dict(sorted(merged.items(), key=lambda kv: -kv[1])),
            "per_symbol": diags,
        },
    })


@app.route("/api/entry-quality/<symbol>")
def entry_quality(symbol):
    """Root-cause diagnostics: entry vs exit failure and gate value."""
    symbol = symbol.upper()
    if symbol not in SYMBOLS:
        return jsonify({"error": f"symbol must be one of {SYMBOLS}"}), 400
    bars = D.clamp_bars(request.args.get("bars", REPORT_BARS_5M))
    try:
        res, hit = cached(("eq", symbol, bars), REPORT_TTL,
                          lambda: build_entry_quality(symbol, bars))
        return jsonify({**res, "from_cache": hit})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"symbol": symbol, "error": str(e)}), 500


@app.route("/api/data-probe/<symbol>")
def data_probe(symbol):
    symbol = symbol.upper()
    if symbol not in SYMBOLS:
        return jsonify({"error": f"symbol must be one of {SYMBOLS}"}), 400
    bars = D.clamp_bars(request.args.get("bars", REPORT_BARS_5M))
    try:
        res, hit = cached(("probe", symbol, bars), 300,
                          lambda: probe_data(symbol, bars))
        return jsonify({**res, "from_cache": hit})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"symbol": symbol, "error": str(e)}), 500


@app.route("/api/trades/<symbol>")
def trades(symbol):
    symbol = symbol.upper()
    if symbol not in SYMBOLS:
        return jsonify({"error": f"symbol must be one of {SYMBOLS}"}), 400
    try:
        limit = max(0, min(int(request.args.get("limit", 150)), 500))
    except ValueError:
        limit = 150
    try:
        bars = D.clamp_bars(request.args.get("bars", REPORT_BARS_5M))
        res, hit = cached(("log", symbol, limit, bars), REPORT_TTL,
                          lambda: build_trade_log(symbol, limit, bars))
        return jsonify({**res, "from_cache": hit})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/")
def root():
    return jsonify({"service": "smc-mtf-scanner",
                    "endpoints": ["/api/health", "/api/version",
                                  "/api/config",
                                  "/api/live-prices", "/api/live-status",
                                  "/api/signal/<symbol>", "/api/signals",
                                  "/api/paper-status",
                                  "/api/report/<symbol>",
                                  "/api/trades/<symbol>",
                                  "/api/data-probe/<symbol>",
                                  "/api/diagnostic/<symbol>",
                                  "/api/portfolio",
                                  "/api/entry-quality/<symbol>"]})


# WebSocket startup is lazy: /api/live-prices starts it on demand.
# Do not start background network threads when tests or tools import app.py.


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
