# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-12-03 (Auto-Generated via collect.py)  
**Objective:** Measure the production SMC_MTF rules against a matched-random null, then improve only when the improvement survives out-of-sample testing, walk-forward validation, and sensitivity checks.

## Canonical Strategy / Execution Contract
- **Measured arm:** `SMC_MTF`
- **Matched null:** `MATCHED_RANDOM_vs_SMC_MTF`
- **Risk cap:** Rs.700 inclusive of fees and slippage
- **Backtest max cost gate:** 0.75R
- **1H bias / 15M setup / 5M trigger:** trigger is informational; 5M quality blocks only when explicitly enabled
- **Retest requirement:** False
- **Structure confirmation:** True
- **Entry model:** `limit_ote` at the canonical POI edge

## Executive Summary & Latest Pooled Metrics
- **Total Symbols Usable:** 17
- **Total Trades Pooled:** 60
- **Pooled Edge (INR):** 64.5
- **Standard Error:** 6.7
- **Sigma (Z-Score):** 9.6
- **Significant at 95%:** True
- **Pooled Net PnL (INR):** -1844.0
- **Pooled Profit Factor:** 0.81
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BTC | 3 | 33.3% | 1.94 | 463.0 | -429.9 | +132.0 | 1389.0 | 4/4 |
| SOL | 4 | 50.0% | 0.9 | -9.2 | -129.5 | +53.7 | -37.0 | 4/4 |
| XRP | 4 | 50.0% | 1.35 | 44.5 | -114.4 | +38.6 | 178.0 | 4/4 |
| AVAX | 7 | 0.0% | 0.0 | -234.1 | -103.9 | +86.2 | -1639.0 | 4/4 |
| LINK | 1 | 100.0% | n/a | 362.0 | -107.0 | +61.9 | 362.0 | 4/4 |
| ADA | 6 | 50.0% | 0.72 | -33.3 | -93.6 | +83.3 | -200.0 | 4/4 |
| BANK | 10 | 20.0% | 0.16 | -228.2 | -125.2 | +82.8 | -2282.0 | 4/4 |
| BNB | 2 | 0.0% | 0.0 | -231.0 | -97.5 | +102.5 | -462.0 | 4/4 |
| SUI | 2 | 50.0% | 1.72 | 66.5 | -124.1 | +1.9 | 133.0 | 3/4 |
| HBAR | 5 | 60.0% | 2.01 | 74.0 | -111.2 | +60.3 | 370.0 | 4/4 |
| LTC | 4 | 50.0% | 0.83 | -12.8 | -67.5 | +41.1 | -51.0 | 4/4 |
| BCH | 3 | 100.0% | n/a | 104.3 | -86.4 | +78.1 | 313.0 | 4/4 |
| DOT | 3 | 33.3% | 0.68 | -59.7 | -118.5 | +53.0 | -179.0 | 4/4 |
| 1000PEPE | 6 | 50.0% | 1.49 | 43.5 | -98.1 | +80.7 | 261.0 | 4/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
