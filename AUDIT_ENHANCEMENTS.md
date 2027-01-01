# 📅 Daily SMC MTF Audit Report

**Date (T-1, IST):** 2026-12-31 — trades that exited yesterday IST  
**Generated:** 2027-01-01 23:15 IST via collect.py (GitHub Action)  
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
- **Pooled Edge (INR/trade, full OOS window):** 42.0
- **Standard Error:** 4.0
- **Sigma (Z-Score):** 10.58
- **Significant at 95%:** True
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## T-1 Day Results (2026-12-31 IST only, core symbols — SKYAI/XAU excluded)
- **Total Trades Pooled (T-1):** 5
- **Pooled Net PnL (INR, T-1):** -169.0
- **Pooled Profit Factor (T-1):** 0.15
- **Long (T-1):** {'trades': 5, 'win_rate_pct': 20.0, 'per_trade_inr': -33.8, 'net_inr': -169.0}
- **Short (T-1):** {'trades': 0}

## Observation-Only Symbols (T-1, not pooled — unvalidated)
- **Symbols:** SKYAI, XAU
- **Trades (T-1):** 1
- **Net PnL (INR, T-1):** 70.0
- **Profit Factor (T-1):** None
- SKYAI (HIGH RISK) and XAU (gold) are observation-only; their results never enter the pooled headline or verdict.

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% (T-1) | PF (T-1) | Expectancy (INR, T-1) | Random Mean (full OOS) | Edge (full OOS) | Net PnL (INR, T-1) | WF Folds (full OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| SOL | 1 | 0.0% | 0.0 | -50.0 | -60.3 | +58.5 | -50.0 | 4/4 |
| ADA | 1 | 0.0% | 0.0 | -50.0 | -40.1 | +49.0 | -50.0 | 4/4 |
| LTC | 2 | 50.0% | 0.62 | -9.5 | -70.1 | +39.1 | -19.0 | 4/4 |
| BCH | 1 | 0.0% | 0.0 | -50.0 | -84.4 | +48.0 | -50.0 | 4/4 |
| SKYAI | 1 | 100.0% | n/a | 70.0 | -83.3 | +63.3 | 70.0 | 4/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
