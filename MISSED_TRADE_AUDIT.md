# Missed Trade Audit (generated with AUDIT_ENHANCEMENTS.md)

**Date:** 2026-12-27 (Auto-Generated via audit_missed.py)  
**Window:** 2026-12-27 (full IST day)  
**Symbols audited:** 17 of 17

```text
A) Unique setups by final outcome (what actually happened to each setup)
      47  NO_REACHABLE_TARGETS
      19  ALERT
       1  COST_GATE

B) 5M bars by first blocking gate (time spent blocked, not trade count)
    2085  SETUP_EXPIRED
    1227  SETUP_MITIGATED
    1062  WEAK_5M_CONFIRMATION
     292  NO_REACHABLE_TARGETS
     130  ALERT
      93  LOW_CONTEXT_SCORE
       6  COST_GATE
       1  EXPIRED

D) Where to look (report only, nothing here is applied automatically)

   NO_REACHABLE_TARGETS  (47)
      file : risk.py
      where: _rupee_targets() (about line 331), TP_R_LADDER (about line 56); structure_limit is passed from live_signal.py (~143) and backtest.py (~311)
      find : grep -n "TP_R_LADDER\|structure_limit\|def _rupee_targets" risk.py services/live_signal.py backtest.py
      try  : A/B: lower the minimum R of TP1 in TP_R_LADDER (1.5 -> 1.0), behind a flag, default unchanged
      try  : A/B: structure_limit = farthest swing instead of the nearest, behind a flag
      try  : Check stop width first: a very wide OB-wick stop makes 1.5R unreachable by construction
      note : Live does not pass atr to size_position(); backtest does. Align that before comparing.

   COST_GATE  (1)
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
  (last bar of window 2026-12-27 18:25:00, 4 setups seen)

ETH
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ✅
  Entry Valid        ✅
  Cost Gate          ✅
  Root cause: ALERT (setup would be shown)
  (last bar of window 2026-12-27 18:25:00, 4 setups seen)

SOL
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ❌
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_REACHABLE_TARGETS
  (last bar of window 2026-12-27 18:25:00, 6 setups seen)

XRP
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-27 18:25:00, 6 setups seen)

AVAX
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ❌
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_REACHABLE_TARGETS
  (last bar of window 2026-12-27 18:25:00, 3 setups seen)

LINK
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ❌
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_REACHABLE_TARGETS
  (last bar of window 2026-12-27 18:25:00, 4 setups seen)

DOGE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-27 18:25:00, 5 setups seen)

ADA
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-27 18:25:00, 4 setups seen)

DEXE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-27 18:25:00, 3 setups seen)

BANK
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-27 18:25:00, 1 setups seen)

BNB
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ✅
  Entry Valid        ✅
  Cost Gate          ❌
  Root cause: COST_GATE
  (last bar of window 2026-12-27 18:25:00, 5 setups seen)

SUI
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ❌
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_REACHABLE_TARGETS
  (last bar of window 2026-12-27 18:25:00, 5 setups seen)

HBAR
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2026-12-27 18:25:00, 3 setups seen)

LTC
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-27 18:25:00, 2 setups seen)

BCH
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-27 18:25:00, 3 setups seen)

DOT
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ✅
  Entry Valid        ✅
  Cost Gate          ✅
  Root cause: LOW_CONTEXT_SCORE
  (last bar of window 2026-12-27 18:25:00, 6 setups seen)

1000PEPE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ❌
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_REACHABLE_TARGETS
  (last bar of window 2026-12-27 18:25:00, 3 setups seen)
```

> This shows WHICH gate blocked a trade, not whether the gate was wrong. A gate is only relaxed after out-of-sample evidence.

---
*Note: updated by the same daily GitHub Action as AUDIT_ENHANCEMENTS.md.*
