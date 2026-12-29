"""
risk.py — position sizing, leverage and rupee targets.

Replaces sizing.py. The rule this module enforces is the one from the spec:

    Position size comes from the STOP DISTANCE, never from leverage.
    Leverage is a constraint that can only make a position smaller.

The ₹700 risk cap is inclusive of entry fee, exit fee and slippage on both
legs, so the solved quantity is:

    risk_inr = qty * sl_distance_inr + qty * entry_inr * (fee_rt + 2*slip)

        qty = risk_inr / (sl_distance_inr + entry_inr * (fee_rt + 2*slip))

Rupee take-profit levels are DERIVED from that quantity, then checked against
market structure. If the structure cannot carry the move, the level is
returned with reachable=False rather than being quietly forced.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, asdict

# _rupee_targets() calls np.isfinite() on structure-target prices. That path
# only runs when structure_targets is non-empty (currently ETH/XRP in
# practice), which is why every OTHER symbol never hit this and the missing
# import went unnoticed until now.
import numpy as np

# Per-call sizing diagnostics ([TARGET_MIN_R_REJECT] / [TARGET_UNREACHABLE])
# fire for nearly every candidate in a backtest/report scan -- thousands of
# lines per /api/report request, which on Render's free tier costs real CPU
# and log I/O in the same single worker that serves /api/signals. They are
# off unless SMC_DEBUG_LOG is set; the information itself is preserved in
# the returned targets (reachable flag + note), so nothing is lost.
_DEBUG_LOG = os.environ.get("SMC_DEBUG_LOG", "").strip().lower() in (
    "1", "true", "yes")


def _debug_log(*args):
    if _DEBUG_LOG:
        print(*args, flush=True)

# ── Account ────────────────────────────────────────────────────────────────
CAPITAL_INR = float(os.environ.get("CAPITAL_INR", 10000))
MAX_RISK_INR = float(os.environ.get("MAX_RISK_INR", 700))
USDT_INR = float(os.environ.get("USDT_INR", 88.0))

# What you would LIKE each level to pay. Aspiration, not instruction.
TP_TARGETS_INR = [
    float(os.environ.get("TP1_INR", 1800)),
    float(os.environ.get("TP2_INR", 2600)),
    float(os.environ.get("TP3_INR", 4100)),
]

# What the market is actually asked to deliver, in R.
#
# BUG FIX: the ladder used to be solved backwards from the rupee targets. At a
# Rs.1200 risk cap that demanded 2.47R / 3.94R / 6.68R, and the last two needed
# 7 to 12 ATR of travel — levels a 5M chart reaches almost never. Two thirds of
# every position was therefore aimed at prices that could not print, so the
# only way to book a net win was to hit an impossible target. Hitting TP1 and
# then stopping out netted MINUS Rs.69. That is the whole 1.1% win rate.
#
# The ladder is now structural. Rupee value is REPORTED per level, so you can
# see what each one pays and whether it clears your target, but it no longer
# dictates where the level sits.
TP_R_LADDER = [
    # WAS 1.0. At 1.0R the round-trip cost (0.14% of notional) was eating
    # 24-42% of the gross win on real setups (measured via cost_breakdown.py:
    # BTC cost_in_r=0.24, ETH cost_in_r=0.42), while the stop loss always
    # pays out the FULL risk cap. That asymmetry forced a 60%+ win rate just
    # to break even on TP1 alone, even on setups with a genuine directional
    # edge. Moving TP1 to 1.5R keeps the net win roughly equal to the full
    # loss, cutting the required win rate back toward 50%.
    float(os.environ.get("TP1_R", 1.5)),
    float(os.environ.get("TP2_R", 2.0)),
    float(os.environ.get("TP3_R", 3.0)),
]

# ── Costs ──────────────────────────────────────────────────────────────────
FEE_PER_LEG = float(os.environ.get("FEE_PER_LEG", 0.0005))       # 0.05% taker

# MAKER vs TAKER. The old model charged the taker rate on BOTH legs. That is
# right for entry_model="next_open" closing on a stop, and wrong otherwise:
#
#   entry_model="limit_ote"  -> a resting limit -> MAKER
#   exit at a TP             -> a limit order   -> MAKER
#   exit at the SL           -> a stop          -> TAKER
#
# cost_in_R = round_trip_cost% / stop_distance%, and SMC stops are structurally
# tight (a 5M order block wick is ~0.09% of price on BTC), so the fee rate is
# not a rounding detail here - it decides whether any setup clears the gate.
#
# DEFAULTS ARE UNCHANGED: both rates fall back to FEE_PER_LEG, so nothing moves
# until the real CoinDCX schedule is entered. Do NOT lower these on a hunch.
#
# NOTE: backtest.py's default entry_model is now "limit_ote" (a resting limit
# order), which on a real exchange is a MAKER fill, not a taker one. If
# CoinDCX's actual maker fee is lower than its taker fee, ENTRY_IS_MAKER
# should be set to "true" via environment variable to reflect that correctly
# — check the real CoinDCX futures fee schedule before changing this, since
# an incorrect maker rate here would understate real trading costs.
FEE_MAKER_PER_LEG = float(os.environ.get("FEE_MAKER_PER_LEG", FEE_PER_LEG))
FEE_TAKER_PER_LEG = float(os.environ.get("FEE_TAKER_PER_LEG", FEE_PER_LEG))
ENTRY_IS_MAKER = os.environ.get("ENTRY_IS_MAKER", "false").lower() == "true"

SLIPPAGE_PER_LEG = float(os.environ.get("SLIPPAGE_PER_LEG", 0.0002))
FUNDING_PER_8H = float(os.environ.get("FUNDING_PER_8H", 0.0001))  # 0.01%

# How often the venue actually settles funding (hours). Perpetual funding is
# a discrete stamp, not a continuous accrual — see funding_cost_inr() below.
# This was referenced in three places (funding_events, cost_summary) but
# never defined anywhere in the module, which is what crashed every symbol's
# report/portfolio/diagnostic call the moment pnl_inr() reached a funding
# calculation.
FUNDING_INTERVAL_HOURS = float(os.environ.get("FUNDING_INTERVAL_HOURS", 8))

# Venue minimum order size. NOT changed on a hunch: on DEXE this rejected 57
# in-sample setups with "notional Rs.108 below venue minimum", which is real
# information — a Rs.1200 risk cap against DEXE's 5x leverage cap and wide stop
# distance simply cannot build a position that clears the floor. Verify the
# true CoinDCX minimum before altering it; until then it stays configurable
# and every rejection says which number it failed.
MIN_NOTIONAL_INR = float(os.environ.get("MIN_NOTIONAL_INR", 200))

# ── NEW: Dynamic Symbol Costs (कॉइन-नुसार अचूक फी आणि स्लिपेज) ──────────────
SYMBOL_COST_CONFIG = {
    "DEFAULT": {
        "maker": 0.0005,      # 0.05%
        "taker": 0.0005,      # 0.05%
        "slippage": 0.0002,   # 0.02%
        "min_notional_inr": 200
    },
    "BTC": {
        "maker": 0.0002,      # 0.02%
        "taker": 0.0004,      # 0.04%
        "slippage": 0.0001,   # 0.01%
        "min_notional_inr": 500
    },
    "ETH": {
        "maker": 0.0002,
        "taker": 0.0004,
        "slippage": 0.0001,
        "min_notional_inr": 500
    },
    "DEXE": {
        "maker": 0.0005,
        "taker": 0.0006,
        "slippage": 0.0005,   # 0.05% Slippage
        "min_notional_inr": 500
    },
    "XAU": {  # GOLD perpetual; CoinDCX instrument maker/taker 0.0118% incl. GST
        "maker": 0.000118,
        "taker": 0.000118,
        "slippage": 0.0002,
        "min_notional_inr": 650
    },
    "SKYAI": {  # HIGH RISK unvalidated; CoinDCX maker 0.0236% taker 0.059%
        "maker": 0.000236,
        "taker": 0.00059,
        "slippage": 0.001,   # conservative: crash/pump-dump volatility
        "min_notional_inr": 650  # venue min 6 USDT
    },
    "DOGE": {
        "maker": 0.0005,
        "taker": 0.0005,
        "slippage": 0.0003,
        "min_notional_inr": 300
    }
}

def get_symbol_config(symbol: str) -> dict:
    """Return the configured fee/slippage settings for a symbol."""
    base_symbol = str(symbol or "").split('/')[0].upper().replace("1000", "").replace("USDT", "").strip()
    return SYMBOL_COST_CONFIG.get(base_symbol, SYMBOL_COST_CONFIG["DEFAULT"])


def get_symbol_costs(symbol: str, entry_maker=None, exit_maker=False) -> dict:
    """Return the single source of truth for a symbol's round-trip costs.

    Rates are fractions of notional, not percentages. Sizing and realised
    backtest P&L must both use this helper. The default exit is taker because
    a protective stop is assumed to execute as taker; callers may explicitly
    model a maker exit when they have evidence for that execution type.
    """
    cfg = get_symbol_config(symbol)
    if entry_maker is None:
        entry_maker = ENTRY_IS_MAKER

    entry_fee_rate = float(cfg["maker"] if entry_maker else cfg["taker"])
    exit_fee_rate = float(cfg["maker"] if exit_maker else cfg["taker"])
    fee_rate = entry_fee_rate + exit_fee_rate
    slippage_rate = float(cfg["slippage"]) * 2.0

    return {
        "entry_fee_rate": entry_fee_rate,
        "exit_fee_rate": exit_fee_rate,
        "fee_rate": fee_rate,
        "slippage_rate": slippage_rate,
        "total_rate": fee_rate + slippage_rate,
    }


def round_trip_fee(entry_maker=None, exit_maker=False):
    """Fee for one full round trip, as a fraction of notional.

    exit_maker=False is the sizing default on purpose: size_position runs
    before the exit is known, so it must assume the stop (taker). Under-
    charging at sizing time would let a setup through the cost gate that live
    trading then cannot afford.
    """
    if entry_maker is None:
        entry_maker = ENTRY_IS_MAKER
    e = FEE_MAKER_PER_LEG if entry_maker else FEE_TAKER_PER_LEG
    x = FEE_MAKER_PER_LEG if exit_maker else FEE_TAKER_PER_LEG
    return e + x


ROUND_TRIP_FEE = round_trip_fee()
ROUND_TRIP_SLIP = SLIPPAGE_PER_LEG * 2
ROUND_TRIP_COST = ROUND_TRIP_FEE + ROUND_TRIP_SLIP

# ── Leverage: 20% of the venue maximum, per coin ───────────────────────────
LEVERAGE_FRACTION = float(os.environ.get("LEVERAGE_FRACTION", 0.20))

# CoinDCX futures maximums. VERIFY these against the venue before going live —
# they change, and a stale number here silently caps or inflates your margin.
MAX_LEVERAGE_BY_SYMBOL = {"BTC": 100, "ETH": 100, "DEXE": 25, "BANK": 20, "XAU": 5, "SKYAI": 5}  # SKYAI allowed = 1x
DEFAULT_MAX_LEVERAGE = 20


def allowed_leverage(symbol: str) -> float:
    """20% of the coin's maximum. Never the maximum itself."""
    mx = MAX_LEVERAGE_BY_SYMBOL.get(symbol, DEFAULT_MAX_LEVERAGE)
    return round(mx * LEVERAGE_FRACTION, 2)


