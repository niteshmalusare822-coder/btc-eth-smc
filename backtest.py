"""
backtest.py — correct measurement first, profit second.

Three arms are always run on the SAME bars, with the SAME stops, targets, fees,
slippage and session filter. The only difference between them is WHEN they
enter:

    RANDOM   coin-flip entries, matched trade count and stop distribution
    SMC      15M setup only, no 1H bias, no 5M trigger
    SMC_MTF  1H bias + 15M setup + 5M trigger

If SMC_MTF does not beat RANDOM, the extra timeframes are not adding
information and the answer is that there is no edge. That statement is the
deliverable, not a parameter search that makes the curve go up.

Also here: in-sample / out-of-sample split, walk-forward, and parameter
sensitivity. A result that survives only one parameter combination is
reported as fragile.
"""

from __future__ import annotations

import os
import time
import numpy as np
import pandas as pd

import mtf_engine as mtf
import poi_factors as poi
import risk as R

SESSION_HOURS = None  # e.g. (7, 22) UTC. None = all hours.

# Per-candidate diagnostics ([COST_GATE_REJECT] / [NO_REACHABLE_TARGETS])
# fire thousands of times per report scan. Off unless SMC_DEBUG_LOG is
# set (same flag as risk.py); the reject reason is still returned to the
# caller, so no information is lost by silencing the print.
_DEBUG_LOG = os.environ.get("SMC_DEBUG_LOG", "").strip().lower() in (
    "1", "true", "yes")


def _debug_log(*args):
    if _DEBUG_LOG:
        print(*args, flush=True)


# ---------------------------------------------------------------------------
# EXIT
# ---------------------------------------------------------------------------
TP_SPLIT = [0.30, 0.30, 0.40]

# A17: PRE-DECLARED verdict criteria. These are validation-labelling
# thresholds only -- they change no strategy default, gate, entry rule
# or risk setting. PROVEN_EDGE previously required only z >= 1.0 on
# >= 30 OOS trades, which is well inside noise. It now requires ALL of:
#   * >= 100 out-of-sample trades,
#   * z >= 2.0 against the matched-random mean,
#   * positive OOS expectancy, net P&L > 0 and profit factor > 1,
#   * walk-forward stability and non-fragile IN-SAMPLE sensitivity.
# Anything short of that is labelled promising/fragile/unstable/no-edge,
# never proven. Changing these numbers after seeing OOS results would
# itself be selection on OOS, so they are fixed here in advance.
PROVEN_EDGE_MIN_OOS_TRADES = 100
PROVEN_EDGE_MIN_Z = 2.0


def simulate(df, side, entry, sl, tps, start, max_hold, manage=True,
             cost_r=0.0):
    """Scale out 30/30/40 across the reachable targets, trailing the stop.

    STOP MANAGEMENT (spec section 17)
        after TP1  ->  stop moves to breakeven PLUS the estimated remaining
                       cost, so a "breakeven" stop actually breaks even
        after TP2  ->  stop moves to the TP1 price
    The stop never moves further away. That is checked, not assumed.

    INTRABAR RULE (A18, conservative)
        The stop is tested before any target on every bar. A candle containing
        both resolves as a stop. Without tick data the adverse assumption is
        the only honest one, and it is applied to the trailed stop too, so a
        bar that reaches TP2 and then falls back through the trailed stop is
        recorded as exiting at the trailed stop rather than at TP2.

        No target is credited on the fill bar itself (`start`): whether the
        fill or the target touch came first inside that bar is unknowable
        from OHLC, so same-bar fill+TP is never assumed. The stop IS still
        tested on the fill bar (ambiguous same-bar = stop, no TP).

        A bar that OPENS beyond the (possibly trailed) stop gaps through
        it: the exit is that bar's open, worse than the stop level, never
        the stop level itself.
    """
    op = df["open"].to_numpy()
    hi = df["high"].to_numpy()
    lo = df["low"].to_numpy()
    cl = df["close"].to_numpy()
    n = len(df)
    last = min(start + max_hold, n - 1)

    # Never simulate an unreachable structural target. If every target is
    # marked unreachable by risk.py, there is no valid TP path for this trade.
    live = [t for t in (tps or []) if t.get("reachable")]
    if not live:
        _debug_log(
            "[NO_REACHABLE_TARGETS]",
            tps
        )
        realised = [(1.0, cl[min(start + max_hold, n - 1)])]
        return realised, [], "TIMEOUT", min(start + max_hold, n - 1)
    splits = TP_SPLIT[:len(live)]
    if splits:
        splits = [s / sum(splits) for s in splits]

    risk = abs(entry - sl)
    cur_sl = sl
    remaining = 1.0
    realised, hit = [], []
    nxt = 0
    tp_px = [t["price"] for t in live]
    tp_name = [t["level"] for t in live]

    for j in range(start, last + 1):
        stopped = lo[j] <= cur_sl if side == "bull" else hi[j] >= cur_sl
        if stopped:
            # Gap-through-stop: opened beyond the stop, exit at the open.
            if side == "bull" and op[j] < cur_sl:
                exit_px = float(op[j])
            elif side == "bear" and op[j] > cur_sl:
                exit_px = float(op[j])
            else:
                exit_px = cur_sl
            realised.append((remaining, exit_px))
            return realised, hit, ("STOP" if not hit else "TRAILED_STOP"), j

        if j == start:
            # Fill bar: no TP credit (see INTRABAR RULE above).
            continue
        while nxt < len(tp_px):
            reached = hi[j] >= tp_px[nxt] if side == "bull" else lo[j] <= tp_px[nxt]
            if not reached:
                break
            frac = min(splits[nxt], remaining)
            realised.append((frac, tp_px[nxt]))
            remaining -= frac
            hit.append(tp_name[nxt])
            nxt += 1

            if manage and remaining > 1e-9:
                if len(hit) == 1:
                    # breakeven that actually breaks even: cover the round trip
                    pad = cost_r * risk
                    new_sl = entry + pad if side == "bull" else entry - pad
                elif len(hit) == 2:
                    new_sl = tp_px[0]
                else:
                    new_sl = cur_sl
                # a stop may only ever move toward price, never away
                cur_sl = max(cur_sl, new_sl) if side == "bull" \
                    else min(cur_sl, new_sl)

            if remaining <= 1e-9:
                return realised, hit, "TP_ALL", j

    if remaining > 0:
        realised.append((remaining, cl[last]))
    return realised, hit, ("TIMEOUT" if not hit else "PARTIAL"), last


def excursion(df, side, entry, sl, start, exit_i):
    """Maximum favourable and adverse excursion, in R, plus when each occurred.

    This is what separates "the exit is wrong" from "the entry is wrong". A
    timeout trade that reached 1.8R before drifting back says the targets or
    the trailing are at fault. A timeout trade whose best moment was 0.2R says
    the entry had no edge and no exit rule would have saved it.
    """
    hi = df["high"].to_numpy()
    lo = df["low"].to_numpy()
    risk = abs(entry - sl)
    if risk <= 0 or exit_i < start:
        return {}

    seg_hi = hi[start:exit_i + 1]
    seg_lo = lo[start:exit_i + 1]
    if side == "bull":
        fav, adv = seg_hi - entry, entry - seg_lo
    else:
        fav, adv = entry - seg_lo, seg_hi - entry

    i_f, i_a = int(np.argmax(fav)), int(np.argmax(adv))
    return {
        "mfe_r": round(float(fav[i_f] / risk), 3),
        "mae_r": round(float(adv[i_a] / risk), 3),
        "bars_to_mfe": i_f,
        "bars_to_mae": i_a,
    }


def pnl_inr(side, entry, legs, qty, usdt_inr, notional_inr, bars_held, tf_min,
            symbol=None, entry_maker=None, exit_maker=False):
    """Return gross/net INR using the same execution-cost model as sizing.

    When ``symbol`` is supplied, fee and slippage rates come from
    ``risk.get_symbol_costs`` — the same helper used by ``size_position``.
    ``symbol=None`` retains the legacy global-rate behaviour for external and
    older test callers; production backtest execution always supplies symbol.
    Funding remains a separate time-based charge.
    """
    gross = 0.0
    for frac, px in legs:
        move = (px - entry) if side == "bull" else (entry - px)
        gross += move * qty * frac * usdt_inr

    if symbol is None:
        # Backward compatibility for callers using the pre-symbol API.
        fee_rate = R.ROUND_TRIP_FEE
        slippage_rate = R.ROUND_TRIP_SLIP
    else:
        costs = R.get_symbol_costs(
            symbol, entry_maker=entry_maker, exit_maker=exit_maker
        )
        fee_rate = costs["fee_rate"]
        slippage_rate = costs["slippage_rate"]

    fees = notional_inr * fee_rate
    slip = notional_inr * slippage_rate
    funding = R.funding_cost_inr(notional_inr, bars_held, tf_min)
    return gross, gross - fees - slip - funding, fees, slip, funding


