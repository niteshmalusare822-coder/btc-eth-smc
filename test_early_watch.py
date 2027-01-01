from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import pandas as pd
from services import live_signal as LS

ROOT = Path(__file__).parent

def setup(**kw):
    base = dict(side="bull", entry_level=100.0, stop_level=99.0,
        zone_bottom=99.5, zone_top=100.5, poi_tier=2, poi_quality="OB",
        context_score=4.0, swept=True, structure_confirmed=True,
        retest_ts=None, vwap_aligned=True, actionable_poi=True,
        confirmed_ts=datetime.now(timezone.utc)-timedelta(minutes=5),
        expires_ts=datetime.now(timezone.utc)+timedelta(hours=2))
    base.update(kw); return SimpleNamespace(**base)

def frames():
    df = pd.DataFrame({"ts": pd.date_range("2026-12-28", periods=20, freq="5min"),
        "open":100.0,"high":101.0,"low":99.0,"close":100.5,"volume":1.0})
    return df

def test_watch_candidate_fields(monkeypatch):
    monkeypatch.setattr(LS.M, "structure_targets_at", lambda *a, **k: [102.0])
    wc = LS._watch_candidate("BTC", setup(), "BULLISH", "WEAK_5M_CONFIRMATION",
        101.0, frames(), frames(), {}, "2026-12-28", {"risk_pct":0.005,"tp_r_ladder":[1,1.5,2]})
    assert wc["direction"]=="BUY" and wc["entry"]==100.0 and wc["sl"]==99.0
    assert wc["distance_pct"]==0.99 and wc["context_score"]==4.0
    assert "pending limit" in wc["note"]

def test_expired_and_fvg_only_excluded():
    assert LS._watch_candidate("BTC", setup(), "BULLISH", None, 101, frames(), frames(), {}, "t", {}, state="SETUP_EXPIRED") is None
    assert LS._watch_candidate("BTC", setup(poi_tier=3), "BULLISH", None, 101, frames(), frames(), {}, "t", {}) is None
    assert LS._watch_candidate("BTC", setup(expires_ts=datetime.now(timezone.utc)-timedelta(minutes=1)), "BULLISH", None, 101, frames(), frames(), {}, "t", {}) is None

def test_frontend_early_watch():
    js=(ROOT/"script.js").read_text(); html=(ROOT/"index.html").read_text()
    assert 'id="early-watch"' in html and "script.js?v=36" in html
    assert "renderEarlyWatch" in js and "EARLY WATCH" in js
    assert "watch_candidates" in js and "setHtmlIfChanged(el" in js

def test_app_aggregates_fresh_only():
    app=(ROOT/"app.py").read_text()
    assert '"watch_candidates": watch_candidates' in app
    assert 'FRESH_SIGNAL", "FRESH_NO_TRADE"' in app
