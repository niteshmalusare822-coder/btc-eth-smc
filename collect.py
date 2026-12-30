#!/usr/bin/env python3
"""
collect.py — pool trades across many symbols to reach a decidable sample.
"""

from __future__ import annotations

import os
import argparse
import json
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
import numpy as np

import backtest as B

import data as D
import mtf_engine as M
import research_data as RD  # CoinDCX historical loader
import risk as Risk

ARM = "SMC_MTF"
# Audit reports always measure the owner-approved paper profile,
# explicitly, never whatever STRATEGY_PROFILE happens to be in env.
AUDIT_PROFILE = "paper_measurable"
MATCHED = "MATCHED_RANDOM_vs_SMC_MTF"
# Observation-only symbols (unvalidated; SKYAI also HIGH RISK): audited
# and shown separately, never pooled into T-1/OOS headline results.
OBSERVATION_SYMBOLS = {"SKYAI", "XAU"}


def resolve_symbols(requested=None):
    """Audit always covers every PAIR_MAP symbol (incl. XAU gold).

    The GitHub workflow passes an explicit --symbols list that predates
    XAU; unioning with PAIR_MAP keeps reports at 19 symbols even if
    that list is stale. Requested order is preserved, missing
    PAIR_MAP symbols are appended.
    """
    syms = [s.strip().upper() for s in (requested or []) if s and s.strip()]
    for s in D.PAIR_MAP:
        if s not in syms:
            syms.append(s)
    return syms


def discover_pairs(limit=60):
    import requests
    urls = ["https://api.coindcx.com/exchange/v1/derivatives/futures/data/active_instruments",
            "https://public.coindcx.com/market_data/v3/current_prices/futures/rt"]
    found = []
    for u in urls:
        try:
            r = requests.get(u, timeout=20)
            r.raise_for_status()
            data = r.json()
            items = data if isinstance(data, list) else list(
                (data.get("prices") or data.get("data") or data).keys())
            for it in items:
                s = it if isinstance(it, str) else str(it)
                if s.startswith("B-") and s.endswith("_USDT"):
                    found.append(s)
        except Exception:
            continue
    out = sorted(set(found))
    return out[:limit]


def register(symbol, pair):
    D.PAIR_MAP[symbol] = pair
    D.CCXT_MAP.setdefault(symbol, f"{symbol}/USDT:USDT")


def run_symbol(symbol, bars, cfg):
    frames, meta = RD.load_research(symbol, bars)
    if frames is None:
        return {"symbol": symbol, "error": (meta or {}).get("error", "no data")}
    rep = B.full_report(symbol, frames["5m"], frames["15m"], frames["1h"],
                        cfg=cfg, profile=AUDIT_PROFILE)
    oos = {m["arm"]: m for m in rep.get("out_of_sample", [])}
    smc, rnd = oos.get(ARM, {}), oos.get(MATCHED, {})
    log = [t for t in (rep.get("trade_log") or []) if t.get("arm") == "smc_mtf"]

    return {
        "symbol": symbol,
        "coverage_days": (meta or {}).get("coverage_days"),
        "source": (meta or {}).get("source"),
        "strategy_profile": rep.get("strategy_profile"),
        "trades": smc.get("trades", 0),
        "win_rate_pct": smc.get("win_rate_pct"),
        "profit_factor": smc.get("profit_factor"),
        "expectancy_inr": smc.get("expectancy_inr"),
        "gross_pnl_inr": smc.get("gross_pnl_inr"),
        "net_pnl_inr": smc.get("net_pnl_inr"),
        "max_drawdown_inr": smc.get("max_drawdown_inr"),
        "median_cost_in_r": smc.get("median_cost_in_r"),
        "long": smc.get("long"), "short": smc.get("short"),
        "random_mean_expectancy": rnd.get("random_mean_expectancy"),
        "random_std_expectancy": rnd.get("random_std_expectancy"),
        "verdict": (rep.get("verdict") or {}).get("verdict"),
        "wf": f"{(rep.get('walk_forward') or {}).get('folds_beating_random')}"
              f"/{(rep.get('walk_forward') or {}).get('folds_scored')}",
        "_trades": log,
    }


IST = timezone(timedelta(hours=5, minutes=30))


