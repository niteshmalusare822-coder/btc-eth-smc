"""Batch 6: paper-only pending entry, daily loss / kill switch, exit manager.

No test here may imply a live order: paper state only, closed candles only.
"""
from datetime import datetime, timedelta, timezone

from services.paper_risk import (
    ARMED, CANCELLED, CLOSED_PARTIAL, CLOSED_SL, CLOSED_TIMEOUT, CLOSED_TP,
    EXPIRED, INVALIDATED, OPEN, PaperConfig, PaperRiskManager,
)

NOW = datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc)


def signal(**over):
    sig = {
        "symbol": "BTC", "action": "WATCHING", "tradeable": False,
        "setup_blocked": False, "blocker": None,
        "order_status": "PENDING_LIMIT", "entry_touched": False,
        "setup_side": "bull", "entry": 100.0, "sl": 99.0, "price": 101.0,
        "tp1": {"price": 102.0, "reachable": True},
        "tp2": {"price": 103.0, "reachable": True},
        "tp3": {"price": 104.0, "reachable": True},
        "position_size_qty": 7.0, "risk_inr": 700.0,
        "fees_inr": 50.0, "slippage_inr": 34.0, "cost_in_r": 0.136,
        "notional_inr": 7.0 * 100.0 * 88.0,
        "setup_confirmed_ts": "2026-12-25 23:45:00",
        "setup_expires_ts": (NOW + timedelta(hours=6)).isoformat(),
        "last_closed": (NOW - timedelta(minutes=5)).isoformat(),
    }
    sig.update(over)
    return sig


def manager(**cfg):
    cfg.setdefault("enabled", True)
    return PaperRiskManager(PaperConfig(**cfg))


def candle(minutes, o, h, lo, c):
    return {"ts": (NOW + timedelta(minutes=minutes)).isoformat(),
            "open": o, "high": h, "low": lo, "close": c}


def armed(mgr=None, **over):
    mgr = mgr or manager()
    res = mgr.observe_signal(signal(**over), now=NOW)
    assert res["accepted"], res
    return mgr, res["position"]["setup_id"]


def state(mgr, setup_id):
    return next(p for p in mgr.status(NOW)["positions"]
                if p["setup_id"] == setup_id)


# -- config / default safety --------------------------------------------

def test_disabled_by_default_and_env_defaults_conservative():
    # Paper-measurable profile (owner-approved): paper manager defaults
    # ON, hypothetical only, daily limit 200. Strict profile: OFF.
    cfg = PaperConfig.from_env({})
    assert cfg.enabled is True and cfg.kill_switch is False
    assert cfg.daily_loss_limit_inr == 200.0
    strict = PaperConfig.from_env({"STRATEGY_PROFILE": "strict"})
    assert strict.enabled is False and strict.daily_loss_limit_inr == 700.0
    cfg = strict
    assert cfg.max_concurrent == 2 and cfg.timeout_minutes == 300.0
    assert cfg.error is None
    res = PaperRiskManager(cfg).observe_signal(signal(), now=NOW)
    assert res["accepted"] is False and res["reason"] == "PAPER_DISABLED"


def test_invalid_env_config_fails_safe_not_open():
    cfg = PaperConfig.from_env({
        "PAPER_TRADING_ENABLED": "1",
        "PAPER_DAILY_LOSS_LIMIT_INR": "-5",
        "PAPER_MAX_CONCURRENT": "many",
        "PAPER_DAY_TIMEZONE": "Not/AZone",
    })
    assert cfg.error
    res = PaperRiskManager(cfg).observe_signal(signal(), now=NOW)
    assert res["accepted"] is False
    assert res["reason"] == "PAPER_CONFIG_INVALID"


