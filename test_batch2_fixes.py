"""Batch 2 regression tests: A2 FVG first-claim, A3 BOS retirement,
A14 deduplication. Correctness only; no strategy defaults changed.
"""
import numpy as np
import pandas as pd

import mtf_engine as mtf
import poi_factors as poi
from poi_factors import Zone, Swing, BOS


# ---------------------------------------------------------------- A3
def _bos_frame(rows):
    """rows: (open, high, low, close, body_vs_median, upper_wick, lower_wick)"""
    return pd.DataFrame(rows, columns=[
        "open", "high", "low", "close",
        "body_vs_median", "upper_wick_ratio", "lower_wick_ratio"])


def test_a3_failed_displacement_does_not_retire_bull_level():
    df = _bos_frame([
        (99.0, 99.5, 98.5, 99.0, 1.0, 0.1, 0.1),
        # close beyond 100 but body too small: displacement fails
        (99.5, 101.5, 99.5, 101.0, 0.5, 0.1, 0.1),
        # later genuine displacement through the same level
        (101.0, 102.5, 101.0, 102.0, 3.0, 0.1, 0.1),
        # level now genuinely retired: no second break
        (102.0, 103.5, 102.0, 103.0, 3.0, 0.1, 0.1),
    ])
    swings = [Swing(idx=0, price=100.0, kind="high", confirmed_idx=0)]
    events = poi.find_bos(df, swings, body_threshold=2.0)
    breaks = [e for e in events if not e.is_sweep]
    assert len(breaks) == 1
    assert breaks[0].idx == 2 and breaks[0].side == "bull"
    assert breaks[0].level == 100.0


def test_a3_failed_wick_does_not_retire_bear_level():
    df = _bos_frame([
        (101.0, 101.5, 100.5, 101.0, 1.0, 0.1, 0.1),
        # close below 100, body ok, lower wick too large: fails
        (100.5, 100.5, 98.0, 99.0, 3.0, 0.1, 0.9),
        # later clean displacement
        (99.0, 99.0, 97.5, 98.0, 3.0, 0.1, 0.1),
        (98.0, 98.0, 96.5, 97.0, 3.0, 0.1, 0.1),
    ])
    swings = [Swing(idx=0, price=100.0, kind="low", confirmed_idx=0)]
    events = poi.find_bos(df, swings, body_threshold=2.0)
    breaks = [e for e in events if not e.is_sweep]
    assert len(breaks) == 1
    assert breaks[0].idx == 2 and breaks[0].side == "bear"


def test_a3_genuine_break_retires_level_once():
    df = _bos_frame([
        (99.0, 99.5, 98.5, 99.0, 1.0, 0.1, 0.1),
        (99.5, 101.5, 99.5, 101.0, 3.0, 0.1, 0.1),
        (101.0, 102.5, 101.0, 102.0, 3.0, 0.1, 0.1),
    ])
    swings = [Swing(idx=0, price=100.0, kind="high", confirmed_idx=0)]
    breaks = [e for e in poi.find_bos(df, swings, body_threshold=2.0)
              if not e.is_sweep]
    assert len(breaks) == 1 and breaks[0].idx == 1


# ---------------------------------------------------------------- A2
def _fvg(formed, top, bottom, side="bull"):
    return Zone("fvg", side, top, bottom, formed_idx=formed,
                confirmed_idx=formed + 1, meta={})


def _ob(formed, top, bottom, bos_idx, side="bull"):
    return Zone("ob", side, top, bottom, formed_idx=formed,
                confirmed_idx=bos_idx, meta={"bos_idx": bos_idx})


def test_a2_later_overlapping_fvg_beats_first_non_overlapping():
    ob = _ob(formed=10, top=105.0, bottom=100.0, bos_idx=20)
    first = _fvg(formed=12, top=99.0, bottom=97.0)    # no overlap
    later = _fvg(formed=15, top=103.0, bottom=101.0)  # overlaps OB
    chosen = mtf._choose_fvg_candidate([first, later], [ob])
    assert chosen is later


def test_a2_multiple_overlapping_picks_largest_overlap_deterministically():
    ob = _ob(formed=10, top=105.0, bottom=100.0, bos_idx=20)
    small = _fvg(formed=12, top=101.0, bottom=100.5)  # overlap 0.5
    big = _fvg(formed=15, top=104.0, bottom=101.0)    # overlap 3.0
    assert mtf._choose_fvg_candidate([small, big], [ob]) is big
    # order-independent
    assert mtf._choose_fvg_candidate([big, small], [ob]) is big


def test_a2_no_overlap_keeps_first_candidate_behaviour():
    ob = _ob(formed=10, top=105.0, bottom=100.0, bos_idx=20)
    first = _fvg(formed=12, top=99.0, bottom=97.0)
    later = _fvg(formed=15, top=98.0, bottom=96.0)
    assert mtf._choose_fvg_candidate([first, later], [ob]) is first
    assert mtf._choose_fvg_candidate([], [ob]) is None