# ---------------------------------------------------------------------------
# ARMS
# ---------------------------------------------------------------------------
def _find_fill(df, side, level, start, cfg, setup=None):
    """Where and at what price the order actually executes.

    Returns (fill_index, fill_price) or (None, None).

    ENTRY MODELS
      next_open  (default) market order at the OPEN of signal_bar + 1. Always
                 fills, at a price nobody could have known when the signal
                 printed. This is the honest default.
      limit_ote  a resting limit at `level`, which must be TOUCHED by a bar
                 STRICTLY AFTER the signal bar. The signal bar is never
                 eligible: its range was already complete when the decision
                 was taken, so filling on it is look-ahead. Unfilled orders
                 expire after max_wait bars and are counted, not discarded.

    Either way the entry index is >= signal_i + 1, so no stop or target is ever
    evaluated on a bar the decision already saw.
    """
    if start >= len(df) - 1:
        return None, None

    # Setup deadline: min(expires_ts, dead_ts). `setup` must be the setup
    # object; a label string (the old call-site bug, where the "OB+FVG"
    # label was passed and expiry silently never applied) yields None.
    deadline = None
    for attr in ("expires_ts", "dead_ts"):
        val = getattr(setup, attr, None)
        if val is None:
            continue
        try:
            ts_val = pd.Timestamp(val)
        except Exception:
            continue
        if pd.isna(ts_val):
            continue
        # Normalise to naive UTC so tz-aware/naive mixes cannot raise
        # and silently disable the expiry check below.
        if ts_val.tzinfo is not None:
            ts_val = ts_val.tz_convert("UTC").tz_localize(None)
        deadline = ts_val if deadline is None else min(deadline, ts_val)

    if cfg.get("entry_model", "next_open") == "next_open":
        # Market fill at this bar's open: only while the setup is live.
        # A11 half-open: opening exactly at expiry/death is already dead.
        if deadline is not None:
            try:
                bar_ts = pd.Timestamp(df["ts"].iat[start])
                if bar_ts.tzinfo is not None:
                    bar_ts = bar_ts.tz_convert("UTC").tz_localize(None)
                if bar_ts >= deadline:
                    return None, None
            except Exception:
                pass
        return start, float(df["open"].iat[start])

    lows = df["low"].to_numpy()
    highs = df["high"].to_numpy()
    last = min(start + cfg["max_wait"], len(df) - 2)

    # The pending limit cannot outlive the 15M setup itself. This keeps the
    # longer retracement wait causal and aligned with live setup expiry/
    # mitigation rather than turning a historical POI into an indefinite order.
    # A11 half-open + A18 intrabar: the setup is live on
    # [confirmed_ts, min(expires_ts, dead_ts)). A limit touch inside a bar
    # cannot be timed from OHLC, so the last fillable bar is the last bar
    # that CLOSES at or before the deadline -- a bar straddling expiry
    # (opens before, closes after) cannot fill, because the touch may
    # have happened after expiry. Expiry exactly at a bar close still
    # allows that bar; expiry exactly at its open does not.
    if deadline is not None:
        try:
            ts_series = pd.to_datetime(df["ts"], errors="coerce", utc=True)
            ts_series = ts_series.dt.tz_localize(None)
            ts_arr = ts_series.to_numpy()
            diffs = ts_series.diff().dropna()
            step = diffs.median() if len(diffs) else pd.Timedelta(minutes=5)
            if not step or pd.isna(step) or step <= pd.Timedelta(0):
                step = pd.Timedelta(minutes=5)
            last_close_ok = np.datetime64(deadline - step)
            expiry_i = int(np.searchsorted(ts_arr, last_close_ok,
                                           side="right") - 1)
            last = min(last, expiry_i)
        except Exception:
            pass

    # LIVE/BACKTEST PARITY:
    # A resting forward limit is not kept alive indefinitely after price has
    # already run away from the planned POI. Live app.py cancels at a
    # configurable R distance and also cancels a near-miss that approaches
    # the POI but then rejects materially. Reproduce the same lifecycle from
    # OHLC bars so historical fills do not include trades live would cancel.
    try:
        stale_r = float(cfg.get("forward_stale_r", 0.0))
        near_r = float(cfg.get("forward_near_miss_r", 0.0))
        reject_r = float(cfg.get("forward_reject_r", 0.0))
    except (TypeError, ValueError):
        stale_r, near_r, reject_r = 3.0, 0.25, 0.75

    # The same stop distance used by the live helper defines 1R.
    # If the caller supplied an invalid level/SL, retain the old fill logic.
    sl = cfg.get("_forward_entry_sl")
    try:
        risk_dist = abs(float(level) - float(sl))
    except (TypeError, ValueError):
        risk_dist = 0.0

    if risk_dist > 0 and np.isfinite(risk_dist) and (
        stale_r > 0 or (near_r > 0 and reject_r > 0)
    ):
        approached = False
        for j in range(start, last + 1):
            lo = float(lows[j])
            hi = float(highs[j])

            # Exact touch wins: this is a real limit fill, so do not classify
            # the same bar as stale or rejected.
            if side == "bull" and lo <= level:
                return j, level
            if side == "bear" and hi >= level:
                return j, level

            if side == "bull":
                # Price moving upward away from a bullish entry.
                if hi >= level + stale_r * risk_dist:
                    return None, None
                if lo <= level + near_r * risk_dist:
                    approached = True
                if approached and hi >= level + reject_r * risk_dist:
                    return None, None
            else:
                # Price moving downward away from a bearish entry.
                if lo <= level - stale_r * risk_dist:
                    return None, None
                if hi >= level - near_r * risk_dist:
                    approached = True
                if approached and lo <= level - reject_r * risk_dist:
                    return None, None

        return None, None

    # Compatibility fallback when no stop distance is available.
    for j in range(start, last + 1):
        if side == "bull" and lows[j] <= level:
            return j, level
        if side == "bear" and highs[j] >= level:
            return j, level
    return None, None


