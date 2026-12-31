"""Live, closed-candle SMC setup alerts using the shared MTF strategy engine.

This scanner never submits orders and cannot verify an exchange fill. A candle
wick touching a planned limit is reported as an unverified event, never as an
exchange execution signal.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os

import pandas as pd
import data as D
import mtf_engine as M
import risk as R

LIVE_BARS_5M = D.clamp_bars(os.environ.get("LIVE_BARS_5M", 1200))
MAX_COST_IN_R = float(os.environ.get("MAX_COST_IN_R", 0.75))
MAX_SIGNAL_BAR_AGE_SECONDS = float(os.environ.get("MAX_SIGNAL_BAR_AGE_SECONDS", 600))
# HIGH RISK, unvalidated, paper-observation only: never BEST, never
# paper_actionable, never armed in the paper manager.
OBSERVATION_ONLY_SYMBOLS = {"SKYAI"}


def _base(symbol: str, action: str, reason: str, **extra) -> dict:
    result = {
        "symbol": symbol, "action": action, "tradeable": False, "reason": reason,
        "price": None, "entry": None, "sl": None, "tp1": None, "tp2": None,
        "tp3": None, "position_size_qty": 0.0, "notional_inr": 0.0,
        "margin_inr": 0.0, "leverage_used": 0.0, "risk_inr": 0.0,
        "fees_inr": 0.0, "slippage_inr": 0.0, "cost_in_r": None,
        "max_cost_pct": MAX_COST_IN_R * 100.0, "risk_reward": None,
        "sl_distance_pct": None, "htf_bias_1h": "NEUTRAL", "setup_15m": False,
        "trigger_5m": "none", "zone": None, "blocker": None, "source": None,
        "setup_state": None, "setup_blocked": False, "paper_actionable": False,
        "context_score": None, "poi_tier": None, "poi_quality": None,
        "reasons": [], "missing": [], "nearest_poi": None, "watchlist": None,
        "entry_zone": None, "invalidation": None, "setup_age_min": None,
        "watch_candidate": None,
        "expires_at": None,
            "manual_verify": "Scanner only — cross-verify on CoinDCX before any manual trade; no orders placed.",
        "last_closed": None, "last_closed_bar_open_utc": None,
        "data_age_sec": None, "signal_bar_age_seconds": None,
        "freshness_state": None,
        "signal_generated_at": datetime.now(timezone.utc).isoformat(),
        "observation_only": symbol in OBSERVATION_ONLY_SYMBOLS,
        "high_risk": symbol in OBSERVATION_ONLY_SYMBOLS,
        "unvalidated": symbol in OBSERVATION_ONLY_SYMBOLS,
    }
    result.update(extra)
    if result.get("last_closed") and not result.get("last_closed_bar_open_utc"):
        result["last_closed_bar_open_utc"] = result["last_closed"]
    return result


def entry_mode_label(mode: object) -> str:
    """Describe the actual entry calculation; unknown modes are not guessed."""
    key = str(mode or "50").strip().lower().replace(" ", "_")
    labels = {
        "50": "POI midpoint", "50%": "POI midpoint", "mid": "POI midpoint",
        "limit_mid": "POI midpoint", "zone_edge": "POI edge", "edge": "POI edge",
        "bottom_top": "POI edge", "wick": "OB wick level", "body": "OB body level",
        "limit_ote": "OTE level",
    }
    return labels.get(key, f"POI level ({key})")


def classify_entry_state(side: str, current: float, entry: float, stop: float,
                         touched: bool, now: datetime | None = None,
                         expires_at: datetime | None = None) -> str:
    """Classify a proposed limit from closed-candle evidence, not broker fills."""
    if side not in ("bull", "bear"):
        raise ValueError("side must be bull or bear")
    if side == "bull":
        if current <= stop:
            return "INVALIDATED"
    elif current >= stop:
        return "INVALIDATED"

    if now is not None and expires_at is not None:
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if now >= expires_at:
            return "EXPIRED"

    # A limit touch is an event in the setup's history. Preserve it even when
    # price has since moved away; it is unverified, not an exchange fill.
    if touched:
        return "TOUCHED_UNVERIFIED"
    if (side == "bull" and current <= entry) or (side == "bear" and current >= entry):
        return "MISSED_ENTRY"
    return "PENDING_LIMIT"


def _find_entry_touch(df: pd.DataFrame, setup, side: str, entry: float):
    """Find the first closed 5m candle touching entry after the setup is armed.

    Returns (touched, timestamp, positional_index). This records price evidence
    only; it must never be interpreted as a broker-confirmed fill.
    """
    if df is None or df.empty or side not in ("bull", "bear"):
        return False, None, None

    armed_at = getattr(setup, "armed_ts", None) or getattr(setup, "confirmed_ts", None)
    if armed_at is None:
        return False, None, None
    armed_at = pd.Timestamp(armed_at)
    timestamps = pd.to_datetime(df["ts"], errors="coerce")
    try:
        if getattr(timestamps.dtype, "tz", None) is not None:
            timestamps = timestamps.dt.tz_localize(None)
        if armed_at.tzinfo is not None:
            armed_at = armed_at.tz_localize(None)
    except (AttributeError, TypeError):
        pass

    highs = df["high"].to_numpy(dtype=float)
    lows = df["low"].to_numpy(dtype=float)
    for i, stamp in enumerate(timestamps):
        if pd.isna(stamp) or stamp < armed_at:
            continue
        touched = lows[i] <= entry if side == "bull" else highs[i] >= entry
        if touched:
            return True, stamp, i
    return False, None, None


def _as_utc(value) -> datetime | None:
    try:
        parsed = value.to_pydatetime() if hasattr(value, "to_pydatetime") else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def mitigated_kind(setup):
    """Display only: how a mitigated setup died.

    "never_live" — dead_ts <= confirmed_ts: mitigated at/before the
    confirmation instant, so under the half-open convention it was
    never live for even one bar. "zone_broken" — dead after
    confirmation: it was live, then price broke the zone. None when
    the setup has no death timestamp. Never affects gates/action.
    """
    dead = _as_utc(getattr(setup, "dead_ts", None))
    confirmed = _as_utc(getattr(setup, "confirmed_ts", None))
    if dead is None or confirmed is None:
        return None
    return "never_live" if dead <= confirmed else "zone_broken"


def _setup_fields(setup, entry: float, stop: float) -> dict:
    mode = getattr(setup, "entry_mode", "50")
    side = getattr(setup, "side", None)
    poi_quality = getattr(setup, "poi_quality", None)

    return {
        "entry": float(entry),
        "sl": float(stop),
        "setup_15m": True,
        "setup_side": side,
        "setup_15m_side": side,
        "poi_quality": poi_quality,
        "entry_mode": mode,
        "entry_label": entry_mode_label(mode),
        "zone": {
            "has_fvg": bool(getattr(setup, "has_fvg", False)),
            "poi_quality": poi_quality,
            "entry_mode": mode,
            "entry_label": entry_mode_label(mode),
            "top": float(setup.zone_top),
            "bottom": float(setup.zone_bottom),
        },
        "setup_confirmed_ts": str(setup.confirmed_ts),
        "setup_expires_ts": str(setup.expires_ts),
        "setup_state": getattr(setup, "state", None),
        "mitigated_kind": mitigated_kind(setup),
        "poi_tier": getattr(setup, "poi_tier", None),
        "actionable_poi": bool(getattr(setup, "actionable_poi", True)),
        "context_score": getattr(setup, "context_score", None),
        "structure_confirmed": bool(getattr(setup, "structure_confirmed", False)),
        "liquidity_sweep": bool(getattr(setup, "swept", False)),
    }


def atr_5m(df5: pd.DataFrame, period: int = 14) -> float:
    """Return the 5M 14-period EWM ATR used by the backtest."""
    if df5 is None or len(df5) < 2:
        return 0.0

    h = df5["high"]
    l = df5["low"]
    c = df5["close"]
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / period, adjust=False).mean()
    value = float(atr.iloc[-1])
    return value if pd.notna(value) and value > 0 else 0.0



def _display_fields(setup, bias=None, blocker=None):
    """Score/tier/reasons/missing for every card state (display only)."""
    now = datetime.now(timezone.utc)
    confirmed = _as_utc(getattr(setup, "confirmed_ts", None))
    expires = _as_utc(getattr(setup, "expires_ts", None))
    reasons = [f"{getattr(setup,'poi_quality',None)} POI tier {getattr(setup,'poi_tier',None)}",
               f"context score {getattr(setup,'context_score',None)}"]
    if bias: reasons.insert(0, f"1H bias {bias}")
    missing = []
    for label, ok in [("liquidity sweep", bool(getattr(setup,"swept",False))),
                      ("structure confirmation", bool(getattr(setup,"structure_confirmed",False))),
                      ("retest", getattr(setup,"retest_ts",None) is not None),
                      ("session VWAP alignment", bool(getattr(setup,"vwap_aligned",False)))]:
        (reasons if ok else missing).append(label)
    if getattr(setup,"poi_tier",1) and getattr(setup,"poi_tier",1) >= 3:
        missing.append("FVG-only POI (not actionable)")
    if blocker and blocker not in ("OK", None):
        missing.append(str(blocker))
    return {"reasons": reasons, "missing": missing,
            "entry_zone": [float(setup.zone_bottom), float(setup.zone_top)],
            "invalidation": float(setup.stop_level),
            "setup_age_min": round((now-confirmed).total_seconds()/60,1) if confirmed else None,
            "expires_at": expires.isoformat() if expires else None}


def tp1_already_passed(direction, price, tp1_price):
    """True when price is already at/beyond TP1 (direction-aware).

    Display honesty only: the setup was missed, never a chase. BUY
    passes TP1 upward, SELL passes it downward.
    """
    if price is None or tp1_price is None:
        return False
    try:
        price, tp1_price = float(price), float(tp1_price)
    except (TypeError, ValueError):
        return False
    if direction == "BUY":
        return price >= tp1_price
    if direction == "SELL":
        return price <= tp1_price
    return False


def _entry_quality(direction, bias, context_score, poi_tier, cost_in_r,
                   distance_pct, missing, tp1_reachable=True,
                   minutes_to_expiry=None, symbol=None, tp1_passed=False):
    """Display-only entry quality ranking (no gate/strategy change).

    Scores how clean a candidate entry looks so the best pending-limit
    candidate is obvious among many WATCH rows. It never blocks or
    enables a signal; BEST/WATCH/WEAK is information only.
    """
    missing = missing or []
    aligned = (direction == "BUY" and bias == "BULLISH") or \
              (direction == "SELL" and bias == "BEARISH")
    against = (direction == "BUY" and bias == "BEARISH") or \
              (direction == "SELL" and bias == "BULLISH")
    score = 0
    notes = []
    if aligned:
        score += 2; notes.append("bias sobat")
    elif against:
        score -= 2; notes.append("bias viruddha")
    cs = context_score or 0
    if cs >= 3:
        score += 2; notes.append("score 3+")
    elif cs >= 2:
        score += 1
    if poi_tier == 1:
        score += 2; notes.append("tier 1")
    elif poi_tier == 2:
        score += 1
    if cost_in_r is not None:
        if cost_in_r <= 0.3:
            score += 1; notes.append("cost kami")
        elif cost_in_r > 0.5:
            score -= 1; notes.append("cost jast")
    if distance_pct is not None:
        if distance_pct <= 0.5:
            score += 1; notes.append("zone jawal")
        elif distance_pct > 1.0:
            score -= 1; notes.append("entry lamb")
    if "structure confirmation" not in missing:
        score += 1; notes.append("structure aahe")
    if "retest" not in missing:
        score += 1; notes.append("retest aahe")
    label = "BEST" if score >= 6 else "WATCH" if score >= 3 else "WEAK"
    # BEST caps (display honesty only; score/gates/levels unchanged):
    # a candidate whose TP1 cannot be reached, that has neither a
    # retest nor 5M confirmation, expires in under 30 minutes, or whose
    # cost is 0.25R or more (fees eat the trade; research 2026-12-29)
    # must never be presented as the best pending-limit entry.
    cap_reasons = []
    if symbol in OBSERVATION_ONLY_SYMBOLS:
        cap_reasons.append("HIGH RISK observation only")
    if cost_in_r is not None and cost_in_r >= 0.25:
        cap_reasons.append("cost jast (0.25R+)")
    if tp1_passed:
        cap_reasons.append("TP1 aadhi gela — chase nako")
    if not tp1_reachable:
        cap_reasons.append("TP1 reachable nahi")
    if "retest" in missing and any("WEAK_5M" in str(m) for m in missing):
        cap_reasons.append("retest + 5M confirmation donhi missing")
    if minutes_to_expiry is not None and minutes_to_expiry < 30:
        cap_reasons.append("expiry 30 min peksha kami")
    if cap_reasons and label == "BEST":
        label = "WATCH"
    return {"quality_score": score, "quality_label": label,
            "bias_aligned": aligned, "bias_warning": against,
            "zone_near": bool(distance_pct is not None and distance_pct <= 0.2),
            "tp_warning": not tp1_reachable,
            "tp1_passed": bool(tp1_passed),
            "quality_cap_reasons": cap_reasons,
            "quality_notes": notes}


def _watch_candidate(symbol, setup, bias, blocker, price, df5, df15, ctx, ts, params, state=None):
    """Early WATCH candidate at setup confirmation (display only).

    Reuses the same structure-target + sizing calculation as the signal
    path so entry/SL/TP match. Only actual confirmed, still-active,
    actionable-POI setups qualify; expired/mitigated/FVG-only never do.
    No order is placed; this is for manual pending-limit preparation.
    """
    if setup is None or state in ("SETUP_EXPIRED", "SETUP_MITIGATED"):
        return None
    if not getattr(setup, "actionable_poi", True):
        return None
    if (getattr(setup, "poi_tier", 1) or 1) >= 3:
        return None
    expires = _as_utc(getattr(setup, "expires_ts", None))
    now = datetime.now(timezone.utc)
    if expires and now >= expires:
        return None
    side = getattr(setup, "side", None)
    if side not in ("bull", "bear"):
        return None
    entry, stop = float(setup.entry_level), float(setup.stop_level)
    direction = "BUY" if side == "bull" else "SELL"
    targets = M.structure_targets_at(df15, ctx.get("swings_15m", []), ts, side, entry, max_targets=3)
    risk_pct = params.get("risk_pct")
    sizing = R.size_position(symbol, direction, entry, stop, atr=atr_5m(df5),
        structure_targets=targets, structure_limit=(targets[-1] if targets else None),
        tp_r_ladder=params.get("tp_r_ladder"),
        max_risk_inr=(float(risk_pct) * R.CAPITAL_INR if risk_pct else None))
    tps = list(sizing.tps or [])[:3] + [None] * (3 - len(sizing.tps or [])) if sizing.ok else [None, None, None]
    disp = _display_fields(setup, bias, blocker)
    distance_pct = round(abs(entry - float(price)) / float(price) * 100, 3) if price else None
    cost_in_r = float(sizing.cost_in_r) if getattr(sizing, "cost_in_r", None) else None
    tp1 = tps[0] if tps else None
    tp1_reachable = bool(tp1 and tp1.get("reachable"))
    tp1_passed = tp1_already_passed(direction, price,
                                    tp1.get("price") if tp1 else None)
    minutes_to_expiry = ((expires - now).total_seconds() / 60
                         if expires else None)
    quality = _entry_quality(direction, bias, getattr(setup, "context_score", None),
                             getattr(setup, "poi_tier", None), cost_in_r,
                             distance_pct, disp["missing"],
                             tp1_reachable=tp1_reachable,
                             minutes_to_expiry=minutes_to_expiry,
                             symbol=symbol, tp1_passed=tp1_passed)
    return {
        "symbol": symbol, "direction": direction, "side": side,
        "entry": entry, "entry_zone": [float(setup.zone_bottom), float(setup.zone_top)],
        "sl": stop, "invalidation": stop,
        "tp1": tps[0], "tp2": tps[1], "tp3": tps[2],
        "context_score": getattr(setup, "context_score", None),
        "poi_tier": getattr(setup, "poi_tier", None),
        "poi_quality": getattr(setup, "poi_quality", None),
        "distance_pct": distance_pct,
        "cost_in_r": cost_in_r,
        **quality,
        "price": float(price) if price else None,
        "expires_at": expires.isoformat() if expires else None,
        "setup_confirmed_ts": str(getattr(setup, "confirmed_ts", "")),
        "setup_age_min": disp["setup_age_min"],
        "reasons": disp["reasons"], "missing": disp["missing"],
        "blocker": blocker, "setup_state": state,
        "observation_only": symbol in OBSERVATION_ONLY_SYMBOLS,
        "high_risk": symbol in OBSERVATION_ONLY_SYMBOLS,
        "unvalidated": symbol in OBSERVATION_ONLY_SYMBOLS,
        "paper_actionable": False,
        "note": "pending limit sathi — CoinDCX var cross-verify kar, order scanner lavat nahi",
    }

def _blocked_setup_payload(base: dict, setups, ts, bias, blocker: str, watch_ctx=None) -> dict:
    """Expose a blocked 15M setup for display without allowing a trade.

    A8: a WAITING_FOR_RETEST setup is visible (setup_15m True,
    setup_state WAITING_FOR_RETEST) but never actionable; expired or
    mitigated setups carry their state for explanation yet setup_15m is
    False so they are never shown or counted as active.
    """
    candidates = M.active_setups_at(setups, ts, side=None)
    wanted_side = "bull" if bias == "BULLISH" else "bear" if bias == "BEARISH" else None
    matching = [candidate for candidate in candidates if candidate.side == wanted_side]
    candidate = matching[0] if matching else (candidates[0] if candidates else None)
    state = M.setup_state_at(candidate, ts) if candidate is not None else None
    if candidate is None and wanted_side is not None:
        _code, candidate = M.classify_setup_blocker(setups, ts, wanted_side)
        state = M.setup_state_at(candidate, ts) if candidate is not None else None
    if candidate is None:
        return base

    fields = _setup_fields(candidate, candidate.entry_level, candidate.stop_level)
    fields["setup_state"] = state
    if state in ("SETUP_EXPIRED", "SETUP_MITIGATED"):
        fields["setup_15m"] = False
        fields["actionable_poi"] = False  # expired/mitigated is never actionable
    watch = None
    if watch_ctx is not None:
        watch = _watch_candidate(base.get("symbol"), candidate, bias, blocker,
            base.get("price"), watch_ctx["df5"], watch_ctx["df15"],
            watch_ctx["ctx"], ts, watch_ctx["params"], state=state)
    return {
        **base,
        **fields,
        **_display_fields(candidate, bias, blocker),
        "watch_candidate": watch,
        "action": "NO_TRADE",
        "tradeable": False,
        "setup_blocked": True,
        "blocker": blocker,
        "reason": M.BLOCKERS.get(blocker, blocker),
    }


def bos_levels(df15, swings, ts):
    """Last confirmed 15m swing high/low available at ts (display only).

    Same close-time availability as structure_targets_at: a swing is
    knowable only at its confirmation bar's close. Used solely for
    the BOS FORMING shadow label; never a gate or level change.
    """
    high = low = None
    try:
        ts = pd.Timestamp(ts)
        ts_arr = pd.to_datetime(df15["ts"]).to_numpy()
    except Exception:
        return {"swing_high": None, "swing_low": None}
    for sw in swings or []:
        idx = getattr(sw, "confirmed_idx", None)
        if idx is None or idx < 0 or idx >= len(ts_arr):
            continue
        if pd.Timestamp(ts_arr[int(idx)]) + pd.Timedelta(minutes=15) > ts:
            continue
        if sw.kind == "high":
            high = float(sw.price)
        elif sw.kind == "low":
            low = float(sw.price)
    return {"swing_high": high, "swing_low": low}


def build_signal(symbol: str, profile: str | None = None) -> dict:
    """Build a causal setup from closed candles; never claim an order fill."""
    symbol = str(symbol).upper()
    frames, meta = D.load_mtf(symbol, LIVE_BARS_5M, allow_mixed=False, live=True)
    # A13: missing/corrupt data is NO_DATA, never NO_TRADE — the strategy
    # made no decision, so the dashboard must not imply that it did.
    if frames is None:
        return _base(symbol, "NO_DATA", (meta or {}).get("error", "No market data"), blocker="NO_DATA", freshness_state="DATA_UNAVAILABLE", data_quality=meta or {})
    if any(tf not in frames or frames[tf] is None or frames[tf].empty for tf in ("5m", "15m", "1h")):
        return _base(symbol, "NO_DATA", "Required closed timeframe data is unavailable", blocker="NO_DATA", freshness_state="DATA_UNAVAILABLE", source=(meta or {}).get("source"), data_quality=meta or {})

    df5, df15, df1h = (frames["5m"], frames["15m"], frames["1h"])
    params = M.profile_params(profile)
    ctx = M.build_context(df5, df15, df1h, params)
    i = len(df5) - 1
    last_closed = M._ts(df5["ts"]).iat[i]
    bias, trigger, quality = ctx["bias"][i], ctx["trigger"][i], bool(ctx["quality"][i])
    regime = ctx["regime"][i]

    action, setup, side, level, blocker = M.decide(
        bias, trigger, ctx["setups"], last_closed, quality=quality,
        regime=regime, p=params
    )
    base = _base(
        symbol,
        "NO_TRADE",
        M.BLOCKERS.get(blocker, blocker),
        price=float(df5["close"].iat[i]),
        htf_bias_1h=str(bias),
        trigger_5m=trigger or "none",
        blocker=blocker,
        source=(meta or {}).get("source"),
        last_closed=str(last_closed),
        data_quality=meta or {},
        quality_5m=quality,
        regime=regime,
        strategy_profile=params.get("strategy_profile"),
        profile_label=(M.PROFILE_LABEL if params.get("paper_only")
                       else "STRICT PROFILE"),
        paper_only=bool(params.get("paper_only")),
        paper_actionable=False,
        live_orders=False,
    )

    _bar_open = _as_utc(last_closed)
    if _bar_open is not None:
        _age = (datetime.now(timezone.utc) - (_bar_open + timedelta(minutes=5))).total_seconds()
        base["data_age_sec"] = round(_age, 1)
        base["signal_bar_age_seconds"] = round(_age, 1)
    # Scalping visibility: nearest POI + score + missing, even NO_TRADE.
    _side = "bull" if bias == "BULLISH" else "bear" if bias == "BEARISH" else None
    base["nearest_poi"] = M.nearest_poi(ctx["setups"], last_closed, _side,
                                        float(df5["close"].iat[i]))
    base["watchlist"] = base["nearest_poi"]  # near-miss + missing condition
    base["bos_levels"] = bos_levels(df15, ctx.get("swings_15m", []), last_closed)
    # A gate may block the trade, but still return active POI metadata for UI.
    # This is display-only; action remains NO_TRADE and no order is submitted.
    if action not in ("BUY", "SELL") or setup is None:
        return _blocked_setup_payload(base, ctx["setups"], last_closed, bias, blocker, watch_ctx={"df5": df5, "df15": df15, "ctx": ctx, "params": params})

    entry, stop = float(level), float(setup.stop_level)
    fields = _setup_fields(setup, entry, stop)
    now = datetime.now(timezone.utc)
    bar_open = _as_utc(last_closed)
    if bar_open is None:
        return {**base, **fields, "action": "NO_TRADE", "blocker": "STALE_DATA",
                "reason": "Signal candle timestamp is invalid; do not use this setup.", "order_status": "EXPIRED"}
    signal_age = (now - (bar_open + timedelta(minutes=5))).total_seconds()
    expires = _as_utc(setup.expires_ts)
    if signal_age < -30 or signal_age > MAX_SIGNAL_BAR_AGE_SECONDS or (expires and now >= expires):
        return {**base, **fields, "action": "NO_TRADE", "blocker": "EXPIRED",
                "reason": "Signal candle is stale or the setup has expired; do not use it as a fresh entry.",
                "signal_bar_age_seconds": round(signal_age, 1), "order_status": "EXPIRED"}

    targets = M.structure_targets_at(df15, ctx.get("swings_15m", []), last_closed, side, entry, max_targets=3)
    _risk_pct = params.get("risk_pct")
    sizing = R.size_position(
        symbol, action, entry, stop, atr=atr_5m(df5),
        structure_targets=targets,
        structure_limit=(targets[-1] if targets else None),
        tp_r_ladder=params.get("tp_r_ladder"),
        max_risk_inr=(float(_risk_pct) * R.CAPITAL_INR
                      if _risk_pct else None))
    if not sizing.ok:
        return {**base, **fields, "action": "NO_TRADE", "reason": f"Sizing rejected setup: {sizing.reason}", "order_status": "NOT_TRADEABLE_SIZING"}
    reachable = [t for t in (sizing.tps or []) if t.get("reachable")]
    if not reachable:
        return {**base, **fields, "action": "NO_TRADE", "blocker": "NO_REACHABLE_TARGETS",
                "reason": "No reachable take-profit target; setup is not tradeable.", "order_status": "NOT_TRADEABLE_NO_TARGET"}

    touched, touch_ts, touch_i = _find_entry_touch(df5, setup, side, entry)
    current = float(df5["close"].iat[i])
    state = classify_entry_state(side, current, entry, stop, touched, now=now, expires_at=expires)
    if state in ("INVALIDATED", "EXPIRED", "MISSED_ENTRY"):
        descriptions = {
            "INVALIDATED": "Price crossed the planned stop; setup invalidated.",
            "EXPIRED": "Setup expired; it is not a fresh pending entry.",
            "MISSED_ENTRY": "Price already crossed the planned entry; skip it and do not chase.",
        }
        return {**base, **fields, "action": "NO_TRADE", "blocker": state,
                "reason": descriptions[state], "order_status": state,
                "signal_bar_age_seconds": round(signal_age, 1),
                "entry_touched": touched, "entry_touch_ts": str(touch_ts) if touch_ts is not None else None,
                "entry_touch_i": touch_i}

    if sizing.cost_in_r > MAX_COST_IN_R:
        return {**base, **fields, "action": "NO_TRADE", "blocker": "COST_GATE",
                "reason": f"Estimated cost {sizing.cost_in_r:.3f}R exceeds {MAX_COST_IN_R:.3f}R; do not trade.",
                "order_status": "NOT_TRADEABLE_COST"}

    tps = list(sizing.tps or [])[:3] + [None] * (3 - len(sizing.tps or []))
    paper = bool(params.get("paper_only")) and symbol not in OBSERVATION_ONLY_SYMBOLS
    return {**base, **fields,
            "action": (f"PAPER_{action}" if paper else "WATCHING"),
            "tradeable": False, "paper_actionable": paper,
            "poi_tier": getattr(setup, "poi_tier", None),
            "entry_zone": [float(setup.zone_bottom), float(setup.zone_top)],
            "invalidation": float(stop),
            "setup_age_min": round((now - _as_utc(setup.confirmed_ts)).total_seconds() / 60, 1) if _as_utc(setup.confirmed_ts) else None,
            "expires_at": expires.isoformat() if expires else None,
            "reasons": [r for r, ok in [
                (f"1H bias {bias}", True),
                (f"{setup.poi_quality} POI tier {getattr(setup,'poi_tier',None)}", True),
                ("liquidity sweep", bool(setup.swept)),
                ("structure confirmation", bool(getattr(setup,"structure_confirmed",False))),
                ("retest", setup.retest_ts is not None),
                ("session VWAP aligned", bool(getattr(setup,"vwap_aligned",False))),
                (f"context score {getattr(setup,'context_score',None)}", True),
            ] if ok],
            "missing": _display_fields(setup, bias)["missing"],
            "watch_candidate": _watch_candidate(symbol, setup, bias, blocker, current, df5, df15, ctx, last_closed, params),
            "manual_verify": "Scanner only — cross-verify on CoinDCX before any manual trade; no orders placed.",
            "nearest_poi": base.get("nearest_poi"),
            "context_score": getattr(setup, "context_score", None),
            "reason": ("Entry touched on a closed 5m candle; exchange fill is unverified. Do not treat as a fresh entry."
                       if state == "TOUCHED_UNVERIFIED" else
                       "Valid setup; scanner does not place orders. This is a setup alert, not an approved trade."),
            "order_status": state, "entry_touched": touched,
            "entry_touch_ts": str(touch_ts) if touch_ts is not None else None,
            "entry_touch_i": touch_i, "signal_bar_age_seconds": round(signal_age, 1),
            "tp1": tps[0], "tp2": tps[1], "tp3": tps[2],
            "position_size_qty": float(sizing.qty), "notional_inr": float(sizing.notional_inr),
            "margin_inr": float(sizing.margin_inr), "leverage_used": float(sizing.leverage_used),
            "risk_inr": float(sizing.risk_inr), "fees_inr": float(sizing.fees_inr),
            "slippage_inr": float(sizing.slippage_inr), "cost_in_r": float(sizing.cost_in_r),
            "risk_reward": max(float(t["r_multiple"]) for t in reachable),
            "sl_distance_pct": float(sizing.sl_distance_pct)}
