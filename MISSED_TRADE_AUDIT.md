# Missed Trade Audit (generated with AUDIT_ENHANCEMENTS.md)

**Date (T-1, IST):** 2026-12-31  
**Generated:** 2027-01-01 14:42 IST via audit_missed.py  
**Strategy profile:** `paper_measurable` — PAPER PROFILE — not live, edge unproven  
**TP ladder (R):** [1.0, 1.5, 2.0] · **Risk:** 0.50% of capital  
**Data source:** coindcx (research loader label; venue per load is not independently verified)  
**Window:** 2026-12-31 (full IST day)  
**Symbols audited:** 19 of 19

```text
A) Unique setups by final outcome (what actually happened to each setup)
      33  NO_REACHABLE_TARGETS
      25  ALERT
       2  COST_GATE

B) 5M bars by first blocking gate (time spent blocked, not trade count)
    2943  SETUP_EXPIRED
    1604  WEAK_5M_CONFIRMATION
     339  SETUP_MITIGATED
     276  NO_REACHABLE_TARGETS
     213  ALERT
      84  LOW_CONTEXT_SCORE
      12  COST_GATE
       1  EXPIRED

D) Where to look (report only, nothing here is applied automatically)

   NO_REACHABLE_TARGETS  (33)
      file : risk.py
      where: _rupee_targets() (risk.py:386), TP_R_LADDER default (risk.py:70) overridden by profile tp_r_ladder; structure_limit from services/live_signal.py:233/374 and backtest.py:418
      find : grep -n "TP_R_LADDER\|structure_limit\|def _rupee_targets" risk.py services/live_signal.py backtest.py
      try  : Paper profile TP1 is already 1.0R (ladder 1.0/1.5/2.0); check structure_limit reachability instead
      try  : A/B: structure_limit = farthest swing instead of the nearest, behind a flag
      try  : Check stop width first: a very wide OB-wick stop makes even 1.0R unreachable by construction
      note : Audit sizing now passes paper tp_r_ladder + causal atr_5m, matching live_signal.py.

   COST_GATE  (2)
      file : backtest.py / services/live_signal.py
      where: MAX_COST_IN_R env (default 0.75)
      find : grep -n "MAX_COST_IN_R" backtest.py services/live_signal.py
      try  : Cost gate exists because fees eat the trade when the stop is tight. Leave it.

C) Last bar of the window, per symbol

BTC
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 2 setups seen)

ETH
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-31 18:25:00 UTC, 4 setups seen)

SOL
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 3 setups seen)

XRP
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 3 setups seen)

AVAX
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 3 setups seen)

LINK
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 2 setups seen)

DOGE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 2 setups seen)

ADA
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 4 setups seen)

DEXE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 3 setups seen)

BANK
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 1 setups seen)

BNB
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-31 18:25:00 UTC, 3 setups seen)

SUI
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-31 18:25:00 UTC, 5 setups seen)

HBAR
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 4 setups seen)

LTC
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 6 setups seen)

BCH
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-31 18:25:00 UTC, 4 setups seen)

DOT
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-31 18:25:00 UTC, 2 setups seen)

1000PEPE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-31 18:25:00 UTC, 5 setups seen)

XAU
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-31 18:25:00 UTC, 1 setups seen)

SKYAI
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ✅
  Entry Valid        ✅
  Cost Gate          ✅
  Root cause: ALERT (setup would be shown)
  (last bar of window 2026-12-31 18:25:00 UTC, 3 setups seen)
```

> This shows WHICH gate blocked a trade, not whether the gate was wrong. A gate is only relaxed after out-of-sample evidence.

---
*Note: updated by the same daily GitHub Action as AUDIT_ENHANCEMENTS.md.*
