# 📅 Daily SMC MTF Audit Report

**Date (T-1, IST):** 2026-12-28 — trades that exited yesterday IST  
**Generated:** 2026-12-29 13:23 IST via collect.py (GitHub Action)  
**Strategy profile:** `paper_measurable` — PAPER PROFILE — not live, edge unproven  
**Symbols audited:** 18 of 18  
**Data source:** coindcx (research loader label; venue per load is not independently verified)  
**Objective:** Measure the SMC_MTF rules against a matched-random null, then improve only when the improvement survives out-of-sample testing, walk-forward validation, and sensitivity checks.

## Canonical Strategy / Execution Contract (from profile_params)
- **Measured arm:** `SMC_MTF`
- **Matched null:** `MATCHED_RANDOM_vs_SMC_MTF`
- **Paper only:** True · **POI mode:** `parallel` · **Min context score:** 2.0
- **Risk:** 0.50% of Rs.10000 = Rs.50 cap inclusive of fees and slippage
- **TP ladder (R):** [1.0, 1.5, 2.0]
- **Backtest max cost gate:** 0.75R
- **1H bias mandatory:** False (scored context in this profile) / 15M setup / 5M trigger informational
- **Retest requirement:** False (scored context, not mandatory)
- **Structure confirmation:** False (scored context, not mandatory)
- **Liquidity sweep requirement:** False (scored context, not mandatory)
- **Entry model:** `limit_ote` at the canonical POI edge

## Full-Window Out-of-Sample Pooled Edge (not T-1)
- **Total Symbols Usable:** 18
- **Pooled Edge (INR/trade, full OOS window):** 41.7
- **Standard Error:** 3.9
- **Sigma (Z-Score):** 10.64
- **Significant at 95%:** True
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## T-1 Day Results (2026-12-28 IST only)
- **Total Trades Pooled (T-1):** 14
- **Pooled Net PnL (INR, T-1):** -95.0
- **Pooled Profit Factor (T-1):** 0.73
- **Long (T-1):** {'trades': 12, 'win_rate_pct': 58.3, 'per_trade_inr': 0.4, 'net_inr': 5.0}
- **Short (T-1):** {'trades': 2, 'win_rate_pct': 0.0, 'per_trade_inr': -50.0, 'net_inr': -100.0}

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% (T-1) | PF (T-1) | Expectancy (INR, T-1) | Random Mean (full OOS) | Edge (full OOS) | Net PnL (INR, T-1) | WF Folds (full OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| ETH | 2 | 50.0% | 1.02 | 0.5 | -48.0 | +58.8 | 1.0 | 4/4 |
| SOL | 1 | 100.0% | n/a | 24.0 | -49.8 | +45.6 | 24.0 | 4/4 |
| XRP | 1 | 0.0% | 0.0 | -50.0 | -73.6 | +40.8 | -50.0 | 4/4 |
| AVAX | 1 | 0.0% | 0.0 | -50.0 | -53.6 | +38.7 | -50.0 | 4/4 |
| LINK | 1 | 0.0% | 0.0 | -50.0 | -69.9 | +55.7 | -50.0 | 4/4 |
| DOGE | 1 | 0.0% | 0.0 | -50.0 | -88.5 | +48.4 | -50.0 | 4/4 |
| ADA | 2 | 100.0% | n/a | 24.5 | -62.4 | +61.0 | 49.0 | 4/4 |
| BANK | 1 | 100.0% | n/a | 86.0 | -38.5 | +62.5 | 86.0 | 4/4 |
| SUI | 1 | 100.0% | n/a | 27.0 | -73.4 | +49.3 | 27.0 | 4/4 |
| BCH | 1 | 100.0% | n/a | 18.0 | -72.3 | +50.5 | 18.0 | 4/4 |
| 1000PEPE | 2 | 0.0% | 0.0 | -50.0 | -67.6 | +48.7 | -100.0 | 3/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
