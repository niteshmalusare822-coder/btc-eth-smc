# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-12-06 (Auto-Generated via collect.py)  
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
- **Total Trades Pooled:** 11
- **Pooled Edge (INR):** 17.9
- **Standard Error:** 10.3
- **Sigma (Z-Score):** 1.74
- **Significant at 95%:** False
- **Pooled Net PnL (INR):** -2005.0
- **Pooled Profit Factor:** 0.31
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| ETH | 2 | 50.0% | 0.84 | -57.5 | -398.3 | +162.3 | -115.0 | 3/3 |
| SOL | 2 | 0.0% | 0.0 | -197.0 | -171.9 | +189.6 | -394.0 | 4/4 |
| LINK | 1 | 0.0% | 0.0 | -182.0 | -147.6 | -46.4 | -182.0 | 1/4 |
| DOGE | 1 | 0.0% | 0.0 | -275.0 | -40.8 | -72.1 | -275.0 | 1/4 |
| DEXE | 1 | 0.0% | 0.0 | -337.0 | -70.6 | +115.4 | -337.0 | 3/4 |
| BANK | 1 | 0.0% | 0.0 | -416.0 | -134.2 | -107.7 | -416.0 | 2/4 |
| LTC | 2 | 50.0% | 0.79 | -38.0 | -89.3 | +9.3 | -76.0 | 2/4 |
| BCH | 1 | 0.0% | 0.0 | -210.0 | -89.7 | -59.2 | -210.0 | 3/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
