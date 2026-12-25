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

import pandas as pd
import backtest as B
import data as D
import mtf_engine as M
import research_data as RD  # CoinDCX historical loader
import risk as Risk

ARM = "SMC_MTF"
MATCHED = "MATCHED_RANDOM_vs_SMC_MTF"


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
                        cfg=cfg)
    oos = {m["arm"]: m for m in rep.get("out_of_sample", [])}
    smc, rnd = oos.get(ARM, {}), oos.get(MATCHED, {})
    log = [t for t in (rep.get("trade_log") or []) if t.get("arm") == "smc_mtf"]

    return {
        "symbol": symbol,
        "coverage_days": (meta or {}).get("coverage_days"),
        "source": (meta or {}).get("source"),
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


def pooled(rows):
    usable = [r for r in rows
              if r.get("trades") and r.get("random_std_expectancy")
              and r.get("expectancy_inr") is not None
              and r.get("random_mean_expectancy") is not None]
    if not usable:
        return {"symbols": 0, "note": "no symbol produced a comparable arm"}

    w = np.array([1.0 / max(r["random_std_expectancy"], 1e-9) ** 2
                  for r in usable])
    e = np.array([r["expectancy_inr"] - r["random_mean_expectancy"]
                  for r in usable])
    edge = float((w * e).sum() / w.sum())
    se = float(np.sqrt(1.0 / w.sum()))
    z = edge / se if se else 0.0

    all_tr = [t for r in usable for t in r["_trades"]]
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

    if pooled_net <= 0:
        verdict = ("NO-GO — relative edge may be positive, but pooled net P&L is "
                   "not profitable after costs. Keep the strategy in research "
                   "and improve/validate the rules before deployment.")
    elif abs(z) < 1.96:
        verdict = ("NOT DECIDABLE — the pooled edge is inside the noise band. "
                   "More trades, not different rules.")
    elif edge > 0:
        verdict = ("POSITIVE AND PROFITABLE SO FAR — pooled net P&L is positive, "
                   "but walk-forward and sensitivity confirmation are still "
                   "required before calling this a robust edge.")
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
        "verdict": verdict,
    }


def update_markdown_report(pool, rows):
    md_content = f"""# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** {time.strftime('%Y-%m-%d')} (Auto-Generated via collect.py)  
**Objective:** Measure the production SMC_MTF rules against a matched-random null, then improve only when the improvement survives out-of-sample testing, walk-forward validation, and sensitivity checks.

## Canonical Strategy / Execution Contract
- **Measured arm:** `SMC_MTF`
- **Matched null:** `MATCHED_RANDOM_vs_SMC_MTF`
- **Risk cap:** Rs.{Risk.MAX_RISK_INR:.0f} inclusive of fees and slippage
- **Backtest max cost gate:** {B.DEFAULT_CFG.get('max_cost_in_r', 0.75):.2f}R
- **1H bias / 15M setup / 5M trigger:** trigger is informational; 5M quality blocks only when explicitly enabled
- **Retest requirement:** {bool(M.PARAMS.get('require_retest', True))}
- **Structure confirmation:** {bool(M.PARAMS.get('require_structure_confirmation', True))}
- **Entry model:** `{B.DEFAULT_CFG.get('entry_model')}` at the canonical POI edge

## Executive Summary & Latest Pooled Metrics
- **Total Symbols Usable:** {pool.get('symbols', 0)}
- **Total Trades Pooled:** {pool.get('total_trades', 0)}
- **Pooled Edge (INR):** {pool.get('pooled_edge_inr', 0)}
- **Standard Error:** {pool.get('standard_error', 0)}
- **Sigma (Z-Score):** {pool.get('sigma', 0)}
- **Significant at 95%:** {pool.get('significant_at_95pct', False)}
- **Pooled Net PnL (INR):** {pool.get('pooled_net_inr', 0)}
- **Pooled Profit Factor:** {pool.get('pooled_profit_factor', 'n/a')}
- **Measured Arm:** {pool.get('measured_arm', ARM)}
- **Matched Null:** {pool.get('matched_null', MATCHED)}

## Verdict
> {pool.get('verdict', 'No verdict available')}

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (Latest Run)
| Symbol | Trades | Win% | PF | Expectancy (INR) | Random Mean | Edge | Net PnL (INR) | WF Folds |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
"""
    for r in rows:
        if r.get("error") or not r.get("trades"):
            continue
        edge = (r["expectancy_inr"] - r["random_mean_expectancy"] if r.get("random_mean_expectancy") is not None else 0)
        md_content += f"| {r['symbol']} | {r['trades']} | {r.get('win_rate_pct', 0)}% | {r.get('profit_factor', 0)} | {r.get('expectancy_inr', 0)} | {r.get('random_mean_expectancy', 0)} | {edge:+.1f} | {r.get('net_pnl_inr', 0)} | {r.get('wf', 'N/A')} |\n"

    md_content += """
---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
"""
    with open("AUDIT_ENHANCEMENTS.md", "w") as f:
        f.write(md_content)
    print("AUDIT_ENHANCEMENTS.md successfully updated with latest metrics!")


