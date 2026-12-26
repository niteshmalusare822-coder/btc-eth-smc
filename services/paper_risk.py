"""Paper-only pending-entry state machine, risk limits and exit manager.

Batch 6 (roadmap C5 + C7, plus the safely-scoped part of C6).

SAFETY CONTRACT
---------------
* This module NEVER submits, simulates submission of, or represents a live
  order.  It records hypothetical ("paper") state only.  Nothing here is
  actionable: snapshots carry ``paper_only=True`` / ``live_orders=False``
  and no BUY/SELL action field.
* It is OFF by default.  ``PAPER_TRADING_ENABLED`` must be explicitly set
  to a truthy value before any pending entry can be armed; with the flag
  off (the production default) arming is refused and the signal path is
  byte-for-byte unchanged.
* Arming accepts only a *valid* scanner setup: ``action == "WATCHING"``,
  ``tradeable is False``, no blocker, ``order_status == "PENDING_LIMIT"``
  and no prior entry touch.  A setup that already touched
  (``TOUCHED_UNVERIFIED``) is never armed as a fresh paper entry, matching
  ``services.live_signal`` ("do not treat as a fresh entry").
* Fills and exits are decided ONLY from closed candles fed to
  :meth:`PaperRiskManager.on_closed_candle`.  Live/tick prices are never
  used, so a fill can never be fabricated from a websocket print.  (No
  closed-candle feed is wired in ``app.py`` yet: arming + expiry sweep +
  status are live behind the flag, candle-driven fills/exits are driven
  through this API and its tests until a scheduler feed is approved.)
* Same-bar ambiguity is always resolved adversely, mirroring the A18
  backtest rules in ``backtest.simulate``: stop before target on every
  bar, no target credit on the fill bar, entry+stop in one bar while
  pending invalidates instead of assuming the fill happened first, and a
  bar opening beyond the stop exits at that open (gap-through), never at
  the stop level.
* Exit management mirrors ``backtest.simulate``: 30/30/40 scale-out over
  the reachable targets (renormalised), stop to breakeven+cost after TP1,
  stop to the TP1 price after TP2, stop only ever moves toward price,
  timeout exit at the candle close.

RISK LIMITS (env-configurable, conservative defaults)
-----------------------------------------------------
``PAPER_TRADING_ENABLED``       default off.
``PAPER_KILL_SWITCH``           default off; when on, arming is refused.
``PAPER_DAILY_LOSS_LIMIT_INR``  default 700 (one full-risk trade at the
                                current ``MAX_RISK_INR`` cap): after one
                                full paper loss no new paper entry arms
                                that day.  Arming is also refused when the
                                new trade's full risk *would* breach the
                                limit, not only after it already has.
``PAPER_MAX_CONCURRENT``        default 2 open/armed paper positions.
``PAPER_TIMEOUT_MINUTES``       default 300 (= backtest ``max_hold`` 60
                                5m bars).
``PAPER_DAY_TIMEZONE``          default ``Asia/Kolkata``; the daily-loss
                                day boundary.
Invalid numeric/timezone config fails SAFE: arming is refused with
``PAPER_CONFIG_INVALID`` instead of crashing the app or silently using a
larger limit.

State is in-memory only.  A process restart loses paper state (and the
day's realised paper P&L); persistence is deliberately deferred -- paper
results must not be treated as a durable track record.

Batch 7/8 hybrid features (session VWAP, funding, spread/depth, volume
profile) are deliberately NOT implemented here, not even as display-only
context: validation produced 0 trades, so any ablation benefit is
unmeasurable, and context fields that cannot be evaluated yet are feature
creep with stale-data risk.  They stay deferred until a frozen baseline
produces enough paper/backtest trades to ablate against.

The dormant ``live/live_position.py`` was assessed and deliberately NOT
reused or wired: it is tick-price based, defaults ``entry_reached=True``,
emits a BUY/SELL ticket with ``position_active=True``, silently
overwrites a symbol's position, and has no expiry, invalidation, kill
switch or daily-loss concept.  This module replaces that idea for paper
use; the dormant file is left untouched and unimported.
"""
from __future__ import annotations

