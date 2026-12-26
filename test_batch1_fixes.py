"""Batch 1 regression tests: A12 sizing, A13 data validation, A15 funnel."""
import math

import pandas as pd
import pytest

import backtest as B
import data as D
import mtf_engine as M
import risk as R


# --- A12: NaN/invalid sizing protection ------------------------------------

@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, 0.0, -100.0])
def test_size_position_rejects_invalid_entry(bad):
    s = R.size_position("BTC", "BUY", bad, 99000.0)
    assert s.ok is False


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, 0.0, -100.0])
def test_size_position_rejects_invalid_stop(bad):
    s = R.size_position("BTC", "BUY", 100000.0, bad)
    assert s.ok is False


@pytest.mark.parametrize("kw", [
    {"atr": math.nan}, {"atr": math.inf}, {"atr": 0.0}, {"atr": -1.0},
    {"structure_limit": math.nan}, {"structure_limit": math.inf},
    {"structure_limit": 0.0}, {"structure_limit": -5.0},
])
def test_size_position_rejects_invalid_atr_or_limit(kw):
    s = R.size_position("BTC", "BUY", 100000.0, 99000.0, **kw)
    assert s.ok is False


def test_size_position_valid_fixture_unchanged():
    s = R.size_position("BTC", "BUY", 100000.0, 99000.0, atr=250.0,
                        structure_limit=103000.0)
    assert s.ok is True
    assert math.isfinite(s.qty) and s.qty > 0
    assert math.isfinite(s.cost_in_r)


# --- A13: OHLCV hard-failure validation ------------------------------------

def _clean(n=10):
    ts = pd.date_range("2026-10-06 10:00", periods=n, freq="5min")
    return pd.DataFrame({
        "ts": ts, "open": 100.0, "high": 101.0, "low": 99.0,
        "close": 100.5, "volume": 10.0,
    })


def test_clean_frame_has_no_hard_failures():
    assert D.ohlcv_hard_failures(_clean(), "5m") == []
    assert D.validate_ohlcv(_clean(), "5m") == []


@pytest.mark.parametrize("mutate", [
    lambda df: df.assign(ts=[df["ts"].iat[0]] * len(df)),          # dup ts
    lambda df: df.iloc[::-1].reset_index(drop=True),               # order
    lambda df: df.assign(close=[math.nan] * len(df)),              # NaN
    lambda df: df.assign(high=[math.inf] * len(df)),               # inf
    lambda df: df.assign(low=[-1.0] * len(df)),                    # <= 0
    lambda df: df.assign(high=98.0),                               # impossible
])
def test_corrupt_frames_are_hard_failures(mutate):
    bad = mutate(_clean())
    assert D.ohlcv_hard_failures(bad, "5m") != []


def test_empty_frame_is_hard_failure():
    assert D.ohlcv_hard_failures(None, "5m") != []
    assert D.ohlcv_hard_failures(_clean(0), "5m") != []


def test_finish_quarantines_corrupt_frame_as_no_data():
    frames = {"5m": _clean().assign(high=98.0),
              "15m": _clean(), "1h": _clean()}
    metas = {tf: {"short_by": 0, "requested_bars": 10, "actual_bars": 10}
             for tf in frames}
    need = {"5m": 10, "15m": 10, "1h": 10}
    result, meta = D._finish("BTC", frames, metas, "test", need,
                             mixed=False, warnings=[],
                             requested_evaluation_bars=10)
    assert result is None
    assert meta["status"] == "NO_DATA"
    assert meta["hard_failures"]


# --- A15: funnel mirrors decide() gates -------------------------------------

def _setup():
    ts = pd.Timestamp("2026-10-06 10:00")
    return M.Setup(
        ts=ts, side="bull", zone_top=101.0, zone_bottom=100.0,
        ote_low=100.2, ote_high=100.8, stop_level=99.5,
        entry_level=100.5, entry_mode="50", imbalance=True,
        confirmed_ts=ts, armed_ts=ts,
        expires_ts=ts + pd.Timedelta(hours=6),
        has_fvg=True, swept=True, state="RETESTED", poi_quality="OB+FVG",
    )


def test_decide_aligned_without_trigger():
    # Strict profile: decide() ignores trigger; bias+setup+quality enough.
    # (Paper/scalping adds score threshold; covered separately.)
    ts = pd.Timestamp("2026-10-06 11:00")
    action, *_ = M.decide("BULLISH", None, [_setup()], ts, quality=True, p=M.profile_params("strict"))
    assert action == "BUY"
    # Opposite-direction trigger also does not block decide().
    action, *_ = M.decide("BULLISH", "bear", [_setup()], ts, quality=True, p=M.profile_params("strict"))
    assert action == "BUY"
    # Quality failure does block.
    action, _, _, _, code = M.decide("BULLISH", "bull", [_setup()], ts,
                                     quality=False,
                                     p=M.profile_params("strict"))
    assert action == "NO_TRADE" and code == "WEAK_5M_CONFIRMATION"


