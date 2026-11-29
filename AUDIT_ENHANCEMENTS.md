# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-11-28 (Auto-Generated via collect.py)  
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
- **Total Trades Pooled:** 9
- **Pooled Edge (INR):** 69.6
- **Standard Error:** 8.7
- **Sigma (Z-Score):** 8.02
- **Significant at 95%:** True
- **Pooled Net PnL (INR):** -32.0
- **Pooled Profit Factor:** 0.97
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BTC | 1 | 100.0% | n/a | 116.0 | -480.2 | +24.3 | 116.0 | 3/4 |
| ETH | 1 | 0.0% | 0.0 | -779.0 | -402.7 | +100.7 | -779.0 | 3/4 |
| AVAX | 1 | 100.0% | n/a | 164.0 | -102.9 | +138.6 | 164.0 | 3/4 |
| LINK | 1 | 0.0% | 0.0 | -178.0 | -102.7 | +64.9 | -178.0 | 3/4 |
| DOGE | 1 | 100.0% | n/a | 151.0 | -154.4 | +14.4 | 151.0 | 3/4 |
| ADA | 1 | 0.0% | 0.0 | -144.0 | -113.5 | +102.1 | -144.0 | 4/4 |
| BANK | 2 | 100.0% | n/a | 264.5 | -81.0 | +144.1 | 529.0 | 4/4 |
| DOT | 1 | 100.0% | n/a | 109.0 | -78.0 | +102.4 | 109.0 | 3/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
