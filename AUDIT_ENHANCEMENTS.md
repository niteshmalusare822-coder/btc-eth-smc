# 📅 Daily SMC MTF Audit Report

**Date (T-1, IST):** 2027-01-01 — trades that exited yesterday IST  
**Generated:** 2027-01-02 14:09 IST via collect.py (GitHub Action)  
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
- **Pooled Edge (INR/trade, full OOS window):** 42.3
- **Standard Error:** 4.0
- **Sigma (Z-Score):** 10.6
- **Significant at 95%:** True
- **Measured Arm:** SMC_MTF
- **Matched Null:** MATCHED_RANDOM_vs_SMC_MTF

## T-1 Day Results (2027-01-01 IST only, core symbols — SKYAI/XAU excluded)
- **Total Trades Pooled (T-1):** 5
- **Pooled Net PnL (INR, T-1):** -45.0
- **Pooled Profit Factor (T-1):** 0.55
- **Long (T-1):** {'trades': 4, 'win_rate_pct': 50.0, 'per_trade_inr': -16.0, 'net_inr': -64.0}
- **Short (T-1):** {'trades': 1, 'win_rate_pct': 100.0, 'per_trade_inr': 19.0, 'net_inr': 19.0}

## Observation-Only Symbols (T-1, not pooled — unvalidated)
- **Symbols:** SKYAI, XAU
- **Trades (T-1):** 1
- **Net PnL (INR, T-1):** -50.0
- **Profit Factor (T-1):** 0.0
- SKYAI (HIGH RISK) and XAU (gold) are observation-only; their results never enter the pooled headline or verdict.

## Verdict
> NO-GO — relative edge may be positive, but pooled net P&L is not profitable after costs. Keep the strategy in research and improve/validate the rules before deployment.

## Profitability Gate
A relative edge is not enough for production. The strategy is **not considered profitable** unless OOS net P&L is positive, pooled/trade-level profit factor is above 1, the OOS sample is sufficient, walk-forward remains stable, and sensitivity runs do not collapse. A negative pooled net P&L is always a **NO-GO** even when the matched-random edge is positive.

## Per-Symbol Performance Table (T-1 trades only)
| Symbol | Trades (T-1) | Win% (T-1) | PF (T-1) | Expectancy (INR, T-1) | Random Mean (full OOS) | Edge (full OOS) | Net PnL (INR, T-1) | WF Folds (full OOS) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| XRP | 1 | 100.0% | n/a | 19.0 | -64.6 | +39.1 | 19.0 | 4/4 |
| DEXE | 2 | 100.0% | n/a | 18.0 | -60.3 | +39.6 | 36.0 | 4/4 |
| HBAR | 2 | 0.0% | 0.0 | -50.0 | -58.6 | +43.9 | -100.0 | 4/4 |
| SKYAI | 1 | 0.0% | 0.0 | -50.0 | -83.3 | +63.3 | -50.0 | 4/4 |

---
*Note: This report is dynamically updated by the automated daily GitHub Action using `collect.py`.*