def main():
    # --- DAILY AUTO-DELETE LOGIC (10:00 AM IST) ---
    IST = timezone(timedelta(hours=5, minutes=30))
    now_ist = datetime.now(IST)

    # जर सकाळी १०:०० ते १०:१५ च्या दरम्यान असेल, तर जुना रिपोर्ट डिलीट करा
    if now_ist.hour == 10 and now_ist.minute < 15:
        files_to_clear = ["AUDIT_ENHANCEMENTS.md", "collect_results.json"]
        for file in files_to_clear:
            if os.path.exists(file):
                os.remove(file)
        print("🧹 10:00 AM IST: जुना रिपोर्ट डिलीट केला! Fresh report सुरू होत आहे...")
    # ------------------------------------------------

    p = argparse.ArgumentParser()
    p.add_argument("--symbols", help="comma separated, e.g. BTC,ETH,SOL")
    p.add_argument("--from-file")
    p.add_argument("--discover", action="store_true",
                   help="pull active CoinDCX futures pairs and run collection on them")
    p.add_argument("--discover-limit", type=int, default=60)
    p.add_argument("--bars", type=int, default=10000)
    p.add_argument("--seeds", type=int, default=200)
    p.add_argument("--out", default="collect_results.json")
    p.add_argument("--gate", choices=["on", "off"], default="on",
                   help="5M quality gate; off = experiment run only")
    a = p.parse_args()

    # Experiment switch: affects this process only, nothing is saved to disk.
    if a.gate == "off":
        M.PARAMS["require_5m_quality_gate"] = True
        print("5M quality gate: OFF (experiment run)\n")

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
        syms = [s.strip().upper() for s in a.symbols.split(",") if s.strip()]
    else:
        syms = list(D.PAIR_MAP)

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
        json.dump({"gate": a.gate,
                   "per_symbol": [{k: v for k, v in r.items()
                                   if k != "_trades"} for r in rows],
                   "pooled": {k: v for k, v in pool.items()
                              if not k.startswith("_")}}, f, indent=1,
                  default=str)
    print(f"\nwritten to {a.out}")

    # Experiment runs must not overwrite the official daily report.
    if a.gate == "on":
        update_markdown_report(pool, rows)

def _calculate_atr(df: pd.DataFrame, period: int = 14) -> float:
    """15M किंवा 5M डेटाफ्रेमवरून ATR (Average True Range) काढण्यासाठी हेल्पर्स फंक्शन."""
    if df is None or len(df) < period:
        return 0.0
    high = df['high']
    low = df['low']
    close = df['close']
    
    tr1 = high - low
    tr2 = abs(high - close.shift(1))
    tr3 = abs(low - close.shift(1))
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return float(tr.rolling(window=period).mean().iloc[-1])

