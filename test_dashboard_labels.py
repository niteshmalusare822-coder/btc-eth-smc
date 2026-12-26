from pathlib import Path
ROOT=Path(__file__).parent
JS=(ROOT/"script.js").read_text(); HTML=(ROOT/"index.html").read_text()
LS=(ROOT/"services/live_signal.py").read_text()
def test_paper_labels_and_score_every_card():
    assert 's.paper_actionable ? `${watchState} — paper only, not live`' in JS
    assert "no POI within validity" in JS
    assert "Score ${s.context_score" in JS
    assert "paper signals" in JS
    assert "script.js?v=19" in HTML
def test_backend_display_fields_all_states():
    for f in ["context_score","poi_tier","reasons","missing","nearest_poi","entry_zone","setup_age_min","expires_at"]:
        assert f'"{f}"' in LS
    assert "_display_fields(candidate, bias, blocker)" in LS
