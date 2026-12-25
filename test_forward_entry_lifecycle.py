"""A16: entry-touch tests cover the LIVE path only.

services.live_signal._find_entry_touch uses open-eligibility semantics:
a candle is eligible when its open timestamp is >= the setup's
armed/confirmed timestamp. Plan A preserves these semantics exactly;
the dead close-eligibility duplicate formerly in app.py was removed.
"""
from types import SimpleNamespace

import pandas as pd

from services.live_signal import _find_entry_touch


def _df(highs, lows, start="2026-10-06 10:00"):
    return pd.DataFrame({
        "ts": pd.date_range(start, periods=len(highs), freq="5min"),
        "high": highs,
        "low": lows,
    })


def test_sell_entry_touch_is_an_event_not_current_price():
    df = _df([1.4980, 1.5000, 1.4960], [1.4960, 1.4970, 1.4940])
    setup = SimpleNamespace(confirmed_ts=pd.Timestamp("2026-10-06 10:00"))
    touched, touch_ts, touch_i = _find_entry_touch(df, setup, "bear", 1.4991)
    assert touched is True
    assert touch_i == 1
    assert touch_ts == df["ts"].iat[1]


def test_buy_entry_touch_uses_low_not_current_price():
    df = _df([100.8, 101.2, 102.0], [100.5, 99.9, 101.0])
    setup = SimpleNamespace(confirmed_ts=pd.Timestamp("2026-10-06 10:00"))
    touched, _, touch_i = _find_entry_touch(df, setup, "bull", 100.0)
    assert touched is True
    assert touch_i == 1


def test_touch_before_confirmation_never_counts():
    # Only the pre-confirmation candle reaches the entry.
    df = _df([1.5000, 1.4980, 1.4970], [1.4970, 1.4960, 1.4950])
    setup = SimpleNamespace(
        confirmed_ts=pd.Timestamp("2026-10-06 10:10"),
        armed_ts=pd.Timestamp("2026-10-06 10:10"),
    )
    touched, touch_ts, touch_i = _find_entry_touch(df, setup, "bear", 1.4991)
    assert touched is False
    assert touch_ts is None and touch_i is None


def test_same_candle_open_eligibility_semantics():
    # Plan A: the candle opening exactly at armed_ts IS eligible, even
    # though it is the confirmation candle itself. This pins current
    # live semantics; changing to close-eligibility needs owner approval.
    df = _df([1.4980, 1.5002, 1.4970], [1.4960, 1.4980, 1.4950])
    setup = SimpleNamespace(
        confirmed_ts=pd.Timestamp("2026-10-06 10:05"),
        armed_ts=pd.Timestamp("2026-10-06 10:05"),
    )
    touched, _, touch_i = _find_entry_touch(df, setup, "bear", 1.4991)
    assert touched is True
    assert touch_i == 1


def test_touch_after_expiry_current_semantics_documented():
    # Current live _find_entry_touch does not consult dead_ts/expires_ts;
    # expiry is enforced separately by classify_entry_state/build_signal.
    # This test documents that behaviour so a future change is explicit.
    df = _df([1.4980, 1.4985, 1.5002], [1.4960, 1.4965, 1.4980])
    setup = SimpleNamespace(
        confirmed_ts=pd.Timestamp("2026-10-06 10:00"),
        dead_ts=pd.Timestamp("2026-10-06 10:05"),
        expires_ts=pd.Timestamp("2026-10-06 10:05"),
    )
    touched, _, touch_i = _find_entry_touch(df, setup, "bear", 1.4991)
    assert touched is True
    assert touch_i == 2