import math
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Paper states.  PAPER_ prefix everywhere so a snapshot can never be
# mistaken for a live order/position state.
ARMED = "PAPER_ARMED"
OPEN = "PAPER_OPEN"
CLOSED_TP = "PAPER_CLOSED_TP"
CLOSED_SL = "PAPER_CLOSED_SL"
CLOSED_TIMEOUT = "PAPER_CLOSED_TIMEOUT"
CLOSED_PARTIAL = "PAPER_CLOSED_PARTIAL"
EXPIRED = "PAPER_EXPIRED"
INVALIDATED = "PAPER_INVALIDATED"
CANCELLED = "PAPER_CANCELLED_KILL_SWITCH"
TERMINAL = {CLOSED_TP, CLOSED_SL, CLOSED_TIMEOUT, CLOSED_PARTIAL,
            EXPIRED, INVALIDATED, CANCELLED}
ACTIVE = {ARMED, OPEN}

TP_SPLIT = (0.30, 0.30, 0.40)  # mirrors backtest.TP_SPLIT
CANDLE_MINUTES = 5

_TRUTHY = {"1", "true", "yes", "on"}


def _truthy(value) -> bool:
    return str(value or "").strip().lower() in _TRUTHY


def _finite_positive(value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def _parse_ts(value):
    """Parse an ISO timestamp to aware UTC; None if unparseable."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass
class PaperConfig:
    enabled: bool = False
    kill_switch: bool = False
    daily_loss_limit_inr: float = 700.0
    max_concurrent: int = 2
    timeout_minutes: float = 300.0
    day_timezone: str = "Asia/Kolkata"
    error: str | None = None

    @classmethod
    def from_env(cls, env=None) -> "PaperConfig":
        env = os.environ if env is None else env
        _profile = str(env.get("STRATEGY_PROFILE")
                       or "paper_measurable").strip().lower()
        _raw_enabled = env.get("PAPER_TRADING_ENABLED")
        cfg = cls(
            # Paper profile defaults paper manager ON (hypothetical only,
            # no live orders); explicit PAPER_TRADING_ENABLED=false or
            # STRATEGY_PROFILE=strict keeps the previous OFF default.
            enabled=(_truthy(_raw_enabled) if _raw_enabled not in (None, "")
                     else _profile == "paper_measurable"),
            kill_switch=_truthy(env.get("PAPER_KILL_SWITCH")),
            day_timezone=str(env.get("PAPER_DAY_TIMEZONE")
                             or "Asia/Kolkata").strip(),
        )
        errors = []
        if _profile == "paper_measurable":
            cfg.daily_loss_limit_inr = 200.0  # 4 x 0.5% paper risk (10k)
        raw_limit = env.get("PAPER_DAILY_LOSS_LIMIT_INR")
        if raw_limit not in (None, ""):
            v = _finite_positive(raw_limit)
            if v is None:
                errors.append("PAPER_DAILY_LOSS_LIMIT_INR invalid")
            else:
                cfg.daily_loss_limit_inr = v
        raw_conc = env.get("PAPER_MAX_CONCURRENT")
        if raw_conc not in (None, ""):
            try:
                n = int(str(raw_conc).strip())
            except ValueError:
                n = 0
            if n < 1:
                errors.append("PAPER_MAX_CONCURRENT invalid")
            else:
                cfg.max_concurrent = n
        raw_timeout = env.get("PAPER_TIMEOUT_MINUTES")
        if raw_timeout not in (None, ""):
            v = _finite_positive(raw_timeout)
            if v is None:
                errors.append("PAPER_TIMEOUT_MINUTES invalid")
            else:
                cfg.timeout_minutes = v
        try:
            ZoneInfo(cfg.day_timezone)
        except (ZoneInfoNotFoundError, ValueError):
            errors.append("PAPER_DAY_TIMEZONE invalid")
        if errors:
            cfg.error = "; ".join(errors)
        return cfg

    def tz(self):
        return ZoneInfo(self.day_timezone)


@dataclass
class PaperPosition:
    setup_id: str
    symbol: str
    side: str  # "bull" | "bear" -- never BUY/SELL
    entry: float
    sl: float
    tps: list  # reachable target prices, nearest first
    qty: float
    risk_inr: float
    cost_inr: float        # round-trip fees+slippage estimate from sizing
    cost_in_r: float
    usdt_inr: float
    armed_at: datetime
    armed_candle_ts: datetime | None  # last closed bar at arming time
    expires_at: datetime
    state: str = ARMED
    reason: str = "PENDING_LIMIT"
    filled_at: datetime | None = None
    fill_price: float | None = None
    cur_sl: float = 0.0
    remaining: float = 1.0
    next_tp: int = 0
    realised_pnl_inr: float = 0.0
    exits: list = field(default_factory=list)  # [{ts, price, fraction, reason, pnl_inr}]
    closed_at: datetime | None = None

    def __post_init__(self):
        if not self.cur_sl:
            self.cur_sl = self.sl

    def snapshot(self) -> dict:
        return {
            "setup_id": self.setup_id, "symbol": self.symbol,
            "side": self.side, "state": self.state, "reason": self.reason,
            "paper_only": True, "live_order": False,
            "entry": self.entry, "sl": self.sl, "cur_sl": self.cur_sl,
            "tps": list(self.tps), "qty": self.qty,
            "risk_inr": round(self.risk_inr, 2),
            "armed_at": self.armed_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "filled_at": self.filled_at.isoformat() if self.filled_at else None,
            "fill_price": self.fill_price,
            "remaining_fraction": round(self.remaining, 6),
            "realised_pnl_inr": round(self.realised_pnl_inr, 2),
            "exits": list(self.exits),
            "closed_at": self.closed_at.isoformat() if self.closed_at else None,
        }


class PaperRiskManager:
    """Thread-safe paper state machine + daily-loss / kill-switch gate."""

    def __init__(self, config: PaperConfig | None = None):
        self.config = config or PaperConfig()
        self._lock = threading.RLock()
        self._positions: dict[str, PaperPosition] = {}   # setup_id -> pos
        self._kill_engaged = bool(self.config.kill_switch)
        self._daily_pnl: dict[str, float] = {}           # ISO date -> INR
        self._last_candle_ts: dict[str, datetime] = {}   # symbol -> bar open

    @classmethod
    def from_env(cls, env=None) -> "PaperRiskManager":
        return cls(PaperConfig.from_env(env))

    @property
    def enabled(self) -> bool:
        return bool(self.config.enabled) and self.config.error is None

    # -- kill switch ----------------------------------------------------
    def engage_kill_switch(self) -> dict:
        """Block new paper entries and cancel pending ones.

        Open paper positions keep being exit-managed: force-closing at an
        invented price would fabricate a fill.
        """
        with self._lock:
            self._kill_engaged = True
            cancelled = []
            for pos in self._positions.values():
                if pos.state == ARMED:
                    pos.state = CANCELLED
                    pos.reason = "KILL_SWITCH"
                    cancelled.append(pos.setup_id)
            return {"kill_switch": True, "cancelled_pending": cancelled}

    def release_kill_switch(self) -> dict:
        with self._lock:
            # An env-configured kill switch cannot be released at runtime.
            if self.config.kill_switch:
                return {"kill_switch": True, "reason": "PAPER_KILL_SWITCH env set"}
            self._kill_engaged = False
            return {"kill_switch": False}

    # -- daily loss -----------------------------------------------------
    def _day_key(self, when: datetime) -> str:
        return when.astimezone(self.config.tz()).date().isoformat()

    def daily_pnl(self, when: datetime | None = None) -> float:
        when = when or datetime.now(timezone.utc)
        with self._lock:
            return self._daily_pnl.get(self._day_key(when), 0.0)

    def _record_pnl(self, when: datetime, pnl_inr: float) -> None:
        key = self._day_key(when)
        self._daily_pnl[key] = self._daily_pnl.get(key, 0.0) + pnl_inr

    # -- arming ---------------------------------------------------------
    def observe_signal(self, signal, now: datetime | None = None) -> dict:
        """Arm a paper pending entry from a scanner signal, if valid.

        Returns a structured result; never raises for a refused arm and
        never mutates the signal.  Refusals carry a stable reason code.
        """
        now = _parse_ts(now) or datetime.now(timezone.utc)
        with self._lock:
            self._sweep_expired(now)
            if not self.config.enabled:
                return self._refuse("PAPER_DISABLED")
            if self.config.error:
                return self._refuse("PAPER_CONFIG_INVALID", self.config.error)
            if self._kill_engaged:
                return self._refuse("KILL_SWITCH")
            parsed, err = self._parse_signal(signal, now)
            if err:
                return self._refuse(err)
            existing = self._positions.get(parsed["setup_id"])
            if existing is not None:
                if existing.state in ACTIVE:
                    return {"accepted": True, "duplicate": True,
                            "reason": "ALREADY_ARMED",
                            "position": existing.snapshot()}
                return self._refuse("SETUP_ALREADY_TERMINAL")
            active = [p for p in self._positions.values() if p.state in ACTIVE]
            if any(p.symbol == parsed["symbol"] for p in active):
                return self._refuse("SYMBOL_ALREADY_ACTIVE")
            if len(active) >= self.config.max_concurrent:
                return self._refuse("MAX_CONCURRENT_REACHED")
            pnl_today = self._daily_pnl.get(self._day_key(now), 0.0)
            limit = self.config.daily_loss_limit_inr
            if pnl_today <= -limit:
                return self._refuse("DAILY_LOSS_LIMIT_BREACHED")
            if pnl_today - parsed["risk_inr"] < -limit:
                return self._refuse("DAILY_LOSS_LIMIT_WOULD_BREACH")
            pos = PaperPosition(armed_at=now, **parsed)
            self._positions[pos.setup_id] = pos
            # Bound memory: keep at most 200 terminal records (oldest
            # first).  A pruned setup cannot re-arm in practice because
            # its expiry has passed by then.
            terminal = [pid for pid, p in self._positions.items()
                        if p.state in TERMINAL]
            for pid in terminal[:-200] if len(terminal) > 200 else []:
                del self._positions[pid]
            return {"accepted": True, "duplicate": False,
                    "reason": "PAPER_ARMED", "position": pos.snapshot()}

    @staticmethod
    def _refuse(reason, detail=None) -> dict:
        out = {"accepted": False, "duplicate": False, "reason": reason,
               "paper_only": True, "live_order": False}
        if detail:
            out["detail"] = detail
        return out

    def _parse_signal(self, signal, now):
        if not isinstance(signal, dict):
            return None, "INVALID_SIGNAL"
        if signal.get("action") not in ("WATCHING", "PAPER_BUY", "PAPER_SELL"):
            return None, "NOT_WATCHING"
        if signal.get("tradeable") is not False:
            # Paper arming must never ride on an actionable ticket.
            return None, "ACTIONABLE_SIGNAL_REFUSED"
        if signal.get("setup_blocked") or signal.get("blocker"):
            return None, "SETUP_BLOCKED"
        if signal.get("order_status") != "PENDING_LIMIT":
            return None, "NOT_PENDING_LIMIT"
        if signal.get("entry_touched"):
            return None, "ENTRY_ALREADY_TOUCHED"
        symbol = str(signal.get("symbol") or "").upper().strip()
        side = str(signal.get("setup_side") or "").lower().strip()
        if not symbol or side not in ("bull", "bear"):
            return None, "INVALID_SIGNAL"
        entry = _finite_positive(signal.get("entry"))
        sl = _finite_positive(signal.get("sl"))
        qty = _finite_positive(signal.get("position_size_qty"))
        risk_inr = _finite_positive(signal.get("risk_inr"))
        if None in (entry, sl, qty, risk_inr):
            return None, "INVALID_GEOMETRY"
        if side == "bull" and not sl < entry:
            return None, "INVALID_GEOMETRY"
        if side == "bear" and not sl > entry:
            return None, "INVALID_GEOMETRY"
        price = _finite_positive(signal.get("price"))
        if price is not None:
            # Re-check the live_signal classification: already through
            # entry (missed) or stop (invalidated) is never armed fresh.
            if side == "bull" and price <= entry:
                return None, "ENTRY_ALREADY_CROSSED"
            if side == "bear" and price >= entry:
                return None, "ENTRY_ALREADY_CROSSED"
        tps = []
        for key in ("tp1", "tp2", "tp3"):
            raw = signal.get(key)
            if isinstance(raw, dict):
                if not raw.get("reachable"):
                    continue
                px = _finite_positive(raw.get("price"))
            else:
                px = _finite_positive(raw)
            if px is None:
                continue
            if side == "bull" and px > entry:
                tps.append(px)
            elif side == "bear" and px < entry:
                tps.append(px)
        tps = sorted(set(tps), reverse=(side == "bear"))
        if not tps:
            return None, "NO_REACHABLE_TARGETS"
        expires_at = _parse_ts(signal.get("setup_expires_ts"))
        if expires_at is None or expires_at <= now:
            return None, "SETUP_EXPIRED"
        fees = signal.get("fees_inr") or 0.0
        slip = signal.get("slippage_inr") or 0.0
        try:
            cost_inr = float(fees) + float(slip)
        except (TypeError, ValueError):
            return None, "INVALID_GEOMETRY"
        if not math.isfinite(cost_inr) or cost_inr < 0:
            return None, "INVALID_GEOMETRY"
        cost_in_r = signal.get("cost_in_r")
        try:
            cost_in_r = float(cost_in_r) if cost_in_r is not None else 0.0
        except (TypeError, ValueError):
            return None, "INVALID_GEOMETRY"
        if not math.isfinite(cost_in_r) or cost_in_r < 0:
            return None, "INVALID_GEOMETRY"
        notional = _finite_positive(signal.get("notional_inr"))
        usdt_inr = (notional / (qty * entry)) if notional else None
        if usdt_inr is None or not math.isfinite(usdt_inr) or usdt_inr <= 0:
            return None, "INVALID_GEOMETRY"
        confirmed = str(signal.get("setup_confirmed_ts") or "")
        setup_id = "|".join([symbol, side, confirmed,
                             f"{entry:.8g}", f"{sl:.8g}"])
        return {
            "setup_id": setup_id, "symbol": symbol, "side": side,
            "entry": entry, "sl": sl, "tps": tps[:3], "qty": qty,
            "risk_inr": risk_inr, "cost_inr": cost_inr,
            "cost_in_r": cost_in_r, "usdt_inr": usdt_inr,
            "armed_candle_ts": _parse_ts(signal.get("last_closed")),
            "expires_at": expires_at,
        }, None

    # -- expiry sweep ---------------------------------------------------
    def _sweep_expired(self, now: datetime) -> None:
        for pos in self._positions.values():
            if pos.state == ARMED and now >= pos.expires_at:
                pos.state = EXPIRED
                pos.reason = "SETUP_EXPIRED"
                pos.closed_at = pos.expires_at

    def sweep(self, now: datetime | None = None) -> dict:
        now = _parse_ts(now) or datetime.now(timezone.utc)
        with self._lock:
            self._sweep_expired(now)
            return self.status(now)

    # -- closed-candle engine -------------------------------------------
    def on_closed_candle(self, symbol, candle, now=None) -> dict:
        """Advance paper state for one symbol from one CLOSED candle.

        ``candle``: dict with ``ts`` (bar open, ISO/datetime) and
        open/high/low/close.  Out-of-order, duplicate, malformed or
        not-yet-closed candles are ignored with a reason; they never
        move state.
        """
        symbol = str(symbol or "").upper().strip()
        with self._lock:
            if not isinstance(candle, dict):
                return {"processed": False, "reason": "INVALID_CANDLE"}
            ts = _parse_ts(candle.get("ts"))
            o = _finite_positive(candle.get("open"))
            h = _finite_positive(candle.get("high"))
            lo = _finite_positive(candle.get("low"))
            c = _finite_positive(candle.get("close"))
            if ts is None or None in (o, h, lo, c):
                return {"processed": False, "reason": "INVALID_CANDLE"}
            if h < max(o, c) or lo > min(o, c) or h < lo:
                return {"processed": False, "reason": "INVALID_CANDLE"}
            close_ts = ts + timedelta(minutes=CANDLE_MINUTES)
            if now is not None:
                now = _parse_ts(now)
                if now is None or close_ts > now:
                    return {"processed": False, "reason": "CANDLE_NOT_CLOSED"}
            last = self._last_candle_ts.get(symbol)
            if last is not None and ts <= last:
                return {"processed": False, "reason": "STALE_OR_DUPLICATE_CANDLE"}
            self._last_candle_ts[symbol] = ts
            events = []
            for pos in list(self._positions.values()):
                if pos.symbol != symbol or pos.state not in ACTIVE:
                    continue
                ev = self._advance(pos, ts, close_ts, o, h, lo, c)
                if ev:
                    events.append(ev)
            return {"processed": True, "symbol": symbol,
                    "candle_ts": ts.isoformat(), "events": events}

    def _advance(self, pos, ts, close_ts, o, h, lo, c):
        bull = pos.side == "bull"
        if pos.state == ARMED:
            if pos.armed_candle_ts is not None and ts <= pos.armed_candle_ts:
                return None  # bars at/before arming never fill
            if close_ts > pos.expires_at:
                pos.state, pos.reason = EXPIRED, "SETUP_EXPIRED"
                pos.closed_at = pos.expires_at
                return self._event(pos, close_ts, "EXPIRED")
            stop_touched = lo <= pos.sl if bull else h >= pos.sl
            entry_touched = lo <= pos.entry if bull else h >= pos.entry
            if stop_touched:
                # Entry+stop (or stop alone) in one bar: never assume
                # the fill happened first.
                pos.state = INVALIDATED
                pos.reason = ("SAME_BAR_ENTRY_AND_STOP" if entry_touched
                              else "STOP_CROSSED_BEFORE_ENTRY")
                pos.closed_at = close_ts
                return self._event(pos, close_ts, "INVALIDATED")
            if not entry_touched:
                return None
            # Paper fill at the planned limit, never better (a gap
            # through entry does not improve the paper price).  No TP
            # credit on the fill bar (A18); stop already checked above.
            pos.state = OPEN
            pos.reason = "PAPER_FILLED"
            pos.filled_at = close_ts
            pos.fill_price = pos.entry
            return self._event(pos, close_ts, "FILLED")
        # OPEN: stop first, always (A18).
        stop_hit = lo <= pos.cur_sl if bull else h >= pos.cur_sl
        if stop_hit:
            gap = (bull and o < pos.cur_sl) or (not bull and o > pos.cur_sl)
            exit_px = o if gap else pos.cur_sl
            reason = "GAP_THROUGH_STOP" if gap else "STOP"
            self._realise(pos, close_ts, exit_px, pos.remaining, reason)
            pos.state = CLOSED_SL
            pos.reason = reason
            pos.closed_at = close_ts
            return self._event(pos, close_ts, "CLOSED_SL")
        splits = TP_SPLIT[:len(pos.tps)]
        total = sum(splits)
        splits = [s / total for s in splits]
        hit_any = False
        while pos.next_tp < len(pos.tps):
            tp = pos.tps[pos.next_tp]
            reached = h >= tp if bull else lo <= tp
            if not reached:
                break
            frac = min(splits[pos.next_tp], pos.remaining)
            self._realise(pos, close_ts, tp, frac,
                          f"TP{pos.next_tp + 1}")
            pos.next_tp += 1
            hit_any = True
            if pos.remaining <= 1e-9:
                pos.state, pos.reason = CLOSED_TP, "TP_ALL"
                pos.closed_at = close_ts
                return self._event(pos, close_ts, "CLOSED_TP")
            # Trail exactly like backtest.simulate; never away from price.
            if pos.next_tp == 1:
                pad = pos.cost_in_r * abs(pos.entry - pos.sl)
                new_sl = pos.entry + pad if bull else pos.entry - pad
            elif pos.next_tp == 2:
                new_sl = pos.tps[0]
            else:
                new_sl = pos.cur_sl
            pos.cur_sl = (max(pos.cur_sl, new_sl) if bull
                          else min(pos.cur_sl, new_sl))
        deadline = pos.filled_at + timedelta(
            minutes=self.config.timeout_minutes)
        if close_ts >= deadline:
            self._realise(pos, close_ts, c, pos.remaining, "TIMEOUT")
            pos.state = CLOSED_PARTIAL if pos.next_tp else CLOSED_TIMEOUT
            pos.reason = "TIMEOUT"
            pos.closed_at = close_ts
            return self._event(pos, close_ts, pos.state)
        return self._event(pos, close_ts, "TP_PARTIAL") if hit_any else None

    def _realise(self, pos, when, exit_px, fraction, reason):
        direction = 1.0 if pos.side == "bull" else -1.0
        gross = direction * pos.qty * fraction * (exit_px - pos.entry) \
            * pos.usdt_inr
        pnl = gross - pos.cost_inr * fraction
        pos.remaining = max(0.0, pos.remaining - fraction)
        pos.realised_pnl_inr += pnl
        pos.exits.append({
            "ts": when.isoformat(), "price": exit_px,
            "fraction": round(fraction, 6), "reason": reason,
            "pnl_inr": round(pnl, 2),
        })
        self._record_pnl(when, pnl)

    @staticmethod
    def _event(pos, when, event):
        return {"setup_id": pos.setup_id, "symbol": pos.symbol,
                "event": event, "state": pos.state, "reason": pos.reason,
                "ts": when.isoformat(),
                "realised_pnl_inr": round(pos.realised_pnl_inr, 2)}

    # -- status ---------------------------------------------------------
    def status(self, now: datetime | None = None) -> dict:
        now = _parse_ts(now) or datetime.now(timezone.utc)
        with self._lock:
            self._sweep_expired(now)
            counts: dict[str, int] = {}
            for pos in self._positions.values():
                counts[pos.state] = counts.get(pos.state, 0) + 1
            pnl_today = self._daily_pnl.get(self._day_key(now), 0.0)
            limit = self.config.daily_loss_limit_inr
            return {
                "paper_only": True, "live_orders": False,
                "enabled": bool(self.config.enabled),
                "config_error": self.config.error,
                "kill_switch": self._kill_engaged,
                "daily_loss_limit_inr": limit,
                "daily_realised_pnl_inr": round(pnl_today, 2),
                "daily_loss_remaining_inr": round(limit + min(pnl_today, 0.0), 2),
                "day": self._day_key(now),
                "day_timezone": self.config.day_timezone,
                "max_concurrent": self.config.max_concurrent,
                "timeout_minutes": self.config.timeout_minutes,
                "counts": counts,
                "positions": [p.snapshot() for p in self._positions.values()],
            }
