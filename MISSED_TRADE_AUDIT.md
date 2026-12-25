# Missed Trade Audit (generated with AUDIT_ENHANCEMENTS.md)

**Date:** 2026-12-24 (Auto-Generated via audit_missed.py)  
**Window:** 2026-12-24 (full IST day)  
**Symbols audited:** 17 of 17

```text
A) Unique setups by final outcome (what actually happened to each setup)

B) 5M bars by first blocking gate (time spent blocked, not trade count)
    4155  NO_SETUP
     738  HTF_NEUTRAL
       3  WEAK_5M_CONFIRMATION

D) Where to look (report only, nothing here is applied automatically)

   NO_SETUP  (4155)
      file : mtf_engine.py
      where: find_setups()
      find : grep -n "def find_setups" mtf_engine.py
      try  : Normal when the market has not produced a displacement. Not a fault.

   HTF_NEUTRAL  (738)
      file : mtf_engine.py
      where: htf_bias_series()
      find : grep -n "def htf_bias_series" mtf_engine.py
      try  : Quality filter. Do not relax.

   WEAK_5M_CONFIRMATION  (3)
      file : mtf_engine.py
      where: PARAMS['require_5m_quality_gate'], volume_expansion_min, close_ratio_min
      find : grep -n "require_5m_quality_gate\|volume_expansion_min\|close_ratio_min" mtf_engine.py
      try  : A/B: gate off vs on, on in-sample bars first

C) Last bar of the window, per symbol

BTC
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

ETH
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

SOL
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

XRP
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

AVAX
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

LINK
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

DOGE
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

ADA
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

DEXE
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

BANK
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

BNB
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

SUI
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

HBAR
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

LTC
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

BCH
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

DOT
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ✅
  5M Quality         ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: WEAK_5M_CONFIRMATION
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)

1000PEPE
  1H Bias            ✅
  15M Setup          ❌
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: NO_SETUP
  (last bar of window 2026-12-24 18:25:00, 0 setups seen)
```

> This shows WHICH gate blocked a trade, not whether the gate was wrong. A gate is only relaxed after out-of-sample evidence.

---
*Note: updated by the same daily GitHub Action as AUDIT_ENHANCEMENTS.md.*