def test_funnel_stages_mirror_decide_gates():
    gates = {"total_5m_bars": 100, "valid_1h_bias": 80,
             "matching_15m_setup": 40, "quality_5m_pass": 25,
             "required_gates_pass": 25, "matching_5m_trigger": 7,
             "signals_generated": 20, "rejected_by_cost_gate": 5,
             "entries_filled": 9}
    out = B._funnel({"all": gates})["all"]
    stages = {r["stage"]: r["count"] for r in out["stages"]}
    assert stages["valid 1H bias"] == 80
    assert stages["15M setup live"] == 40
    assert stages["5M quality pass"] == 25
    assert stages["required gates pass (1H bias + 15M setup + 5M quality)"] == 25
    assert stages["cost gate pass"] == 15
    # Trigger is informational only, never a funnel stage.
    assert "5M trigger" not in stages
    assert out["matching_5m_trigger_informational"] == 7


# --- A13 correction: raw evidence through fetch/clean/finish path ----------

_BASE_TS = 1791187200  # fixed epoch seconds


def _candles(n=10, mutate=None):
    rows = []
    for i in range(n):
        rows.append({"time": _BASE_TS + i * 300, "open": 100.0,
                     "high": 101.0, "low": 99.0, "close": 100.5,
                     "volume": 10.0})
    if mutate:
        mutate(rows)
    return rows


def _mock_coindcx(monkeypatch, candles):
    import requests

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"data": candles}

    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp())
    monkeypatch.setattr(D.time, "sleep", lambda *_: None)


def _fetch(monkeypatch, candles, target=10):
    _mock_coindcx(monkeypatch, candles)
    return D.fetch_ohlcv_history("coindcx", "BTC", "5m", target,
                                 now=_BASE_TS + 10 * 300)


def _finish_with_meta(df, meta):
    """Genuine fetch-to-finalization: the ACTUAL fetched/cleaned 5m
    dataframe and its metadata go into _finish(), not fresh frames."""
    fetched = df if df is not None else pd.DataFrame(
        columns=["ts", "open", "high", "low", "close", "volume"])
    frames = {"5m": fetched, "15m": _clean(), "1h": _clean()}
    metas = {tf: {"short_by": 0, "requested_bars": 10, "actual_bars": 10}
             for tf in frames}
    metas["5m"] = {**metas["5m"], **meta}
    need = {"5m": 10, "15m": 10, "1h": 10}
    return D._finish("BTC", frames, metas, "test", need, mixed=False,
                     warnings=[], requested_evaluation_bars=10)


def test_e2e_clean_coindcx_page_no_hard_failures(monkeypatch):
    df, meta = _fetch(monkeypatch, _candles())
    assert df is not None and len(df) == 10
    assert meta["hard_failures"] == []


@pytest.mark.parametrize("mutate", [
    lambda r: r.append(dict(r[3], close=100.9)),          # conflicting dup
    lambda r: r.__setitem__(slice(2, 4), [r[3], r[2]]),   # out of order
    lambda r: r[4].__setitem__("close", None),            # missing field
    lambda r: r[4].__setitem__("close", float("nan")),    # NaN close
    lambda r: r[4].__setitem__("volume", float("inf")),   # infinite volume
    lambda r: r[4].__setitem__("volume", -1.0),           # negative volume
    lambda r: r[4].__setitem__("high", 98.0),             # impossible OHLC
    lambda r: r[4].pop("volume"),                         # missing volume
])
def test_e2e_corrupt_coindcx_page_quarantined(monkeypatch, mutate):
    df, meta = _fetch(monkeypatch, _candles(mutate=mutate))
    assert meta["hard_failures"], "raw corruption evidence lost in _clean"
    result, finish_meta = _finish_with_meta(df, meta)
    assert result is None
    assert finish_meta["status"] == "NO_DATA"
    assert finish_meta["hard_failures"]


def test_e2e_identical_duplicate_is_benign_pagination(monkeypatch):
    df, meta = _fetch(monkeypatch,
                      _candles(mutate=lambda r: r.insert(4, dict(r[3]))))
    assert df is not None and len(df) == 10
    assert meta["hard_failures"] == []


def test_e2e_corrupt_ccxt_page_quarantined(monkeypatch):
    rows = [[(_BASE_TS + i * 300) * 1000, 100.0, 101.0, 99.0, 100.5, 10.0]
            for i in range(10)]
    rows[4][5] = float("inf")  # infinite volume via CCXT

    class _Exchange:
        def fetch_ohlcv(self, *a, **k):
            return rows

    monkeypatch.setattr(D, "_get_ccxt_exchange", lambda venue: _Exchange())
    monkeypatch.setattr(D, "_resolve_ccxt_symbol",
                        lambda exchange, symbol: "BTC/USDT:USDT")
    monkeypatch.setattr(D.time, "sleep", lambda *_: None)
    df, meta = D.fetch_ohlcv_history("bybit", "BTC", "5m", 10,
                                     now=_BASE_TS + 10 * 300)
    assert any("non-finite" in f for f in meta["hard_failures"])
    result, finish_meta = _finish_with_meta(df, meta)
    assert result is None and finish_meta["status"] == "NO_DATA"


