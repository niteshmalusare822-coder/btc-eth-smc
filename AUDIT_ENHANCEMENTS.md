# 📅 Daily SMC MTF Audit Report

**Date (T-1, IST):** 2026-12-27 — trades that exited yesterday IST  
**Generated:** 2026-12-28 20:12 IST via collect.py (GitHub Action)  
**Strategy profile:** `paper_measurable` — PAPER PROFILE — not live, edge unproven  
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
- **Total Symbols Usable:** 17
- **Pooled Edge (INR/trade, full OOS window):** 44.7
- **Standard Error:** 4.1
- **Sigma (Z-Score):** 11.03
- **Significant at 95%:** True
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## T-1 Day Results (2026-12-27 IST only)
- **Total Trades Pooled (T-1):** 22
- **Pooled Net PnL (INR, T-1):** -165.0
- **Pooled Profit Factor (T-1):** 0.63
- **Long (T-1):** {'trades': 7, 'win_rate_pct': 42.9, 'per_trade_inr': -18.9, 'net_inr': -132.0}
- **Short (T-1):** {'trades': 15, 'win_rate_pct': 66.7, 'per_trade_inr': -2.2, 'net_inr': -33.0}

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% (T-1) | PF (T-1) | Expectancy (INR, T-1) | Random Mean (full OOS) | Edge (full OOS) | Net PnL (INR, T-1) | WF Folds (full OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BTC | 3 | 66.7% | 1.0 | 0.0 | -55.4 | +39.2 | 0.0 | 4/4 |
| ETH | 2 | 50.0% | 0.64 | -9.0 | -54.8 | +57.9 | -18.0 | 4/4 |
| SOL | 2 | 100.0% | n/a | 19.5 | -51.8 | +45.2 | 39.0 | 4/4 |
| XRP | 1 | 100.0% | n/a | 20.0 | -68.4 | +38.6 | 20.0 | 4/4 |
| AVAX | 1 | 100.0% | n/a | 12.0 | -54.1 | +36.2 | 12.0 | 4/4 |
| LINK | 1 | 100.0% | n/a | 16.0 | -72.2 | +55.4 | 16.0 | 4/4 |
| DOGE | 1 | 100.0% | n/a | 19.0 | -84.9 | +42.6 | 19.0 | 4/4 |
| ADA | 1 | 0.0% | 0.0 | -50.0 | -61.2 | +60.9 | -50.0 | 4/4 |
| DEXE | 1 | 0.0% | 0.0 | -50.0 | -57.0 | +41.6 | -50.0 | 4/4 |
| BNB | 2 | 50.0% | 0.46 | -13.5 | -62.7 | +28.9 | -27.0 | 4/4 |
| HBAR | 2 | 50.0% | 0.62 | -9.5 | -60.1 | +56.4 | -19.0 | 4/4 |
| LTC | 1 | 0.0% | 0.0 | -50.0 | -75.1 | +37.1 | -50.0 | 4/4 |
| DOT | 3 | 66.7% | 0.86 | -2.3 | -70.4 | +56.0 | -7.0 | 4/4 |
| 1000PEPE | 1 | 0.0% | 0.0 | -50.0 | -60.3 | +49.6 | -50.0 | 3/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