def _open_trade(symbol, df, sig_i, side, level, stop_level, atr, cfg, tf_min,
                bias=None, setup=None, trigger=None, arm="",
                setup_ts=None, entry_reason="", flags=None,
                structure_targets=None, setup_obj=None,
                tp_r_multiples=None):
    """Place a resting limit at the close of sig_i, fill from sig_i+1 onward.

    Returns (trade_dict, reject_reason). trade_dict carries the full audit
    trail: what each timeframe said, when the order was placed, when it filled,
    when and why it closed.
    """
    direction = "BUY" if side == "bull" else "SELL"
    # stop_level already sits beyond the OB wick with its own padding, so no
    # second buffer here: doubling it silently widened every stop
    sl = stop_level
    if (side == "bull" and level <= sl) or (side == "bear" and level >= sl):
        return None, "entry on the wrong side of the stop"

    fill_cfg = dict(cfg)
    fill_cfg["_forward_entry_sl"] = stop_level
    # A18: pass the setup OBJECT (expiry/death), not the `setup` label
    # string -- the label made _find_fill's expiry check a silent no-op.
    fill_i, entry = _find_fill(df, side, level, sig_i + 1, fill_cfg,
                               setup=setup_obj)
    if fill_i is None:
        return None, "order never filled"
    if (side == "bull" and entry <= sl) or (side == "bear" and entry >= sl):
        return None, "filled beyond the stop"

    lim = (
        structure_targets[-1]
        if structure_targets
        else (entry + 6 * atr if side == "bull" else entry - 6 * atr)
    )
    _risk_pct = cfg.get("risk_pct")
    s = R.size_position(
        symbol, direction, entry, sl, atr=atr,
        structure_limit=lim, structure_targets=structure_targets,
        tp_r_ladder=cfg.get("tp_r_ladder"),
        max_risk_inr=(float(_risk_pct) * R.CAPITAL_INR
                      if _risk_pct else None),
    )
    if not s.ok:
        return None, s.reason

    if tp_r_multiples:
        # A17 like-for-like baseline geometry: replay the source trade's
        # reachable TP distances (in R, same count/order, hence the same
        # TP_SPLIT scale-out in simulate) in this trade's direction,
        # instead of the fixed R-ladder the strategy itself rarely gets
        # (it uses structural targets). Sizing/costs above are unchanged.
        dist = abs(entry - sl)
        s.tps = [{
            "level": f"TP{k + 1}",
            "price": round(entry + r * dist if side == "bull"
                           else entry - r * dist, 8),
            "r_multiple": round(float(r), 2),
            "reachable": True,
        } for k, r in enumerate(tp_r_multiples) if r and float(r) > 0]

    # LIVE/BACKTEST PARITY: live (services/live_signal.py) returns NO_TRADE with
    # blocker NO_REACHABLE_TARGETS when every TP is unreachable. The backtest used
    # to take the trade anyway and let simulate() close it at the max_hold close
    # as a TIMEOUT, so it counted trades live never takes. Refuse them here.
    if not any(t.get("reachable") for t in (s.tps or [])):
        return None, "no reachable take-profit target"

    # COST GATE — the backtest must refuse what live refuses.
    #
    # app.py has always computed tradeable = cost_in_r <= MAX_COST_IN_R and
    # shown it on the card, but the backtest only RECORDED cost_in_r and took
    # the trade anyway. So every result was averaged over trades the live
    # system would have flagged as untradeable.
    #
    # cost_in_r = round_trip_cost% / stop_distance%. Measured on real setups:
    # BTC 0.140/0.278 = 0.50 (half the risk gone to fees before the trade
    # moves), ETH 0.140/0.755 = 0.19. At 0.50, TP1 (1R) nets Rs.231 while the
    # stop costs Rs.700 — breakeven needs a 75% win rate.
    max_cost = float(cfg.get("max_cost_in_r", 0.75))
    if s.cost_in_r > max_cost:
        _debug_log(
            "[COST_GATE_REJECT]",
            symbol,
            "cost=", round(s.cost_in_r, 3),
            "limit=", max_cost
        )
        return None, "cost above max_cost_in_r limit"


    legs, hit, outcome, ex = simulate(df, side, entry, sl, s.tps, fill_i,
                                      cfg["max_hold"],
                                      manage=cfg.get("manage_stop", True),
                                      cost_r=s.cost_in_r)
    held = ex - fill_i
    gross, net, fees, slip, fund = pnl_inr(
        side, entry, legs, s.qty, R.USDT_INR, s.notional_inr, held, tf_min,
        symbol=symbol,
    )

    reason = {"STOP": "stop hit", "TP_ALL": "all reachable targets hit",
              "PARTIAL": "partial targets then time stop",
              "TIMEOUT": "time stop, no target reached"}.get(outcome, outcome)

    return {
        "arm": arm, "symbol": symbol,
        "signal_ts": str(df["ts"].iat[sig_i]),
        "entry_ts": str(df["ts"].iat[fill_i]),
        "exit_ts": str(df["ts"].iat[ex]),
        "bars_to_fill": fill_i - sig_i,
        "bias_1h": bias, "setup_15m": setup, "trigger_5m": trigger,
        "flags": dict(flags or {}),
        "score": (
            (2 if (flags or {}).get("htf_1h_bias") else 0)
            + (2 if (flags or {}).get("structure_15m") else 0)
            + (2 if (flags or {}).get("liquidity_sweep") else 0)
            + (1 if (flags or {}).get("ob_fvg_15m") else 0)
            + (1 if (flags or {}).get("imbalance") else 0)
            + (2 if (flags or {}).get("confirmation_5m") else 0)
        ),
        "side": direction,
        "signal_level": round(level, 8),
        "actual_entry": round(entry, 8),
        "entry_model": cfg.get("entry_model", "next_open"),
        "entry_slippage_px": round(entry - level, 8),
        "entry": round(entry, 8), "sl": round(sl, 8),
        "setup_confirmed_ts": (str(setup_ts[0]) if setup_ts else None),
        "setup_expires_ts": (str(setup_ts[1]) if setup_ts else None),
        "entry_reason": entry_reason,
        "exit_reason": reason, "outcome": outcome, "tp_hit": hit,
        "targets": [{"level": t["level"], "price": t["price"],
                     "r": t["r_multiple"], "reachable": t["reachable"]}
                    for t in s.tps],
        "qty": s.qty, "notional_inr": round(s.notional_inr, 0),
        "leverage_used": s.leverage_used, "leverage_allowed": s.leverage_allowed,
        "risk_inr": round(s.risk_inr, 0), "cost_in_r": round(s.cost_in_r, 3),
        "gross_inr": round(gross, 0), "net_inr": round(net, 0),
        "fees_inr": round(fees, 0), "slippage_inr": round(slip, 0),
        "funding_inr": round(fund, 2),
        "bars_held": held,
        **excursion(df, side, entry, sl, fill_i, ex),
        "i": sig_i, "fill_i": fill_i, "exit_i": ex,
    }, None


