"""Regression tests for P0/P1 audit fixes (2026-12-26)."""
import pathlib

import data as D

ROOT = pathlib.Path(__file__).parent
JS = (ROOT / "script.js").read_text()


class FakeExchange:
    def __init__(self, markets):
        self.markets = markets


def test_ccxt_resolver_prefers_swap_over_spot():
    ex = FakeExchange({
        "BTC/USDT": {"base": "BTC", "quote": "USDT", "active": True},
        "BTC/USDT:USDT": {"base": "BTC", "quote": "USDT", "active": True,
                          "swap": True},
    })
    assert D._resolve_ccxt_symbol(ex, "BTC") == "BTC/USDT:USDT"


def test_ccxt_resolver_fallback_prefers_swap_market():
    ex = FakeExchange({
        "BTC/USDT": {"base": "BTC", "quote": "USDT", "active": True},
        "BTC-USDT-SWAP": {"base": "BTC", "quote": "USDT", "active": True,
                          "swap": True},
    })
    assert D._resolve_ccxt_symbol(ex, "BTC") == "BTC-USDT-SWAP"


def test_ccxt_resolver_spot_only_still_resolves():
    ex = FakeExchange({
        "BTC/USDT": {"base": "BTC", "quote": "USDT", "active": True},
    })
    assert D._resolve_ccxt_symbol(ex, "BTC") == "BTC/USDT"


def test_live_price_selector_valid_for_1000pepe():
    # `#1000pepe-content .px` is an invalid CSS selector (leading digit);
    # lookup must go through getElementById.
    assert "querySelector(`#${sym" not in JS
    assert 'getElementById(sym.toLowerCase() + "-content")' in JS


def test_watching_setup_not_labelled_plain_buy_sell():
    assert "not actionable" in JS
    assert '`${side} SETUP`' not in JS


def test_viability_panel_is_invoked():
    assert JS.count("loadViability()") >= 2  # definition call site + init


def test_signals_fetch_has_timeout():
    seg = JS.split("async function loadSignals")[1].split("async function")[0]
    assert "AbortController" in seg and "ctrl.abort()" in seg


def test_dormant_signal_service_never_tradeable(monkeypatch):
    from services import signal_service as SS
    monkeypatch.setattr(SS, "_build_signal_legacy",
                        lambda s: {"symbol": s, "action": "NO_TRADE",
                                   "tradeable": True})
    out = SS.build_signal("BTC")
    assert out["tradeable"] is False
    assert out["deprecated"] is True


def test_negative_limit_clamped_in_app_routes():
    src = (ROOT / "app.py").read_text()
    assert 'max(0, min(int(request.args.get("limit", 200)), 1000))' in src
    assert 'max(0, min(int(request.args.get("limit", 150)), 500))' in src


def test_sensitivity_entry_modes_behaviourally_distinct():
    src = (ROOT / "backtest.py").read_text()
    assert '"ob_entry_mode": ["zone_edge", "50"]' in src
    assert '"ob_entry_mode": ["wick", "body", "50"]' not in src


def test_inactive_swap_does_not_shadow_active_spot():
    from data import _resolve_ccxt_symbol
    class E:
        markets = {
            "BTC/USDT": {"base": "BTC", "quote": "USDT",
                         "active": True, "spot": True},
            "BTC/USDT:USDT": {"base": "BTC", "quote": "USDT",
                              "active": False, "swap": True},
        }
    assert _resolve_ccxt_symbol(E(), "BTC") == "BTC/USDT"
