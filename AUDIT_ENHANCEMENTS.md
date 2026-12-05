# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-12-04 (Auto-Generated via collect.py)  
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
- **Pooled Edge (INR):** 20.0
- **Standard Error:** 9.9
- **Sigma (Z-Score):** 2.02
- **Significant at 95%:** True
- **Pooled Net PnL (INR):** -1736.0
- **Pooled Profit Factor:** 0.82
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BTC | 4 | 50.0% | 3.04 | 754.2 | -493.9 | +180.6 | 3017.0 | 3/4 |
| ETH | 7 | 14.3% | 0.12 | -563.9 | -255.5 | -27.7 | -3947.0 | 3/4 |
| SOL | 2 | 0.0% | 0.0 | -194.0 | -251.4 | +8.9 | -388.0 | 4/4 |
| XRP | 4 | 0.0% | 0.0 | -349.8 | -103.0 | -122.1 | -1399.0 | 2/4 |
| AVAX | 1 | 0.0% | 0.0 | -260.0 | -134.9 | +80.2 | -260.0 | 2/4 |
| ADA | 2 | 50.0% | 1.28 | 28.0 | -91.6 | -39.1 | 56.0 | 2/4 |
| BANK | 1 | 100.0% | n/a | 1111.0 | -163.9 | +12.9 | 1111.0 | 3/4 |
| BNB | 7 | 14.3% | 0.75 | -48.0 | -184.5 | +37.8 | -336.0 | 4/4 |
| HBAR | 1 | 0.0% | 0.0 | -280.0 | -147.5 | +139.3 | -280.0 | 4/4 |
| DOT | 1 | 100.0% | n/a | 330.0 | -131.5 | +47.0 | 330.0 | 3/4 |
| 1000PEPE | 1 | 100.0% | n/a | 360.0 | -174.5 | +111.1 | 360.0 | 2/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
