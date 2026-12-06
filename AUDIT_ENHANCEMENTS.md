# 📅 Daily SMC MTF Audit Report (Auto-Reset at 10:00 AM IST)

**Author:** Elite Quant Algorithmic Trader | SMC Specialist  
**Date:** 2026-12-05 (Auto-Generated via collect.py)  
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
- **Total Trades Pooled:** 17
- **Pooled Edge (INR):** 8.1
- **Standard Error:** 9.8
- **Sigma (Z-Score):** 0.83
- **Significant at 95%:** False
- **Pooled Net PnL (INR):** -4169.0
- **Pooled Profit Factor:** 0.26
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% | PF | Expectancy (INR) | Random Mean (OOS) | Edge (OOS) | Net PnL (INR) | WF Folds (OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BTC | 1 | 0.0% | 0.0 | -713.0 | -419.3 | +217.3 | -713.0 | 2/4 |
| ETH | 1 | 0.0% | 0.0 | -714.0 | -236.3 | -147.9 | -714.0 | 2/4 |
| XRP | 2 | 0.0% | 0.0 | -481.0 | -39.1 | -176.4 | -962.0 | 2/4 |
| AVAX | 1 | 0.0% | 0.0 | -211.0 | -112.0 | -69.7 | -211.0 | 2/4 |
| LINK | 3 | 0.0% | 0.0 | -329.7 | -143.0 | -52.5 | -989.0 | 2/4 |
| DOGE | 1 | 0.0% | 0.0 | -157.0 | -90.2 | -90.6 | -157.0 | 2/4 |
| DEXE | 1 | 100.0% | n/a | 792.0 | 159.1 | +105.9 | 792.0 | 3/3 |
| SUI | 1 | 100.0% | n/a | 429.0 | -43.9 | +35.4 | 429.0 | 3/4 |
| HBAR | 1 | 100.0% | n/a | 229.0 | -120.0 | +102.9 | 229.0 | 3/4 |
| LTC | 2 | 0.0% | 0.0 | -331.0 | -58.1 | -6.7 | -662.0 | 3/4 |
| BCH | 2 | 50.0% | 0.09 | -255.5 | -100.1 | +7.8 | -511.0 | 4/4 |
| 1000PEPE | 1 | 0.0% | 0.0 | -700.0 | -290.7 | +13.7 | -700.0 | 1/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
