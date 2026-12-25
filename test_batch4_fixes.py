"""Batch 4: A17 backtest validity + A18 fill/exit realism + version.

A17: sensitivity/selection in-sample only (never OOS), pre-declared
stricter PROVEN_EDGE criteria (z>=2, >=100 OOS trades, PF>1, net>0 --
validation labelling only, no strategy default/gate/risk change), and
random baselines with like-for-like exit geometry.
A18: no same-bar fill+TP credit, ambiguous same-bar = stop, gap-through
-stop exits at the open, no fill after setup expiry/death intrabar.
Version: deployed commit from RENDER_GIT_COMMIT, fallback "unknown".
"""
from types import SimpleNamespace

import pandas as pd
import pytest

import backtest as B

T0 = pd.Timestamp("2026-01-01 00:00")


def _df(rows):
    return pd.DataFrame({
        "ts": pd.date_range(T0, periods=len(rows), freq="5min"),
        "open": [r[0] for r in rows], "high": [r[1] for r in rows],
        "low": [r[2] for r in rows], "close": [r[3] for r in rows],
        "volume": [1.0] * len(rows)})


FLAT = (100.0, 100.0, 100.0, 100.0)
TP1 = [{"level": "TP1", "price": 110.0, "reachable": True}]
TP1_BEAR = [{"level": "TP1", "price": 90.0, "reachable": True}]


# --- A18 simulate -----------------------------------------------------------

@pytest.mark.parametrize("side,tps,fill_bar", [
    ("bull", TP1, (100.0, 115.0, 99.0, 112.0)),
    ("bear", TP1_BEAR, (100.0, 101.0, 85.0, 88.0)),
])
def test_a18_no_tp_credit_on_fill_bar(side, tps, fill_bar):
    # Fill bar reaches TP (not stop); TP must not be credited that bar,
    # and with no later touch the trade times out instead of TP_ALL.
    df = _df([FLAT, fill_bar, FLAT, FLAT])
    legs, hit, outcome, ex = B.simulate(df, side, 100.0, 90.0 if side == "bull"
                                        else 110.0, tps, 1, 2)
    assert hit == [] and outcome == "TIMEOUT" and ex == 3


@pytest.mark.parametrize("side,tps,fill_bar,sl", [
    ("bull", TP1, (100.0, 115.0, 85.0, 100.0), 90.0),
    ("bear", TP1_BEAR, (100.0, 115.0, 85.0, 100.0), 110.0),
])
def test_a18_ambiguous_same_bar_is_stop_no_tp(side, tps, fill_bar, sl):
    df = _df([FLAT, fill_bar, FLAT])
    legs, hit, outcome, ex = B.simulate(df, side, 100.0, sl, tps, 1, 2)
    assert outcome == "STOP" and hit == [] and legs == [(1.0, sl)]


def test_a18_tp_credited_from_bar_after_fill():
    df = _df([FLAT, (100.0, 115.0, 99.0, 112.0),
              (112.0, 115.0, 111.0, 114.0), FLAT])
    legs, hit, outcome, ex = B.simulate(df, "bull", 100.0, 90.0, TP1, 1, 3)
    assert hit == ["TP1"] and outcome == "TP_ALL" and ex == 2


@pytest.mark.parametrize("side,tps,sl,gap_bar,expected", [
    ("bull", TP1, 90.0, (80.0, 82.0, 75.0, 81.0), 80.0),
    ("bear", TP1_BEAR, 110.0, (120.0, 125.0, 118.0, 119.0), 120.0),
])
def test_a18_gap_through_stop_exits_at_open(side, tps, sl, gap_bar, expected):
    df = _df([FLAT, (100.0, 101.0, 99.0, 100.0), gap_bar])
    legs, hit, outcome, ex = B.simulate(df, side, 100.0, sl, tps, 1, 2)
    assert outcome == "STOP" and legs == [(1.0, expected)]


def test_a18_gap_through_trailed_stop_exits_at_open():
    # TP1 pays on bar 2, stop trails to breakeven (100), bar 3 gaps to 95.
    tps = TP1 + [{"level": "TP2", "price": 200.0, "reachable": True}]
    df = _df([FLAT, FLAT, (100.0, 111.0, 100.0, 110.0),
              (95.0, 96.0, 94.0, 95.0), FLAT])
    legs, hit, outcome, ex = B.simulate(df, "bull", 100.0, 90.0, tps, 1, 4,
                                        manage=True, cost_r=0.0)
    assert hit == ["TP1"] and outcome == "TRAILED_STOP"
    assert legs[-1][1] == 95.0


def test_a18_intrabar_stop_still_exits_at_stop_level():
    df = _df([FLAT, FLAT, (100.0, 101.0, 85.0, 95.0)])
    legs, hit, outcome, ex = B.simulate(df, "bull", 100.0, 90.0, TP1, 1, 2)
    assert outcome == "STOP" and legs == [(1.0, 90.0)]


