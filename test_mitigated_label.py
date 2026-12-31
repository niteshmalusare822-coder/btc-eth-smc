"""Mitigated label distinction (display only)."""
import os
from types import SimpleNamespace
import pandas as pd
from services.live_signal import mitigated_kind, _setup_fields

here = os.path.dirname(os.path.abspath(__file__))
JS = open(os.path.join(here, "script.js")).read()
HTML = open(os.path.join(here, "index.html")).read()
T0 = pd.Timestamp("2026-12-30 10:00", tz="UTC")

def _s(dead):
    return SimpleNamespace(confirmed_ts=T0, dead_ts=dead)

def test_never_live_at_or_before_confirmation():
    assert mitigated_kind(_s(T0)) == "never_live"
    assert mitigated_kind(_s(T0 - pd.Timedelta(minutes=15))) == "never_live"

def test_zone_broken_after_confirmation():
    assert mitigated_kind(_s(T0 + pd.Timedelta(minutes=15))) == "zone_broken"

def test_no_death_no_kind():
    assert mitigated_kind(_s(None)) is None

def test_setup_fields_carry_kind():
    s = SimpleNamespace(confirmed_ts=T0, dead_ts=T0, expires_ts=T0,
                        zone_top=2.0, zone_bottom=1.0, side="bull",
                        poi_quality="OB", state="SETUP_MITIGATED")
    assert _setup_fields(s, 1.5, 0.9)["mitigated_kind"] == "never_live"

def test_frontend_badge_and_cache_bust():
    assert "confirm hotanach mitigated — kadhich live navhta" in JS
    assert "zone tutla — setup mitigated" in JS
    assert "mitigatedBadge(s)" in JS
    assert "script.js?v=34" in HTML
