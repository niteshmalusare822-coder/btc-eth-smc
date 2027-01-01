"""Lookahead-shift sanity check for backtests (research only).

Idea (clean-room, our own code): if every decision input is delayed by
one 5M bar -- setups become known one bar later, bias/trigger/quality
arrays shift one bar later -- a causal backtest MUST change: signals
move, disappear, or fill differently. If the trade set comes back
bit-for-bit identical, either the shifted inputs are not actually
driving decisions, or something downstream is reading future
information to compensate. Either way the result cannot be trusted
until explained.

This module is research tooling only. Nothing in app.py, the live
signal path, or the audit generators imports it, and it changes no
strategy, gate, entry, SL, TP, risk, or paper behaviour. It exists so
a backtest result can be challenged before it is believed -- evidence
quality only, zero timing or profit claim.
"""
import copy

import numpy as np
import pandas as pd

# Setup timestamp fields that decide when a setup is knowable/live.
_SETUP_TS_FIELDS = ("ts", "confirmed_ts", "armed_ts", "expires_ts",
                    "dead_ts", "retest_ts")
# Per-5M-bar decision arrays in the build_context() dict.
_CTX_ARRAY_FIELDS = ("bias", "regime", "trigger", "quality")


def delay_array(values, bars=1, fill=None):
    """Return `values` delayed by `bars`: out[i] = values[i-bars].

    The first `bars` entries are `fill` (nothing was knowable yet).
    Works for bool, object-string, and numeric arrays alike.
    """
    if bars < 0:
        raise ValueError("bars must be >= 0 (delay only, never advance)")
    arr = np.asarray(values)
    if bars == 0 or len(arr) == 0:
        return arr.copy()
    if fill is None:
        if arr.dtype == bool:
            fill = False
        elif arr.dtype.kind in "OUS":  # object / unicode strings
            fill = ""
        else:
            fill = np.nan
    out = np.empty_like(arr)
    out[:bars] = fill
    out[bars:] = arr[:-bars]
    return out


def shifted_context(ctx, bars=1, bar_minutes=5):
    """Copy of a build_context() dict with every decision input delayed.

    Setups are deep-copied and their knowable/live timestamps move
    `bars` 5M bars later; bias/regime/trigger/quality arrays delay by
    the same amount. The original context is never mutated, so the
    baseline run stays reproducible. Price frames (df15 etc.) are
    shared unchanged: fills/exits still happen on real candles, only
    *when the strategy may know things* moves.
    """
    if bars < 0:
        raise ValueError("bars must be >= 0 (delay only, never advance)")
    delta = pd.Timedelta(minutes=bar_minutes * bars)
    out = dict(ctx)
    for field in _CTX_ARRAY_FIELDS:
        if field in ctx and ctx[field] is not None:
            out[field] = delay_array(ctx[field], bars)
    setups = []
    for setup in ctx.get("setups") or []:
        shifted = copy.deepcopy(setup)
        for field in _SETUP_TS_FIELDS:
            value = getattr(shifted, field, None)
            if value is not None:
                setattr(shifted, field, pd.Timestamp(value) + delta)
        setups.append(shifted)
    out["setups"] = setups
    return out


def _trade_key(trade):
    return (str(trade.get("signal_ts")), str(trade.get("side")),
            round(float(trade.get("entry", 0.0)), 10))


def _net_inr(trades):
    return round(sum(float(t.get("net_inr", 0.0)) for t in trades), 2)


def compare_trade_sets(baseline, shifted):
    """Verdict on a baseline vs one-bar-delayed trade set.

    - INCONCLUSIVE_NO_BASELINE_TRADES: nothing to challenge.
    - SUSPECT_IDENTICAL_AFTER_SHIFT: delaying every input changed
      nothing -- investigate before trusting the backtest.
    - CHANGED_AS_EXPECTED: the delay moved the result, as a causal
      engine must. (This does not prove zero lookahead anywhere; it
      proves the shifted inputs genuinely drive decisions.)
    """
    base_keys = [_trade_key(t) for t in baseline]
    shift_keys = [_trade_key(t) for t in shifted]
    overlap = len(set(base_keys) & set(shift_keys))
    identical = sorted(base_keys) == sorted(shift_keys) and \
        _net_inr(baseline) == _net_inr(shifted)
    if not baseline:
        verdict = "INCONCLUSIVE_NO_BASELINE_TRADES"
    elif identical:
        verdict = "SUSPECT_IDENTICAL_AFTER_SHIFT"
    else:
        verdict = "CHANGED_AS_EXPECTED"
    return {
        "verdict": verdict,
        "baseline_trades": len(baseline),
        "shifted_trades": len(shifted),
        "identical_signal_keys": overlap,
        "baseline_net_inr": _net_inr(baseline),
        "shifted_net_inr": _net_inr(shifted),
        "note": ("research-only evidence check; not a profit or "
                 "timing claim"),
    }


def lookahead_shift_check(symbol, df5, ctx, cfg, lo_i, hi_i, bars=1,
                          arm="smc_mtf"):
    """Run one arm baseline vs delayed-input and compare.

    Uses the same backtest.run_arm entry point, fees, sizing and exit
    rules for both runs; only decision-input timing differs. Returns
    the compare_trade_sets() dict plus run metadata.
    """
    import backtest as bt  # local import: research tooling, no cycle

    baseline, _ = bt.run_arm(symbol, df5, ctx, arm, cfg, lo_i, hi_i,
                             rng=np.random.default_rng(
                                 cfg.get("seed", 0)))
    delayed = shifted_context(ctx, bars=bars)
    shifted, _ = bt.run_arm(symbol, df5, delayed, arm, cfg, lo_i, hi_i,
                            rng=np.random.default_rng(cfg.get("seed", 0)))
    result = compare_trade_sets(baseline, shifted)
    result.update({"symbol": symbol, "arm": arm, "shift_bars": bars,
                   "window": [int(lo_i), int(hi_i)]})
    return result