# --- A18 fill expiry/death --------------------------------------------------

def _fill_frame():
    # Only bar 3 (opens T0+15m, closes T0+20m) touches the 100 limit.
    return _df([(105.0, 106.0, 104.0, 105.0)] * 3
               + [(105.0, 106.0, 99.0, 105.0)]
               + [(105.0, 106.0, 104.0, 105.0)] * 2)


@pytest.mark.parametrize("deadline", [
    T0 + pd.Timedelta(minutes=15),   # expiry at fill bar open
    T0 + pd.Timedelta(minutes=17),   # expiry intrabar: touch may be after
    T0 + pd.Timedelta(minutes=19),
])
def test_a18_no_fill_at_or_after_expiry_intrabar(deadline):
    cfg = {"entry_model": "limit_ote", "max_wait": 10}
    for setup in (SimpleNamespace(expires_ts=deadline, dead_ts=None),
                  SimpleNamespace(expires_ts=T0 + pd.Timedelta(hours=6),
                                  dead_ts=deadline)):
        assert B._find_fill(_fill_frame(), "bull", 100.0, 1, cfg,
                            setup=setup) == (None, None)


def test_a18_fill_allowed_when_bar_closes_at_expiry():
    cfg = {"entry_model": "limit_ote", "max_wait": 10}
    setup = SimpleNamespace(expires_ts=T0 + pd.Timedelta(minutes=20),
                            dead_ts=None)
    assert B._find_fill(_fill_frame(), "bull", 100.0, 1, cfg,
                        setup=setup) == (3, 100.0)


def test_a18_next_open_fill_not_at_or_after_expiry():
    cfg = {"entry_model": "next_open"}
    setup = SimpleNamespace(expires_ts=T0 + pd.Timedelta(minutes=15),
                            dead_ts=None)
    assert B._find_fill(_fill_frame(), "bull", 100.0, 3, cfg,
                        setup=setup) == (None, None)
    setup.expires_ts = T0 + pd.Timedelta(minutes=16)
    fill_i, px = B._find_fill(_fill_frame(), "bull", 100.0, 3, cfg,
                              setup=setup)
    assert fill_i == 3


def test_a18_open_trade_enforces_setup_object_expiry():
    # Regression: run_arm passed the "OB+FVG" label where the setup
    # object belonged, so expiry never applied on the production path.
    cfg = {**B.DEFAULT_CFG, "entry_model": "limit_ote", "max_wait": 10}
    df = _df([(105.0, 106.0, 104.0, 105.0)] * 3
             + [(100.0, 101.0, 99.0, 100.0)]
             + [(100.0, 101.0, 99.0, 100.0)] * 70)
    expired = SimpleNamespace(expires_ts=T0 + pd.Timedelta(minutes=17),
                              dead_ts=None)
    tr, why = B._open_trade("ETH", df, 0, "bull", 100.0, 90.0, 2.0, cfg, 5,
                            setup="OB+FVG", setup_obj=expired,
                            tp_r_multiples=[0.5])
    assert tr is None and why == "order never filled"
    alive = SimpleNamespace(expires_ts=T0 + pd.Timedelta(hours=6),
                            dead_ts=None)
    tr, why = B._open_trade("ETH", df, 0, "bull", 100.0, 90.0, 2.0, cfg, 5,
                            setup="OB+FVG", setup_obj=alive,
                            tp_r_multiples=[0.5])
    assert tr is not None, why


# --- A17 verdict criteria ---------------------------------------------------

def _verdict_out(n=150, exp=100.0, base_mean=0.0, base_sd=40.0,
                 net=15000.0, pf=1.5, fragile=False, wf=(4, 4)):
    return {"out_of_sample": [
                {"arm": "SMC_MTF", "trades": n, "expectancy_inr": exp,
                 "net_pnl_inr": net, "profit_factor": pf},
                {"arm": "MATCHED_RANDOM_vs_SMC_MTF",
                 "random_mean_expectancy": base_mean,
                 "random_std_expectancy": base_sd}],
            "walk_forward": {"folds_beating_random": wf[0],
                             "folds_scored": wf[1]},
            "sensitivity": {"fragile": fragile}, "min_trades": 30}


def test_a17_old_threshold_z1_n30_no_longer_proven():
    v = B._verdict(_verdict_out(n=30, base_sd=100.0))  # z = 1.0
    assert v["verdict"] != "PROVEN_EDGE" and v["profitable"] is False


def test_a17_z_below_2_not_proven_even_with_100_trades():
    v = B._verdict(_verdict_out(n=150, base_sd=66.7))  # z ~= 1.5
    assert v["verdict"] == "FRAGILE" and v["profitable"] is False


