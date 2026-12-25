# Missed Trade Audit (generated with AUDIT_ENHANCEMENTS.md)

**Date:** 2026-12-25 (Auto-Generated via audit_missed.py)  
**Window:** 2026-12-25 (full IST day)  
**Symbols audited:** 17 of 17

```text
A) Unique setups by final outcome (what actually happened to each setup)

B) 5M bars by first blocking gate (time spent blocked, not trade count)
    2490  SETUP_MITIGATED
    1926  SETUP_EXPIRED
     432  HTF_NEUTRAL
      39  AWAITING_RETEST
       9  WEAK_5M_CONFIRMATION

D) Where to look (report only, nothing here is applied automatically)

   SETUP_MITIGATED  (2490)
      file : mtf_engine.py / poi_factors.py
      where: PARAMS['kill_on'] and update_zones()
      find : grep -n "kill_on\|def update_zones" mtf_engine.py poi_factors.py
      try  : Only inspect. A zone price already invalidated should not be traded.
      note : Do not relax this; it protects against entering a dead zone.

   SETUP_EXPIRED  (1926)
      file : mtf_engine.py
      where: PARAMS['max_age'] (about line 52, env MAX_AGE_BARS) and expires_ts (about line 407)
      find : grep -n "max_age\|MAX_AGE_BARS\|expires_ts" mtf_engine.py
      try  : A/B: max_age 24 -> 36 or 48 on in-sample bars, then check OOS
      note : A longer life lets older zones trade; check that win rate does not fall.

   HTF_NEUTRAL  (432)
      file : mtf_engine.py
      where: htf_bias_series()
      find : grep -n "def htf_bias_series" mtf_engine.py
      try  : Quality filter. Do not relax.

   AWAITING_RETEST  (39)
      file : mtf_engine.py
      where: PARAMS['require_retest'], retest_max_wait
      find : grep -n "require_retest\|retest_max_wait" mtf_engine.py
      try  : Retest is off by default; this code appears only if it was turned on

C) Last bar of the window, per symbol

BTC
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

ETH
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

SOL
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

XRP
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

AVAX
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

LINK
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

DOGE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

ADA
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

DEXE
  1H Bias            ❌
  15M Setup          -
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: HTF_NEUTRAL
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

BANK
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

BNB
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

SUI
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

HBAR
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

LTC
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

BCH
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_MITIGATED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

DOT
  1H Bias            ❌
  15M Setup          -
  Setup Alive        -
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: HTF_NEUTRAL
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)

1000PEPE
  1H Bias            ✅
  15M Setup          ✅
  Setup Alive        ❌
  Target Reachable   -
  Entry Valid        -
  Cost Gate          -
  Root cause: SETUP_EXPIRED
  (last bar of window 2026-12-25 18:25:00, 0 setups seen)
```

> This shows WHICH gate blocked a trade, not whether the gate was wrong. A gate is only relaxed after out-of-sample evidence.

---
*Note: updated by the same daily GitHub Action as AUDIT_ENHANCEMENTS.md.*
