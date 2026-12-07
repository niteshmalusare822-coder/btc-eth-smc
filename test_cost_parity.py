"""Regression tests: sizing, target estimates and backtest use identical costs."""

import pytest

import backtest as B
import risk as R


SYMBOLS = [
    "BTC/USDT",
    "ETH/USDT",
    "DEXE/USDT",
    "DOGE/USDT",
    "UNKNOWN/USDT",
]


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_pnl_costs_match_sizing_cost_model(symbol):
    """The actual backtest fee/slippage deductions equal sizing's rates."""
    costs = R.get_symbol_costs(symbol)
    notional = 100_000.0

    gross, net, fees, slip, funding = B.pnl_inr(
        side="bull",
        entry=100.0,
        legs=[(1.0, 100.0)],
        qty=1.0,
        usdt_inr=1.0,
        notional_inr=notional,
        bars_held=0,
        tf_min=5,
        symbol=symbol,
    )

    assert fees == pytest.approx(notional * costs["fee_rate"])
    assert slip == pytest.approx(notional * costs["slippage_rate"])
    assert funding == pytest.approx(0.0)
    assert net == pytest.approx(gross - fees - slip - funding)


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_size_position_uses_shared_symbol_costs(symbol):
    costs = R.get_symbol_costs(symbol)
    sizing = R.size_position(
        symbol,
        "BUY",
        100.0,
        99.0,
        capital_inr=10_000_000.0,
        max_risk_inr=700.0,
        usdt_inr=1.0,
    )
    assert sizing.ok, sizing.reason
    assert sizing.fees_inr == pytest.approx(
        sizing.notional_inr * costs["fee_rate"]
    )
    assert sizing.slippage_inr == pytest.approx(
        sizing.notional_inr * costs["slippage_rate"]
    )
    assert sizing.risk_inr == pytest.approx(
        sizing.gross_loss_inr + sizing.fees_inr + sizing.slippage_inr
    )
    assert sizing.risk_inr <= 700.0 + 1e-8


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_rupee_target_net_uses_same_symbol_round_trip_cost(symbol):
    costs = R.get_symbol_costs(symbol)
    sizing = R.size_position(
        symbol,
        "BUY",
        100.0,
        99.0,
        capital_inr=10_000_000.0,
        max_risk_inr=700.0,
        usdt_inr=1.0,
    )
    assert sizing.ok, sizing.reason

    tp1 = sizing.tps[0]
    gross_target = sizing.qty * (tp1["price"] - sizing.entry)
    expected_cost = sizing.notional_inr * costs["total_rate"]
    assert tp1["gross_inr"] == pytest.approx(round(gross_target, 0))
    assert tp1["net_inr"] == pytest.approx(round(gross_target - expected_cost, 0))


@pytest.mark.parametrize(
    "symbol,taker_total,maker_entry_total",
    [
        ("BTC/USDT", 0.0010, 0.0008),
        ("ETH/USDT", 0.0010, 0.0008),
        ("DEXE/USDT", 0.0022, 0.0021),
        ("DOGE/USDT", 0.0016, 0.0016),
        ("UNKNOWN/USDT", 0.0014, 0.0014),
    ],
)
def test_maker_entry_cost_is_explicit_and_exit_defaults_to_taker(
    symbol, taker_total, maker_entry_total
):
    taker = R.get_symbol_costs(symbol, entry_maker=False)
    maker_entry = R.get_symbol_costs(symbol, entry_maker=True)
    assert taker["total_rate"] == pytest.approx(taker_total)
    assert maker_entry["total_rate"] == pytest.approx(maker_entry_total)


def test_legacy_pnl_call_without_symbol_keeps_old_api_compatibility():
    notional = 25_000.0
    gross, net, fees, slip, funding = B.pnl_inr(
        "bull", 100.0, [(1.0, 100.0)], 1.0, 1.0, notional, 0, 5
    )
    assert fees == pytest.approx(notional * R.ROUND_TRIP_FEE)
    assert slip == pytest.approx(notional * R.ROUND_TRIP_SLIP)
    assert net == pytest.approx(-(fees + slip + funding))