def run_arm(symbol, df5, ctx, arm, cfg, lo_i, hi_i, rng=None, matched=None):
    """arm: 'random' | 'smc' | 'smc_mtf' | 'matched_random'.

    All arms share _open_trade, so entry timing, fill rules, sizing, costs and
    exits are identical. Only the decision of WHEN and WHICH SIDE differs.

    matched_random replays a given trade list at the SAME signal bars with the
    SAME stop distances and a coin-flipped side. That is the fair null: it
    isolates whether the setup picks direction and timing better than chance,
    rather than comparing against trades taken at unrelated moments.
    """
    atr = _atr(df5, 14).to_numpy()
    ts_all = mtf._ts(df5["ts"])
    tf_min = 5
    trades, rejected = [], {}
    # ONE ENTRY PER SETUP. active_setups_at() returns the same live zone on
    # every 5M bar until it expires, so decide() answers OK repeatedly for one
    # setup at one entry level. SMC enters an order block once, on the retest.
    traded_setups = set()
    busy_until = -1
    open_until = {"bull": -1, "bear": -1}     # mode B
    open_slots = []                            # mode C/D: list of exit indices
    # FIX 12: where trades disappear, counted rather than guessed at
    busy_side = {}
    gates = {"total_5m_bars": 0, "bars_with_atr": 0, "bars_not_busy": 0,
             "valid_1h_bias": 0, "matching_15m_setup": 0,
             "quality_5m_pass": 0,
             "matching_5m_trigger": 0, "required_gates_pass": 0,
             "entry_level_touched": 0, "entry_level_touched_applies": False,
             "signals_generated": 0, "entries_filled": 0,
             "rejected_by_sizing": 0, "expired_setup": 0,
             "rejected_by_cost_gate": 0,
             "duplicate_signal_rejected": 0, "order_never_filled": 0}

    def _rej(why):
        rejected[why] = rejected.get(why, 0) + 1

    if arm == "matched_random":
        # Apply the SAME position-management constraint as the source strategy.
        # The side is randomized, but the opportunity timestamp and stop width
        # remain matched.  This prevents the null from holding overlapping
        # positions that the strategy's own position_mode would reject.
        matched_busy_until = -1
        matched_open_until = {"bull": -1, "bear": -1}
        matched_open_slots = []

        for t in sorted(matched or [], key=lambda x: x["i"]):
            i = t["i"]
            if not np.isfinite(atr[i]) or atr[i] <= 0:
                continue

            side = "bull" if rng.random() < 0.5 else "bear"
            mode = cfg.get("position_mode", "C")

            if mode == "A":
                blocked = i <= matched_busy_until
            elif mode == "B":
                blocked = i <= matched_open_until.get(side, -1)
            else:
                matched_open_slots = [
                    x for x in matched_open_slots if x >= i
                ]
                blocked = (
                    len(matched_open_slots)
                    >= cfg.get("max_concurrent", 2)
                )

            if blocked:
                _rej("matched position overlap")
                continue

            level = t["entry"]
            dist = abs(t["entry"] - t["sl"])
            stop = level - dist if side == "bull" else level + dist
            # A17: same exit geometry as the source trade -- its reachable
            # TP R-multiples, count and scale-out -- in the flipped
            # direction. Previously matched trades silently got the fixed
            # 1.5/2/3R ladder while the strategy got structural targets.
            tp_rs = [tgt["r"] for tgt in (t.get("targets") or [])
                     if tgt.get("reachable") and tgt.get("r")]

            tr, why = _open_trade(
                symbol, df5, i, side, level, stop, atr[i], cfg,
                tf_min, bias="RANDOM", setup="matched",
                trigger="coin flip", arm=arm,
                tp_r_multiples=tp_rs or None,
            )
            if tr:
                trades.append(tr)
                if mode == "A":
                    matched_busy_until = tr["exit_i"]
                elif mode == "B":
                    matched_open_until[side] = tr["exit_i"]
                else:
                    matched_open_slots.append(tr["exit_i"])
            else:
                _rej(why)

        return trades, rejected

    if arm == "random":
        idxs = sorted(rng.integers(lo_i, hi_i, cfg["n_random"]).tolist())
        for i in idxs:
            if i <= busy_until or not np.isfinite(atr[i]) or atr[i] <= 0:
                continue
            if not _in_session(ts_all.iat[i]):
                continue
            side = "bull" if rng.random() < 0.5 else "bear"
            level = float(df5["close"].iat[i])
            dist = cfg["rand_sl_atr"] * atr[i]
            stop = level - dist if side == "bull" else level + dist
            tr, why = _open_trade(symbol, df5, i, side, level, stop, atr[i], cfg,
                                  tf_min, bias="RANDOM", setup="none",
                                  trigger="coin flip", arm=arm,
                                  tp_r_multiples=cfg.get(
                                      "random_tp_r_multiples"))
            if tr:
                trades.append(tr)
                busy_until = tr["exit_i"]
            else:
                _rej(why)
        return trades, rejected

    for i in range(lo_i, hi_i):
        gates["total_5m_bars"] += 1
        if not np.isfinite(atr[i]) or atr[i] <= 0:
            continue
        gates["bars_with_atr"] += 1

        ts = ts_all.iat[i]
        bias_here = ctx["bias"][i]
        has_bias = bias_here in ("BULLISH", "BEARISH")
        if has_bias:
            gates["valid_1h_bias"] += 1
        want = "bull" if bias_here == "BULLISH" else \
               "bear" if bias_here == "BEARISH" else None
        live_now = mtf.active_setups_at(ctx["setups"], ts, want)
        if live_now:
            gates["matching_15m_setup"] += 1
        elif has_bias and mtf.active_setups_at(ctx["setups"], ts):
            gates["expired_setup"] += 1
        # A15: funnel mirrors decide() gates — bias -> live same-side 15M
        # setup -> 5M quality. The 5M trigger is informational only
        # (decide() ignores it) and counts direction-matched triggers
        # only; it must not gate required_gates_pass.
        has_trig = ctx["trigger"][i] == want and want is not None
        if has_trig:
            gates["matching_5m_trigger"] += 1
        _pp = ctx.get("params") or {}
        quality_pass = bool(ctx["quality"][i]) or (
            bool(_pp.get("trigger_or_quality")) and has_trig)
        if has_bias and live_now and quality_pass:
            gates["quality_5m_pass"] += 1
            gates["required_gates_pass"] += 1
            # Only meaningful under a limit entry model. With next_open the
            # order fills at the following bar's open regardless of whether
            # price touched the level, so a touch counter reported a constant
            # zero and looked like a bug. It is now flagged not-applicable.
            if cfg.get("entry_model") == "limit_ote":
                gates["entry_level_touched_applies"] = True
                lv = live_now[0].entry_level
                touched = (df5["low"].iat[i] <= lv) if want == "bull" \
                    else (df5["high"].iat[i] >= lv)
                if touched:
                    gates["entry_level_touched"] += 1

        mode = cfg.get("position_mode", "C")
        want_side = want or "bull"
        if mode == "A":
            blocked = i <= busy_until
        elif mode == "B":
            blocked = i <= open_until.get(want_side, -1)
        else:                                   # C and D
            open_slots = [x for x in open_slots if x >= i]
            blocked = len(open_slots) >= cfg.get("max_concurrent", 2)
        if blocked:
            if has_bias and live_now and quality_pass:
                gates["duplicate_signal_rejected"] += 1
            continue
        gates["bars_not_busy"] += 1
        if not _in_session(ts):
            continue

        if arm == "smc_mtf":
            action, s, side, level, why = mtf.decide(
                ctx["bias"][i], ctx["trigger"][i], ctx["setups"], ts,
                quality=ctx["quality"][i], regime=ctx["regime"][i],
                p=ctx.get("params"))
            if action == "NO_TRADE":
                continue
            gates["signals_generated"] += 1
            bias_s, setup_s, trig_s = ctx["bias"][i], \
                ("OB+FVG" if s.has_fvg else "OB"), ctx["trigger"][i]
            reason_s = f"1H {bias_s} + 15M {setup_s} after confirmed BOS + 5M RSI/volume {trig_s}"
        else:  # smc: 15M setup only, no 1H bias gate and no 5M trigger gate
            live = mtf.active_setups_at(ctx["setups"], ts)
            if not live:
                continue
            s = live[0]
            side = s.side
            level = s.entry_level
            gates["signals_generated"] += 1
            bias_s, setup_s, trig_s = "ignored", \
                ("OB+FVG" if s.has_fvg else "OB"), "ignored"
            reason_s = f"15M {setup_s} only, 1H and 5M gates bypassed"

        # A14: stable identity (OB event + zone + entry), not confirmed_ts,
        # so the same setup re-armed by a second BOS is not re-traded.
        setup_key = mtf.setup_identity(s)
        if setup_key in traded_setups:
            gates["duplicate_signal_rejected"] += 1
            _rej("setup already traded once")
            continue

        structure_targets = mtf.structure_targets_at(
            ctx.get("df15"),
            ctx.get("swings_15m", []),
            ts,
            side,
            level,
            max_targets=3,
        )

        tr, why = _open_trade(symbol, df5, i, side, level, s.stop_level, atr[i],
                              cfg, tf_min, bias=bias_s, setup=setup_s,
                              trigger=trig_s, arm=arm,
                              setup_ts=(s.confirmed_ts, s.expires_ts),
                              entry_reason=reason_s,
                              flags={
                                  "htf_1h_bias": bias_s in ("BULLISH", "BEARISH"),
                                  "structure_15m": True,
                                  "liquidity_sweep": bool(s.swept),
                                  "ob_fvg_15m": bool(s.has_fvg),
                                  "imbalance": bool(s.imbalance),
                                  "confirmation_5m": bool(arm == "smc_mtf"),
                              },
                              structure_targets=structure_targets,
                              setup_obj=s)
        if tr:
            # marked only on a real fill, so a sizing rejection does not
            # burn the setup
            traded_setups.add(setup_key)
            gates["entries_filled"] += 1
            trades.append(tr)

            if mode == "A":
                busy_until = tr["exit_i"]
            elif mode == "B":
                # WAS: mode == "c". Lowercase, so it never matched. The
                # blocking test above reads open_until, which therefore stayed
                # at -1 forever and blocked nothing. Under the default
                # position_mode "B" the engine opened a fresh position on
                # every bar while one was already running: 3043 SMC trades on
                # ETH where 87 distinct opportunities existed. Those were not
                # independent observations, so no verdict built on them meant
                # anything.
                open_until[side] = tr["exit_i"]
            else:  # C / D
                open_slots.append(tr["exit_i"])
        else:
            _rej(why)
            if why and why.startswith("cost above"):
                gates["rejected_by_cost_gate"] += 1
            elif why and "fill" in why:
                gates["order_never_filled"] += 1
            elif why:
                gates["rejected_by_sizing"] += 1

    rejected["_gates"] = gates
    return trades, rejected


def _in_session(ts):
    if SESSION_HOURS is None:
        return True
    lo, hi = SESSION_HOURS
    return lo <= ts.hour < hi


def _atr(df, period=14):
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()


def _match_stop_atr(df5, src_trades, fallback):
    """Give the RANDOM arm the same stop WIDTH the strategy actually uses.

    A fixed rand_sl_atr of 1.0 was not a neutral control. SMC stops sit beyond
    the order-block wick and measured 9.35x ATR median on BTC; the random arm
    was handed stops nine times tighter. Since cost_in_r is round-trip cost
    divided by stop distance, every random entry blew through max_cost_in_r
    and was rejected: 400 attempts, 0 trades, in every run to date. The
    control arm was not losing, it was absent.

    Matching the median stop multiple makes the two arms comparable on cost
    and leaves entry timing as the only difference, which is the whole point.
    """
    if not src_trades:
        return fallback
    atr = _atr(df5, 14).to_numpy()
    mult = [abs(t["entry"] - t["sl"]) / atr[t["i"]]
            for t in src_trades
            if np.isfinite(atr[t["i"]]) and atr[t["i"]] > 0]
    return float(np.median(mult)) if mult else fallback


# ---------------------------------------------------------------------------
# METRICS
# ---------------------------------------------------------------------------
def metrics(trades, label):
    if not trades:
        return {"arm": label, "trades": 0, "note": "no trades"}
    net = np.array([t["net_inr"] for t in trades])
    gross = np.array([t["gross_inr"] for t in trades])
    wins, losses = net[net > 0], net[net <= 0]

    eq = np.cumsum(net)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))
    dd = float((peak[1:] - eq).max())

    longs = [t for t in trades if t["side"] == "BUY"]
    shorts = [t for t in trades if t["side"] == "SELL"]

    def _side(ts_):
        if not ts_:
            return {"trades": 0}
        a = np.array([t["net_inr"] for t in ts_])
        return {"trades": len(a), "win_pct": round(float((a > 0).mean() * 100), 1),
                "net_inr": round(float(a.sum()), 0)}

    gp, gl = float(wins.sum()), float(abs(losses.sum()))
    return {
        "arm": label,
        "trades": len(net),
        "win_rate_pct": round(float((net > 0).mean() * 100), 1),
        "avg_win_inr": round(float(wins.mean()), 0) if wins.size else 0.0,
        "avg_loss_inr": round(float(losses.mean()), 0) if losses.size else 0.0,
        "profit_factor": round(gp / gl, 2) if gl > 0 else None,
        "expectancy_inr": round(float(net.mean()), 1),
        "gross_pnl_inr": round(float(gross.sum()), 0),
        "net_pnl_inr": round(float(net.sum()), 0),
        "max_drawdown_inr": round(dd, 0),
        "fees_paid_inr": round(sum(t["fees_inr"] for t in trades), 0),
        "slippage_inr": round(sum(t["slippage_inr"] for t in trades), 0),
        "funding_inr": round(sum(t["funding_inr"] for t in trades), 0),
        "median_cost_in_r": round(float(np.median([t["cost_in_r"] for t in trades])), 3),
        "tp1_hit": sum(1 for t in trades if "TP1" in t["tp_hit"]),
        "tp2_hit": sum(1 for t in trades if "TP2" in t["tp_hit"]),
        "tp3_hit": sum(1 for t in trades if "TP3" in t["tp_hit"]),
        "stopped": sum(1 for t in trades if t["outcome"] == "STOP"),
        "timeouts": sum(1 for t in trades if t["outcome"] == "TIMEOUT"),
        "avg_bars_to_fill": round(float(np.mean([t["bars_to_fill"] for t in trades])), 1),
        "long": _side(longs), "short": _side(shorts),
    }


