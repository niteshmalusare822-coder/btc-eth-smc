"""Live order-flow delta (observation only, in-memory, no database).

Delta = aggressive buy quantity - aggressive sell quantity, from the
CoinDCX futures trades websocket. Buyer-maker flag semantics:
m=0 buyer taker (market buy) -> +q; m=1 buyer maker, i.e. seller taker
(market sell) -> -q.

This is unvalidated forward observation: there is no historical trade
data to backtest against, state is lost on restart, and it covers only
CoinDCX flow, not the whole market. It must never gate a signal.
"""
import threading
import time
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
BUCKET_SEC = 300
MAX_AGE_SEC = 120


class DeltaTracker:
    def __init__(self):
        self._lock = threading.Lock()
        self._sym = {}

    def record(self, symbol, quantity, buyer_is_maker, ts=None):
        try:
            q = float(quantity)
        except (TypeError, ValueError):
            return False
        if q <= 0 or q != q or q in (float("inf"), float("-inf")):
            return False
        if buyer_is_maker is None:
            return False
        maker = buyer_is_maker in (1, "1", True, "true", "True")
        now = float(ts) if ts else time.time()
        bucket = int(now // BUCKET_SEC) * BUCKET_SEC
        day = datetime.fromtimestamp(now, IST).date().isoformat()
        with self._lock:
            st = self._sym.setdefault(symbol, {
                "buckets": {}, "cumulative": 0.0, "session": 0.0,
                "session_day": day, "last_trade_at": None, "trades": 0,
                "started_at": now})
            if st["session_day"] != day:
                st["session"] = 0.0
                st["session_day"] = day
            b = st["buckets"].setdefault(bucket, {"buy": 0.0, "sell": 0.0, "n": 0})
            if maker:
                b["sell"] += q
                st["cumulative"] -= q
                st["session"] -= q
            else:
                b["buy"] += q
                st["cumulative"] += q
                st["session"] += q
            b["n"] += 1
            st["trades"] += 1
            st["last_trade_at"] = now
            # keep current + previous bucket only
            for old in [k for k in st["buckets"] if k < bucket - BUCKET_SEC]:
                del st["buckets"][old]
        return True

    def snapshot(self, symbol, now=None):
        now = float(now) if now else time.time()
        bucket = int(now // BUCKET_SEC) * BUCKET_SEC
        with self._lock:
            st = self._sym.get(symbol)
            if not st or not st["last_trade_at"]:
                return {"available": False, "label": "delta unavailable",
                        "unvalidated": True, "source": "coindcx_ws_trades"}
            age = now - st["last_trade_at"]
            cur = dict(st["buckets"].get(bucket, {"buy": 0.0, "sell": 0.0, "n": 0}))
            prev = dict(st["buckets"].get(bucket - BUCKET_SEC,
                                           {"buy": 0.0, "sell": 0.0, "n": 0}))
            cumulative, session = st["cumulative"], st["session"]
            trades, started = st["trades"], st["started_at"]
        buy, sell = cur["buy"], cur["sell"]
        delta = buy - sell
        total = buy + sell
        ratio = (delta / total) if total > 0 else 0.0
        prev_delta = prev["buy"] - prev["sell"]
        if age > MAX_AGE_SEC or total <= 0:
            return {"available": False, "label": "delta unavailable",
                    "age_sec": round(age, 1), "unvalidated": True,
                    "source": "coindcx_ws_trades"}
        if ratio >= 0.15:
            strength = "buyers strong"
        elif ratio <= -0.15:
            strength = "sellers strong"
        else:
            strength = "balanced"
        trend = ("improving" if delta > prev_delta else
                 "worsening" if delta < prev_delta else "flat")
        return {
            "available": True, "unvalidated": True,
            "source": "coindcx_ws_trades",
            "delta_5m": round(delta, 6), "buy_qty_5m": round(buy, 6),
            "sell_qty_5m": round(sell, 6), "trades_5m": cur["n"],
            "prev_delta_5m": round(prev_delta, 6),
            "cumulative_delta": round(cumulative, 6),
            "session_delta": round(session, 6),
            "imbalance_ratio": round(ratio, 4),
            "strength": strength, "trend": trend,
            "age_sec": round(age, 1), "trades_total": trades,
            "since": int(started),
            "label": f"delta {delta:+.4g} · {strength} · {trend}",
        }


DELTA = DeltaTracker()


def delta_alignment(direction, snap):
    """Entry-quality context only: +1 aligned, -1 against, 0 otherwise.

    Never a gate. Unavailable/balanced delta changes nothing.
    """
    if not snap or not snap.get("available"):
        return 0
    ratio = snap.get("imbalance_ratio") or 0
    if abs(ratio) < 0.10:
        return 0
    bullish = ratio > 0
    if (direction == "BUY" and bullish) or (direction == "SELL" and not bullish):
        return 1
    return -1