@dataclass
class Sizing:
    ok: bool
    reason: str
    symbol: str = ""
    direction: str = ""
    entry: float = 0.0
    sl: float = 0.0
    qty: float = 0.0
    notional_usdt: float = 0.0
    notional_inr: float = 0.0
    margin_inr: float = 0.0
    leverage_used: float = 0.0
    leverage_allowed: float = 0.0
    leverage_max: float = 0.0
    sl_distance_pct: float = 0.0
    risk_inr: float = 0.0
    gross_loss_inr: float = 0.0
    fees_inr: float = 0.0
    slippage_inr: float = 0.0
    cost_in_r: float = 0.0
    tps: list = None

    def to_dict(self):
        d = asdict(self)
        return {k: (round(v, 8) if isinstance(v, float) else v) for k, v in d.items()}

def size_position(symbol, direction, entry, sl,
                  capital_inr=None, max_risk_inr=None, usdt_inr=None,
                  atr=None, structure_limit=None, structure_targets=None,
                  tp_r_ladder=None):
    """Solve quantity from the stop distance with all costs inside the cap.

    structure_limit: the furthest price the market structure can plausibly
    reach (next liquidity pool, or entry ± N*ATR). Used only to mark rupee
    targets reachable or not. It never changes the size.
    """
    capital_inr = CAPITAL_INR if capital_inr is None else float(capital_inr)
    max_risk_inr = MAX_RISK_INR if max_risk_inr is None else float(max_risk_inr)
    usdt_inr = USDT_INR if usdt_inr is None else float(usdt_inr)

    if (
        not np.isfinite(capital_inr) or capital_inr <= 0
        or not np.isfinite(max_risk_inr) or max_risk_inr <= 0
        or not np.isfinite(usdt_inr) or usdt_inr <= 0
    ):
        return Sizing(False, "invalid capital, risk cap or USDT/INR")

    try:
        entry, sl = float(entry), float(sl)
        atr = None if atr is None else float(atr)
        structure_limit = (None if structure_limit is None
                           else float(structure_limit))
    except (TypeError, ValueError):
        return Sizing(False, "bad entry/sl")
    # A12: NaN comparisons are all False, so without an explicit finite
    # check a NaN entry/stop slipped past every guard below and produced
    # ok=True with qty=nan. Reject non-finite/non-positive inputs up front.
    if (not np.isfinite(entry) or entry <= 0
            or not np.isfinite(sl) or sl <= 0
            or (atr is not None and (not np.isfinite(atr) or atr <= 0))
            or (structure_limit is not None
                and (not np.isfinite(structure_limit)
                     or structure_limit <= 0))):
        return Sizing(False, "invalid entry/stop")
    if direction not in ("BUY", "SELL"):
        return Sizing(False, "bad direction or price")

    sl_dist = abs(entry - sl)
    if sl_dist <= 0:
        return Sizing(False, "stop sits on the entry")
    if (direction == "BUY" and sl >= entry) or (direction == "SELL" and sl <= entry):
        return Sizing(False, "stop is on the wrong side of the entry")

    sl_dist_inr = sl_dist * usdt_inr
    entry_inr = entry * usdt_inr

    # Keep the symbol config for venue minimum-notional validation; rates are
    # read through the shared helper also used by backtest P&L.
    cfg = get_symbol_config(symbol)
    symbol_costs = get_symbol_costs(symbol)
    dynamic_round_trip_fee = symbol_costs["fee_rate"]
    dynamic_round_trip_slip = symbol_costs["slippage_rate"]
    dynamic_round_trip_cost = symbol_costs["total_rate"]

    cost_per_unit = entry_inr * dynamic_round_trip_cost
    denom = sl_dist_inr + cost_per_unit
    if denom <= 0:
        return Sizing(False, "degenerate risk")

    qty = max_risk_inr / denom
    notional_inr = qty * entry_inr
    
    # ── NEW: Dynamic Minimum Notional Check (पहिली तपासणी) ───────────────
    min_notional = cfg["min_notional_inr"]
    if notional_inr < min_notional:
        return Sizing(False, f"notional Rs.{notional_inr:.0f} below symbol minimum Rs.{min_notional:.0f}")

    lev_allowed = allowed_leverage(symbol)
    lev_max = MAX_LEVERAGE_BY_SYMBOL.get(symbol, DEFAULT_MAX_LEVERAGE)
    max_notional = capital_inr * lev_allowed

    capped = False
    if notional_inr > max_notional:
        # leverage can only shrink the position, never justify a bigger one
        qty *= max_notional / notional_inr
        notional_inr = max_notional
        capped = True

        # Re-check the venue minimum AFTER leverage has capped the position.
        if notional_inr < min_notional:
            return Sizing(
                False,
                f"notional Rs.{notional_inr:.0f} below symbol minimum Rs.{min_notional:.0f} after leverage cap"
            )

    lev_used = round(notional_inr / capital_inr, 2) if capital_inr > 0 else 0.0
    margin_inr = notional_inr / lev_allowed if lev_allowed > 0 else notional_inr

    # ── NEW: Final Risk Calculation with Dynamic Fees ────────────────────
    gross_loss = qty * sl_dist_inr
    fees = qty * entry_inr * dynamic_round_trip_fee
    slip = qty * entry_inr * dynamic_round_trip_slip
    total_risk = gross_loss + fees + slip

    # fee expressed against the stop: the number that decides viability
    cost_in_r = (entry_inr * dynamic_round_trip_cost) / sl_dist_inr

    tps = _rupee_targets(
        direction,
        entry,
        qty,
        usdt_inr,
        sl_dist,
        atr=atr,
        structure_limit=structure_limit,
        structure_targets=structure_targets,
        round_trip_cost=dynamic_round_trip_cost,
        tp_r_ladder=tp_r_ladder,
    )
                      
    return Sizing(
        ok=True,
        reason="leverage-capped, risk below cap" if capped else "sized to risk cap",
        symbol=symbol, direction=direction, entry=entry, sl=sl,
        qty=qty,
        notional_usdt=notional_inr / usdt_inr, notional_inr=notional_inr,
        margin_inr=margin_inr,
        leverage_used=lev_used, leverage_allowed=lev_allowed, leverage_max=lev_max,
        sl_distance_pct=sl_dist / entry * 100,
        risk_inr=total_risk, gross_loss_inr=gross_loss,
        fees_inr=fees, slippage_inr=slip,
        cost_in_r=cost_in_r,
        tps=tps,
    )