# ---------------------------------------------------------------------------
# ORCHESTRATION
# ---------------------------------------------------------------------------
# spec section 29: a thousand paths, not twenty. With 20 seeds the standard
# error on the random mean is large enough that a real difference and a lucky
# draw look the same.
RANDOM_SEEDS = list(range(11, 11 + 1000))

DEFAULT_CFG = {"max_hold": 60, "rand_sl_atr": 1.0, "n_random": 400,
               "wf_seeds": 10,
               "entry_model": "limit_ote",   # was "next_open": ignored the OB
                                              # level entirely and filled at
                                              # the next bar's market open,
                                              # with SL still pinned to the
                                              # zone wick -- risk/reward had
                                              # no relation to the zone depth
               # Keep a valid POI armed for the full 15M setup lifetime: 96x15M = 288x5M.
               "max_wait": 288,
               "forward_stale_r": 0.0,
               "forward_near_miss_r": 0.0,
               "forward_reject_r": 0.0,
               "manage_stop": True, # breakeven after TP1, TP1 after TP2
               "matched_seeds": 200,
               "bootstrap_n": 5000,
               "cooldown_bars": 3,
               # TASK 5. On real ETH data 35 of 40 aligned bars were discarded
               # only because a position was already open, so the constraint
               # that decides trade count is position management, not the
               # filters. These modes make that testable instead of assumed.
               #   A  one position at a time            (current behaviour)
               #   B  one position per direction
               #   C  up to max_concurrent independent positions
               #   D  replace a losing-so-far position if a stronger setup
               #      appears (requires score_margin improvement)
               "max_cost_in_r": float(__import__("os").environ.get("MAX_COST_IN_R", 0.75)),
               "position_mode": "B",
               "max_concurrent": 2,
               "replace_score_margin": 2,
               "min_trades": 30,    # below this the verdict is INSUFFICIENT SAMPLE
               "log_trades": 150,   # trades returned in the audit log
               "is_frac": 0.60, "wf_folds": 4, "seed": 42}


def full_report(symbol, df5, df15, df1h, cfg=None, params=None,
                profile=None):
    started_at = time.perf_counter()
    cfg = {**DEFAULT_CFG, **(cfg or {})}
    # Profile selectable (strict | paper_measurable); default is the
    # STRATEGY_PROFILE env / paper_measurable dashboard default.
    params = params or mtf.profile_params(profile)
    cfg.setdefault("tp_r_ladder", params.get("tp_r_ladder"))
    cfg.setdefault("risk_pct", params.get("risk_pct"))
    rng = np.random.default_rng(cfg["seed"])

    n = len(df5)
    warm = 100
    split = int(n * cfg["is_frac"])

    # Calibration is a trailing rolling quantile computed per bar, so there is
    # no split to get wrong and live computes the identical number.
    t0 = time.perf_counter()
    ctx = mtf.build_context(df5, df15, df1h, params)
    context_seconds = round(time.perf_counter() - t0, 3)
    ts = mtf._ts(df5["ts"])
    out = {"symbol": symbol, "bars_5m": n,
           "split": {
               "is_start": str(ts.iat[warm]), "is_end": str(ts.iat[split - 1]),
               "oos_start": str(ts.iat[split]), "oos_end": str(ts.iat[n - 1]),
               "is_bars": split - warm, "oos_bars": n - split,
               "is_frac": cfg["is_frac"], "warmup_bars": warm,
               "note": "strict chronological split, never shuffled",
           },
           "in_sample_bars": split - warm, "out_of_sample_bars": n - split,
           "costs": R.cost_summary(), "params": params,
           "strategy_profile": params.get("strategy_profile"),
           "profile_label": (mtf.PROFILE_LABEL
                             if params.get("paper_only") else "STRICT PROFILE")}
    log, gate_report = [], {}
    timing_detail = {
        "arms": {},
        "matched_baseline": {},
        "walk_forward_seconds": None,
        "sensitivity_seconds": None,
        "timeout_analysis_seconds": None,
        "funnel_seconds": None,
        "verdict_seconds": None,
    }

    for name, lo, hi in [
        ("in_sample", warm, split),
        # run_arm() uses an EXCLUSIVE hi_i boundary, so n includes the
        # final available 5M bar in OOS.
        ("out_of_sample", split, n),
    ]:
        arms, by_arm = [], {}

        rand_sl_atr_matched = cfg["rand_sl_atr"]
        rand_tp_rs = None
        for arm in ("smc_mtf", "smc", "random"):
            arm_started_at = time.perf_counter()

            tr, rej = run_arm(
                symbol, df5, ctx, arm,
                    ({**cfg, "rand_sl_atr": rand_sl_atr_matched,
                      "random_tp_r_multiples": rand_tp_rs}
                     if arm == "random" else cfg),
                    lo, hi,
                rng=np.random.default_rng(cfg["seed"])
            )

            arm_seconds = round(time.perf_counter() - arm_started_at, 3)

            timing_detail["arms"][f"{name}_{arm}"] = {
                "seconds": arm_seconds,
                "trades": len(tr),
            }

            by_arm[arm] = tr
            if arm == "smc_mtf":
                rand_sl_atr_matched = _match_stop_atr(
                    df5, tr, cfg["rand_sl_atr"])
                # A17: unmatched RANDOM also gets the strategy's exit
                # geometry (median reachable TP R per target index),
                # not just its stop width.
                rand_tp_rs = _median_tp_r_multiples(tr)

            g = rej.pop("_gates", None)
            if g and arm == "smc_mtf":
                gate_report[name] = g

            m = metrics(tr, arm.upper())
            m["rejected"] = rej
            m["rejected_by_sizing"] = sum(
                v for k, v in rej.items()
                if k != "_gates" and (
                    "size" in k
                    or "notional" in k
                    or "risk" in k
                    or "minimum" in k
                )
            )
            arms.append(m)

        for base in ("smc_mtf", "smc"):
            baseline_started_at = time.perf_counter()

            mb = matched_baseline(
                symbol,
                df5,
                ctx,
                cfg,
                by_arm.get(base) or [],
            )

            baseline_seconds = round(
                time.perf_counter() - baseline_started_at,
                3,
            )

            timing_detail["matched_baseline"][
                f"{name}_{base}"
            ] = {
                "seconds": baseline_seconds,
            }

            if mb:
                mb["arm"] = f"MATCHED_RANDOM_vs_{base.upper()}"
                arms.append(mb)

        if name == "out_of_sample":
            for arm in ("smc_mtf", "smc", "random"):
                log.extend(by_arm.get(arm) or [])

        out[name] = arms

    log.sort(key=lambda t: t["signal_ts"])
    out["gate_counters"] = gate_report
    out["trade_log"] = log
    out["trade_log_total"] = len(log)

    wf_started_at = time.perf_counter()
    out["walk_forward"] = _walk_forward(
        symbol, df5, ctx, cfg, warm, n
    )
    timing_detail["walk_forward_seconds"] = round(
        time.perf_counter() - wf_started_at, 3
    )
    # A17: sensitivity/selection runs on the IN-SAMPLE slice ONLY, on
    # frames truncated at the split so no OOS bar can influence a fill,
    # exit or context either. Scoring variants on OOS turns the test set
    # into a second training set; OOS is touched exactly once, by the
    # verdict arms above. (This reverses the old "FIX C" OOS-only
    # sensitivity, which was selection on the test set.)
    is5, is15, is1h = _in_sample_frames(df5, df15, df1h, split)
    sensitivity_started_at = time.perf_counter()
    out["sensitivity"] = _sensitivity(
        symbol,
        is5,
        is15,
        is1h,
        cfg,
        params,
        warm,
        split,
    )
    timing_detail["sensitivity_seconds"] = round(
        time.perf_counter() - sensitivity_started_at, 3
    )

    # A/B test for structure confirmation and retest: selection, so
    # in-sample only, on the same truncated frames.
    out["structure_retest_ab"] = _structure_retest_ab(
        symbol, is5, is15, is1h, cfg, params, warm, split)

    timeout_started_at = time.perf_counter()
    out["timeout_analysis"] = _timeout_analysis(log)
    timing_detail["timeout_analysis_seconds"] = round(
        time.perf_counter() - timeout_started_at, 3
    )

    funnel_started_at = time.perf_counter()
    out["signal_funnel"] = _funnel(gate_report)
    timing_detail["funnel_seconds"] = round(
        time.perf_counter() - funnel_started_at, 3
    )

    out["min_trades"] = cfg["min_trades"]

    verdict_started_at = time.perf_counter()
    out["verdict"] = _verdict(out)
    timing_detail["verdict_seconds"] = round(
        time.perf_counter() - verdict_started_at, 3
    )

    out["timing"] = {
        "context_seconds": context_seconds,
        "detail": timing_detail,
        "total_seconds": round(
            time.perf_counter() - started_at,
            3,
        ),
    } 

    return out


