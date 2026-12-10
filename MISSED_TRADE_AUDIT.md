# Missed Trade Audit (generated with AUDIT_ENHANCEMENTS.md)

**Date:** 2026-12-10 (Auto-Generated via audit_missed.py)  
**Window:** 2026-12-10 (full IST day)  
**Symbols audited:** 17 of 17

```text
A) Unique setups by final outcome (what actually happened to each setup)
      10  NO_REACHABLE_TARGETS
       1  ALERT

B) 5M bars by first blocking gate (time spent blocked, not trade count)
    4426  NO_SETUP
     224  WEAK_5M_CONFIRMATION
     211  SETUP_WRONG_WAY
      33  NO_REACHABLE_TARGETS
       1  ALERT
       1  INVALIDATED

D) Where to look (report only, nothing here is applied automatically)

   NO_REACHABLE_TARGETS  (10)
      file : risk.py
      where: _rupee_targets() (about line 331), TP_R_LADDER (about line 56); structure_limit is passed from live_signal.py (~143) and backtest.py (~311)
      find : grep -n "TP_R_LADDER\|structure_limit\|def _rupee_targets" risk.py services/live_signal.py backtest.py
      try  : A/B: lower the minimum R of TP1 in TP_R_LADDER (1.5 -> 1.0), behind a flag, default unchanged
      try  : A/B: structure_limit = farthest swing instead of the nearest, behind a flag
      try  : Check stop width first: a very wide OB-wick stop makes 1.5R unreachable by construction
      note : Live does not pass atr to size_position(); backtest does. Align that before comparing.

C) Last bar of the window, per symbol

BTC
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 1 setups seen)

ETH
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 0 setups seen)

SOL
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 0 setups seen)

XRP
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 0 setups seen)

AVAX
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ❌
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_REACHABLE_TARGETS
  (last bar of window 2026-12-10 18:25:00, 2 setups seen)

LINK
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 1 setups seen)

DOGE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  Target Reachable   ❌
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_REACHABLE_TARGETS
  (last bar of window 2026-12-10 18:25:00, 1 setups seen)

ADA
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 0 setups seen)

DEXE
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 1 setups seen)

BANK
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 0 setups seen)

BNB
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 1 setups seen)

SUI
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 1 setups seen)

HBAR
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 0 setups seen)

LTC
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 1 setups seen)

BCH
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 0 setups seen)

DOT
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 1 setups seen)

1000PEPE
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-10 18:25:00, 1 setups seen)
```

> This shows WHICH gate blocked a trade, not whether the gate was wrong. A gate is only relaxed after out-of-sample evidence.

---
*Note: updated by the same daily GitHub Action as AUDIT_ENHANCEMENTS.md.*
