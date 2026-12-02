# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-12-01 (Auto-Generated via collect.py)  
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
- **Total Trades Pooled:** 13
- **Pooled Edge (INR):** 70.2
- **Standard Error:** 6.2
- **Sigma (Z-Score):** 11.31
- **Significant at 95%:** True
- **Pooled Net PnL (INR):** 428.0
- **Pooled Profit Factor:** 1.35
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> POSITIVE AND PROFITABLE SO FAR — pooled net P&L is positive, but walk-forward and sensitivity confirmation are still required before calling this a robust edge.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| ADA | 1 | 0.0% | 0.0 | -184.0 | -93.0 | +101.5 | -184.0 | 4/4 |
| DEXE | 3 | 100.0% | n/a | 236.3 | -110.1 | +134.1 | 709.0 | 4/4 |
| BANK | 3 | 66.7% | 2.44 | 68.7 | -112.8 | +102.0 | 206.0 | 4/4 |
| SUI | 1 | 0.0% | 0.0 | -155.0 | -129.3 | +28.5 | -155.0 | 3/4 |
| HBAR | 1 | 100.0% | n/a | 87.0 | -111.6 | +43.7 | 87.0 | 4/4 |
| LTC | 1 | 0.0% | 0.0 | -190.0 | -84.3 | +23.5 | -190.0 | 4/4 |
| 1000PEPE | 3 | 33.3% | 0.92 | -15.0 | -101.5 | +73.1 | -45.0 | 4/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
