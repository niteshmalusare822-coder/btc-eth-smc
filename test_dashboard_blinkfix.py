"""Dashboard blink fix: in-place DOM updates, no full card rerender.

Static guards over script.js/index.html: polls must morph existing
card DOM (skipping identical HTML), status/viability writes must be
change-guarded, layout heights reserved, Stage 1 freshness states and
counts preserved, cache-bust bumped.
"""
from pathlib import Path

ROOT = Path(__file__).parent
JS = (ROOT / "script.js").read_text()
HTML = (ROOT / "index.html").read_text()


def test_cache_bust_bumped():
    assert "script.js?v=38" in HTML


def test_cards_morph_in_place_and_skip_identical():
    assert "function morphNode(oldNode, newNode)" in JS
    assert "function updateCard(el, html)" in JS
    assert "cardHtmlCache.get(el.id) === html" in JS
    # Signal polls go through updateCard, never direct card innerHTML.
    assert "updateCard(el, (s.action" in JS
    assert "el.innerHTML = (s.action" not in JS


def test_live_price_preserved_across_signal_render():
    assert 'el.querySelector(".livepx")?.textContent' in JS
    assert "lp.textContent = livePx" in JS


def test_status_and_viability_change_guarded():
    assert "if (el.textContent !== text) el.textContent = text;" in JS
    assert "function setHtmlIfChanged(el, html)" in JS
    assert "setHtmlIfChanged(el," in JS


def test_layout_heights_reserved():
    assert "#status{min-height:40px" in JS
    assert ".coin-card{min-height:250px}" in JS  # simple mode: shorter reserved height
    assert ".sig .fresh-slot{min-height:34px" in JS
    assert '<div class="fresh-slot"></div>' in JS
    assert '<div class="livepx"></div>' in JS


def test_stage1_freshness_preserved():
    for state in ("FRESH_SIGNAL", "FRESH_NO_TRADE", "STALE",
                  "EXPIRED", "DATA_UNAVAILABLE"):
        assert state in JS
    assert "paper signals" in JS
    assert "setTimeout(loadSignals, 7000)" in JS  # stale fast-repoll
