# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-12-02 (Auto-Generated via collect.py)  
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
- **Total Trades Pooled:** 18
- **Pooled Edge (INR):** 68.3
- **Standard Error:** 6.4
- **Sigma (Z-Score):** 10.7
- **Significant at 95%:** True
- **Pooled Net PnL (INR):** -1202.0
- **Pooled Profit Factor:** 0.4
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| DOGE | 1 | 0.0% | 0.0 | -143.0 | -146.0 | +67.2 | -143.0 | 4/4 |
| ADA | 2 | 100.0% | n/a | 93.5 | -91.9 | +93.6 | 187.0 | 4/4 |
| BANK | 8 | 12.5% | 0.13 | -154.2 | -120.5 | +85.1 | -1234.0 | 4/4 |
| SUI | 1 | 100.0% | n/a | 88.0 | -126.7 | +34.0 | 88.0 | 4/4 |
| HBAR | 1 | 0.0% | 0.0 | -132.0 | -110.9 | +55.7 | -132.0 | 4/4 |
| LTC | 3 | 100.0% | n/a | 114.0 | -73.9 | +26.3 | 342.0 | 3/4 |
| BCH | 1 | 0.0% | 0.0 | -158.0 | -87.6 | +88.3 | -158.0 | 4/4 |
| DOT | 1 | 0.0% | 0.0 | -152.0 | -110.3 | +59.6 | -152.0 | 4/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
