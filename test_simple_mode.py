"""Simple mode: entry levels up front, diagnostics behind Details toggle."""
import pathlib

ROOT = pathlib.Path(__file__).parent
JS = (ROOT / "script.js").read_text()
HTML = (ROOT / "index.html").read_text()


def test_cache_bust_v33():
    assert "script.js?v=33" in HTML


def test_details_hidden_by_default_and_toggle():
    assert ".more{display:none}" in JS
    assert "body.show-details .more{display:block}" in JS
    assert "injectDetailsToggle" in JS
    assert "Details dakhav" in JS and "Details lapav" in JS
    assert 'aria-pressed' in JS


def test_early_watch_simple_then_details():
    ew = JS[JS.index("function renderEarlyWatch"):JS.index("async function loadSignals")]
    simple, _, more = ew.partition('<div class="more">')
    # Simple part: quality label, direction, entry zone, SL/TP, delta, distance, expiry
    for token in ("qualityBadge(w)", "Entry", "zone", "SL", "TP1", "TP2", "TP3",
                  "deltaLine(w)", "Distance", "expires"):
        assert token in simple, token
    # Hidden part: score, tier, quality score, cost, reasons, missing
    for token in ("score", "tier", "quality score", "cost", "reasons", "missing"):
        assert token in more, token
    # cost number now shows in simple mode beside the cap badge (user request)
    assert "costTag(w.cost_in_r" in simple


def test_setup_card_simple_then_details():
    setup = JS[JS.index("function renderSetup"):JS.index("function renderTicket")]
    simple, _, more = setup.partition('<div class="more">')
    for token in ("Entry", "zone", "SL", "tpRows", "deltaLine(s)",
                  "distanceExpiryLine", "qualityBadge"):
        assert token in simple, token
    for token in ("Score", "tier", "cost", "risk", "missing"):
        assert token in more, token


def test_ticket_risk_hidden_behind_details():
    ticket = JS[JS.index("function renderTicket"):JS.index("let livePricesLoading")]
    simple, _, more = ticket.partition('<div class="more">')
    assert "Entry" in simple and "SL" in simple and "tpRow(s.tp1)" in simple
    for token in ("Risk", "Fees", "Leverage", "Margin", "Notional"):
        assert token in more, token
        assert token not in simple, token


def test_freshness_and_blink_fix_preserved():
    assert "paper signals ata" in JS and "expiring/lamb/weak" in JS
    assert "structureSignature" in JS and "replaceChildren" in JS
    assert "freshnessBanner" in JS


def test_cost_number_simple_mode_all_surfaces():
    # Helper formats e.g. Cost 0.48R and keeps the cap badge beside it
    assert "function costTag(costInR, capReasons)" in JS
    assert "Cost ${Number(costInR).toFixed(2)}R" in JS
    assert "⚠️ cost jast" in JS
    # Early WATCH, setup/blocked card and ticket card all show it up front
    ew = JS[JS.index("function renderEarlyWatch"):JS.index("async function loadSignals")]
    assert "costTag(w.cost_in_r, w.quality_cap_reasons)" in ew.partition('<div class="more">')[0]
    setup = JS[JS.index("function renderSetup"):JS.index("function renderTicket")]
    assert "costTag(s.watch_candidate?.cost_in_r ?? s.cost_in_r" in setup.partition('<div class="more">')[0]
    ticket = JS[JS.index("function renderTicket"):JS.index("let livePricesLoading")]
    assert "costTag(s.cost_in_r ?? s.watch_candidate?.cost_in_r" in ticket.partition('<div class="more">')[0]
