"""Live forming candles + BOS FORMING shadow (display only).

CoinDCX candlestick websocket probe (31 Dec 2026) verified forming
OHLCV with is_closed=false on {pair}_{5m,15m,1h}-futures channels.
A forming 15m candle closing beyond the last confirmed swing level
is shown as "BOS FORMING — not confirmed" shadow only: it can repaint
before close, so it never feeds BEST/paper/gates/entry/SL/TP.
Confirm remains closed-candle only. If the candlestick channel is
silent, forming candles are aggregated from the trades websocket as
a labelled fallback. State is in-memory; a restart resets it and
the forward log (no database, per owner decision).
"""
import threading
import time

TIMEFRAMES = ("5m", "15m", "1h")
_TF_SEC = {"5m": 300, "15m": 900, "1h": 3600}

# Noise guard (1 Jan 2027 audit: ~26 warnings/hour from recounting the
# same level every candle + 1-tick pokes). Shadow display only; these
# thresholds never touch BEST/paper/gates/entry/SL/TP.
MIN_BODY_PCT = 0.04       # forming body at least 0.04% of level
MIN_BEYOND_PCT = 0.02     # close at least 0.02% beyond the level
MAX_BEYOND_PCT = 1.5      # farther = stale level / chase, not a warning
CONVERSION_WINDOW_SEC = 3 * 3600  # setup validity; older rows never convert


def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