def _median_tp_r_multiples(trades):
    """Median reachable TP distance (R) per target index, or None."""
    by_idx = {}
    for t in trades or []:
        rs = [tgt["r"] for tgt in (t.get("targets") or [])
              if tgt.get("reachable") and tgt.get("r")]
        for k, r in enumerate(rs):
            by_idx.setdefault(k, []).append(float(r))
    if not by_idx:
        return None
    return [round(float(np.median(by_idx[k])), 4)
            for k in sorted(by_idx)]


def _in_sample_frames(df5, df15, df1h, split):
    """Frames containing only bars that CLOSE at or before the split.

    A17: sensitivity/selection must never see OOS data -- not via a
    signal bar, a fill/exit extending past the split, or a 15M/1H bar
    whose OHLC aggregates OOS 5M bars. df5 is cut at `split`; the
    higher timeframes keep only bars closing by the first OOS bar open.
    """
    is5 = df5.iloc[:split].reset_index(drop=True)
    try:
        split_ts = pd.Timestamp(pd.to_datetime(df5["ts"]).iat[split])
    except Exception:
        return is5, df15, df1h

    def _closed_by(df):
        try:
            ts = pd.to_datetime(df["ts"], errors="coerce")
            diffs = ts.diff().dropna()
            step = diffs.median() if len(diffs) else pd.Timedelta(0)
            keep = (ts + step) <= split_ts
            return df.loc[keep].reset_index(drop=True)
        except Exception:
            return df

    return is5, _closed_by(df15), _closed_by(df1h)


def matched_baseline(symbol, df5, ctx, cfg, src_trades, seeds=None):
    """FIX 3. The fair null: same signal bars, same stop distances, same
    sizing, costs, session filter, max_hold and no-overlap rule as the arm it
    is matched to. Only the SIDE is randomised.

    Run across many seeds so a single lucky or unlucky path cannot decide the
    verdict. Returns the full distribution, not one number.

    The old baseline drew 400 entries at unrelated moments while SMC_MTF had
    three. That is not a control, it is a different experiment.
    """
    seeds = seeds or RANDOM_SEEDS[:cfg.get("matched_seeds", 200)]
    if not src_trades:
        return None
    strat_exp = metrics(src_trades, "src").get("expectancy_inr")

    exps, nets, wins, counts = [], [], [], []
    for sd in seeds:
        mt, _ = run_arm(symbol, df5, ctx, "matched_random", cfg, 0, 0,
                        rng=np.random.default_rng(sd), matched=src_trades)
        m = metrics(mt, "matched")
        if not m.get("trades"):
            continue
        exps.append(m["expectancy_inr"])
        nets.append(m["net_pnl_inr"])
        wins.append(m["win_rate_pct"])
        counts.append(m["trades"])

    if not exps:
        return None
    exps = np.array(exps, dtype=float)
    return {
        "arm": "MATCHED_RANDOM",
        "seeds_used": len(exps),
        "trades": int(np.mean(counts)),
        "source_trades": len(src_trades),
        "win_rate_pct": round(float(np.mean(wins)), 1),
        "random_mean_expectancy": round(float(exps.mean()), 1),
        "random_median_expectancy": round(float(np.median(exps)), 1),
        "random_std_expectancy": round(float(exps.std(ddof=1)) if exps.size > 1 else 0.0, 1),
        "random_p5_expectancy": round(float(np.percentile(exps, 5)), 1),
        "random_p95_expectancy": round(float(np.percentile(exps, 95)), 1),
        "pct_random_paths_beating_strategy": (
            round(float((exps >= strat_exp).mean() * 100), 1)
            if strat_exp is not None else None),
        "random_mean_net_pnl": round(float(np.mean(nets)), 0),
        "expectancy_inr": round(float(exps.mean()), 1),
        "net_pnl_inr": round(float(np.mean(nets)), 0),
    }


