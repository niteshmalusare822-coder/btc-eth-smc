# Missed Trade Audit (generated with AUDIT_ENHANCEMENTS.md)

**Date:** 2026-12-16 (Auto-Generated via audit_missed.py)  
**Window:** 2026-12-16 (full IST day)  
**Symbols audited:** 17 of 17

```text
A) Unique setups by final outcome (what actually happened to each setup)

B) 5M bars by first blocking gate (time spent blocked, not trade count)
    4769  NO_SETUP
     120  HTF_NEUTRAL
       7  SETUP_WRONG_WAY

D) Where to look (report only, nothing here is applied automatically)

   NO_SETUP  (4769)
      file : mtf_engine.py
      where: find_setups()
      find : grep -n "def find_setups" mtf_engine.py
      try  : Normal when the market has not produced a displacement. Not a fault.

   HTF_NEUTRAL  (120)
      file : mtf_engine.py
      where: htf_bias_series()
      find : grep -n "def htf_bias_series" mtf_engine.py
      try  : Quality filter. Do not relax.

   SETUP_WRONG_WAY  (7)
      file : mtf_engine.py
      where: _evaluate()
      find : grep -n "def _evaluate" mtf_engine.py
      try  : Quality filter. Do not relax.

C) Last bar of the window, per symbol

BTC
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

ETH
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

SOL
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

XRP
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

AVAX
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

LINK
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

DOGE
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

ADA
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

DEXE
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

BANK
  1H Bias            ❌
  15M Setup          -
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: HTF_NEUTRAL
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

BNB
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

SUI
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

HBAR
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

LTC
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

BCH
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

DOT
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)

1000PEPE
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-16 18:25:00, 0 setups seen)
```

> This shows WHICH gate blocked a trade, not whether the gate was wrong. A gate is only relaxed after out-of-sample evidence.

---
*Note: updated by the same daily GitHub Action as AUDIT_ENHANCEMENTS.md.*