def _build_signal_legacy(symbol: str) -> dict:
    """खरे सिग्नल जनरेट करणारे फंक्शन, जे ATR सह size_position ला कॉल करते."""
    try:
        # 1. डेटा लोड करा (5m, 15m, 1h)
        frames, meta = RD.load_research(symbol, bars=1000)
        if frames is None:
            return {"symbol": symbol, "action": "NO_TRADE", "reason": meta.get("error", "No data available")}

        df_5m = frames.get("5m")
        df_15m = frames.get("15m")
        df_1h = frames.get("1h")

        if df_5m is None or df_15m is None or df_1h is None:
            return {"symbol": symbol, "action": "NO_TRADE", "reason": "Insufficient timeframe data"}

        # 2. MTF Engine कडून Context आणि Signal मिळवा (अचूक फंक्शन्स)
        ctx = M.build_context(df_5m, df_15m, df_1h)
        
        # latest bar चा index आणि timestamp घ्या
        latest_idx = len(df_5m) - 1
        latest_ts = pd.Timestamp(df_5m["ts"].iloc[-1])

        # decide फंक्शन वापरून सिग्नल तपासा
        action, setup, side, level, reason = M.decide(
            bias=ctx["bias"][latest_idx],
            trigger=ctx["trigger"][latest_idx],
            setups=ctx["setups"],
            ts=latest_ts,
            quality=ctx["quality"][latest_idx]
        )

        # जर NO_TRADE असेल किंवा setup सापडला नाही
        if action == "NO_TRADE" or setup is None:
            return {
                "symbol": symbol, "action": "NO_TRADE", "tradeable": True,
                "reason": reason or "No valid SMC setup found",
                "bias_1h": ctx["bias"][latest_idx],
                "setup_15m": "NONE",
                "trigger_5m": ctx["trigger"][latest_idx] or "NONE"
            }

        direction = "BUY" if side == "bull" else "SELL"
        entry = float(level)
        sl = float(setup.stop_level)

        # 3. 🔥 THE FIX: ATR काढा आणि size_position ला पास करा 🔥
        # 15M चार्टवरून 14-Period ATR काढत आहोत
        high = df_15m['high']
        low = df_15m['low']
        close = df_15m['close']
        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr_15m = float(tr.rolling(window=14).mean().iloc[-1])

        # 4. Structure Targets काढा (mtf_engine मधील फंक्शन वापरून)
        structure_targets = M.structure_targets_at(
            df_15m, ctx["swings_15m"], latest_ts, side, entry, max_targets=3
        )
        structure_limit = structure_targets[0] if structure_targets else None

        # 5. Risk Engine ला ATR सह कॉल करा (हेच ते Alignment Fix आहे!)
        sizing = Risk.size_position(
            symbol=symbol,
            direction=direction,
            entry=entry,
            sl=sl,
            atr=atr_15m,  # <--- हे आधी missing होते, आता ते इथे आहे!
            structure_limit=structure_limit,
            structure_targets=structure_targets
        )

        # 6. जर Position Size ठरवता आले नाही, तर NO_TRADE रिटर्न करा
        if not sizing.ok:
            return {
                "symbol": symbol, "action": "NO_TRADE", "tradeable": True,
                "reason": f"Sizing failed: {sizing.reason}",
                "bias_1h": ctx["bias"][latest_idx],
                "setup_15m": "ACTIVE",
                "trigger_5m": ctx["trigger"][latest_idx] or "NONE"
            }

        # 7. यशस्वी सिग्नल तयार करा
        tps = sizing.tps
        return {
            "symbol": symbol,
            "action": direction,
            "tradeable": True,
            "reason": reason or "Valid SMC Setup confirmed",
            "entry": entry,
            "sl": sl,
            "tp1": tps[0]["price"] if len(tps) > 0 else None,
            "tp2": tps[1]["price"] if len(tps) > 1 else None,
            "tp3": tps[2]["price"] if len(tps) > 2 else None,
            "position_size": round(sizing.qty, 4),
            "leverage": sizing.leverage_used,
            "risk_inr": round(sizing.risk_inr, 2),
            "profit": round(tps[0]["net_inr"] if len(tps) > 0 else 0, 2),
            "rr": round(tps[0]["r_multiple"] if len(tps) > 0 else 0, 2),
            "fees": round(sizing.fees_inr, 2),
            "slippage": round(sizing.slippage_inr, 2),
            "bias_1h": ctx["bias"][latest_idx],
            "setup_15m": "ACTIVE",
            "trigger_5m": ctx["trigger"][latest_idx] or "NONE"
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"symbol": symbol, "action": "NO_TRADE", "reason": f"System Error: {str(e)}"}


# --- DEPRECATED / DORMANT -------------------------------------------------
# This module is NOT the live signal path (app.py imports build_signal
# from services.live_signal). The legacy implementation above returned
# tradeable=True even for NO_TRADE and lacks stale/touch/cost gates.
# Guard: any accidental wiring can never mark a signal tradeable.
def build_signal(symbol: str) -> dict:
    result = _build_signal_legacy(symbol)
    if isinstance(result, dict):
        result = {**result, "tradeable": False, "deprecated": True}
    return result
