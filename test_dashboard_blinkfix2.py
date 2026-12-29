"""Blink fix 2: no duplicate/ghost cards on structure changes.

User video showed overlapping duplicate cards when banner rows were
added/removed: positional morphing shifted nodes and extra children
were never pruned. Fix: structural signature gate — same structure
morphs in place, different structure is ONE atomic replaceChildren;
keyed container invariant (exactly one .sig child, ghosts pruned);
results deduped by symbol before rendering.
"""
from pathlib import Path

ROOT = Path(__file__).parent
JS = (ROOT / "script.js").read_text()
HTML = (ROOT / "index.html").read_text()


def test_cache_bust_v22():
    assert "script.js?v=27" in HTML


def test_atomic_replace_on_structure_change():
    assert "function structureSignature(node)" in JS
    assert "structureSignature(existing) !== structureSignature(fresh)" in JS
    assert "el.replaceChildren(fresh)" in JS
    # Old positional append/remove morph must be gone.
    assert "oldNode.appendChild(newKids[i])" not in JS
    assert "oldNode.replaceWith(newNode)" not in JS


def test_keyed_container_invariant_prunes_ghosts():
    assert 'el.querySelectorAll(":scope > .sig")' in JS
    assert "if (i > 0) n.remove()" in JS
    assert "sigs.length === 1" in JS


def test_results_deduped_by_symbol():
    assert "new Map((d.results || []).map(s => [s.symbol, s]))" in JS


def test_inplace_and_live_price_preserved():
    assert "function morphNode(oldNode, newNode)" in JS
    assert "cardHtmlCache.get(el.id) === html" in JS
    assert "lp.textContent = livePx" in JS
    for state in ("FRESH_SIGNAL", "FRESH_NO_TRADE", "STALE",
                  "EXPIRED", "DATA_UNAVAILABLE"):
        assert state in JS