def _t1_trades(trades):
    """Return only trades whose exit_ts falls on yesterday (IST)."""
    yesterday = datetime.now(IST).date() - timedelta(days=1)
    out = []
    for t in trades or []:
        try:
            dt = datetime.fromisoformat(str(t["exit_ts"]).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt.astimezone(IST).date() == yesterday:
                out.append(t)
        except Exception:
            continue
    return out


def _t1_stats(trades):
    """T-1 stats for one symbol, computed from its filtered trades."""
    if not trades:
        return None
    a = np.array([t["net_inr"] for t in trades], dtype=float)
    wins = float(a[a > 0].sum())
    losses = float(abs(a[a <= 0].sum()))
    return {
        "trades": len(a),
        "win_rate_pct": round(float((a > 0).mean() * 100), 1),
        "profit_factor": round(wins / losses, 2) if losses > 0 else None,
        "expectancy_inr": round(float(a.mean()), 1),
        "net_pnl_inr": round(float(a.sum()), 0),
    }


def pooled(rows):
    usable_all = [r for r in rows
              if r.get("trades") and r.get("random_std_expectancy")
              and r.get("expectancy_inr") is not None
              and r.get("random_mean_expectancy") is not None]
    usable = [r for r in usable_all
              if r.get("symbol") not in OBSERVATION_SYMBOLS]
    observation = [r for r in rows
                   if r.get("symbol") in OBSERVATION_SYMBOLS]
    if not usable:
        return {"symbols": 0, "note": "no symbol produced a comparable arm"}

    w = np.array([1.0 / max(r["random_std_expectancy"], 1e-9) ** 2
                  for r in usable])
    e = np.array([r["expectancy_inr"] - r["random_mean_expectancy"]
                  for r in usable])
    edge = float((w * e).sum() / w.sum())
    se = float(np.sqrt(1.0 / w.sum()))
    z = edge / se if se else 0.0

    # --- T-1 filter: only trades whose exit_ts falls on yesterday (IST) ---
    all_tr = []
    for r in usable:
        all_tr.extend(_t1_trades(r["_trades"]))

    net = np.array([t["net_inr"] for t in all_tr], dtype=float) \
        if all_tr else np.array([0.0])
    longs = [t for t in all_tr if t["side"] == "BUY"]
    shorts = [t for t in all_tr if t["side"] == "SELL"]

    def _side(rows_):
        if not rows_:
            return {"trades": 0}
        a = np.array([t["net_inr"] for t in rows_], dtype=float)
        return {"trades": len(a),
                "win_rate_pct": round(float((a > 0).mean() * 100), 1),
                "per_trade_inr": round(float(a.mean()), 1),
                "net_inr": round(float(a.sum()), 0)}

    pooled_net = float(net.sum())
    win_net = float(net[net > 0].sum()) if len(net) else 0.0
    loss_net = float(abs(net[net <= 0].sum())) if len(net) else 0.0
    pooled_pf = (win_net / loss_net) if loss_net > 0 else None

    obs_tr = []
    for r in observation:
        obs_tr.extend(_t1_trades(r.get("_trades")))
    obs_net = np.array([t["net_inr"] for t in obs_tr], dtype=float) \
        if obs_tr else np.array([])
    obs_wins = float(obs_net[obs_net > 0].sum()) if len(obs_net) else 0.0
    obs_losses = float(abs(obs_net[obs_net <= 0].sum())) if len(obs_net) else 0.0
    observation_t1 = {
        "symbols": sorted(OBSERVATION_SYMBOLS),
        "trades": len(obs_tr),
        "net_inr": round(float(obs_net.sum()), 0) if len(obs_net) else 0,
        "profit_factor": (round(obs_wins / obs_losses, 2)
                          if obs_losses > 0 else None),
    }

    if pooled_net <= 0:
        verdict = ("NO-GO — relative edge may be positive, but pooled net P&L is "
                   "not profitable after costs. Keep the strategy in research "
                   "and improve/validate the rules before deployment.")
    elif abs(z) < 1.96:
        verdict = ("NOT DECIDABLE — T-1 net is positive but the pooled edge "
                   "is inside the noise band; one day does not prove "
                   "profitability. More trades, not different rules.")
    elif edge > 0:
        verdict = ("ONE-DAY POSITIVE — T-1 pooled net P&L is positive, but "
                   "one day does not prove profitability; edge remains "
                   "unproven until forward, walk-forward and sensitivity "
                   "confirmation.")
    else:
        verdict = ("NO-GO — pooled edge is significantly negative versus the "
                   "matched-random baseline. Stop tuning and reconsider the "
                   "premise.")

    return {
        "symbols": len(usable),
        "total_trades": len(all_tr),
        "pooled_edge_inr": round(edge, 1),
        "standard_error": round(se, 1),
        "sigma": round(z, 2),
        "significant_at_95pct": bool(abs(z) > 1.96),
        "trades_needed_for_95pct": (
            int(((1.96 + 0.84) * float(np.std(e, ddof=1) if len(e) > 1
                                       else se) / abs(edge)) ** 2)
            if edge else None),
        "pooled_net_inr": round(pooled_net, 0),
        "pooled_profit_factor": (round(pooled_pf, 2) if pooled_pf is not None else None),
        "measured_arm": ARM,
        "matched_null": MATCHED,
        "long": _side(longs), "short": _side(shorts),
        "observation_t1": observation_t1,
        "verdict": verdict,
    }


def update_markdown_report(pool, rows):
    IST = timezone(timedelta(hours=5, minutes=30))
    report_date = datetime.now(IST).date() - timedelta(days=1)

    params = M.profile_params(AUDIT_PROFILE)
    generated_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    sources = sorted({str(r.get("source")) for r in rows if r.get("source")})
    risk_pct = params.get("risk_pct")
    risk_cap = (float(risk_pct) * Risk.CAPITAL_INR if risk_pct
                else Risk.MAX_RISK_INR)
    obs = pool.get('observation_t1') or {}
    md_content = f"""# 📅 Daily SMC MTF Audit Report

**Date (T-1, IST):** {report_date} — trades that exited yesterday IST  
**Generated:** {generated_ist} via collect.py (GitHub Action)  
**Strategy profile:** `{AUDIT_PROFILE}` — {M.PROFILE_LABEL}  
**Symbols audited:** {len(rows)} of {len(D.PAIR_MAP)}  \n**Data source:** {", ".join(sources) if sources else "unknown"} (research loader label; venue per load is not independently verified)  
**Objective:** Measure the SMC_MTF rules against a matched-random null, then improve only when the improvement survives out-of-sample testing, walk-forward validation, and sensitivity checks.

## Canonical Strategy / Execution Contract (from profile_params)
- **Measured arm:** `SMC_MTF`
- **Matched null:** `MATCHED_RANDOM_vs_SMC_MTF`
- **Paper only:** {bool(params.get('paper_only'))} · **POI mode:** `{params.get('poi_mode')}` · **Min context score:** {params.get('min_context_score')}
- **Risk:** {float(risk_pct or 0) * 100:.2f}% of Rs.{Risk.CAPITAL_INR:.0f} = Rs.{risk_cap:.0f} cap inclusive of fees and slippage
- **TP ladder (R):** {params.get('tp_r_ladder')}
- **Backtest max cost gate:** {B.DEFAULT_CFG.get('max_cost_in_r', 0.75):.2f}R
- **1H bias mandatory:** {bool(params.get('bias_mandatory'))} (scored context in this profile) / 15M setup / 5M trigger informational
- **Retest requirement:** {bool(params.get('require_retest', False))} (scored context, not mandatory)
- **Structure confirmation:** {bool(params.get('require_structure_confirmation', False))} (scored context, not mandatory)
- **Liquidity sweep requirement:** {bool(params.get('require_liquidity_sweep', False))} (scored context, not mandatory)
- **Entry model:** `{B.DEFAULT_CFG.get('entry_model')}` at the canonical POI edge

## Full-Window Out-of-Sample Pooled Edge (not T-1)
- **Total Symbols Usable:** {pool.get('symbols', 0)}
- **Pooled Edge (INR/trade, full OOS window):** {pool.get('pooled_edge_inr', 0)}
- **Standard Error:** {pool.get('standard_error', 0)}
- **Sigma (Z-Score):** {pool.get('sigma', 0)}
- **Significant at 95%:** {pool.get('significant_at_95pct', False)}
- **Measured Arm:** {pool.get('measured_arm', ARM)}
- **Matched Null:** {pool.get('matched_null', MATCHED)}

## T-1 Day Results ({report_date} IST only, core symbols — SKYAI/XAU excluded)
- **Total Trades Pooled (T-1):** {pool.get('total_trades', 0)}
- **Pooled Net PnL (INR, T-1):** {pool.get('pooled_net_inr', 0)}
- **Pooled Profit Factor (T-1):** {pool.get('pooled_profit_factor', 'n/a')}
- **Long (T-1):** {pool.get('long')}
- **Short (T-1):** {pool.get('short')}

## Observation-Only Symbols (T-1, not pooled — unvalidated)
- **Symbols:** {", ".join(obs.get('symbols', []))}
- **Trades (T-1):** {obs.get('trades', 0)}
- **Net PnL (INR, T-1):** {obs.get('net_inr', 0)}
- **Profit Factor (T-1):** {obs.get('profit_factor', 'n/a')}
- SKYAI (HIGH RISK) and XAU (gold) are observation-only; their results never enter the pooled headline or verdict.

## Verdict
> {pool.get('verdict', 'No verdict available')}

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% (T-1) | PF (T-1) | Expectancy (INR, T-1) | Random Mean (full OOS) | Edge (full OOS) | Net PnL (INR, T-1) | WF Folds (full OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
"""
    for r in sorted(rows, key=lambda r: r.get("symbol") in OBSERVATION_SYMBOLS):
        if r.get("error") or not r.get("trades"):
            continue
        s = _t1_stats(_t1_trades(r.get("_trades")))
        if s is None:
            continue
        edge = (r["expectancy_inr"] - r["random_mean_expectancy"] if r.get("random_mean_expectancy") is not None and r.get("expectancy_inr") is not None else 0)
        md_content += f"| {r['symbol']} | {s['trades']} | {s['win_rate_pct']}% | {s['profit_factor'] if s['profit_factor'] is not None else 'n/a'} | {s['expectancy_inr']} | {r.get('random_mean_expectancy', 0)} | {edge:+.1f} | {s['net_pnl_inr']} | {r.get('wf', 'N/A')} |\n"

    md_content += """
---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
"""
    with open("AUDIT_ENHANCEMENTS.md", "w") as f:
        f.write(md_content)
    print("AUDIT_ENHANCEMENTS.md successfully updated with latest metrics!")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--symbols", help="comma separated, e.g. BTC,ETH,SOL")
    p.add_argument("--from-file")
    p.add_argument("--discover", action="store_true",
                    help="pull active CoinDCX futures pairs and run collection on them")
    p.add_argument("--discover-limit", type=int, default=60)
    p.add_argument("--bars", type=int, default=10000)
    p.add_argument("--seeds", type=int, default=200)
    p.add_argument("--out", default="collect_results.json")
    a = p.parse_args()

    if a.discover:
        pairs = discover_pairs(limit=a.discover_limit)
        if not pairs:
            print("no pairs returned; check network access to CoinDCX")
            sys.exit(1)
        syms = [pr.replace("B-", "").replace("_USDT", "") for pr in pairs]
        print(f"{len(syms)} futures pairs found via discovery\n")
    elif a.from_file:
        syms = [s.strip().upper() for s in open(a.from_file)
                if s.strip() and not s.startswith("#")]
    elif a.symbols:
        syms = resolve_symbols(a.symbols.split(","))
    else:
        syms = resolve_symbols()

    if not syms:
        print("no symbols resolved; nothing to collect. "
              "Pass --discover, --symbols, or --from-file.")
        sys.exit(1)

    for s in syms:
        if s not in D.PAIR_MAP:
            register(s, f"B-{s}_USDT")

    cfg = {**B.DEFAULT_CFG, "matched_seeds": a.seeds}
    bars = D.clamp_bars(a.bars)
    print(f"{len(syms)} symbols, {bars} 5m bars each, {a.seeds} matched seeds\n")

    rows, t0 = [], time.time()
    for i, s in enumerate(syms, 1):
        t1 = time.time()
        try:
            r = run_symbol(s, bars, cfg)
        except Exception as e:
            traceback.print_exc()
            r = {"symbol": s, "error": str(e)}
        rows.append(r)
        if r.get("error"):
            print(f"  [{i}/{len(syms)}] {s:8s} FAILED: {r['error']}")
        else:
            print(f"  [{i}/{len(syms)}] {s:8s} n={r['trades']:3} "
                  f"exp=Rs.{str(r['expectancy_inr']):>8} "
                  f"rnd=Rs.{str(r['random_mean_expectancy']):>8} "
                  f"{r['coverage_days']}d  {time.time() - t1:.0f}s")

    print(f"\ncollected in {time.time() - t0:.0f}s")
    pool = pooled(rows)

    with open(a.out, "w") as f:
        json.dump({"per_symbol": [{k: v for k, v in r.items()
                                   if k != "_trades"} for r in rows],
                   "pooled": {k: v for k, v in pool.items()
                              if not k.startswith("_")}}, f, indent=1,
                  default=str)
    print(f"\nwritten to {a.out}")

    update_markdown_report(pool, rows)


if __name__ == "__main__":
    main()