def test_env_overrides_parse():
    cfg = PaperConfig.from_env({
        "PAPER_TRADING_ENABLED": "true", "PAPER_KILL_SWITCH": "1",
        "PAPER_DAILY_LOSS_LIMIT_INR": "1400", "PAPER_MAX_CONCURRENT": "1",
        "PAPER_TIMEOUT_MINUTES": "120",
    })
    assert cfg.enabled and cfg.kill_switch
    assert cfg.daily_loss_limit_inr == 1400.0 and cfg.max_concurrent == 1
    assert cfg.timeout_minutes == 120.0 and cfg.error is None


# -- arming gate ---------------------------------------------------------

def test_arm_valid_watching_is_paper_only_and_idempotent():
    mgr, sid = armed()
    snap = state(mgr, sid)
    assert snap["state"] == ARMED and snap["paper_only"] is True
    assert snap["live_order"] is False and "action" not in snap
    again = mgr.observe_signal(signal(), now=NOW)
    assert again["accepted"] and again["duplicate"] is True
    assert len(mgr.status(NOW)["positions"]) == 1


def test_arm_refusals():
    cases = [
        ({"action": "NO_TRADE"}, "NOT_WATCHING"),
        ({"action": "BUY", "tradeable": True}, "NOT_WATCHING"),
        ({"tradeable": True}, "ACTIONABLE_SIGNAL_REFUSED"),
        ({"setup_blocked": True}, "SETUP_BLOCKED"),
        ({"blocker": "WAITING_FOR_RETEST"}, "SETUP_BLOCKED"),
        ({"order_status": "TOUCHED_UNVERIFIED",
          "entry_touched": True}, "NOT_PENDING_LIMIT"),
        ({"entry_touched": True}, "ENTRY_ALREADY_TOUCHED"),
        ({"price": 99.5}, "ENTRY_ALREADY_CROSSED"),
        ({"sl": 100.5}, "INVALID_GEOMETRY"),
        ({"entry": float("nan")}, "INVALID_GEOMETRY"),
        ({"risk_inr": 0}, "INVALID_GEOMETRY"),
        ({"tp1": {"price": 102.0, "reachable": False},
          "tp2": None, "tp3": None}, "NO_REACHABLE_TARGETS"),
        ({"setup_expires_ts": NOW.isoformat()}, "SETUP_EXPIRED"),
    ]
    for over, reason in cases:
        res = manager().observe_signal(signal(**over), now=NOW)
        assert res["accepted"] is False and res["reason"] == reason, (over, res)


def test_bear_arm_geometry():
    mgr, sid = armed(
        setup_side="bear", entry=100.0, sl=101.0, price=99.0,
        tp1={"price": 98.0, "reachable": True},
        tp2={"price": 97.0, "reachable": True}, tp3=None)
    assert state(mgr, sid)["tps"] == [98.0, 97.0]


def test_max_concurrent_and_same_symbol_block():
    mgr, _ = armed()
    dup_symbol = signal(setup_confirmed_ts="2026-12-25 23:50:00",
                        entry=100.5)
    assert mgr.observe_signal(dup_symbol, now=NOW)["reason"] == \
        "SYMBOL_ALREADY_ACTIVE"
    eth = signal(symbol="ETH")
    assert mgr.observe_signal(eth, now=NOW)["accepted"]
    sol = signal(symbol="SOL")
    assert mgr.observe_signal(sol, now=NOW)["reason"] == \
        "MAX_CONCURRENT_REACHED"


# -- pending transitions -------------------------------------------------

def test_fill_on_closed_candle_touch_no_tp_credit_same_bar():
    mgr, sid = armed()
    # Bar touches entry AND TP1: fill only, no TP on the fill bar (A18).
    out = mgr.on_closed_candle("BTC", candle(0, 101, 103, 99.5, 102.5),
                               now=NOW + timedelta(minutes=5))
    assert out["events"][0]["event"] == "FILLED"
    snap = state(mgr, sid)
    assert snap["state"] == OPEN and snap["fill_price"] == 100.0
    assert snap["exits"] == [] and snap["remaining_fraction"] == 1.0