def test_a17_below_100_oos_trades_not_proven_even_with_high_z():
    v = B._verdict(_verdict_out(n=99, base_sd=10.0))  # z = 10
    assert v["verdict"] == "PROMISING_BUT_INSUFFICIENT_SAMPLE"
    assert v["profitable"] is False


def test_a17_pf_or_net_not_positive_not_proven():
    for kw in ({"pf": 1.0}, {"pf": 0.9}, {"net": 0.0}, {"net": -5.0}):
        v = B._verdict(_verdict_out(**kw))
        assert v["verdict"] == "POSITIVE_EDGE_BUT_UNPROFITABLE", kw


def test_a17_zero_random_sd_not_proven():
    v = B._verdict(_verdict_out(base_sd=0.0))
    assert v["verdict"] == "FRAGILE" and v["z_vs_random"] is None


def test_a17_all_criteria_met_is_proven_and_criteria_echoed():
    v = B._verdict(_verdict_out())  # n=150, z=2.5, PF 1.5, net > 0
    assert v["verdict"] == "PROVEN_EDGE" and v["profitable"] is True
    assert v["proven_edge_criteria"]["min_oos_trades"] == 100
    assert v["proven_edge_criteria"]["min_z_vs_matched_random"] == 2.0
    assert v["proven_edge_criteria"]["sensitivity_slice"] == "in_sample"


def test_a17_fragile_in_sample_sensitivity_blocks_proven():
    v = B._verdict(_verdict_out(fragile=True))
    assert v["verdict"] == "FRAGILE"


# --- A17 IS-only selection --------------------------------------------------

def test_a17_in_sample_frames_exclude_oos_bars():
    df5 = _df([FLAT] * 40)
    df15 = pd.DataFrame({"ts": pd.date_range(T0, periods=14, freq="15min")})
    df1h = pd.DataFrame({"ts": pd.date_range(T0, periods=4, freq="1h")})
    is5, is15, is1h = B._in_sample_frames(df5, df15, df1h, 24)
    split_ts = T0 + pd.Timedelta(minutes=120)
    assert len(is5) == 24 and is5["ts"].max() < split_ts
    # 15M/1H bars closing after the split aggregate OOS 5M bars: excluded.
    assert (is15["ts"] + pd.Timedelta(minutes=15) <= split_ts).all()
    assert (is1h["ts"] + pd.Timedelta(hours=1) <= split_ts).all()


# --- A17 like-for-like random exit geometry ---------------------------------

class _Rng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


@pytest.mark.parametrize("coin", [0.1, 0.9])  # bull / bear flip
def test_a17_matched_random_replays_source_tp_geometry(coin):
    df = _df([(100.0, 101.0, 99.0, 100.0)] * 90)
    src = [{"i": 20, "entry": 100.0, "sl": 90.0,
            "targets": [{"level": "TP1", "price": 108.0, "r": 0.8,
                         "reachable": True},
                        {"level": "TP2", "price": 125.0, "r": 2.5,
                         "reachable": True},
                        {"level": "TP3", "price": 160.0, "r": 6.0,
                         "reachable": False}]}]
    cfg = {**B.DEFAULT_CFG}
    trades, _ = B.run_arm("ETH", df, {}, "matched_random", cfg, 0, 0,
                          rng=_Rng(coin), matched=src)
    assert len(trades) == 1
    # Same reachable TP R-multiples/count as source, not the 1.5/2/3 ladder.
    assert [t["r"] for t in trades[0]["targets"]] == [0.8, 2.5]


def test_a17_median_tp_r_multiples():
    trades = [
        {"targets": [{"r": 0.8, "reachable": True},
                     {"r": 2.0, "reachable": True}]},
        {"targets": [{"r": 1.2, "reachable": True},
                     {"r": 3.0, "reachable": False}]},
    ]
    assert B._median_tp_r_multiples(trades) == [1.0, 2.0]
    assert B._median_tp_r_multiples([]) is None


# --- Version endpoint -------------------------------------------------------

def test_version_endpoint_reports_render_commit(monkeypatch):
    import app as A
    sha = "a2f7aca68c466517671cafcef3f0bcd3f17b35a0"
    monkeypatch.setenv("RENDER_GIT_COMMIT", sha)
    client = A.app.test_client()
    assert client.get("/api/version").get_json()["commit"] == sha
    health = client.get("/api/health").get_json()
    assert health["commit"] == sha and health["status"] == "ok"
    assert "/api/version" in client.get("/").get_json()["endpoints"]


def test_version_endpoint_fallback_unknown(monkeypatch):
    import app as A
    client = A.app.test_client()
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    assert client.get("/api/version").get_json()["commit"] == "unknown"
    assert client.get("/api/health").get_json()["commit"] == "unknown"
    # Non-SHA env content is never echoed back.
    monkeypatch.setenv("RENDER_GIT_COMMIT", "not a sha; secret-ish")
    body = client.get("/api/version").get_json()
    assert body["commit"] == "unknown"
