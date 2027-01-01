from pathlib import Path
import app as A
import data as D
import risk as R

ROOT = Path(__file__).parent

def test_xau_is_18th_symbol_everywhere():
    assert A.SYMBOLS[-2] == "XAU" and len(A.SYMBOLS) == 19
    assert D.PAIR_MAP["XAU"] == "B-XAU_USDT"
    assert D.CCXT_MAP["XAU"] == "B-XAU_USDT"
    js = (ROOT / "script.js").read_text()
    html = (ROOT / "index.html").read_text()
    assert '"XAU"' in js and 'id="xau-content"' in html
    assert "XAU/USDT · GOLD" in html and "script.js?v=37" in html
    # audit generators union with PAIR_MAP, so XAU is included even
    # when the workflow passes a stale explicit symbol list
    assert "resolve_symbols" in (ROOT / "audit_missed.py").read_text()
    assert "def resolve_symbols" in (ROOT / "collect.py").read_text()

def test_xau_costs_and_conservative_leverage():
    cfg = R.get_symbol_config("XAU")
    assert cfg["maker"] == cfg["taker"] == 0.000118
    costs = R.get_symbol_costs("XAU")
    assert abs(costs["fee_rate"] - 0.000236) < 1e-12
    assert R.allowed_leverage("XAU") == 1.0

def test_freshness_counts_are_dynamic_not_hardcoded_17():
    js = (ROOT / "script.js").read_text()
    assert "freshCount === results.length" in js
    assert "${freshCount}/${results.length} fresh" in js
