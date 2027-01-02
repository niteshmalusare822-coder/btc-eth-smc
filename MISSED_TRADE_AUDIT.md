# Missed Trade Audit (generated with AUDIT_ENHANCEMENTS.md)

**Date (T-1, IST):** 2027-01-01  
**Generated:** 2027-01-02 11:06 IST via audit_missed.py  
**Strategy profile:** `paper_measurable` — PAPER PROFILE — not live, edge unproven  
**TP ladder (R):** [1.0, 1.5, 2.0] · **Risk:** 0.50% of capital  
**Data source:** coindcx (research loader label; venue per load is not independently verified)  
**Window:** 2027-01-01 (full IST day)  
**Symbols audited:** 19 of 19

```text
A) Unique setups by final outcome (what actually happened to each setup)
      24  NO_REACHABLE_TARGETS
      16  ALERT

B) 5M bars by first blocking gate (time spent blocked, not trade count)
    4014  SETUP_EXPIRED
     860  WEAK_5M_CONFIRMATION
     303  SETUP_MITIGATED
     121  NO_REACHABLE_TARGETS
      85  ALERT
      84  LOW_CONTEXT_SCORE
       3  EXPIRED
       2  INVALIDATED

D) Where to look (report only, nothing here is applied automatically)

   NO_REACHABLE_TARGETS  (24)
      file : risk.py
      where: _rupee_targets() (risk.py:386), TP_R_LADDER default (risk.py:70) overridden by profile tp_r_ladder; structure_limit from services/live_signal.py:233/374 and backtest.py:418
      find : grep -n "TP_R_LADDER\|structure_limit\|def _rupee_targets" risk.py services/live_signal.py backtest.py
      try  : Paper profile TP1 is already 1.0R (ladder 1.0/1.5/2.0); check structure_limit reachability instead
      try  : A/B: structure_limit = farthest swing instead of the nearest, behind a flag
      try  : Check stop width first: a very wide OB-wick stop makes even 1.0R unreachable by construction
      note : Audit sizing now passes paper tp_r_ladder + causal atr_5m, matching live_signal.py.

C) Last bar of the window, per symbol

BTC
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 0 setups seen)

ETH
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 1 setups seen)

SOL
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 3 setups seen)

XRP
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ❌
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_REACHABLE_TARGETS
  (last bar of window 2027-01-01 18:25:00 UTC, 3 setups seen)

AVAX
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 2 setups seen)

LINK
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 1 setups seen)

DOGE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2027-01-01 18:25:00 UTC, 1 setups seen)

ADA
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2027-01-01 18:25:00 UTC, 2 setups seen)

DEXE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 3 setups seen)

BANK
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2027-01-01 18:25:00 UTC, 2 setups seen)

BNB
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 1 setups seen)

SUI
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 3 setups seen)

HBAR
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 4 setups seen)

LTC
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 1 setups seen)

BCH
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 3 setups seen)

DOT
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ❌
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_REACHABLE_TARGETS
  (last bar of window 2027-01-01 18:25:00 UTC, 7 setups seen)

1000PEPE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ✅
  Entry Valid        ✅
  Cost Gate          ✅
  Root cause: LOW_CONTEXT_SCORE
  (last bar of window 2027-01-01 18:25:00 UTC, 1 setups seen)

XAU
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2027-01-01 18:25:00 UTC, 0 setups seen)

SKYAI
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2027-01-01 18:25:00 UTC, 2 setups seen)
```

> This shows WHICH gate blocked a trade, not whether the gate was wrong. A gate is only relaxed after out-of-sample evidence.

---
*Note: updated by the same daily GitHub Action as AUDIT_ENHANCEMENTS.md.*