def _walk_forward(symbol, df5, ctx, cfg, warm, n):
    """Anchored walk-forward.

    Each fold tests a later unseen slice. Every test slice has a real
    historical period before it, so fold 1 no longer has train_bars=0.

    Parameters are identical in every fold. Nothing is refitted; calibration
    is a trailing rolling window, so each later fold simply has more history
    behind it.
    """
    folds = cfg["wf_folds"]
    ts = mtf._ts(df5["ts"])

    if folds <= 0 or n <= warm:
        return {
            "folds": [],
            "folds_beating_random": 0,
            "folds_scored": 0,
            "total_folds": 0,
        }

    # Reserve an initial historical window before the first test fold.
    # This prevents the invalid situation where fold 1 has zero training bars.
    available = n - warm

    # Keep approximately equal test windows while ensuring that the first
    # fold has genuine history before it.
    initial_train = max(warm, warm + available // (folds + 1))
    test_start = initial_train

    remaining = n - test_start
    test_size = max(1, remaining // folds)

    res, beat = [], 0

    for k in range(folds):
        lo = test_start + k * test_size

        if k == folds - 1:
            hi = n
        else:
            hi = min(n, test_start + (k + 1) * test_size)

        if lo >= n or hi <= lo:
            continue

        tr, _ = run_arm(
            symbol,
            df5,
            ctx,
            "smc_mtf",
            cfg,
            lo,
            hi,
            rng=np.random.default_rng(cfg["seed"] + k),
        )

        m = metrics(tr, "smc_mtf")

        sm, _ = run_arm(
            symbol,
            df5,
            ctx,
            "smc",
            cfg,
            lo,
            hi,
            rng=np.random.default_rng(cfg["seed"] + k),
        )

        msm = metrics(sm, "smc")

        base = matched_baseline(
            symbol,
            df5,
            ctx,
            cfg,
            tr,
            seeds=RANDOM_SEEDS[:cfg.get("wf_seeds", 10)],
        )

        row = {
            "fold": k + 1,
            "period_start": str(ts.iat[lo]),
            "period_end": str(ts.iat[hi - 1]),
            "train_bars": lo - warm,
            "test_bars": hi - lo,

            "smc_mtf_trades": m.get("trades", 0),
            "smc_mtf_expectancy_inr": m.get("expectancy_inr"),

            "smc_trades": msm.get("trades", 0),
            "smc_expectancy_inr": msm.get("expectancy_inr"),

            "random_mean_expectancy": (
                base["random_mean_expectancy"] if base else None
            ),
            "random_median_expectancy": (
                base["random_median_expectancy"] if base else None
            ),
            "random_std_expectancy": (
                base["random_std_expectancy"] if base else None
            ),
            "random_runs": (
                base["seeds_used"] if base else None
            ),
        }

        if base and m.get("expectancy_inr") is not None:
            row["difference_inr"] = round(
                m["expectancy_inr"] - base["random_mean_expectancy"],
                1,
            )
            row["beat_random"] = bool(row["difference_inr"] > 0)
            beat += int(row["beat_random"])
        else:
            row["difference_inr"] = None
            row["beat_random"] = None

        res.append(row)

    scored = sum(
        1 for r in res
        if r["beat_random"] is not None
    )

    return {
        "folds": res,
        "folds_beating_random": beat,
        "folds_scored": scored,
        "total_folds": folds,
    }

def _structure_retest_ab(
    symbol,
    df5,
    df15,
    df1h,
    cfg,
    params,
    lo,
    hi,
):
    """In-sample A/B test for structure confirmation and retest (A17).

    BASE is the current strategy configuration. Each variant changes only
    structure-confirmation and/or retest. No source parameters are mutated.
    All variants use exactly the same IN-SAMPLE window [lo, hi) and
    execution engine; callers pass frames truncated at the split, so
    selection here can never touch OOS bars.
    """

    variants = [
        ("BASE", False, False),
        ("STRUCTURE_ON", True, False),
        ("RETEST_ON", False, True),
        ("STRUCTURE_RETEST_ON", True, True),
    ]

    rows = []

    for name, structure, retest in variants:
        p = {
            **params,
            "require_structure_confirmation": structure,
            "require_retest": retest,
        }

        try:
            ctx = mtf.build_context(
                df5,
                df15,
                df1h,
                p,
            )

            tr, rej = run_arm(
                symbol,
                df5,
                ctx,
                "smc_mtf",
                cfg,
                lo,
                hi,
                rng=np.random.default_rng(cfg["seed"]),
            )

            m = metrics(tr, "smc_mtf")

            rows.append({
                "test": name,
                "structure_confirmation": structure,
                "retest": retest,
                "trades": m.get("trades", 0),
                "win_rate_pct": m.get("win_rate_pct"),
                "profit_factor": m.get("profit_factor"),
                "expectancy_inr": m.get("expectancy_inr", 0),
                "net_pnl_inr": m.get("net_pnl_inr", 0),
                "max_drawdown_inr": m.get("max_drawdown_inr"),
                "timeouts": m.get("timeouts", 0),
                "stopped": m.get("stopped", 0),
                "tp1_hit": m.get("tp1_hit", 0),
                "tp2_hit": m.get("tp2_hit", 0),
                "tp3_hit": m.get("tp3_hit", 0),
            })

        except Exception as e:
            rows.append({
                "test": name,
                "structure_confirmation": structure,
                "retest": retest,
                "error": str(e),
            })

    return {
        "tests": rows,
        "slice": "in_sample",
        "in_sample_only": True,
        "note": (
            "In-sample A/B test (A17): variant selection is never scored "
            "on out-of-sample bars. Only structure confirmation and "
            "retest flags change; all other strategy parameters remain "
            "unchanged."
        ),
    }


def _sensitivity(symbol, df5, df15, df1h, cfg, params, lo, hi):
    """Nudge one parameter at a time, IN SAMPLE ONLY (A17).

    Each parameter is tested independently while all other parameters remain
    fixed. The test uses ONLY the in-sample window [lo, hi); callers pass
    frames truncated at the IS/OOS split. Scoring nudges on OOS and then
    judging fragility from them is selection on the test set, so OOS is
    never touched here.

    Important:
      - run_arm() uses an exclusive hi_i boundary, so `hi` is the split
        index itself.
      - Parameters that are not actually consumed by the engine are excluded.
      - Zero-trade runs are reported separately and are NOT counted as
        profitable or losing runs.
    """

    # These parameters are genuinely consumed by mtf_engine.
    #
    # ote_high was intentionally removed from this grid because OTE entries
    # were replaced by order-block entries. find_setups() now makes
    # ote_low/ote_high equal to entry_level, so testing ote_high created
    # duplicate runs and inflated the apparent number of independent tests.
    grid = {
        "max_age": [40, 60, 90],
        "sweep_window": [10, 20, 30],
        "trigger_lookback": [2, 3, 5],
        # Only behaviourally distinct modes: find_setups maps every
        # non-edge mode (wick/body/50/10) to the overlap midpoint, so
        # listing them separately would fake independent evidence.
        "ob_entry_mode": ["zone_edge", "50"],
        "stop_buffer_frac": [0.05, 0.10, 0.30],
        # IS-only experiments; production defaults remain unchanged.
        "require_5m_quality_gate": [False, True],
        "require_liquidity_sweep": [False, True],
    }

    rows = []

    for key, vals in grid.items():
        for v in vals:
            p = {**params, key: v}

            try:
                # Rebuild the complete MTF context with ONLY this parameter
                # changed.
                ctx = mtf.build_context(df5, df15, df1h, p)

                # run_arm() treats hi_i as an EXCLUSIVE endpoint, so
                # `hi` (the split) covers the complete in-sample slice.
                tr, _ = run_arm(
                    symbol,
                    df5,
                    ctx,
                    "smc_mtf",
                    cfg,
                    lo,
                    hi,
                )

                m = metrics(tr, "smc_mtf")

                rows.append({
                    "param": key,
                    "value": v,
                    "slice": "in_sample",
                    "trades": m.get("trades", 0),
                    "win_rate_pct": m.get("win_rate_pct"),
                    "profit_factor": m.get("profit_factor"),
                    "expectancy_inr": m.get("expectancy_inr", 0),
                    "net_inr": m.get("net_pnl_inr", 0),
                })

            except Exception as e:
                rows.append({
                    "param": key,
                    "value": v,
                    "slice": "in_sample",
                    "error": str(e),
                })

    # Only successful runs with at least one trade can tell us anything about
    # performance.
    scored = [
        r for r in rows
        if "error" not in r and r.get("trades", 0) > 0
    ]

    exps = [
        float(r.get("expectancy_inr", 0))
        for r in scored
    ]

    positive = sum(
        1 for e in exps
        if e > 0
    )

    errors = [
        r for r in rows
        if "error" in r
    ]

    no_trade = [
        r for r in rows
        if "error" not in r and r.get("trades", 0) == 0
    ]

    # A strategy should not be called fragile merely because a parameter
    # completely suppresses trading. Those runs are reported separately.
    fragile = bool(exps) and positive <= max(
        1,
        len(exps) // 4,
    )

    return {
        "runs": rows,

        "total_runs": len(rows),

        "successful_runs_with_trades": len(scored),

        "positive_runs": positive,

        "positive_of_total": (
            f"{positive}/{len(exps)}"
            if exps
            else "0/0"
        ),

        "runs_with_no_trades": len(no_trade),

        "runs_with_errors": len(errors),

        "distinct_params": len(
            set(r["param"] for r in rows)
        ),

        "fragile": fragile,

        "slice": "in_sample",
        "note": (
            "Sensitivity was measured on in-sample bars only (A17); "
            "out-of-sample bars are never used for selection or "
            "fragility. Runs producing zero trades are excluded from "
            "the positive ratio because they indicate that the "
            "parameter suppressed the strategy rather than that the "
            "strategy lost money."
        ),
    }


def _excursion_stat(rows):
    if not rows:
        return {"trades": 0}
    mfe = np.array([r.get("mfe_r", 0.0) for r in rows], dtype=float)
    mae = np.array([r.get("mae_r", 0.0) for r in rows], dtype=float)
    return {
        "trades": len(rows),
        "median_mfe_r": round(float(np.median(mfe)), 2),
        "median_mae_r": round(float(np.median(mae)), 2),
        "pct_reaching_0_5R": round(float((mfe >= 0.5).mean() * 100), 1),
        "pct_reaching_1R": round(float((mfe >= 1.0).mean() * 100), 1),
        "median_bars_to_mfe": int(np.median(
            [r.get("bars_to_mfe", 0) for r in rows])),
        "net_inr": round(sum(r["net_inr"] for r in rows), 0),
    }


def _diagnose_arm(rows, arm):
    """Entry failure or exit failure, for ONE arm.

    BUG FIX: this used to be computed on the pooled trade log of all three
    arms. RANDOM contributes several hundred trades with a cost-in-R above 1.0
    that are structurally doomed, so the pooled numbers described RANDOM, not
    the strategy — and the conclusion "the ENTRY has no edge" was being drawn
    from coin-flip entries. Each arm is now diagnosed on its own trades.
    """
    stops = [t for t in rows if t["outcome"] == "STOP"]
    timeouts = [t for t in rows if t["outcome"] == "TIMEOUT"]
    out = {"arm": arm,
           "by_exit_reason": {k: _excursion_stat([t for t in rows
                                                  if t["outcome"] == k])
                              for k in {t["outcome"] for t in rows}}}

    if not timeouts and not stops:
        out["diagnosis"] = f"{arm}: no stop or timeout trades to diagnose"
        return out

    t = _excursion_stat(timeouts) if timeouts else {"trades": 0}
    s = _excursion_stat(stops) if stops else {"trades": 0}
    n = t.get("trades", 0) + s.get("trades", 0)

    if n < 10:
        out["diagnosis"] = (f"{arm}: only {n} stop/timeout trades. Too few to "
                            f"attribute failure to entries or exits.")
        return out

    if t.get("trades", 0) and t.get("pct_reaching_1R", 0) >= 40:
        d = (f"{arm}: {t['pct_reaching_1R']}% of timeout trades reached 1R and "
             f"gave it back. EXIT problem.")
    elif t.get("trades", 0) and t.get("median_mfe_r", 0) < 0.4:
        d = (f"{arm}: timeout trades peak at a median {t['median_mfe_r']}R. No "
             f"exit rule rescues trades that never move. ENTRY problem.")
    elif s.get("trades", 0) and s.get("median_mae_r", 0) > 2 * max(
            s.get("median_mfe_r", 0), 0.01):
        d = (f"{arm}: stopped trades show MAE {s['median_mae_r']}R against MFE "
             f"{s['median_mfe_r']}R — they went adverse immediately. ENTRY "
             f"problem, and a wider stop would only enlarge the same loss.")
    else:
        d = (f"{arm}: timeout trades reach a median "
             f"{t.get('median_mfe_r', 0)}R, real but under the first target. "
             f"Test a nearer TP1 before touching the entry.")
    out["diagnosis"] = d
    return out


def _timeout_analysis(trades):
    """Per arm, never pooled. SMC_MTF is the strategy; the rest are controls."""
    by_arm = {}
    for t in trades:
        by_arm.setdefault(t.get("arm", "unknown"), []).append(t)

    per_arm = {arm: _diagnose_arm(rows, arm) for arm, rows in by_arm.items()}
    primary = per_arm.get("smc_mtf") or per_arm.get("smc")
    return {
        "per_arm": per_arm,
        "primary_arm": (primary or {}).get("arm"),
        "diagnosis": (primary or {}).get(
            "diagnosis", "no strategy trades to diagnose"),
        "note": ("RANDOM and MATCHED_RANDOM are controls. Their exit profile "
                 "describes the benchmark, not the strategy, and must not be "
                 "read as a diagnosis of the signal."),
    }


def _funnel(gate_report):
    """Spec 31. Conversion at every stage, so rejections are visible."""
    out = {}
    for slice_name, g in (gate_report or {}).items():
        total = max(g.get("total_5m_bars", 0), 1)
        # A15: stages are decide()'s actual gates in order, then the
        # cost gate. The 5M trigger is reported separately below as
        # informational — decide() does not require it.
        stages = [
            ("5m bars", g.get("total_5m_bars", 0)),
            ("valid 1H bias", g.get("valid_1h_bias", 0)),
            ("15M setup live", g.get("matching_15m_setup", 0)),
            ("5M quality pass", g.get("quality_5m_pass",
                                       g.get("required_gates_pass", 0))),
            ("required gates pass (1H bias + 15M setup + 5M quality)", g.get("required_gates_pass", 0)),
            ("signals generated", g.get("signals_generated", 0)),
            ("cost gate pass", max(
                g.get("signals_generated", 0)
                - g.get("rejected_by_cost_gate", 0), 0)),
            ("entries filled", g.get("entries_filled", 0)),
        ]
        rows, prev = [], None
        for name, n in stages:
            rows.append({
                "stage": name, "count": n,
                "pct_of_bars": round(n / total * 100, 2),
                "pct_of_previous": (round(n / prev * 100, 1)
                                    if prev else 100.0),
            })
            prev = max(n, 1)
        out[slice_name] = {
            "stages": rows,
            "matching_5m_trigger_informational":
                g.get("matching_5m_trigger", 0),
            "rejected_by_sizing": g.get("rejected_by_sizing", 0),
            "order_never_filled": g.get("order_never_filled", 0),
            "duplicate_signal_rejected": g.get("duplicate_signal_rejected", 0),
            "expired_setup": g.get("expired_setup", 0),
        }
    return out


def _verdict(out):
    """FIX 13. One of: NO_TRADES, INSUFFICIENT_SAMPLE, NO_EDGE, UNSTABLE,
    FRAGILE, EDGE. Never forced to profitable.

    Judged against the MATCHED baseline, not the unmatched RANDOM arm, and
    against its mean across many seeds rather than a single path.
    """
    cfg_min = out.get("min_trades", 30)
    oos = {m["arm"]: m for m in out["out_of_sample"]}
    smc = oos.get("SMC_MTF", {})
    base = oos.get("MATCHED_RANDOM_vs_SMC_MTF")
    wf = out["walk_forward"]
    sens = out["sensitivity"]

    n = smc.get("trades", 0)
    e = smc.get("expectancy_inr")

    def _v(code, statement, edge=None, z=None):
        return {"verdict": code, "profitable": code == "PROVEN_EDGE",
                "edge_vs_random_inr": edge, "statement": statement,
                "trades_out_of_sample": n, "min_trades_required": cfg_min,
                "z_vs_random": z,
                # Pre-declared A17 criteria, echoed so a reader can see
                # exactly what PROVEN_EDGE required for this verdict.
                "proven_edge_criteria": {
                    "min_oos_trades": PROVEN_EDGE_MIN_OOS_TRADES,
                    "min_z_vs_matched_random": PROVEN_EDGE_MIN_Z,
                    "min_profit_factor_exclusive": 1.0,
                    "net_pnl_positive": True,
                    "sensitivity_slice": "in_sample",
                }}

    if not n:
        return _v("NO_TRADES",
                  "No trades survived out of sample. Nothing to measure. "
                  "Check the gate counters to see where they were filtered out.")
    if base is None:
        return _v("INSUFFICIENT_SAMPLE",
                  f"{n} trades but no matched baseline could be built.")

    edge = round(e - base["random_mean_expectancy"], 1)
    sd = base["random_std_expectancy"] or 0.0
    z = round(edge / sd, 2) if sd > 0 else None

    if n < cfg_min and e is not None and e > 0 and edge > 0:
        return _v("PROMISING_BUT_INSUFFICIENT_SAMPLE",
                  f"Positive expectancy of Rs.{e:.0f} against a random mean of "
                  f"Rs.{base['random_mean_expectancy']:.0f}, but only {n} "
                  f"out-of-sample trades against {cfg_min} required. Promising, "
                  f"not proven.", edge, z)
    if n < cfg_min:
        return _v("INSUFFICIENT_SAMPLE",
                  f"Only {n} out-of-sample trades, {cfg_min} required. "
                  f"Expectancy Rs.{e:.0f} against a random mean of "
                  f"Rs.{base['random_mean_expectancy']:.0f}, but at this sample "
                  f"size that difference is not evidence of anything.", edge, z)
    if e <= 0:
        return _v("NO_EDGE",
                  f"Expectancy is Rs.{e:.0f} per trade after fees, slippage and "
                  f"funding. Losing money slowly is still losing money.", edge, z)
    if edge <= 0:
        return _v("NO_EDGE",
                  f"Positive P&L, but a coin flip on the same bars with the same "
                  f"stops averages Rs.{base['random_mean_expectancy']:.0f} against "
                  f"this strategy's Rs.{e:.0f}. Not an edge.", edge, z)

    # A relative edge is not enough for a trading system. Require direct
    # profitability before the final verdict can become PROVEN_EDGE.
    net_oos = smc.get("net_pnl_inr")
    pf_oos = smc.get("profit_factor")
    if net_oos is None or float(net_oos) <= 0 or pf_oos is None or float(pf_oos) <= 1.0:
        return _v(
            "POSITIVE_EDGE_BUT_UNPROFITABLE",
            f"Relative edge is positive, but OOS net P&L is Rs.{float(net_oos or 0):.0f} "
            f"and profit factor is {pf_oos if pf_oos is not None else 'n/a'}. "
            "Do not treat a relative edge as a profitable strategy.",
            edge, z,
        )
    if n < PROVEN_EDGE_MIN_OOS_TRADES:
        return _v("PROMISING_BUT_INSUFFICIENT_SAMPLE",
                  f"Positive, profitable and ahead of the matched random "
                  f"mean, but only {n} out-of-sample trades against the "
                  f"pre-declared {PROVEN_EDGE_MIN_OOS_TRADES} required for "
                  f"PROVEN_EDGE. Promising, not proven.", edge, z)
    if z is None or z < PROVEN_EDGE_MIN_Z:
        return _v("FRAGILE",
                  f"Beats the random mean by Rs.{edge:.0f}, but the random "
                  f"distribution has a standard deviation of Rs.{sd:.0f}. "
                  f"That is {z} sigma, below the pre-declared "
                  f"{PROVEN_EDGE_MIN_Z} sigma required for PROVEN_EDGE.",
                  edge, z)
    if wf["folds_scored"] and wf["folds_beating_random"] < wf["folds_scored"] - 1:
        return _v("UNSTABLE",
                  f"Beats random overall but only in "
                  f"{wf['folds_beating_random']}/{wf['folds_scored']} scored "
                  f"walk-forward folds. The edge does not persist.", edge, z)
    if sens.get("fragile"):
        return _v("FRAGILE",
                  "Edge exists at the chosen parameters and collapses when they "
                  "are nudged in-sample. That is a fitted result, not a "
                  "discovered one.", edge, z)
    return _v("PROVEN_EDGE",
              f"Rs.{edge:.0f} per trade over the matched random mean ({z} sigma), "
              f"profitable net of costs, stable across folds and in-sample "
              f"parameter nudges, on {n} out-of-sample trades.", edge, z)
