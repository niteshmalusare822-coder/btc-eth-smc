"""Dashboard-only 2,000-bar diagnostic report; research default stays 30,000."""
import pathlib

import app as app_module
import data as D

ROOT = pathlib.Path(__file__).parent
SCRIPT = (ROOT / "script.js").read_text()
INDEX = (ROOT / "index.html").read_text()
LABEL = "9-Day Diagnostic Window — Not Valid for Edge/Profitability Assessment"


def test_dashboard_viability_request_uses_2000_bars_for_any_symbol():
    # loadViability(symbol) builds the URL from the symbol parameter, so
    # BTC and ETH both resolve to ?bars=2000; the dashboard calls ETH.
    assert "const DASHBOARD_REPORT_BARS = 2000;" in SCRIPT
    assert ("/api/report/${symbol}?bars=${DASHBOARD_REPORT_BARS}"
            in SCRIPT)
    assert 'async function loadViability(symbol = "ETH")' in SCRIPT
    for symbol in ("BTC", "ETH"):
        url = f"/api/report/{symbol}?bars=2000"
        assert url.split("?")[0] in ("/api/report/BTC", "/api/report/ETH")


def test_dashboard_pending_polling_and_label_preserved():
    assert "r.status === 202" in SCRIPT
    assert "MAX_POLLS" in SCRIPT
    assert LABEL in SCRIPT
    # Label rendered in waiting, measuring, verdict and unmeasured states.
    assert SCRIPT.count("${REPORT_WINDOW_LABEL}") >= 4
    assert "script.js?v=19" in INDEX


def test_research_defaults_remain_30000():
    assert D.DEFAULT_BACKTEST_BARS == 30000
    assert D.clamp_bars(None) == 30000
    assert D.clamp_bars(30000) == 30000
    assert D.clamp_bars(2000) == 2000


def test_report_endpoint_bars_routing(monkeypatch):
    seen = []

    def fake_swr(key, ttl, fn, wait_if_missing=True):
        seen.append(key)
        return ({"verdict": {}}, {"pending": False, "from_cache": True,
                                  "stale": False, "age_sec": 0,
                                  "refreshing": False})

    monkeypatch.setattr(app_module, "cached_swr", fake_swr)
    client = app_module.app.test_client()
    assert client.get("/api/report/ETH?bars=2000").status_code == 200
    assert client.get("/api/report/BTC?bars=2000").status_code == 200
    assert client.get("/api/report/ETH?bars=30000").status_code == 200
    assert seen == [("rep", "ETH", 2000, "paper_measurable"),
                    ("rep", "BTC", 2000, "paper_measurable"),
                    ("rep", "ETH", 30000, "paper_measurable")]
    # No-bars request uses the configured default (30,000 unless the
    # operator set REPORT_BARS_5M, which this change does not touch).
    assert client.get("/api/report/ETH").status_code == 200
    assert seen[-1] == ("rep", "ETH", app_module.REPORT_BARS_5M, "paper_measurable")


def test_other_report_family_defaults_unchanged():
    src = (ROOT / "app.py").read_text()
    # Every report-family endpoint still defaults via REPORT_BARS_5M,
    # never a hard-coded 2000.
    assert src.count('request.args.get("bars", REPORT_BARS_5M)') >= 5
    assert "bars=2000" not in src