class FormingCandles:
    """Thread-safe latest forming candle per (symbol, timeframe)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._candles = {}  # (sym, tf) -> dict
        self._log = {}      # key -> forward-log row (in-memory)
        self.source_counts = {"candlestick_ws": 0, "trades_fallback": 0}

    def record_candlestick(self, symbol, tf, row, now=None):
        """Store one candlestick-websocket row. Returns True if kept."""
        if tf not in TIMEFRAMES or not isinstance(row, dict):
            return False
        o, h, l, c = (_f(row.get(k)) for k in ("open", "high", "low", "close"))
        if None in (o, h, l, c) or min(o, h, l, c) <= 0:
            return False
        open_time = _f(row.get("open_time"))
        candle = {
            "open": o, "high": h, "low": l, "close": c,
            "volume": _f(row.get("volume")) or 0.0,
            "open_time": int(open_time) if open_time else None,
            "is_closed": bool(row.get("is_closed")),
            "source": "coindcx_candlestick_ws",
            "updated_at": int(now if now is not None else time.time()),
        }
        with self._lock:
            self._candles[(symbol, tf)] = candle
            self.source_counts["candlestick_ws"] += 1
        return True

    def record_trade(self, symbol, price, now=None):
        """Fallback: aggregate forming candles from trades websocket.

        Only fills a bucket the candlestick channel has not supplied
        for the current period, so official candles always win.
        """
        price = _f(price)
        if price is None or price <= 0:
            return False
        now = now if now is not None else time.time()
        with self._lock:
            for tf, sec in _TF_SEC.items():
                bucket = int(now // sec) * sec
                cur = self._candles.get((symbol, tf))
                if cur and cur.get("source") == "coindcx_candlestick_ws" \
                        and cur.get("open_time") == bucket:
                    continue
                if not cur or cur.get("open_time") != bucket:
                    self._candles[(symbol, tf)] = {
                        "open": price, "high": price, "low": price,
                        "close": price, "volume": 0.0,
                        "open_time": bucket, "is_closed": False,
                        "source": "trades_fallback",
                        "updated_at": int(now)}
                else:
                    cur["high"] = max(cur["high"], price)
                    cur["low"] = min(cur["low"], price)
                    cur["close"] = price
                    cur["updated_at"] = int(now)
            self.source_counts["trades_fallback"] += 1
        return True

    def snapshot(self, symbol):
        with self._lock:
            return {tf: dict(self._candles[(symbol, tf)])
                    for tf in TIMEFRAMES if (symbol, tf) in self._candles}

    def available_symbols(self, symbols):
        with self._lock:
            return [s for s in symbols
                    if any((s, tf) in self._candles for tf in TIMEFRAMES)]

    # -- forward log: forming -> confirmed conversion (in-memory) --
    def register_forming(self, symbol, bos, now=None):
        """Register a BOS-forming sighting; retire the level after it.

        Returns "new" (first sight, show), "active" (same forming
        candle still running, keep showing) or "retired" (same level
        in a later candle — already warned once, do not show/count
        again until a new swing level appears). Dedupe key excludes
        candle time so one level can never recount every 15 minutes.
        """
        if not bos or not bos.get("forming"):
            return "retired"
        now = int(now if now is not None else time.time())
        candle = bos.get("candle_open_time")
        if candle is None:
            candle = (now // 900) * 900
        key = (symbol, bos.get("direction"), bos.get("level"))
        with self._lock:
            row = self._log.get(key)
            if row is not None:
                return "active" if row.get("candle_open_time") == candle \
                    else "retired"
            self._log[key] = {
                "symbol": symbol, "direction": bos.get("direction"),
                "level": bos.get("level"), "candle_open_time": candle,
                "first_seen_at": now,
                "converted": False, "converted_at": None}
            return "new"

    def log_forming(self, symbol, bos, now=None):
        """True only on first sight of a level (compat wrapper)."""
        return self.register_forming(symbol, bos, now=now) == "new"

    def mark_converted(self, symbol, direction, now=None):
        """A confirmed watch candidate in the same direction appeared.

        Only warnings first seen within the conversion window (setup
        validity, 3h) convert; stale rows stay pending forever rather
        than inflating the conversion count in one jump.
        """
        now = int(now if now is not None else time.time())
        changed = 0
        with self._lock:
            for row in self._log.values():
                if row["symbol"] == symbol and row["direction"] == direction \
                        and not row["converted"] \
                        and 0 <= now - row["first_seen_at"] \
                        <= CONVERSION_WINDOW_SEC:
                    row["converted"] = True
                    row["converted_at"] = now
                    changed += 1
        return changed

    def log_summary(self):
        with self._lock:
            rows = list(self._log.values())
            return {"forming_seen": len(rows),
                    "converted": sum(1 for r in rows if r["converted"]),
                    "pending": sum(1 for r in rows if not r["converted"]),
                    "source_counts": dict(self.source_counts),
                    "persistence": "in-memory only; restart resets",
                    "shadow_only": True}


FORMING = FormingCandles()

# MARKET SHOCK warning (2 Jan 2027, owner-approved shadow/display
# only): a fast BTC/ETH move usually means news/volatility the
# scanner cannot see. The banner warns once the move has started;
# it cannot warn before the news. Thresholds are display choices,
# not validated gates — they never cap BEST/paper/entry/SL/TP.
SHOCK_SYMBOLS = ("BTC", "ETH")
SHOCK_15M_PCT = 1.0   # |move| >= 1.0% over ~15 min
SHOCK_5M_PCT = 0.6    # |move| >= 0.6% over ~5 min


def _move_pct(start, end):
    start, end = _f(start), _f(end)
    if start is None or end is None or start <= 0 or end <= 0:
        return None
    return (end - start) / start * 100.0


def market_shock(forming_by_symbol=None, minute_bars_by_symbol=None,
                 now=None):
    """Shadow market-shock check from existing CoinDCX live data.

    Preferred source: trailing 1m bars aggregated from the trades
    websocket (true trailing ~15m/~5m move). Fallback: body of the
    current forming 15m/5m candlestick-websocket candle. Display
    only — the result never feeds BEST/paper/gates/entry/SL/TP.
    """
    forming_by_symbol = forming_by_symbol or {}
    minute_bars_by_symbol = minute_bars_by_symbol or {}
    now = int(now if now is not None else time.time())
    candidates = []
    for symbol in SHOCK_SYMBOLS:
        bars = minute_bars_by_symbol.get(symbol) or []
        forming = forming_by_symbol.get(symbol) or {}
        for window, threshold in ((15, SHOCK_15M_PCT),
                                  (5, SHOCK_5M_PCT)):
            pct = source = None
            if len(bars) >= window:
                pct = _move_pct(bars[-window].get("open"),
                                bars[-1].get("close"))
                source = "coindcx_ws_trades_1m"
            if pct is None:
                candle = forming.get(f"{window}m") or {}
                pct = _move_pct(candle.get("open"), candle.get("close"))
                source = candle.get("source") or "coindcx_candlestick_ws"
            if pct is None:
                continue
            candidates.append({
                "symbol": symbol, "pct": round(pct, 3),
                "window_min": window, "threshold_pct": threshold,
                "direction": "DOWN" if pct < 0 else "UP",
                "source": source,
                "strength": abs(pct) / threshold})
    base = {"active": False, "shadow_only": True, "asof": now,
            "thresholds": {"15m_pct": SHOCK_15M_PCT,
                           "5m_pct": SHOCK_5M_PCT},
            "note": "display warning only — not a signal, "
                    "does not change BEST/paper/entry/SL/TP"}
    if not candidates:
        return {**base, "available": False}
    best = max(candidates, key=lambda c: c["strength"])
    strength = best.pop("strength")
    if strength < 1.0:
        return {**base, "available": True, "observed": best}
    return {**base, "available": True, "active": True, **best}


def bos_forming(forming_15m, swing_high, swing_low):
    """Shadow BOS check on the forming 15m candle (display only).

    Bullish forming: candle body up and close beyond last confirmed
    swing high. Bearish mirror. A closed candle is never "forming"
    (confirmation is the closed-candle engine's job). Repaint risk:
    price can fall back before close, so this is observation only.
    """
    if not isinstance(forming_15m, dict) or forming_15m.get("is_closed"):
        return {"forming": False, "shadow_only": True}
    o, c = _f(forming_15m.get("open")), _f(forming_15m.get("close"))
    if o is None or c is None:
        return {"forming": False, "shadow_only": True}
    direction = level = None
    if swing_high is not None and c > float(swing_high) and c > o:
        direction, level = "BUY", float(swing_high)
    elif swing_low is not None and c < float(swing_low) and c < o:
        direction, level = "SELL", float(swing_low)
    if direction is None or not level:
        return {"forming": False, "shadow_only": True,
                "forming_close": c,
                "candle_open_time": forming_15m.get("open_time"),
                "source": forming_15m.get("source")}
    # Noise guard: a 1-tick poke with a tiny body is not a warning,
    # and price already far past a stale level is a chase, not a
    # pending-limit opportunity. Shadow thresholds only.
    body_pct = abs(c - o) / level * 100.0
    beyond_pct = abs(c - level) / level * 100.0
    if body_pct < MIN_BODY_PCT or beyond_pct < MIN_BEYOND_PCT \
            or beyond_pct > MAX_BEYOND_PCT:
        return {"forming": False, "shadow_only": True,
                "forming_close": c, "distance_pct": round(beyond_pct, 4),
                "candle_open_time": forming_15m.get("open_time"),
                "source": forming_15m.get("source")}
    return {"forming": True, "shadow_only": True,
            "label": "BOS FORMING — not confirmed",
            "direction": direction, "level": level,
            "forming_close": c, "forming_open": o,
            "distance_pct": round(beyond_pct, 4),
            "body_pct": round(body_pct, 4),
            "candle_open_time": forming_15m.get("open_time"),
            "source": forming_15m.get("source"),
            "note": "shadow observation only — not BEST/paper, "
                    "confirmation only on candle close"}