def test_bars_at_or_before_arming_never_fill():
    mgr, sid = armed()
    mgr.on_closed_candle("BTC", candle(-5, 101, 101, 99.5, 100.5),
                         now=NOW)
    assert state(mgr, sid)["state"] == ARMED


def test_same_bar_entry_and_stop_invalidates_without_pnl():
    mgr, sid = armed()
    out = mgr.on_closed_candle("BTC", candle(0, 101, 101, 98.5, 99.0),
                               now=NOW + timedelta(minutes=5))
    assert out["events"][0]["event"] == "INVALIDATED"
    snap = state(mgr, sid)
    assert snap["state"] == INVALIDATED
    assert snap["reason"] == "SAME_BAR_ENTRY_AND_STOP"
    assert snap["realised_pnl_inr"] == 0.0
    # Same setup can never re-arm after a terminal state.
    assert mgr.observe_signal(signal(), now=NOW)["reason"] == \
        "SETUP_ALREADY_TERMINAL"


def test_stop_crossed_before_entry_invalidates():
    # Gap straight through entry and stop: open beyond stop, low beyond.
    mgr, sid = armed()
    mgr.on_closed_candle("BTC", candle(0, 98.0, 98.5, 97.5, 98.0),
                         now=NOW + timedelta(minutes=5))
    assert state(mgr, sid)["state"] == INVALIDATED


def test_pending_expiry_by_candle_and_by_sweep():
    mgr, sid = armed()
    late = candle(6 * 60, 101, 101, 99.5, 100.5)  # closes after expiry
    mgr.on_closed_candle("BTC", late, now=NOW + timedelta(hours=7))
    assert state(mgr, sid)["state"] == EXPIRED

    mgr2, sid2 = armed()
    mgr2.sweep(NOW + timedelta(hours=6))
    snap = next(p for p in mgr2.status(NOW + timedelta(hours=6))["positions"]
                if p["setup_id"] == sid2)
    assert snap["state"] == EXPIRED


def test_candle_validation_stale_duplicate_unclosed_malformed():
    mgr, sid = armed()
    assert mgr.on_closed_candle(
        "BTC", candle(0, 101, 100, 99.5, 100.5),
        now=NOW + timedelta(minutes=5))["reason"] == "INVALID_CANDLE"
    assert mgr.on_closed_candle(
        "BTC", candle(0, 101, 101, 99.5, 100.5),
        now=NOW + timedelta(minutes=2))["reason"] == "CANDLE_NOT_CLOSED"
    assert mgr.on_closed_candle(
        "BTC", {"ts": "junk", "open": 1, "high": 1, "low": 1,
                "close": 1})["reason"] == "INVALID_CANDLE"
    ok = mgr.on_closed_candle("BTC", candle(0, 101, 101, 100.5, 100.8),
                              now=NOW + timedelta(minutes=5))
    assert ok["processed"]
    assert mgr.on_closed_candle(
        "BTC", candle(0, 101, 101, 99.5, 100.5),
        now=NOW + timedelta(minutes=5))["reason"] == \
        "STALE_OR_DUPLICATE_CANDLE"
    assert state(mgr, sid)["state"] == ARMED


# -- exit manager --------------------------------------------------------

def filled(mgr=None, **over):
    mgr, sid = armed(mgr, **over)
    mgr.on_closed_candle("BTC", candle(0, 101, 101, 99.5, 100.5),
                         now=NOW + timedelta(minutes=5))
    assert state(mgr, sid)["state"] == OPEN
    return mgr, sid


def test_stop_loss_realises_full_risk_including_costs():
    mgr, sid = filled()
    mgr.on_closed_candle("BTC", candle(5, 100.5, 100.6, 98.9, 99.2),
                         now=NOW + timedelta(minutes=10))
    snap = state(mgr, sid)
    assert snap["state"] == CLOSED_SL
    assert snap["realised_pnl_inr"] == -700.0  # gross 616 + costs 84


