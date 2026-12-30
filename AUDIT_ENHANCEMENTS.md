# 📅 Daily SMC MTF Audit Report

**Date (T-1, IST):** 2026-12-29 — trades that exited yesterday IST  
**Generated:** 2026-12-30 18:19 IST via collect.py (GitHub Action)  
**Strategy profile:** `paper_measurable` — PAPER PROFILE — not live, edge unproven  
**Symbols audited:** 19 of 19  
**Data source:** coindcx (research loader label; venue per load is not independently verified)  
**Objective:** Measure the SMC_MTF rules against a matched-random null, then improve only when the improvement survives out-of-sample testing, walk-forward validation, and sensitivity checks.

## Canonical Strategy / Execution Contract (from profile_params)
- **Measured arm:** `SMC_MTF`
- **Matched null:** `MATCHED_RANDOM_vs_SMC_MTF`
- **Paper only:** True · **POI mode:** `parallel` · **Min context score:** 2.0
- **Risk:** 0.50% of Rs.10000 = Rs.50 cap inclusive of fees and slippage
- **TP ladder (R):** [1.0, 1.5, 2.0]
- **Backtest max cost gate:** 0.75R
- **1H bias mandatory:** False (scored context in this profile) / 15M setup / 5M trigger informational
- **Retest requirement:** False (scored context, not mandatory)
- **Structure confirmation:** False (scored context, not mandatory)
- **Liquidity sweep requirement:** False (scored context, not mandatory)
- **Entry model:** `limit_ote` at the canonical POI edge

## Full-Window Out-of-Sample Pooled Edge (not T-1)
- **Total Symbols Usable:** 17
- **Pooled Edge (INR/trade, full OOS window):** 42.6
- **Standard Error:** 3.9
- **Sigma (Z-Score):** 10.83
- **Significant at 95%:** True
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## T-1 Day Results (2026-12-29 IST only, core symbols — SKYAI/XAU excluded)
- **Total Trades Pooled (T-1):** 13
- **Pooled Net PnL (INR, T-1):** 60.0
- **Pooled Profit Factor (T-1):** 1.3
- **Long (T-1):** {'trades': 5, 'win_rate_pct': 60.0, 'per_trade_inr': 2.2, 'net_inr': 11.0}
- **Short (T-1):** {'trades': 8, 'win_rate_pct': 75.0, 'per_trade_inr': 6.1, 'net_inr': 49.0}

## Observation-Only Symbols (T-1, not pooled — unvalidated)
- **Symbols:** SKYAI, XAU
- **Trades (T-1):** 1
- **Net PnL (INR, T-1):** -50.0
- **Profit Factor (T-1):** 0.0
- SKYAI (HIGH RISK) and XAU (gold) are observation-only; their results never enter the pooled headline or verdict.

## Verdict
> ONE-DAY POSITIVE — T-1 pooled net P&L is positive, but one day does not prove profitability; edge remains unproven until forward, walk-forward and sensitivity confirmation.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% (T-1) | PF (T-1) | Expectancy (INR, T-1) | Random Mean (full OOS) | Edge (full OOS) | Net PnL (INR, T-1) | WF Folds (full OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| BTC | 1 | 100.0% | n/a | 16.0 | -64.3 | +34.2 | 16.0 | 4/4 |
| SOL | 1 | 100.0% | n/a | 20.0 | -44.5 | +49.9 | 20.0 | 4/4 |
| AVAX | 2 | 50.0% | 0.42 | -14.5 | -55.1 | +34.1 | -29.0 | 4/4 |
| ADA | 1 | 100.0% | n/a | 29.0 | -41.5 | +50.4 | 29.0 | 4/4 |
| DEXE | 1 | 0.0% | 0.0 | -50.0 | -55.9 | +34.6 | -50.0 | 4/4 |
| BANK | 1 | 100.0% | n/a | 56.0 | -38.5 | +62.5 | 56.0 | 4/4 |
| BNB | 1 | 100.0% | n/a | 33.0 | -56.3 | +31.5 | 33.0 | 4/4 |
| HBAR | 1 | 0.0% | 0.0 | -50.0 | -63.1 | +57.9 | -50.0 | 4/4 |
| LTC | 1 | 0.0% | 0.0 | -50.0 | -75.7 | +42.0 | -50.0 | 4/4 |
| DOT | 3 | 100.0% | n/a | 28.3 | -62.5 | +63.0 | 85.0 | 4/4 |
| SKYAI | 1 | 0.0% | 0.0 | -50.0 | -95.9 | +45.9 | -50.0 | 4/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
