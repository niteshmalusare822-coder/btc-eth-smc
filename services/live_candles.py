"""Live forming candles + BOS FORMING shadow (display only).

CoinDCX candlestick websocket probe (31 Dec 2026) verified forming
OHLCV with is_closed=false on {pair}_{5m,15m,1h}-futures channels.
A forming 15m candle closing beyond the last confirmed swing level
is shown as "BOS FORMING — confirm nahi" shadow only: it can repaint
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
    def log_forming(self, symbol, bos, now=None):
        """Freeze first sight of a BOS-forming event; dedupe by bucket."""
        if not bos or not bos.get("forming"):
            return False
        key = (symbol, bos.get("direction"), bos.get("level"),
               bos.get("candle_open_time"))
        with self._lock:
            if key in self._log:
                return False
            self._log[key] = {
                "symbol": symbol, "direction": bos.get("direction"),
                "level": bos.get("level"),
                "first_seen_at": int(now if now is not None else time.time()),
                "converted": False, "converted_at": None}
            return True

    def mark_converted(self, symbol, direction, now=None):
        """A confirmed watch candidate in the same direction appeared."""
        changed = 0
        with self._lock:
            for row in self._log.values():
                if row["symbol"] == symbol and row["direction"] == direction \
                        and not row["converted"]:
                    row["converted"] = True
                    row["converted_at"] = int(
                        now if now is not None else time.time())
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
    if direction is None:
        return {"forming": False, "shadow_only": True,
                "forming_close": c,
                "candle_open_time": forming_15m.get("open_time"),
                "source": forming_15m.get("source")}
    return {"forming": True, "shadow_only": True,
            "label": "BOS FORMING — confirm nahi",
            "direction": direction, "level": level,
            "forming_close": c, "forming_open": o,
            "candle_open_time": forming_15m.get("open_time"),
            "source": forming_15m.get("source"),
            "note": "shadow observation only — BEST/paper nahi, "
                    "confirm closed candle varach"}