def test_infinite_volume_is_hard_failure_direct():
    bad = _clean()
    bad.loc[0, "volume"] = float("inf")
    assert any("volume" in f for f in D.ohlcv_hard_failures(bad, "5m"))


# --- Post-merge review: malformed timestamps must not crash or vanish -----

@pytest.mark.parametrize("mutate", [
    lambda r: r[0].__setitem__("time", "not-a-timestamp"),   # first ts
    lambda r: r[4].__setitem__("time", "not-a-timestamp"),   # later ts
    lambda r: r[0].__setitem__("time", float("inf")),         # inf first
    lambda r: r[4].__setitem__("time", float("nan")),         # NaN later
    lambda r: r[4].__setitem__("time", (_BASE_TS + 1200) * 1000),  # ms in s page
    lambda r: r.__setitem__(4, "garbage-candle"),             # non-dict candle
])
def test_e2e_malformed_coindcx_timestamp_quarantined(monkeypatch, mutate):
    # Must not raise (previously float(df["ts"].iloc[0]) crashed on a
    # malformed first timestamp) and must not silently drop the row.
    df, meta = _fetch(monkeypatch, _candles(mutate=mutate))
    assert meta["hard_failures"], "timestamp corruption evidence lost"
    result, finish_meta = _finish_with_meta(df, meta)
    assert result is None
    assert finish_meta["status"] == "NO_DATA"
    assert finish_meta["hard_failures"]


def _fetch_ccxt(monkeypatch, rows):
    class _Exchange:
        def fetch_ohlcv(self, *a, **k):
            return rows

    monkeypatch.setattr(D, "_get_ccxt_exchange", lambda venue: _Exchange())
    monkeypatch.setattr(D, "_resolve_ccxt_symbol",
                        lambda exchange, symbol: "BTC/USDT:USDT")
    monkeypatch.setattr(D.time, "sleep", lambda *_: None)
    return D.fetch_ohlcv_history("bybit", "BTC", "5m", 10,
                                 now=_BASE_TS + 10 * 300)


def _ccxt_rows(mutate=None):
    rows = [[(_BASE_TS + i * 300) * 1000, 100.0, 101.0, 99.0, 100.5, 10.0]
            for i in range(10)]
    if mutate:
        mutate(rows)
    return rows


@pytest.mark.parametrize("mutate", [
    lambda r: r[0].__setitem__(0, "not-a-timestamp"),   # first ts
    lambda r: r[4].__setitem__(0, "not-a-timestamp"),   # later ts
    lambda r: r[4].__setitem__(0, float("inf")),         # inf ts
    lambda r: r[4].__setitem__(0, _BASE_TS + 1200),      # seconds in ms page
    lambda r: r.__setitem__(4, [1, 2, 3]),               # malformed row shape
    lambda r: r.__setitem__(4, None),                    # null row
])
def test_e2e_malformed_ccxt_timestamp_quarantined(monkeypatch, mutate):
    df, meta = _fetch_ccxt(monkeypatch, _ccxt_rows(mutate))
    assert meta["hard_failures"], "CCXT timestamp corruption evidence lost"
    result, finish_meta = _finish_with_meta(df, meta)
    assert result is None
    assert finish_meta["status"] == "NO_DATA"
    assert finish_meta["hard_failures"]


def test_e2e_clean_ccxt_page_no_hard_failures(monkeypatch):
    df, meta = _fetch_ccxt(monkeypatch, _ccxt_rows())
    assert df is not None and len(df) == 10
    assert meta["hard_failures"] == []


# --- Final review: non-positive / out-of-range epoch timestamps ---------

@pytest.mark.parametrize("bad_ts", [
    0,                 # zero epoch
    -300,              # negative epoch
    946684800,         # 2000-01-01, before supported range
    4102444800,        # 2100-01-01, exclusive upper bound
])
def test_e2e_out_of_range_coindcx_timestamp_quarantined(monkeypatch, bad_ts):
    df, meta = _fetch(
        monkeypatch, _candles(mutate=lambda r: r[4].__setitem__("time", bad_ts)))
    assert any("supported range" in f for f in meta["hard_failures"])
    result, finish_meta = _finish_with_meta(df, meta)
    assert result is None
    assert finish_meta["status"] == "NO_DATA"
    assert finish_meta["hard_failures"]


@pytest.mark.parametrize("bad_ts", [
    0,                    # zero epoch (ms page)
    -300000,              # negative epoch (ms page)
    946684800000,         # 2000-01-01 in ms, before supported range
    4102444800000,        # 2100-01-01 in ms, exclusive upper bound
])
def test_e2e_out_of_range_ccxt_timestamp_quarantined(monkeypatch, bad_ts):
    df, meta = _fetch_ccxt(
        monkeypatch, _ccxt_rows(lambda r: r[4].__setitem__(0, bad_ts)))
    assert meta["hard_failures"], "out-of-range CCXT timestamp not flagged"
    result, finish_meta = _finish_with_meta(df, meta)
    assert result is None
    assert finish_meta["status"] == "NO_DATA"
    assert finish_meta["hard_failures"]
