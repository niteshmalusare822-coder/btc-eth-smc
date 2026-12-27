# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-12-27 (Auto-Generated via collect.py)  
**Objective:** Measure the production SMC_MTF rules against a matched-random null, then improve only when the improvement survives out-of-sample testing, walk-forward validation, and sensitivity checks.

## Canonical Strategy / Execution Contract
- **Measured arm:** `SMC_MTF`
- **Matched null:** `MATCHED_RANDOM_vs_SMC_MTF`
- **Risk cap:** Rs.700 inclusive of fees and slippage
- **Backtest max cost gate:** 0.75R
- **1H bias / 15M setup / 5M trigger:** trigger is informational; 5M quality blocks only when explicitly enabled
- **Retest requirement:** True
- **Structure confirmation:** True
- **Entry model:** `limit_ote` at the canonical POI edge

## Executive Summary & Latest Pooled Metrics
- **Total Symbols Usable:** 17
- **Total Trades Pooled:** 22
- **Pooled Edge (INR):** 44.7
- **Standard Error:** 4.0
- **Sigma (Z-Score):** 11.11
- **Significant at 95%:** True
- **Pooled Net PnL (INR):** -165.0
- **Pooled Profit Factor:** 0.63
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BTC | 3 | 66.7% | 1.0 | 0.0 | -55.4 | +39.2 | 0.0 | 4/4 |
| ETH | 2 | 50.0% | 0.64 | -9.0 | -51.2 | +58.7 | -18.0 | 4/4 |
| SOL | 2 | 100.0% | n/a | 19.5 | -51.8 | +45.2 | 39.0 | 4/4 |
| XRP | 1 | 100.0% | n/a | 20.0 | -65.8 | +41.3 | 20.0 | 4/4 |
| AVAX | 1 | 100.0% | n/a | 12.0 | -48.2 | +33.2 | 12.0 | 4/4 |
| LINK | 1 | 100.0% | n/a | 16.0 | -65.2 | +50.7 | 16.0 | 3/4 |
| DOGE | 1 | 100.0% | n/a | 19.0 | -87.2 | +45.8 | 19.0 | 4/4 |
| ADA | 1 | 0.0% | 0.0 | -50.0 | -65.9 | +63.1 | -50.0 | 4/4 |
| DEXE | 1 | 0.0% | 0.0 | -50.0 | -57.0 | +41.6 | -50.0 | 4/4 |
| BNB | 2 | 50.0% | 0.46 | -13.5 | -57.3 | +33.7 | -27.0 | 4/4 |
| HBAR | 2 | 50.0% | 0.62 | -9.5 | -60.1 | +56.4 | -19.0 | 4/4 |
| LTC | 1 | 0.0% | 0.0 | -50.0 | -75.1 | +37.1 | -50.0 | 4/4 |
| DOT | 3 | 66.7% | 0.86 | -2.3 | -70.8 | +52.8 | -7.0 | 4/4 |
| 1000PEPE | 1 | 0.0% | 0.0 | -50.0 | -50.7 | +44.4 | -50.0 | 4/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