def test_a2_adoption_no_duplicate_fvg_consumption():
    # Two breaks, one overlapping FVG eligible for both: claimed once.
    ob1 = _ob(formed=10, top=105.0, bottom=100.0, bos_idx=20)
    ob2 = _ob(formed=22, top=106.0, bottom=101.0, bos_idx=32)
    shared = _fvg(formed=15, top=103.0, bottom=101.0)
    obs = [ob1, ob2]
    breaks = [BOS(20, "bull", 106.0, 5, 3.0, False),
              BOS(32, "bull", 107.0, 25, 3.0, False)]
    rng = np.full(60, 10.0)
    mtf._adopt_fvgs(obs, [shared], breaks, look=30, floor_atr=0.0, rng=rng)
    adopted = [z for z in obs if z.kind == "fvg"]
    assert len(adopted) == 1
    assert adopted[0].meta["from_break_idx"] == 20


def test_a2_adoption_later_fvg_paired_to_break():
    ob = _ob(formed=10, top=105.0, bottom=100.0, bos_idx=20)
    first = _fvg(formed=12, top=99.0, bottom=97.0)
    later = _fvg(formed=15, top=103.0, bottom=101.0)
    obs = [ob]
    breaks = [BOS(20, "bull", 106.0, 5, 3.0, False)]
    rng = np.full(60, 10.0)
    mtf._adopt_fvgs(obs, [first, later], breaks, look=30,
                    floor_atr=0.0, rng=rng)
    adopted = [z for z in obs if z.kind == "fvg"]
    assert len(adopted) == 1 and adopted[0] is later
    assert later.meta["from_break_idx"] == 20
    assert "from_break_idx" not in first.meta


# ---------------------------------------------------------------- A14
def _setup(ts, confirmed, top=105.0, bottom=100.0, side="bull"):
    bar = pd.Timedelta(minutes=15)
    return mtf.Setup(
        ts=pd.Timestamp(ts), side=side, zone_top=top, zone_bottom=bottom,
        ote_low=102.5, ote_high=102.5, stop_level=98.0, entry_level=102.5,
        entry_mode="10", imbalance=True,
        confirmed_ts=pd.Timestamp(confirmed),
        armed_ts=pd.Timestamp(confirmed),
        expires_ts=pd.Timestamp(confirmed) + bar * 25,
        has_fvg=True, swept=True)


def test_a14_same_ob_via_two_bos_deduped_earliest_kept():
    a = _setup("2026-01-01 00:00", "2026-01-01 02:00")
    b = _setup("2026-01-01 00:00", "2026-01-01 05:00")  # same OB, later BOS
    out = mtf._dedupe_setups([b, a])
    assert len(out) == 1 and out[0] is a


def test_a14_distinct_setups_preserved():
    a = _setup("2026-01-01 00:00", "2026-01-01 02:00")
    other_zone = _setup("2026-01-01 00:00", "2026-01-01 02:00",
                        top=115.0, bottom=110.0)
    other_time = _setup("2026-01-02 00:00", "2026-01-02 02:00")
    bear = _setup("2026-01-01 00:00", "2026-01-01 02:00", side="bear")
    out = mtf._dedupe_setups([a, other_zone, other_time, bear])
    assert len(out) == 4


def test_a14_repeated_and_overlapping_scans_stable_identity():
    scan1 = [_setup("2026-01-01 00:00", "2026-01-01 02:00")]
    # overlapping rescan re-detects same setup (later confirmation)
    scan2 = [_setup("2026-01-01 00:00", "2026-01-01 03:00"),
             _setup("2026-01-03 00:00", "2026-01-03 02:00")]
    merged = mtf._dedupe_setups(scan1 + scan2)
    assert len(merged) == 2
    assert mtf.setup_identity(scan1[0]) == mtf.setup_identity(scan2[0])
    assert mtf.setup_identity(scan1[0]) != mtf.setup_identity(scan2[1])


def test_a14_duplicate_zones_deduped_bos_lineage_kept():
    early = Zone("ob", "bull", 105.0, 100.0, formed_idx=10,
                 confirmed_idx=11, meta={"early_displacement": True})
    bos_ob = _ob(formed=10, top=105.0, bottom=100.0, bos_idx=20)
    distinct = _ob(formed=40, top=115.0, bottom=110.0, bos_idx=50)
    out = mtf._dedupe_zones([early, bos_ob, distinct])
    assert len(out) == 2
    kept = [z for z in out if z.formed_idx == 10][0]
    assert kept.meta.get("bos_idx") == 20


def test_a14_distinct_bos_zones_not_merged():
    a = _ob(formed=10, top=105.0, bottom=100.0, bos_idx=20)
    b = _ob(formed=10, top=106.0, bottom=100.0, bos_idx=30)  # diff bounds
    c = _fvg(formed=10, top=105.0, bottom=100.0)              # diff kind
    assert len(mtf._dedupe_zones([a, b, c])) == 3