def _rupee_targets(direction, entry, qty, usdt_inr, sl_dist,
                   atr=None, structure_limit=None, structure_targets=None,
                   round_trip_cost=None, tp_r_ladder=None):
    """Build TP levels from confirmed market structure.

    structure_targets contains causal 15M opposing swing/liquidity levels.
    When supplied, those levels become TP1/TP2/TP3. The function still
    validates that every returned target is on the profitable side of entry;
    invalid levels are skipped rather than forced into the ticket.

    No future swing should reach this function: the caller is responsible
    for passing only structure levels confirmed at the signal timestamp.

    If no structure targets are available, retain the existing R-ladder
    fallback so the sizing engine remains backward compatible.
    """
    out = []

    if qty <= 0 or sl_dist <= 0:
        return out

    entry_inr = entry * usdt_inr
    # Keep direct/legacy callers compatible, while size_position always passes
    # the symbol-specific rate used to calculate its quantity and risk cap.
    if round_trip_cost is None:
        round_trip_cost = ROUND_TRIP_COST
    cost_inr = qty * entry_inr * float(round_trip_cost)

    # ---------------------------------------------------------------
    # PRIMARY: confirmed structure / liquidity targets
    #
    # A structural target is useful only if it pays enough R to justify
    # the trade. Skip nearby noise levels rather than calling them TP1.
    # The same thresholds are used by live and backtest.
    # ---------------------------------------------------------------
    if structure_targets:
        minimum_r = list(tp_r_ladder or TP_R_LADDER)
        for raw_px in structure_targets[:7]:
            try:
                px = float(raw_px)
            except (TypeError, ValueError):
                continue
            if not np.isfinite(px) or px <= 0:
                continue
            if direction == "BUY" and px <= entry:
                continue
            if direction == "SELL" and px >= entry:
                continue

            move_px = abs(px - entry)
            r_multiple = move_px / sl_dist
            target_index = len(out)
            if target_index >= 3:
                break
            if r_multiple < minimum_r[target_index]:
                _debug_log(
                    "[TARGET_MIN_R_REJECT]",
                    "price=", px,
                    "r=", round(r_multiple, 2),
                    "required=", minimum_r[target_index]
                )
                continue


            gross_inr = qty * move_px * usdt_inr
            net_inr = gross_inr - cost_inr
            reachable = True
            why = ""

            if atr and atr > 0 and move_px > 6 * atr:
                reachable = False
                why = f"needs {r_multiple:.1f}R / {move_px / atr:.1f} ATR of travel"

            want = TP_TARGETS_INR[target_index] if target_index < len(TP_TARGETS_INR) else None
            out.append({
                "level": f"TP{target_index + 1}",
                "price": round(px, 8),
                "r_multiple": round(r_multiple, 2),
                "gross_inr": round(gross_inr, 0),
                "net_inr": round(net_inr, 0),
                "target_inr": want,
                "meets_target": bool(want is not None and net_inr >= want),
                "reachable": reachable,
                "note": why,
            })

        if out:
            return out

    # ---------------------------------------------------------------
    # FALLBACK: existing R ladder
    # ---------------------------------------------------------------
    for i, r_mult in enumerate(list(tp_r_ladder or TP_R_LADDER), start=1):
        move_px = r_mult * sl_dist
        px = (
            entry + move_px
            if direction == "BUY"
            else entry - move_px
        )

        gross_inr = qty * move_px * usdt_inr
        net_inr = gross_inr - cost_inr

        reachable, why = True, ""

        if structure_limit is not None:
            if direction == "BUY" and px > structure_limit:
                reachable, why = False, "beyond the next liquidity level"
            elif direction == "SELL" and px < structure_limit:
                reachable, why = False, "beyond the next liquidity level"

            if not reachable:
                _debug_log(
                    "[TARGET_UNREACHABLE]",
                    "price=", px,
                    "structure_limit=", structure_limit
                )

        if reachable and atr and atr > 0 and move_px > 6 * atr:
            reachable, why = False, f"needs {move_px / atr:.1f} ATR of travel"

        want = (
            TP_TARGETS_INR[i - 1]
            if i <= len(TP_TARGETS_INR)
            else None
        )

        out.append({
            "level": f"TP{i}",
            "price": round(px, 8),
            "r_multiple": round(r_mult, 2),
            "gross_inr": round(gross_inr, 0),
            "net_inr": round(net_inr, 0),
            "target_inr": want,
            "meets_target": bool(
                want is not None and net_inr >= want
            ),
            "reachable": reachable,
            "note": why,
        })

    return out


