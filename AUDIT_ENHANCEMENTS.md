# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-11-30 (Auto-Generated via collect.py)  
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
- **Total Trades Pooled:** 34
- **Pooled Edge (INR):** 71.4
- **Standard Error:** 6.1
- **Sigma (Z-Score):** 11.76
- **Significant at 95%:** True
- **Pooled Net PnL (INR):** -3370.0
- **Pooled Profit Factor:** 0.43
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BTC | 2 | 0.0% | 0.0 | -662.5 | -450.9 | +91.5 | -1325.0 | 4/4 |
| ETH | 4 | 25.0% | 0.34 | -344.5 | -456.0 | +220.7 | -1378.0 | 4/4 |
| SOL | 1 | 0.0% | 0.0 | -139.0 | -127.5 | +74.0 | -139.0 | 4/4 |
| AVAX | 9 | 44.4% | 0.76 | -22.6 | -84.1 | +109.0 | -203.0 | 3/4 |
| DOGE | 1 | 100.0% | n/a | 51.0 | -136.0 | +71.7 | 51.0 | 4/4 |
| ADA | 2 | 50.0% | 0.9 | -7.5 | -96.6 | +100.7 | -15.0 | 4/4 |
| DEXE | 1 | 0.0% | 0.0 | -240.0 | -107.2 | +122.9 | -240.0 | 3/4 |
| BANK | 4 | 25.0% | 0.13 | -143.5 | -117.1 | +101.7 | -574.0 | 4/4 |
| SUI | 3 | 66.7% | 1.78 | 35.0 | -124.8 | +25.2 | 105.0 | 3/4 |
| HBAR | 1 | 100.0% | n/a | 124.0 | -107.2 | +51.2 | 124.0 | 4/4 |
| LTC | 1 | 100.0% | n/a | 149.0 | -92.8 | +26.9 | 149.0 | 4/4 |
| BCH | 1 | 100.0% | n/a | 233.0 | -96.0 | +70.1 | 233.0 | 4/4 |
| DOT | 4 | 75.0% | 0.52 | -39.5 | -100.9 | +64.0 | -158.0 | 4/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
