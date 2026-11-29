# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-11-29 (Auto-Generated via collect.py)  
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
- **Total Trades Pooled:** 16
- **Pooled Edge (INR):** 58.6
- **Standard Error:** 8.4
- **Sigma (Z-Score):** 6.97
- **Significant at 95%:** True
- **Pooled Net PnL (INR):** -448.0
- **Pooled Profit Factor:** 0.76
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| AVAX | 2 | 50.0% | 0.45 | -58.5 | -115.7 | +101.5 | -117.0 | 3/4 |
| ADA | 1 | 100.0% | n/a | 168.0 | -109.6 | +83.7 | 168.0 | 4/4 |
| DEXE | 3 | 0.0% | 0.0 | -287.3 | -131.5 | +109.7 | -862.0 | 3/4 |
| BANK | 2 | 100.0% | n/a | 378.0 | -107.3 | +121.8 | 756.0 | 4/4 |
| BNB | 1 | 100.0% | n/a | 143.0 | -124.0 | +144.7 | 143.0 | 3/4 |
| SUI | 1 | 0.0% | 0.0 | -156.0 | -81.5 | -81.8 | -156.0 | 2/4 |
| HBAR | 3 | 33.3% | 0.26 | -69.3 | -117.3 | +64.6 | -208.0 | 4/4 |
| DOT | 2 | 0.0% | 0.0 | -173.0 | -73.2 | +83.8 | -346.0 | 2/4 |
| 1000PEPE | 1 | 100.0% | n/a | 174.0 | -96.1 | +92.8 | 174.0 | 4/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
