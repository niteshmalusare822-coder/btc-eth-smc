# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-12-07 (Auto-Generated via collect.py)  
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
- **Total Trades Pooled:** 31
- **Pooled Edge (INR):** 24.7
- **Standard Error:** 13.2
- **Sigma (Z-Score):** 1.87
- **Significant at 95%:** False
- **Pooled Net PnL (INR):** -1553.0
- **Pooled Profit Factor:** 0.73
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BTC | 1 | 0.0% | 0.0 | -700.0 | -126.6 | +202.2 | -700.0 | 2/4 |
| ETH | 1 | 100.0% | n/a | 605.0 | -337.9 | +162.3 | 605.0 | 3/3 |
| SOL | 2 | 100.0% | n/a | 276.0 | -143.8 | +192.7 | 552.0 | 4/4 |
| XRP | 4 | 50.0% | 1.55 | 76.5 | -62.2 | -70.6 | 306.0 | 1/4 |
| AVAX | 4 | 25.0% | 0.42 | -110.5 | -121.8 | -33.8 | -442.0 | 3/4 |
| DOGE | 3 | 66.7% | 1.12 | 9.0 | -51.6 | -81.7 | 27.0 | 1/4 |
| ADA | 3 | 0.0% | 0.0 | -273.3 | -151.0 | +0.8 | -820.0 | 1/4 |
| DEXE | 2 | 50.0% | 0.88 | -24.5 | -110.6 | +115.4 | -49.0 | 3/4 |
| BANK | 2 | 0.0% | 0.0 | -362.0 | -144.0 | -99.2 | -724.0 | 2/4 |
| BNB | 4 | 50.0% | 1.75 | 83.2 | -99.2 | +59.6 | 333.0 | 3/4 |
| SUI | 2 | 0.0% | 0.0 | -197.5 | -12.9 | -22.2 | -395.0 | 2/4 |
| BCH | 1 | 0.0% | 0.0 | -427.0 | -115.6 | -73.0 | -427.0 | 3/4 |
| DOT | 2 | 50.0% | 1.94 | 90.5 | -190.6 | +38.7 | 181.0 | 3/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
