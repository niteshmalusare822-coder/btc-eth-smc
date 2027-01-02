"""Dashboard UI language: simple English only (no Roman Marathi labels)."""
import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
MARATHI = re.compile(
    r"\b(nako|viruddha|aadhi|jawal|lamb|dakhav|lapav|bagh|kartoy|shakto|"
    r"hotach|sathi|tutla|kadhich|navhta|hotanach|sobat|antar|ajun|fakt|"
    r"gela|paar|nahi|donhi|peksha|madhun|kadhle|navin|vaat|karan|madhe|"
    r"asu|varach|vichar|ekhi|jawalche)\b", re.I)


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def test_no_marathi_ui_strings():
    for parts in [("script.js",), ("index.html",), ("app.py",),
                  ("services", "live_signal.py"),
                  ("services", "live_candles.py")]:
        assert not MARATHI.search(_read(*parts)), parts


def test_english_warnings_present():
    js = _read("script.js")
    for text in ("BOS FORMING — not confirmed (shadow)",
                 "TP1 already passed — do not chase",
                 "against 1H bias", "TP not reachable",
                 "near zone — time for a pending limit",
                 "EARLY WATCH — for pending limit",
                 "Show details", "Hide details",
                 "paper signals now", "expiring/far/weak",
                 "zone broken — setup mitigated",
                 "mitigated at confirmation — never went live",
                 "Cross-verify on CoinDCX — the scanner does not place orders.",
                 "No confirmed WATCH setup right now."):
        assert text in js, text
    assert "script.js?v=38" in _read("index.html")
