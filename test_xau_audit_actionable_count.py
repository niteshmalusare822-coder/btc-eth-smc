"""XAU in audit symbols (18) + paper actionable count separation."""
import os
from datetime import datetime, timedelta, timezone

import collect
import data as D

OLD17 = "BTC,ETH,SOL,XRP,AVAX,LINK,DOGE,ADA,DEXE,BANK,BNB,SUI,HBAR,LTC,BCH,DOT,1000PEPE"


def test_resolve_symbols_unions_xau_from_stale_workflow_list():
    syms = collect.resolve_symbols(OLD17.split(","))
    assert len(syms) == 19 and "XAU" in syms and "SKYAI" in syms
    assert syms[:17] == OLD17.split(",")
    assert collect.resolve_symbols() == list(D.PAIR_MAP)
    assert len(D.PAIR_MAP) == 19


def test_workflow_and_generators_include_xau():
    here = os.path.dirname(__file__)
    wf = open(os.path.join(here, ".github/workflows/test-ws.yml")).read()
    assert wf.count("1000PEPE,XAU") == 2
    assert "resolve_symbols" in open(os.path.join(here, "audit_missed.py")).read()
    assert "Symbols audited" in open(os.path.join(here, "collect.py")).read()


def test_actionable_breakdown_separates_expiring_distant_weak():
    import app as A
    served = int(datetime.now(timezone.utc).timestamp())
    def row(sym, mins, dist, label):
        return {"symbol": sym, "paper_actionable": True,
                "freshness_state": "FRESH_SIGNAL",
                "expires_at": datetime.fromtimestamp(
                    served + mins * 60, tz=timezone.utc).isoformat(),
                "watch_candidate": {"distance_pct": dist,
                                    "quality_label": label}}
    rows = [row("BTC", 120, 0.1, "BEST"),      # now
            row("AVAX", 10, 0.1, "WATCH"),     # expiring
            row("LINK", 120, 2.0, "WATCH"),    # distant
            row("1000PEPE", 120, 0.1, "WEAK"), # weak
            {**row("ETH", 120, 0.1, "BEST"), "freshness_state": "STALE"}]
    b = A.actionable_breakdown(rows, served)
    assert b == {"paper_actionable_now": 1, "paper_actionable_other": 3,
                 "paper_actionable_expiring": 1,
                 "paper_actionable_distant": 1,
                 "paper_actionable_weak": 1}


def test_frontend_header_shows_both_counts():
    here = os.path.dirname(__file__)
    js = open(os.path.join(here, "script.js")).read()
    assert "paper_actionable_now" in js and "paper_actionable_other" in js
    assert "paper signals ata" in js and "expiring/lamb/weak" in js
    assert "script.js?v=32" in open(os.path.join(here, "index.html")).read()