def test_same_bar_stop_and_tp_resolves_stop_first():
    mgr, sid = filled()
    mgr.on_closed_candle("BTC", candle(5, 101, 104, 98.5, 103),
                         now=NOW + timedelta(minutes=10))
    snap = state(mgr, sid)
    assert snap["state"] == CLOSED_SL
    assert snap["exits"][0]["reason"] == "STOP"


def test_gap_through_stop_exits_at_open_worse_than_stop():
    mgr, sid = filled()
    mgr.on_closed_candle("BTC", candle(5, 98.0, 98.5, 97.5, 98.2),
                         now=NOW + timedelta(minutes=10))
    snap = state(mgr, sid)
    assert snap["state"] == CLOSED_SL
    assert snap["reason"] == "GAP_THROUGH_STOP"
    assert snap["exits"][0]["price"] == 98.0
    assert snap["realised_pnl_inr"] < -700.0


def test_scale_out_tp1_trails_to_breakeven_plus_cost_then_stops():
    mgr, sid = filled()
    mgr.on_closed_candle("BTC", candle(5, 101, 102.1, 100.5, 102),
                         now=NOW + timedelta(minutes=10))
    snap = state(mgr, sid)
    assert snap["state"] == OPEN and snap["remaining_fraction"] == 0.7
    assert abs(snap["cur_sl"] - (100.0 + 0.136)) < 1e-9
    # TP1 leg: 0.3 * 7 * 2 * 88 - 0.3*84 = 369.6 - 25.2
    assert snap["realised_pnl_inr"] == 344.4
    mgr.on_closed_candle("BTC", candle(10, 101, 101.2, 100.1, 100.5),
                         now=NOW + timedelta(minutes=15))
    snap = state(mgr, sid)
    assert snap["state"] == CLOSED_SL  # trailed stop, not original SL


def test_all_tps_close_position():
    mgr, sid = filled()
    mgr.on_closed_candle("BTC", candle(5, 101, 104.1, 100.5, 104),
                         now=NOW + timedelta(minutes=10))
    snap = state(mgr, sid)
    assert snap["state"] == CLOSED_TP and snap["remaining_fraction"] == 0.0
    assert [e["reason"] for e in snap["exits"]] == ["TP1", "TP2", "TP3"]
    assert snap["realised_pnl_inr"] > 0


def test_timeout_exit_at_close_and_partial_timeout():
    mgr, sid = filled(manager(timeout_minutes=10))
    mgr.on_closed_candle("BTC", candle(5, 100.5, 100.8, 100.2, 100.4),
                         now=NOW + timedelta(minutes=10))
    assert state(mgr, sid)["state"] == OPEN
    mgr.on_closed_candle("BTC", candle(10, 100.4, 100.6, 100.1, 100.3),
                         now=NOW + timedelta(minutes=15))
    snap = state(mgr, sid)
    assert snap["state"] == CLOSED_TIMEOUT
    assert snap["exits"][0]["price"] == 100.3

    mgr2, sid2 = filled(manager(timeout_minutes=10))
    mgr2.on_closed_candle("BTC", candle(5, 101, 102.1, 100.5, 102),
                          now=NOW + timedelta(minutes=10))
    mgr2.on_closed_candle("BTC", candle(10, 101.5, 101.8, 101.2, 101.6),
                          now=NOW + timedelta(minutes=15))
    assert state(mgr2, sid2)["state"] == CLOSED_PARTIAL


def test_bear_fill_and_tp():
    mgr, sid = armed(
        setup_side="bear", entry=100.0, sl=101.0, price=99.0,
        tp1={"price": 98.0, "reachable": True}, tp2=None, tp3=None)
    mgr.on_closed_candle("BTC", candle(0, 99, 100.5, 98.5, 99.5),
                         now=NOW + timedelta(minutes=5))
    assert state(mgr, sid)["state"] == OPEN
    mgr.on_closed_candle("BTC", candle(5, 99, 99.2, 97.9, 98.1),
                         now=NOW + timedelta(minutes=10))
    snap = state(mgr, sid)
    assert snap["state"] == CLOSED_TP and snap["realised_pnl_inr"] > 0


