from pathlib import Path
from services import live_signal as LS

ROOT = Path(__file__).parent

def test_best_aligned():
    q = LS._entry_quality("BUY", "BULLISH", 4.0, 1, 0.2, 0.1, [])
    assert q["quality_label"] == "BEST" and q["bias_aligned"] and q["zone_near"]
    assert not q["bias_warning"]

def test_weak_against_bias():
    q = LS._entry_quality("SELL", "BULLISH", 2.0, 2, 0.6, 1.3,
                          ["structure confirmation", "retest"])
    assert q["quality_label"] == "WEAK" and q["bias_warning"] and not q["zone_near"]

def test_watch_middle_and_neutral():
    q = LS._entry_quality("BUY", "NEUTRAL", 3.0, 2, 0.4, 0.8,
                          ["retest"])
    assert q["quality_label"] == "WATCH" and not q["bias_warning"]

def test_frontend_and_sort():
    js = (ROOT / "script.js").read_text()
    app = (ROOT / "app.py").read_text()
    html = (ROOT / "index.html").read_text()
    assert "script.js?v=25" in html
    assert "quality_label" in js and "bias viruddha" in js and "zone jawal" in js
    assert "zone-near" in js and "setHtmlIfChanged(el" in js
    assert 'w.get("quality_score")' in app