def funding_events(bars_held, tf_minutes):
    """How many funding stamps a trade of this length actually sits through."""
    hours = max(0.0, bars_held) * tf_minutes / 60.0
    if FUNDING_INTERVAL_HOURS <= 0:
        return 0
    return int(hours // FUNDING_INTERVAL_HOURS)


def funding_cost_inr(notional_inr, bars_held, tf_minutes):
    """Funding is charged AT a stamp, not continuously.

    BUG FIX: this used hours / 8, which charged a 1-hour trade 12.5% of a
    funding payment. Perpetual funding does not accrue smoothly; it is settled
    at discrete stamps (typically 00:00, 08:00, 16:00 UTC). A trade that opens
    and closes between two stamps pays nothing at all.

    Counting whole elapsed intervals is still an approximation — it does not
    know where the stamps fall on the clock — but it is the right SHAPE, and
    it stops charging every short trade a fee it would never have paid. The
    error now runs in the conservative direction only at the boundary.
    """
    return notional_inr * FUNDING_PER_8H * funding_events(bars_held, tf_minutes)


def cost_summary():
    return {
        "capital_inr": CAPITAL_INR,
        "max_risk_inr": MAX_RISK_INR,
        "usdt_inr": USDT_INR,
        "fee_per_leg_pct": FEE_PER_LEG * 100,
        "fee_maker_per_leg_pct": FEE_MAKER_PER_LEG * 100,
        "fee_taker_per_leg_pct": FEE_TAKER_PER_LEG * 100,
        "entry_is_maker": ENTRY_IS_MAKER,
        "slippage_per_leg_pct": SLIPPAGE_PER_LEG * 100,
        "round_trip_cost_pct": ROUND_TRIP_COST * 100,
        "funding_per_8h_pct": FUNDING_PER_8H * 100,
        "leverage_fraction": LEVERAGE_FRACTION,
        "min_notional_inr": MIN_NOTIONAL_INR,
        "funding_interval_hours": FUNDING_INTERVAL_HOURS,
        "tp_targets_inr": TP_TARGETS_INR,
        "tp_r_ladder": TP_R_LADDER,
    }