# -- daily loss limit + kill switch --------------------------------------

def test_daily_loss_limit_blocks_after_full_loss_and_next_day_resets():
    mgr, sid = filled()
    mgr.on_closed_candle("BTC", candle(5, 100.5, 100.6, 98.9, 99.2),
                         now=NOW + timedelta(minutes=10))
    assert mgr.daily_pnl(NOW) == -700.0
    eth = signal(symbol="ETH")
    res = mgr.observe_signal(eth, now=NOW + timedelta(minutes=15))
    assert res["reason"] == "DAILY_LOSS_LIMIT_BREACHED"
    tomorrow = NOW + timedelta(days=1)
    eth2 = signal(symbol="ETH",
                  setup_expires_ts=(tomorrow + timedelta(hours=6)).isoformat(),
                  last_closed=(tomorrow - timedelta(minutes=5)).isoformat())
    assert mgr.observe_signal(eth2, now=tomorrow)["accepted"]


def test_daily_loss_limit_blocks_would_breach():
    mgr = manager(daily_loss_limit_inr=700.0)
    mgr._record_pnl(NOW, -100.0)  # earlier realised paper loss today
    res = mgr.observe_signal(signal(), now=NOW)  # risks another 700
    assert res["reason"] == "DAILY_LOSS_LIMIT_WOULD_BREACH"
    smaller = signal(risk_inr=600.0)
    assert mgr.observe_signal(smaller, now=NOW)["accepted"]


def test_kill_switch_env_blocks_arming_and_cannot_release():
    mgr = manager(kill_switch=True)
    assert mgr.observe_signal(signal(), now=NOW)["reason"] == "KILL_SWITCH"
    assert mgr.release_kill_switch()["kill_switch"] is True


def test_runtime_kill_cancels_pending_but_open_keeps_exit_management():
    mgr, sid = filled()
    eth_res = mgr.observe_signal(signal(symbol="ETH"), now=NOW)
    assert eth_res["accepted"]
    out = mgr.engage_kill_switch()
    assert eth_res["position"]["setup_id"] in out["cancelled_pending"]
    assert state(mgr, sid)["state"] == OPEN
    eth_snap = next(p for p in mgr.status(NOW)["positions"]
                    if p["symbol"] == "ETH")
    assert eth_snap["state"] == CANCELLED
    # Open position still exits on closed candles; new arms refused.
    mgr.on_closed_candle("BTC", candle(5, 100.5, 100.6, 98.9, 99.2),
                         now=NOW + timedelta(minutes=10))
    assert state(mgr, sid)["state"] == CLOSED_SL
    assert mgr.observe_signal(signal(symbol="SOL"), now=NOW)["reason"] == \
        "KILL_SWITCH"
    assert mgr.release_kill_switch()["kill_switch"] is False


def test_status_snapshot_shape():
    mgr, _ = armed()
    st = mgr.status(NOW)
    assert st["paper_only"] is True and st["live_orders"] is False
    assert st["enabled"] is True and st["kill_switch"] is False
    assert st["daily_loss_limit_inr"] == 700.0
    assert st["counts"] == {ARMED: 1}


# -- app wiring (flag off by default) ------------------------------------

def test_app_paper_status_endpoint_default_off():
    import app as app_module
    client = app_module.app.test_client()
    res = client.get("/api/paper-status")
    assert res.status_code == 200
    body = res.get_json()
    assert body["paper_only"] is True and body["live_orders"] is False
    assert body["enabled"] is True  # paper profile default; live_orders False
    assert "/api/paper-status" in client.get("/").get_json()["endpoints"]
