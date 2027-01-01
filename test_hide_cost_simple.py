"""Fees/cost hidden in simple display and BEST cost cap removed."""
import pathlib
ROOT = pathlib.Path(__file__).parent
JS = (ROOT / "script.js").read_text()
HTML = (ROOT / "index.html").read_text()

def test_cache_bust_v35():
    assert "script.js?v=36" in HTML

def test_no_cost_badge_anywhere_frontend():
    assert "cost jast" not in JS

def test_simple_surfaces_entry_sl_tp_no_cost():
    for start, end in [("function renderSetup","function renderTicket"),
                       ("function renderEarlyWatch","async function loadSignals"),
                       ("function renderBosForming","function renderFlat")]:
        seg = JS[JS.index(start):JS.index(end)]
        simple = seg.partition('<div class="more">')[0]
        assert "cost" not in simple.lower(), start
        assert "fee" not in simple.lower(), start
    assert "Entry" in JS and "SL" in JS and "TP1" in JS

def test_details_retain_cost_diagnostics():
    # Details (.more) still carries cost/fees for diagnostics
    assert "cost_in_r" in JS and "Fees" in JS

def test_backend_cost_cap_removed():
    ls = (ROOT / "services" / "live_signal.py").read_text()
    assert "cost jast" not in ls and "cost kami" not in ls
    # Other BEST caps remain
    for cap in ("TP1 reachable nahi", "TP1 aadhi gela", "HIGH RISK observation only",
                "expiry 30 min peksha kami"):
        assert cap in ls, cap
