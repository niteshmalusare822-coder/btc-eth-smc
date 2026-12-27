# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-12-26 (Auto-Generated via collect.py)  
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
- **Total Trades Pooled:** 8
- **Pooled Edge (INR):** 42.5
- **Standard Error:** 3.8
- **Sigma (Z-Score):** 11.21
- **Significant at 95%:** True
- **Pooled Net PnL (INR):** -40.0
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
| BTC | 1 | 0.0% | 0.0 | -50.0 | -54.2 | +38.0 | -50.0 | 4/4 |
| ETH | 1 | 100.0% | n/a | 42.0 | -49.5 | +57.0 | 42.0 | 4/4 |
| SOL | 1 | 0.0% | 0.0 | -50.0 | -52.2 | +43.1 | -50.0 | 4/4 |
| XRP | 1 | 100.0% | n/a | 9.0 | -61.5 | +35.8 | 9.0 | 4/4 |
| AVAX | 1 | 0.0% | 0.0 | -50.0 | -50.1 | +32.2 | -50.0 | 4/4 |
| LINK | 1 | 100.0% | n/a | 14.0 | -67.0 | +46.2 | 14.0 | 3/4 |
| ADA | 2 | 100.0% | n/a | 22.5 | -68.9 | +68.7 | 45.0 | 4/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
