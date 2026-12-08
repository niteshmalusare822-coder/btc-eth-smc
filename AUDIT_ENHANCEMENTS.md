# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-12-08 (Auto-Generated via collect.py)  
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
- **Total Trades Pooled:** 7
- **Pooled Edge (INR):** 22.6
- **Standard Error:** 15.8
- **Sigma (Z-Score):** 1.43
- **Significant at 95%:** False
- **Pooled Net PnL (INR):** -1436.0
- **Pooled Profit Factor:** 0.17
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BTC | 1 | 0.0% | 0.0 | -700.0 | -222.2 | +168.5 | -700.0 | 2/4 |
| SOL | 1 | 100.0% | n/a | 236.0 | -143.8 | +192.7 | 236.0 | 4/4 |
| ADA | 1 | 100.0% | n/a | 65.0 | -136.1 | +21.8 | 65.0 | 2/4 |
| DEXE | 2 | 0.0% | 0.0 | -308.5 | -100.0 | +15.3 | -617.0 | 2/3 |
| BNB | 1 | 0.0% | 0.0 | -237.0 | -78.5 | +16.9 | -237.0 | 3/4 |
| 1000PEPE | 1 | 0.0% | 0.0 | -183.0 | -247.4 | -28.0 | -183.0 | 2/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
