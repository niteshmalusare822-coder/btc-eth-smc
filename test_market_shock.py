"""MARKET SHOCK banner: shadow/display only, own CoinDCX data."""
import pathlib

from services.live_candles import market_shock

ROOT = pathlib.Path(__file__).parent


def _bars(start, end, n=15):
    bars = []
    for i in range(n):
        px = start + (end - start) * i / max(n - 1, 1)
        bars.append({"ts": i * 60, "open": px, "high": px,
                     "low": px, "close": px, "volume": 0.0})
    bars[0]["open"] = start
    bars[-1]["close"] = end
    return bars


def test_shock_down_15m_from_minute_bars():
    out = market_shock({}, {"BTC": _bars(49000, 47970)}, now=1000)
    assert out["active"] is True
    assert out["symbol"] == "BTC" and out["direction"] == "DOWN"
    assert out["window_min"] == 15 and out["pct"] < -2.0
    assert out["shadow_only"] is True


def test_shock_up_5m_from_forming_candle():
    forming = {"ETH": {"5m": {"open": 1600, "close": 1612,
                               "source": "coindcx_candlestick_ws"}}}
    out = market_shock(forming, {}, now=1000)
    assert out["active"] is True
    assert out["symbol"] == "ETH" and out["direction"] == "UP"
    assert out["window_min"] == 5


def test_calm_market_inactive():
    out = market_shock({}, {"BTC": _bars(49000, 49100),
                            "ETH": _bars(1600, 1604)}, now=1000)
    assert out["active"] is False and out["available"] is True


def test_no_data_inactive_unavailable():
    out = market_shock({}, {}, now=1000)
    assert out["active"] is False and out["available"] is False


def test_below_threshold_observed_not_active():
    # -0.9% in 15m is below the 1.0% display threshold.
    out = market_shock({}, {"BTC": _bars(49000, 48559)}, now=1000)
    assert out["active"] is False
    assert out["observed"]["symbol"] == "BTC"


def test_frontend_banner_hidden_when_calm_and_cache_bust():
    html = (ROOT / "index.html").read_text()
    js = (ROOT / "script.js").read_text()
    assert 'id="market-shock"' in html and "script.js?v=38" in html
    assert "MARKET SHOCK — high volatility" in js
    assert "trade carefully, do not chase" in js
    assert "renderMarketShock(d)" in js
    # Hidden when inactive: empty html, in-place via setHtmlIfChanged.
    assert 'if (!s || !s.active) { setHtmlIfChanged(el, ""); return; }' in js


def test_backend_payload_wired_display_only():
    app = (ROOT / "app.py").read_text()
    assert '"market_shock": _market_shock_payload()' in app
    assert "market_shock" in (ROOT / "services/live_candles.py").read_text()
