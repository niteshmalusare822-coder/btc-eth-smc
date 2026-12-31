"""
mtf_engine.py — 1H bias, 15M setup, 5M trigger. One decision, three jobs.

    1H   decides DIRECTION.   BULLISH / BEARISH / NEUTRAL. Neutral = no trade.
    15M  decides WHETHER a setup exists, in the 1H direction only.
    5M   decides WHEN to enter. It never picks a side.

LOOK-AHEAD CONTROL
------------------
This is the part that is easy to get wrong and impossible to notice.

Higher-timeframe state is joined to the 5M timeline with merge_asof on the
higher frame's CLOSE time, not its open time. A 15M candle stamped 10:00 does
not exist as information until 10:15. The join therefore uses
`ts + one_bar_duration` as the key, so a 5M bar at 10:05 sees the 15M candle
that closed at 10:00 and nothing newer. Same for 1H.

Every structural object (swing, BOS, order block) already carries
confirmed_idx from poi_factors, and zones are only read through
zones_active_at(). Nothing in this file touches an index above the current bar.

DECISION PARAMETERS: 7 total. That is the whole tunable surface.
    swing_left/right, body_pct, max_age, sweep_window, ote band, trigger_lookback

ENTRY QUALITY GATE
-------------------
trigger_series() stays informational by design — see decide() below, that
contract is unchanged. Separately, entry_quality_series() reads the 5M
candle AT THE ENTRY BAR ITSELF for volume expansion and a close near one
extreme of its range (i.e. not a wick-poke/doji). This is a DIFFERENT,
BLOCKING gate: decide() will not return OK on a bar that fails it, even when
a live 15M setup exists. Before this gate existed, the 5M candle at the
entry bar was never inspected at all — the 15M-setup path accepted any bar
inside a live setup's window regardless of what the 5M candle looked like.
"""

from __future__ import annotations
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

import poi_factors as poi

TF_MINUTES = {"5m": 5, "15m": 15, "1h": 60}

PARAMS = {
    "swing_left": 2,
    "swing_right": 2,
    "body_pct": 0.85,        # calibration quantile, not a hand-picked constant
    "max_age": int(os.environ.get("MAX_AGE_BARS", 24)),   # 15M bars a zone stays valid (8 = ~2h15m)
    "sweep_window": 24,      # bars allowed between the sweep and the BOS
    "require_liquidity_sweep": True,  # sweep is quality/context, not a mandatory POI gate
    # OB entry model from the source material: "wick", "body" or "50".
    # OTE is a different school's entry and is no longer used for order blocks.
    "ob_entry_mode": "10",  # "zone_edge" ऐवजी "50" करा
    "require_ob_sweep": False,        # the OB candle must take prior liquidity
    "require_ob_imbalance": False,    # a gap must sit next to the OB
    "imbalance_window": 3,
    "stop_buffer_frac": 0.30,        # padding beyond the OB wick
    "ote_low": 0.618,
    "ote_high": 0.79,
    "trigger_lookback": 3,   # 5M bars the entry trigger may look back over
    "kill_on": "full",       # when a 15M zone is considered mitigated
    "calib_window": 500,     # trailing bars behind the displacement threshold

    # ── STRUCTURE CONFIRMATION (off by default so A/B stays possible) ──
    # A BOS says a level broke. It does not say the market accepted the break.
    # Requiring a fresh HH+HL (bull) or LL+LH (bear) afterwards is the
    # difference between "a level broke" and "structure shifted".
    #
    # OFF by default. Turning it on must be justified out of sample against
    # the unchanged baseline, not assumed.
    "require_structure_confirmation": True,
    "confirm_bars": 1,          # closed 15M candles the shift must survive
    "confirm_max_wait": 8,     # bars allowed to complete confirmation

    # ── RETEST (off by default so A/B stays possible) ──────────────────
    # Creating a POI is not an entry. The research architecture requires price
    # to RETURN to the zone before a trade is allowed. Without this the engine
    # can enter on a bar where price is nowhere near the order block, which is
    # not what the setup describes.
    "require_retest": True,
    "retest_max_wait": 9,      # bars a POI waits to be retested before expiry
    "retest_depth": 0.25,        # 0 = touching the zone edge counts as a retest

    # ── POI SOURCES ────────────────────────────────────────────────────
    # The architecture has two PARALLEL paths after structure acceptance:
    #
    #     STRUCTURE ACCEPTANCE
    #        |            |
    #        v            v
    #      OB POI      FVG POI
    #        |            |
    #        +-----+------+
    #              v
    #            RETEST
    #
    # They are alternatives, not an AND. The research explicitly rejected
    # making OB+FVG overlap mandatory, so an FVG left by the displacement leg
    # is a POI in its own right even when no order block qualified.
    #
    # Default uses both POI paths; each is still independently lineage-checked.
    "poi_sources": ["ob", "fvg"],       # ["ob"], ["fvg"], or ["ob", "fvg"]
    "fvg_min_size_atr": 0.0,     # optional floor on FVG height

    # ── 5M ENTRY QUALITY GATE (blocking, unlike trigger_series) ────────
    "require_5m_quality_gate": True,
    "early_poi": False,  # Strict SMC mode: no pre-BOS displacement POIs
    "volume_expansion_min": 1.2,   # 1.2 वरून 1.0 करा (कमी Volume चालेल)
    # A6 (documented, deferred to Batch 5 / B5): close_ratio_min is
    # currently defined but never read; the 5M quality gate does not use
    # it. Do not remove or wire it in without the owner's B5 decision.
    "close_ratio_min": 0.5,        # 0.5 वरून 0.4 करा (थोडा कमकुवत Close चालेल)
                                
    # ── REGIME FILTER (off by default so A/B stays possible) ────────
    # SMC setups only pay when price actually travels. In a compressed
    # range the zones mitigate or expire — which is what the audit
    # reports as SETUP_MITIGATED and SETUP_EXPIRED. Turning this on
    # must be justified out of sample, not assumed.
    "require_trending_regime": False,  # A/B flag; OFF until OOS evidence supports it
    "regime_lookback": 20,              # 1H bars in the compression box
    "regime_compression_ratio": 2.5,    # box > ratio × ATR => TRENDING
}

# ── STRATEGY PROFILES (owner-approved 26 Dec 2026) ─────────────────────
# strict: the previous identity, preserved selectable. paper_measurable:
# retest/sweep/structure are scored context (1H bias still mandatory),
# parallel POI (OB+FVG tier 1, OB-only tier 2, FVG-only tier 3 visible
# but never actionable), TP ladder 1.0/1.5/2.0R, 5M quality 3-bar causal
# lookback, 0.5% paper risk. Dashboard defaults to paper_measurable;
# STRATEGY_PROFILE=strict restores the strict identity everywhere.
# Edge is UNPROVEN for both; paper profile exists to create a measurable
# paper population, not to claim profitability.
STRICT_PARAMS = {**PARAMS,
    "strategy_profile": "strict", "poi_mode": "strict_overlap",
    "quality_lookback": 1, "tp_r_ladder": [1.5, 2.0, 3.0],
    "risk_pct": None, "paper_only": False, "min_context_score": 0.0,
    "trigger_or_quality": False, "bias_mandatory": True}
PAPER_PARAMS = {**PARAMS,
    "strategy_profile": "paper_measurable", "poi_mode": "parallel",
    "require_liquidity_sweep": False,
    "require_structure_confirmation": False,
    "require_retest": False,
    "quality_lookback": 3, "tp_r_ladder": [1.0, 1.5, 2.0],
    "risk_pct": 0.005, "paper_only": True, "min_context_score": 2.0,
    "trigger_or_quality": True, "bias_mandatory": False,
    "require_trending_regime": False, "max_age": 12}
PROFILES = {"strict": STRICT_PARAMS, "paper_measurable": PAPER_PARAMS}
PROFILE_LABEL = "PAPER PROFILE — not live, edge unproven"

def profile_name(value=None):
    name = str(value or os.environ.get("STRATEGY_PROFILE")
               or "paper_measurable").strip().lower()
    return name if name in PROFILES else "paper_measurable"

def profile_params(name=None):
    return dict(PROFILES[profile_name(name)])


def _calibrate(df, p, calib_end=None):
    """Per-bar displacement threshold from a trailing window.

    PARITY. Earlier versions calibrated once per run: the backtest used its
    in-sample slice, live used its whole frame. Both were causal, but they
    produced DIFFERENT numbers, so the same candle could pass the displacement
    filter live and fail it in the backtest. Shared decide() logic does not
    help if the two sides are fed different thresholds.

    A trailing rolling quantile is identical in both. At bar t the threshold
    comes from the `calib_window` bars strictly before t, whether those bars
    arrived from a websocket or from a CSV. calib_end is accepted and ignored,
    kept only so older callers do not break.
    """
    return poi.rolling_body_threshold(
        df, window=p.get("calib_window", 500), target_pct=p["body_pct"])


# ---------------------------------------------------------------------------
# 1H BIAS
# ---------------------------------------------------------------------------
def htf_bias_series(df_1h, p=None, calib_end=None):
    """Causal EMA bias: close above EMA200 and EMA20>EMA50 is bullish;
    inverse is bearish; all mixed/insufficient states are neutral."""
    df = df_1h.copy()
    close = pd.to_numeric(df["close"], errors="coerce")
    e20 = close.ewm(span=20, adjust=False, min_periods=20).mean()
    e50 = close.ewm(span=50, adjust=False, min_periods=50).mean()
    e200 = close.ewm(span=200, adjust=False, min_periods=200).mean()
    bull = (close > e200) & (e20 > e50)
    bear = (close < e200) & (e20 < e50)
    bias = np.select([bull, bear], ["BULLISH", "BEARISH"], default="NEUTRAL")
    return pd.DataFrame({"ts": _ts(df["ts"]).values, "htf_bias": bias})


# ---------------------------------------------------------------------------
# 1H REGIME (trending vs ranging)
# ---------------------------------------------------------------------------
def htf_regime_series(df_1h, p=None, calib_end=None):
    """Per-1H-bar causal regime: TRENDING or RANGING.

    RANGING: the last `regime_lookback` 1H bars fit inside a box smaller
    than `regime_compression_ratio` × ATR. Price is coiling, not travelling.
    SMC setups in this state mitigate or expire without paying — which is
    exactly what the audit reports as SETUP_MITIGATED and SETUP_EXPIRED.

    TRENDING: the box is larger. Price actually makes distance, which is
    what the TP ladder assumes.

    Causal: at bar i the box uses only bars [i-lookback+1 .. i]. Nothing
    from the future is read.
    """
    p = p or PARAMS

    df = poi.add_candle_metrics(df_1h)
    n = len(df)
    lookback = int(p.get("regime_lookback", 20))
    ratio = float(p.get("regime_compression_ratio", 2.5))

    regime = np.array(["RANGING"] * n, dtype=object)

    hi = df["high"].to_numpy()
    lo = df["low"].to_numpy()
    cl = df["close"].to_numpy()

    # ATR on 1H, rolling (causal)
    prev_cl = np.roll(cl, 1)
    prev_cl[0] = cl[0]
    tr = np.maximum(hi - lo,
         np.maximum(np.abs(hi - prev_cl), np.abs(lo - prev_cl)))
    atr = pd.Series(tr).rolling(14, min_periods=5).mean().to_numpy()

    for i in range(lookback, n):
        a = atr[i]
        if not np.isfinite(a) or a <= 0:
            continue
        box = hi[i - lookback + 1: i + 1].max() - lo[i - lookback + 1: i + 1].min()
        if box > ratio * a:
            regime[i] = "TRENDING"

    return pd.DataFrame({
        "ts": df["ts"].values,
        "htf_regime": regime,
    })


# ---------------------------------------------------------------------------
# 15M SETUP
# ---------------------------------------------------------------------------
@dataclass
class Setup:
    ts: pd.Timestamp
    side: str            # 'bull' | 'bear'
    zone_top: float
    zone_bottom: float
    ote_low: float
    ote_high: float
    stop_level: float
    entry_level: float
    entry_mode: str
    imbalance: bool
    confirmed_ts: pd.Timestamp
    # Causal timestamp when this POI becomes known/armed (the candle close).
    armed_ts: pd.Timestamp
    expires_ts: pd.Timestamp
    has_fvg: bool
    # A9: swept is the actual liquidity-sweep-before-BOS gate event for
    # this setup's break (see find_setups), i.e. what liquidity_sweep
    # reporting means. It is NOT the OB candle's swept_previous flag;
    # that separate fact is kept in ob_swept_previous below.
    swept: bool
    dead_ts: object = None    # when price invalidated the zone, if it did
    ob_swept_previous: bool = False  # OB candle took prior candle's extreme
    retest_ts: object = None  # when price first returned into the POI
    state: str = "READY"      # READY | WAITING_FOR_RETEST | RETESTED | DEAD
    poi_quality: str = "OB"   # OB | OB+FVG | FVG
    poi_tier: int = 1         # 1 OB+FVG, 2 OB-only, 3 FVG-only
    actionable_poi: bool = True  # FVG-only (tier 3) is display-only
    structure_confirmed: bool = False
    context_score: float = 0.0  # sweep+structure+retest+tier, context only
    retest_required: bool = True
    vwap_aligned: bool = False


def _zone_identity(z):
    """Stable identity of one underlying zone event (A14)."""
    return (z.kind, z.side, int(z.formed_idx), float(z.top), float(z.bottom))


def _dedupe_zones(zones):
    """Drop duplicate records of the same zone event, keep distinct zones.

    The same OB candle can be found for two BOS events, and early
    displacement POIs can duplicate a BOS OB/FVG. Identity is
    kind+side+formed bar+bounds; among duplicates the record carrying
    BOS lineage wins, then the earliest confirmation. Zones differing
    in formed bar or bounds are distinct legitimate zones and survive.
    """
    best = {}
    order = []
    for z in zones:
        key = _zone_identity(z)
        if key not in best:
            best[key] = z
            order.append(key)
            continue
        cur = best[key]
        cur_rank = (0 if "bos_idx" in cur.meta else 1, cur.confirmed_idx)
        new_rank = (0 if "bos_idx" in z.meta else 1, z.confirmed_idx)
        if new_rank < cur_rank:
            best[key] = z
    return [best[k] for k in order]


def setup_identity(s):
    """Stable setup identity across scans (A14).

    Keyed on the underlying OB event (side, OB candle timestamp, zone
    bounds, entry), NOT confirmed_ts: the same setup re-detected on a
    later scan, or re-armed by a second BOS off the same OB, is the
    same setup. Distinct zones/timestamps remain distinct.
    """
    return (s.side, s.ts, float(s.zone_top), float(s.zone_bottom),
            float(s.entry_level))


def _dedupe_setups(setups):
    """Keep the earliest-confirmed record per setup identity (A14)."""
    seen = {}
    for s in sorted(setups, key=lambda x: x.confirmed_ts):
        seen.setdefault(setup_identity(s), s)
    return sorted(seen.values(), key=lambda x: x.confirmed_ts)


def _choose_fvg_candidate(candidates, break_obs):
    """Deterministically choose which eligible FVG a BOS adopts (A2).

    All eligible candidates in the window are evaluated. A candidate
    that strictly overlaps an OB from the same BOS is preferred
    (largest overlap wins, earliest formed breaks ties) so a later
    overlapping FVG is not starved by an earlier non-overlapping one.
    If none overlaps, the earliest candidate is adopted, preserving
    the previous FVG-as-POI behaviour.
    """
    if not candidates:
        return None
    def overlap(f):
        best = 0.0
        for ob in break_obs:
            best = max(best, min(float(ob.top), float(f.top))
                       - max(float(ob.bottom), float(f.bottom)))
        return best
    scored = [(overlap(f), -f.formed_idx, f) for f in candidates]
    best_overlap = max(x[0] for x in scored)
    if best_overlap > 0:
        return max((x for x in scored if x[0] == best_overlap),
                   key=lambda x: x[1])[2]
    return candidates[0]


def _adopt_fvgs(obs, fvgs, breaks, look, floor_atr, rng):
    """Adopt at most one FVG per BOS; each FVG consumed at most once.

    Mutates obs (appends adopted FVGs) and the adopted FVGs'
    confirmed_idx/from_break_idx, exactly as the previous inline loop
    did for the first candidate — except candidate selection now
    evaluates the whole eligible window (A2).
    """
    claimed = {(z.kind, z.formed_idx) for z in obs}
    for ev in breaks:
        candidates = []
        for f in fvgs:
            if f.side != ev.side:
                continue
            if not (ev.idx - look <= f.formed_idx <= ev.idx):
                continue
            if ("fvg", f.formed_idx) in claimed:
                continue
            if floor_atr > 0:
                a = rng[f.formed_idx]
                if not np.isfinite(a) or a <= 0 or (f.top - f.bottom) < floor_atr * a:
                    continue
            candidates.append(f)
        break_obs = [z for z in obs if z.kind == "ob"
                     and z.meta.get("bos_idx") == ev.idx and z.side == ev.side]
        chosen = _choose_fvg_candidate(candidates, break_obs)
        if chosen is None:
            continue
        # the gap becomes tradeable only once the break confirmed it
        chosen.confirmed_idx = max(chosen.confirmed_idx, ev.idx)
        chosen.meta["from_break_idx"] = ev.idx
        obs.append(chosen)
        claimed.add(("fvg", chosen.formed_idx))
    return obs



def find_setups(df_15m, p=None, calib_end=None):
    """Displacement/BOS -> OB or FVG POI, with liquidity sweep as context.

    A valid displacement BOS can create a tradeable POI on its own. A prior
    opposite-side liquidity sweep is preferred SMC context, but it is not a
    mandatory gate by default. This prevents the engine from going silent
    during clean displacement moves where price never produces the exact
    sweep+BOS sequence.

    If require_liquidity_sweep=True, the sweep->BOS path is restored.
    """
    p = p or profile_params()
    df = poi.add_candle_metrics(df_15m)
    thr = _calibrate(df, p, calib_end)
    swings = poi.find_swings(df, p["swing_left"], p["swing_right"])
    bos = poi.find_bos(df, swings, body_threshold=thr, require_displacement=True)

    breaks = [b for b in bos if not b.is_sweep]
    sweeps = [b for b in bos if b.is_sweep]

    kept = []
    require_sweep = bool(p.get("require_liquidity_sweep", True))
    # A9: record the gate event per break so Setup.swept / the reported
    # liquidity_sweep flag reflects this sweep, not the OB candle's
    # swept_previous metadata. Recording only; the gate itself is unchanged.
    sweep_by_break = {}
    for b in breaks:
        want = "bear" if b.side == "bull" else "bull"
        swept = any(
            s.side == want and 0 < b.idx - s.idx <= p["sweep_window"]
            for s in sweeps
        )
        sweep_by_break[(b.idx, b.side)] = bool(swept)
        if (not require_sweep) or swept:
            kept.append(b)

    # Structure confirmation is always measured (scored context in the
    # paper profile); it only filters/delays when the profile requires it.
    _structure_kept, structure_at = _confirm_structure(df, kept, swings, p)
    confirm_at = {}
    if p.get("require_structure_confirmation"):
        kept, confirm_at = _structure_kept, structure_at

    use_ob = "ob" in p.get("poi_sources", ["ob", "fvg"])
    use_fvg = "fvg" in p.get("poi_sources", ["ob", "fvg"])

    obs = poi.find_order_blocks(
        df, kept,
        lookback=p.get("ob_lookback", 30),
        require_sweep=p.get("require_ob_sweep", True),
        require_imbalance=p.get("require_ob_imbalance", True),
        imbalance_window=p.get("imbalance_window", 3))

    # STRICT SMC MODE (Option A): every tradeable POI must originate from
    # a displacement BOS that passed the configured structure confirmation.
    # Early displacement candidates are deliberately disabled here because
    # they have no confirmed BOS lineage and would bypass the acceptance gate.
    # The legacy flag remains readable for compatibility, but cannot override
    # strict mode while structure confirmation is required.
    structure = bool(p.get("require_structure_confirmation", True))
    allow_early_poi = bool(p.get("early_poi", False)) 
    if allow_early_poi:
        early = poi.find_displacement_pois(df, body_threshold=thr)
        if not use_ob:
            early = [z for z in early if z.kind != "ob"]
        if not use_fvg:
            early = [z for z in early if z.kind != "fvg"]
        obs.extend(early)

    fvgs = poi.find_fvgs(df, body_threshold=thr, require_displacement=True)

    if not use_ob:
        # Preserve early FVGs when OB is disabled; the old clear deleted them.
        obs = [z for z in obs if z.kind != "ob"]

    # A14: one record per underlying zone event before pairing/lifecycle.
    obs = _dedupe_zones(obs)

    # ── FVG AS A POI IN ITS OWN RIGHT ───────────────────────────────────
    # An FVG only qualifies when it was left BY the displacement leg that
    # broke structure: same side, formed at or before the break, and inside
    # the lookback window. A gap that merely happens to sit nearby is not a
    # point of interest, it is a coincidence — which is exactly what the
    # lineage audit found when it reported fvg_from_displacement_leg at zero.
    if use_fvg:
        look = int(p.get("ob_lookback", 30))
        floor_atr = float(p.get("fvg_min_size_atr", 0.0))
        rng = (df["high"] - df["low"]).rolling(14, min_periods=5).mean().to_numpy()
        obs = _adopt_fvgs(obs, fvgs, kept, look, floor_atr, rng)

    obs.sort(key=lambda z: z.confirmed_idx)

    ts = _ts(df["ts"]).to_numpy()
    bar = pd.Timedelta(minutes=TF_MINUTES["15m"])

    # ORDER MATTERS. Structure confirmation is applied BEFORE the mitigation
    # replay, not after.
    #
    # update_zones() guards with `z.confirmed_idx > i: continue`, which is
    # correct only if confirmed_idx is already final. Running the replay first
    # judged zones from their BREAK bar, then confirmation pushed confirmed_idx
    # forward by up to confirm_max_wait bars. Zones ended up carrying dead_ts
    # EARLIER than confirmed_ts: dead before they were born, never tradeable
    # at any instant.
    #
    # The lookup key is the BREAK index, because that is how _confirm_structure
    # keys its map. Order blocks carry confirmed_idx == break idx and match
    # directly, but an FVG POI sets confirmed_idx = max(own, break) and can end
    # up ABOVE the break bar, missing the lookup and skipping the confirmation
    # delay entirely — two POI paths under different rules, which makes any A/B
    # between them meaningless. from_break_idx is recorded when the FVG is
    # adopted, so it is used when present.
    if confirm_at:
        for z in obs:
            key = z.meta.get("from_break_idx", z.confirmed_idx)
            c = confirm_at.get(key)
            if c is not None and c > z.confirmed_idx:
                z.confirmed_idx = c
        obs.sort(key=lambda z: z.confirmed_idx)

    for i in range(len(df)):
        poi.update_zones(obs, df, i, p.get("kill_on", "full"))

    # Tradeable only when an OB and FVG from the same BOS have strict overlap.
    ob_fvg_pairs = {}
    paired_fvg_ids = set()
    for ob in obs:
        if ob.kind != "ob":
            continue
        bos_idx = ob.meta.get("bos_idx")
        for fvg in fvgs:
            if id(fvg) in paired_fvg_ids:
                continue
            if fvg.side != ob.side or fvg.meta.get("from_break_idx") != bos_idx:
                continue
            if fvg.confirmed_idx > ob.confirmed_idx:
                continue
            top = min(float(ob.top), float(fvg.top))
            bottom = max(float(ob.bottom), float(fvg.bottom))
            if top > bottom:
                ob_fvg_pairs[id(ob)] = (fvg, top, bottom)
                paired_fvg_ids.add(id(fvg))
                break

    # Session VWAP (UTC day, causal, 15M): scored context only.
    _tp = (df["high"] + df["low"] + df["close"]) / 3.0
    _vol = pd.to_numeric(df.get("volume", 0), errors="coerce").fillna(0.0)
    _day = _ts(df["ts"]).dt.floor("D")
    _pv = (_tp * _vol).groupby(_day).cumsum()
    _vv = _vol.groupby(_day).cumsum().replace(0, float("nan"))
    _vwap = (_pv / _vv).to_numpy()
    _close15 = df["close"].to_numpy()

    # ── POI CANDIDATES ────────────────────────────────────────────────
    # strict_overlap: only OB+FVG pairs (previous identity).
    # parallel (paper profile): OB+FVG tier 1, OB-only tier 2, adopted
    # FVG-only tier 3 (visible, never actionable). Dedupe by zone event
    # already happened above; setup dedupe below keeps earliest.
    parallel = p.get("poi_mode") == "parallel"
    candidates = []  # (zone, zone_top, zone_bottom, tier, quality, has_fvg)
    for z in obs:
        pair = ob_fvg_pairs.get(id(z))
        if z.kind == "ob" and pair is not None:
            _fvg, zt, zb = pair
            candidates.append((z, zt, zb, 1, "OB+FVG", True))
        elif parallel and z.kind == "ob":
            candidates.append((z, float(z.top), float(z.bottom), 2, "OB", False))
        elif parallel and z.kind == "fvg" and id(z) not in paired_fvg_ids:
            candidates.append((z, float(z.top), float(z.bottom), 3, "FVG", True))

    # ── RETEST DETECTION (always measured; gating only if required) ──
    # First bar after confirmation where price returns into the zone.
    # Scanned forward from confirmation, so it can never see a return
    # that has not happened. In the paper profile retest is scored
    # context, not a mandatory gate.
    retest_idx = {}
    hi_a = df["high"].to_numpy(); lo_a = df["low"].to_numpy()
    wait = int(p.get("retest_max_wait", 9)); depth = float(p.get("retest_depth", 0.25))
    for z, zone_top, zone_bottom, _t, _q, _h in candidates:
        span = zone_top - zone_bottom
        edge = (zone_top - span * depth) if z.side == "bull" else (zone_bottom + span * depth)
        last = min(z.confirmed_idx + wait, len(df) - 1)
        if z.dead_idx is not None:
            last = min(last, z.dead_idx - 1)
        for j in range(z.confirmed_idx + 1, last + 1):
            if hi_a[j] >= zone_bottom and lo_a[j] <= zone_top and \
                    ((lo_a[j] <= edge) if z.side == "bull" else (hi_a[j] >= edge)):
                retest_idx[id(z)] = j
                break

    setups = []
    for z, zone_top, zone_bottom, tier, quality, has_fvg in candidates:
        mode = p.get("ob_entry_mode", "10")
        entry = (zone_bottom if z.side == "bull" else zone_top) \
            if mode in ("zone_edge", "edge", "bottom_top") \
            else (zone_top + zone_bottom) / 2.0
        stop = z.stop_at(p.get("stop_buffer_frac", 0.30))
        bos_idx = z.meta.get("bos_idx", z.meta.get("from_break_idx"))
        swept = bool(sweep_by_break.get((bos_idx, z.side), False))
        structure_ok = bos_idx in structure_at
        retested = id(z) in retest_idx
        _vw = _vwap[z.confirmed_idx] if z.confirmed_idx < len(_vwap) else float("nan")
        vwap_ok = bool(_vw == _vw and ((z.side == "bull" and _close15[z.confirmed_idx] >= _vw)
                       or (z.side == "bear" and _close15[z.confirmed_idx] <= _vw)))
        score = ((3 - tier) + (1.0 if swept else 0.0)
                 + (1.0 if structure_ok else 0.0)
                 + (1.0 if retested else 0.0)
                 + (1.0 if vwap_ok else 0.0))
        setups.append(Setup(
            ts=pd.Timestamp(ts[z.formed_idx]), side=z.side,
            zone_top=zone_top, zone_bottom=zone_bottom,
            ote_low=entry, ote_high=entry, entry_level=entry, entry_mode=mode,
            stop_level=stop, swept=swept,
            ob_swept_previous=bool(z.meta.get("swept_previous")),
            imbalance=bool(z.meta.get("imbalance")),
            confirmed_ts=pd.Timestamp(ts[z.confirmed_idx]) + bar,
            armed_ts=pd.Timestamp(ts[z.confirmed_idx]) + bar,
            expires_ts=pd.Timestamp(ts[z.confirmed_idx]) + bar * (1 + int(p["max_age"])),
            has_fvg=has_fvg, poi_quality=quality, poi_tier=tier,
            actionable_poi=(tier < 3), structure_confirmed=bool(structure_ok),
            context_score=float(score),
            retest_required=bool(p.get("require_retest")), vwap_aligned=vwap_ok,
            retest_ts=(pd.Timestamp(ts[retest_idx[id(z)]]) + bar if retested else None),
            state=("RETESTED" if retested else
                   "WAITING_FOR_RETEST" if p.get("require_retest") else "READY"),
            dead_ts=(pd.Timestamp(ts[z.dead_idx]) + bar if z.dead_idx is not None else None),
        ))
    # A14: same underlying setup via two BOS events / repeated scans
    # is one setup; earliest confirmation wins.
    setups = _dedupe_setups(setups)
    # report the latest usable threshold value, not the whole series
    last = pd.Series(thr).dropna()
    return setups, (float(last.iat[-1]) if len(last) else float("nan"))


def _confirm_structure(df, breaks, swings, p):
    """A break is only a structure SHIFT once the market builds on it.

    For a bull BOS at bar b, all three must happen within confirm_max_wait
    bars, and only then is the setup tradeable:

        1. no candle CLOSES back below the broken level
        2. a higher low forms   (a pullback low above the break bar's low)
        3. a higher high prints (above the high of the break candle)

    Bear is the mirror.

    THE COST, STATED PLAINLY. The expensive part is not the rejected breaks,
    it is the DELAY. A setup confirmed at bar b+5 cannot be traded at bar b,
    so price has already moved by the time the zone opens. The confirmation
    bar is returned separately and applied to the zone, because leaving the
    zone tradeable from b would let the backtest act on a confirmation that
    had not happened yet.

    b.idx is deliberately NOT moved: find_order_blocks searches backwards from
    b.idx for the last opposite-colour candle, so shifting it would select a
    candle from inside the post-break move instead of the one that caused it.

    Returns (confirmed_breaks, {break_idx: confirmation_idx}).
    """
    highs = df["high"].to_numpy()
    lows = df["low"].to_numpy()
    closes = df["close"].to_numpy()
    n = len(df)
    need = int(p.get("confirm_bars", 1))
    wait = int(p.get("confirm_max_wait", 12))

    kept, at = [], {}
    for b in breaks:
        i = b.idx
        last = min(i + wait, n - 1)
        if last - i < need:
            continue

        ref_high, ref_low, level = highs[i], lows[i], b.level
        got_pullback, pull_extreme = False, None
        shift_at, done = None, None

        for j in range(i + 1, last + 1):
            # 1. the break must hold on a CLOSING basis
            if b.side == "bull" and closes[j] < level:
                break
            if b.side == "bear" and closes[j] > level:
                break

            # PERSISTENCE COUNTING. confirm_bars means N closed bars AFTER the
            # shift completes, not including the bar that completed it. The
            # earlier version counted the completing candle itself, so
            # confirm_bars=1 was really demanding one bar of persistence.
            if shift_at is not None:
                if j - shift_at >= need:
                    done = j
                    break
                continue

            if b.side == "bull":
                if not got_pullback:
                    if lows[j] < lows[j - 1]:
                        got_pullback, pull_extreme = True, lows[j]
                else:
                    pull_extreme = min(pull_extreme, lows[j])
                    if pull_extreme > ref_low and highs[j] > ref_high:
                        shift_at = j          # HL then HH: the shift is complete
                        if need == 0:
                            done = j
                            break
            else:
                if not got_pullback:
                    if highs[j] > highs[j - 1]:
                        got_pullback, pull_extreme = True, highs[j]
                else:
                    pull_extreme = max(pull_extreme, highs[j])
                    if pull_extreme < ref_high and lows[j] < ref_low:
                        shift_at = j          # LH then LL: the shift is complete
                        if need == 0:
                            done = j
                            break

        if done is not None:
            kept.append(b)
            at[b.idx] = done
    return kept, at


# ---------------------------------------------------------------------------
# 5M TRIGGER (informational — see module docstring)
# ---------------------------------------------------------------------------
def trigger_series(df_5m, p=None, calib_end=None):
    """Micro structure shift on 5M. Direction-agnostic: it reports what the
    5M chart just did, and the caller checks it against the 1H/15M side.

    STAYS INFORMATIONAL. decide() does not gate on this — see
    entry_quality_series() below for the blocking 5M check.
    """
    p = p or PARAMS
    df = poi.add_candle_metrics(df_5m)
    thr = _calibrate(df, p, calib_end)
    swings = poi.find_swings(df, p["swing_left"], p["swing_right"])
    bos = poi.find_bos(df, swings, body_threshold=thr, require_displacement=True)

    n = len(df)
    trig = np.array([""] * n, dtype=object)
    for b in bos:
        if not b.is_sweep:
            trig[b.idx] = "bull" if b.side == "bull" else "bear"

    # a trigger stays warm for trigger_lookback bars
    warm = np.array([""] * n, dtype=object)
    for i in range(n):
        for k in range(0, p["trigger_lookback"] + 1):
            j = i - k
            if j >= 0 and trig[j]:
                warm[i] = trig[j]
                break
    return warm


# ---------------------------------------------------------------------------
# 5M ENTRY QUALITY GATE (blocking)
# ---------------------------------------------------------------------------
def entry_quality_series(df_5m, p=None, bias=None):
    """Directional 5M gate: RSI14, expanded volume and candle body direction."""
    p = p or profile_params()
    close = pd.to_numeric(df_5m["close"], errors="coerce")
    open_ = pd.to_numeric(df_5m["open"], errors="coerce")
    volume = pd.to_numeric(df_5m["volume"], errors="coerce")
    delta = close.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rs = gain / loss.replace(0.0, np.nan)
    rsi = 100.0 - 100.0 / (1.0 + rs)
    rsi = rsi.mask((loss == 0) & (gain > 0), 100.0)
    rsi = rsi.mask((gain == 0) & (loss > 0), 0.0)
    vol_ma = volume.shift(1).rolling(20, min_periods=20).mean()
    vol_ok = volume > vol_ma * float(p.get("volume_expansion_min", 1.2))
    bull = (close > open_) & (rsi > 50.0) & vol_ok
    bear = (close < open_) & (rsi < 50.0) & vol_ok
    if bias is None:
        return np.zeros(len(df_5m), dtype=bool)
    bias = np.asarray(bias, dtype=object)
    if len(bias) != len(df_5m):
        raise ValueError("bias must align one-to-one with df_5m")
    valid = rsi.notna().to_numpy() & vol_ma.notna().to_numpy()
    raw = valid & (((bias == "BULLISH") & bull.to_numpy()) | ((bias == "BEARISH") & bear.to_numpy()))
    lookback = max(1, int(p.get("quality_lookback", 1)))
    if lookback == 1:
        return raw
    # Causal lookback: quality on any of the last `lookback` closed bars
    # (current included). Never reads a future bar.
    out = raw.copy()
    for k in range(1, lookback):
        out[k:] |= raw[:-k]
    return out


# ---------------------------------------------------------------------------
# ALIGNMENT
# ---------------------------------------------------------------------------
def _ns(series):
    """Every timestamp in this project, as int64 nanoseconds since the epoch.

    Not datetime64. merge_asof refuses to join datetime64[ns] against [us] or
    [ms], and which resolution you get depends on the pandas version, the
    Python version and which venue answered. Chasing that with astype() means
    the code breaks again the next time any of those three changes.

    Integers have one dtype. Merging on int64 cannot mismatch, on any pandas.
    """
    out = pd.to_datetime(series, errors="coerce")
    try:
        if getattr(out.dtype, "tz", None) is not None:
            out = out.dt.tz_localize(None)
    except (AttributeError, TypeError):
        pass
    # NOT .astype("int64"): that returns the raw underlying integer in
    # WHATEVER unit the column happens to carry, so a seconds-resolution
    # column and a nanosecond one produce numbers a billion times apart and
    # the merge silently finds nothing. Dividing by a Timedelta is explicit
    # about the unit and behaves the same on every pandas version.
    return ((out - pd.Timestamp("1970-01-01")) // pd.Timedelta(1, "ns")).astype("int64")


def _ts(series):
    """Real Timestamps, for display and for comparing against setup windows."""
    out = pd.to_datetime(series, errors="coerce")
    try:
        if getattr(out.dtype, "tz", None) is not None:
            out = out.dt.tz_localize(None)
    except (AttributeError, TypeError):
        pass
    return out


def align_htf(df_5m, df_htf_state, tf, col):
    """Join higher-timeframe state onto the 5M timeline with NO look-ahead.

    The join key is the higher frame's CLOSE time (ts + one bar) expressed in
    integer nanoseconds, so a 5M bar can only ever see higher-frame candles
    that had already finished.
    """
    bar_ns = int(TF_MINUTES[tf] * 60 * 1_000_000_000)

    right = pd.DataFrame({
        "available_at": _ns(df_htf_state["ts"]) + bar_ns,
        col: df_htf_state[col].to_numpy(),
    }).dropna(subset=["available_at"]).sort_values("available_at")

    left = pd.DataFrame({"ts": _ns(df_5m["ts"])}).sort_values("ts")

    merged = pd.merge_asof(left, right, left_on="ts", right_on="available_at",
                           direction="backward")
    return merged[col].to_numpy()

def structure_targets_at(df_15m, swings, ts, side, entry, max_targets=3):
    """Return confirmed opposing swing/liquidity targets available at ts.

    A swing's confirmed_idx is the first bar at whose CLOSE it is
    knowable, so it is available only from that bar's close
    (open ts + one 15M bar), never from its open. Only swings already
    available at ts are eligible; no future swing can be used (A10).
    """
    ts = pd.Timestamp(ts)
    entry = float(entry)
    candidates = []

    if df_15m is None or df_15m.empty:
        return []

    _key = (id(df_15m), len(df_15m))
    ts_arr = _ts_array_cache.get(_key)
    if ts_arr is None:
        if len(_ts_array_cache) > 8: _ts_array_cache.clear()
        ts_arr = pd.to_datetime(df_15m["ts"]).to_numpy()
        _ts_array_cache[_key] = ts_arr

    for sw in swings:
        if sw.confirmed_idx is None:
            continue

        idx = int(sw.confirmed_idx)

        if idx < 0 or idx >= len(ts_arr):
            continue

        # Close-time availability, like align_htf: the confirmation
        # bar's open timestamp would make the target usable up to
        # 15 minutes before the swing could be known.
        available_ts = pd.Timestamp(ts_arr[idx]) + pd.Timedelta(
            minutes=TF_MINUTES["15m"])

        if available_ts > ts:
            continue

        price = float(sw.price)

        if side == "bull":
            if sw.kind == "high" and price > entry:
                candidates.append(price)

        elif side == "bear":
            if sw.kind == "low" and price < entry:
                candidates.append(price)

    if side == "bull":
        levels = sorted(set(candidates))
    else:
        levels = sorted(set(candidates), reverse=True)

    # Remove levels that are effectively duplicates.
    unique = []
    for level in levels:
        if not unique:
            unique.append(level)
            continue

        # Keep only materially different target levels.
        if abs(level - unique[-1]) / max(abs(unique[-1]), 1e-12) > 0.001:
            unique.append(level)

    # Prefer confirmed opposing swing/liquidity levels when available.
    if unique:
        return unique[:max_targets]

    # Fallback only when no confirmed opposing swing target exists.
    atr = abs(entry) * 0.01
    if side == "bull":
        return [
            entry + atr,
            entry + atr * 2,
            entry + atr * 3,
        ][:max_targets]

    return [
        entry - atr,
        entry - atr * 2,
        entry - atr * 3,
    ][:max_targets]


def build_context(df_5m, df_15m, df_1h, p=None, calib_end=None):
    """Everything a bar-by-bar loop needs, precomputed and causal.

    calib_end is accepted and ignored. Calibration is now a trailing rolling
    quantile computed per bar, so live and backtest produce identical
    thresholds on identical candles.

    swings_15m contains the confirmed 15M swing structure used for
    causal liquidity/structure-based TP targeting.

    "quality" is the blocking 5M entry-quality gate (entry_quality_series).
    It is a plain boolean numpy array aligned 1:1 with df_5m, so callers can
    index it the same way as "trigger": ctx["quality"][i].
    """
    p = p or profile_params()

    bias_df = htf_bias_series(df_1h, p, calib_end)
    regime_df = htf_regime_series(df_1h, p, calib_end)   # 🔥 नवीन
    setups, thr15 = find_setups(df_15m, p, calib_end)
    trig = trigger_series(df_5m, p, calib_end)
    bias_on_5m = align_htf(df_5m, bias_df, "1h", "htf_bias")
    regime_on_5m = align_htf(df_5m, regime_df, "1h", "htf_regime")
    quality = entry_quality_series(df_5m, p, bias=bias_on_5m)

    swings_15m = poi.find_swings(df_15m, p["swing_left"], p["swing_right"])

    return {
        "bias": bias_on_5m,
        "regime": regime_on_5m,          # 🔥 नवीन
        "setups": setups,
        "trigger": trig,
        "quality": quality,
        "threshold_15m": thr15,
        "swings_15m": swings_15m,
        "df15": df_15m,
        "params": p,
    }


_active_cache = {}
_active_index = {}
_ts_array_cache = {}
_ACTIVE_CACHE_MAX = 20000


def _setups_fingerprint(setups):
    """Identity+state fingerprint so memoised results can never go stale
    if a setup object is mutated between calls."""
    return tuple(
        (id(s), s.confirmed_ts, s.expires_ts, s.dead_ts, s.retest_ts,
         s.state, s.side)
        for s in setups
    )


def active_setups_at(setups, ts, side=None):
    """Setups already confirmed and not yet expired at this instant.

    A11 half-open convention, shared live and backtest: a setup is
    live on [confirmed_ts, min(expires_ts, dead_ts)). confirmed_ts is
    the confirmation bar's close (first eligible instant, included);
    expires_ts/dead_ts are the instants expiry/mitigation take effect
    (excluded), matching live_signal's `now >= expires` check. A bar
    opening exactly at expiry or death is therefore not tradeable.
    """
    # Memoised: backtest loops call this 3-4x per bar with the same
    # (setups, ts, side); the fingerprint check makes the cache safe
    # against mutation, and a copy is returned so callers cannot
    # corrupt the cached list. Output is identical to the scan below.
    cache_key = (id(setups), ts, side)
    fingerprint = _setups_fingerprint(setups) if len(setups) <= 64 else (
        len(setups), id(setups[0]) if setups else None,
        id(setups[-1]) if setups else None)
    cached_entry = _active_cache.get(cache_key)
    if cached_entry is not None and cached_entry[0] == fingerprint:
        return list(cached_entry[1])
    # Window scan: only setups confirmed within their max lifespan of ts
    # can be live; avoids O(all setups) per 5M bar in long backtests.
    pool = setups
    if len(setups) > 64:
        import bisect as _bisect
        idx = _active_index.get(id(setups))
        if idx is None or idx[0] != fingerprint:
            ordered = sorted(setups, key=lambda x: x.confirmed_ts)
            life = max(((x.expires_ts - x.confirmed_ts) for x in ordered),
                       default=pd.Timedelta(0))
            idx = (fingerprint, ordered,
                   [x.confirmed_ts for x in ordered], life)
            if len(_active_index) > 8:
                _active_index.clear()
            _active_index[id(setups)] = idx
        _fp, ordered, stamps, life = idx
        lo = _bisect.bisect_left(stamps, ts - life)
        hi = _bisect.bisect_right(stamps, ts)
        pool = ordered[lo:hi]
    out = []
    for s in pool:
        if s.confirmed_ts > ts or s.expires_ts <= ts:
            continue
        if s.dead_ts is not None and s.dead_ts <= ts:
            continue
        # a POI that has not been retested is not tradeable. This is the whole
        # point of the retest architecture: the setup is defined once and then
        # followed until price returns, expires or is invalidated.
        if s.state == "WAITING_FOR_RETEST":
            continue
        if not getattr(s, "actionable_poi", True):
            continue  # FVG-only tier 3: visible, never actionable
        if getattr(s, "retest_required", True) and s.retest_ts is not None and s.retest_ts > ts:
            continue
        if side and s.side != side:
            continue
        out.append(s)

    # Prefer the FRESHEST confirmed setup.  The previous implementation
    # returned setups in creation order, so decide() and app.py could select
    # an older live zone while a newer valid 15M setup was already available.
    # That makes the planned entry stale even though a newer setup exists.
    # This changes selection only; it does not loosen any SMC gate.
    # OB priority: tier first, then context score, then freshness.
    out.sort(key=lambda s: (-getattr(s, "poi_tier", 1),
                            getattr(s, "context_score", 0.0),
                            s.confirmed_ts), reverse=True)
    if len(_active_cache) >= _ACTIVE_CACHE_MAX:
        _active_cache.clear()
    _active_cache[cache_key] = (fingerprint, list(out))
    return out


def setup_state_at(setup, ts):
    """Lifecycle state of one setup at instant ts (A8, labelling only).

    Uses only timestamps already on the setup, judged at ts, so a setup
    whose retest/death lies in the future relative to ts is reported as it
    stood then. Returns None before confirmation (not yet known), else
    WAITING_FOR_RETEST / READY / SETUP_MITIGATED / SETUP_EXPIRED.
    Boundary semantics mirror active_setups_at (A11 half-open):
    live on [confirmed_ts, min(expires_ts, dead_ts)), so at ts equal
    to dead_ts/expires_ts the setup is already mitigated/expired.
    """
    if setup.confirmed_ts > ts:
        return None
    dead = setup.dead_ts
    if dead is not None and dead <= ts and dead <= setup.expires_ts:
        return "SETUP_MITIGATED"
    if setup.expires_ts <= ts:
        return "SETUP_EXPIRED"
    if setup.state == "WAITING_FOR_RETEST" or (
            getattr(setup, "retest_required", True)
            and setup.retest_ts is not None and setup.retest_ts > ts):
        return "WAITING_FOR_RETEST"
    return "READY"


def classify_setup_blocker(setups, ts, side):
    """Most informative same-side blocker when no setup is live (A8).

    Returns (code, setup): AWAITING_RETEST for a confirmed, unexpired,
    unmitigated setup still waiting for its retest; otherwise the most
    recent terminal event (SETUP_MITIGATED / SETUP_EXPIRED); otherwise
    (None, None). Labelling only — never makes a setup tradeable.
    """
    waiting, terminal = [], []
    for s in setups or []:
        if side and s.side != side:
            continue
        state = setup_state_at(s, ts)
        if state == "WAITING_FOR_RETEST":
            waiting.append(s)
        elif state in ("SETUP_MITIGATED", "SETUP_EXPIRED"):
            event_ts = s.dead_ts if state == "SETUP_MITIGATED" else s.expires_ts
            terminal.append((event_ts, state, s))
    if waiting:
        waiting.sort(key=lambda s: s.confirmed_ts, reverse=True)
        return "AWAITING_RETEST", waiting[0]
    if terminal:
        terminal.sort(key=lambda item: item[0], reverse=True)
        return terminal[0][1], terminal[0][2]
    return None, None


def nearest_poi(setups, ts, side, price):
    """Nearest POI to price (any tier/state) + what is missing. Display
    only: never makes a setup actionable. Scalping dashboard visibility."""
    cands = [s for s in (setups or []) if not side or s.side == side]
    cands = [s for s in cands if s.confirmed_ts <= ts]
    if not cands or not price:
        return None
    s = min(cands, key=lambda x: abs(float(x.entry_level) - float(price)))
    missing = []
    if getattr(s, "poi_tier", 1) >= 3: missing.append("FVG-only POI (not actionable)")
    if not s.swept: missing.append("liquidity sweep")
    if not getattr(s, "structure_confirmed", False): missing.append("structure confirmation")
    if not (s.retest_ts is not None and s.retest_ts <= ts): missing.append("retest")
    if not getattr(s, "vwap_aligned", False): missing.append("session VWAP alignment")
    state = setup_state_at(s, ts)
    if state in ("SETUP_EXPIRED", "SETUP_MITIGATED"): missing.append(state.lower().replace("_", " "))
    return {"poi_quality": s.poi_quality, "poi_tier": getattr(s, "poi_tier", None),
            "side": s.side, "zone_top": float(s.zone_top),
            "zone_bottom": float(s.zone_bottom),
            "entry": float(s.entry_level), "sl": float(s.stop_level),
            "distance_pct": round(abs(float(s.entry_level) - float(price)) / float(price) * 100, 3),
            "context_score": getattr(s, "context_score", None),
            "state": state, "missing": missing,
            "mitigated_kind": (None if s.dead_ts is None else
                               "never_live" if s.dead_ts <= s.confirmed_ts
                               else "zone_broken"),
            "actionable_poi": bool(getattr(s, "actionable_poi", True))}

BLOCKERS = {
    "OK": "aligned, trade allowed",
    "HTF_NEUTRAL": "1H bias neutral",
    "NO_TRIGGER": "no 5M trigger",
    "TRIGGER_WRONG_WAY": "5M trigger against the 1H direction",
    "NO_SETUP": "no live 15M setup",
    "SETUP_WRONG_WAY": "15M setup exists but on the other side",
    "SETUP_EXPIRED": "15M setup aged out",
    "SETUP_MITIGATED": "15M zone already invalidated by price",
    "AWAITING_RETEST": "POI formed but price has not returned to it",
    "WEAK_5M_CONFIRMATION":
        "15M setup is live but the 5M entry bar lacks volume/close conviction",
    "LOW_CONTEXT_SCORE": "POI context score below profile minimum",

    # FORWARD_ENTRY stale protection
    # Used by app.py when an unfilled limit entry has moved >= 3R away.
    "FORWARD_ENTRY_STALE":
        "Forward entry is stale; price moved too far before the entry was reached",
    "FORWARD_ENTRY_NEAR_MISS":
        "Forward entry was approached/touched and then rejected; pending limit cancelled",

    # 🔥 नवीन: Regime blocker
    "MARKET_RANGING":
        "1H range is compressed; SMC setups do not pay in this regime",
}


def decide(bias, trigger, setups, ts, quality=True, p=None, regime=None):
    """Main decision uses 1H bias + 15M setup.

    5M trigger is INFORMATION ONLY and never blocks a valid setup.

    The optional 5M quality gate is controlled by
    `require_5m_quality_gate`. It is OFF by default, so quality remains
    informational unless explicitly enabled.
    
    regime is optional. When `require_trending_regime` is on and the 1H
    state is RANGING, the trade is blocked before any other gate runs.
    
    Returns:
        (action, setup, side, level, reason)
    """
    p = p or profile_params()
    action, s, side, level, code = _evaluate(
        bias,
        trigger,
        setups,
        ts,
        quality,
        p,
        regime,
    )

    return action, s, side, level, code


def _evaluate(bias, trigger, setups, ts, quality=True, p=None, regime=None):
    p = p or profile_params()
    
    # ------------------------------------------------------------
    # 0. REGIME GATE — runs before everything else
    #
    # 🔥 STEP 2: Default आता True केले आहे (Regime Filter ON)
    # जेव्हा मार्केट Ranging असेल, तेव्हा ट्रेड बंद.
    # ------------------------------------------------------------
    if p.get("require_trending_regime", True) and regime == "RANGING":
        return (
            "NO_TRADE",
            None,
            None,
            None,
            "MARKET_RANGING",
        )

    # ------------------------------------------------------------
    # 🔥 FIX: 1H BIAS PARAT AANLA - SMC cha pahila niyam
    # 1H BEARISH asel tar fakt SELL, BULLISH asel tar fakt BUY
    # ------------------------------------------------------------
    bias_side = ("bull" if bias == "BULLISH"
                 else "bear" if bias == "BEARISH" else None)
    if bias_side is None and p.get("bias_mandatory", True):
        return ("NO_TRADE", None, None, None, "HTF_NEUTRAL")
    # Scalping/paper: 5M+15M primary, 1H bias is scored context only.
    # Side comes from the best live POI; bias alignment adjusts score.
    if p.get("bias_mandatory", True):
        side = bias_side
        live = active_setups_at(setups, ts, side=side)
    else:
        live = active_setups_at(setups, ts, side=None)
        side = live[0].side if live else bias_side

    if not live:
        # A8: name the actual same-side state instead of collapsing every
        # absence into NO_SETUP. Decision unchanged: still NO_TRADE, and a
        # waiting/expired/mitigated setup is never offered as live.
        code, _classified = classify_setup_blocker(setups, ts, side)
        if code == "AWAITING_RETEST":
            return ("NO_TRADE", None, None, None, code)
        # Dusrya dishecha setup asel tar WRONG_WAY
        live_any = active_setups_at(setups, ts, side=None)
        if live_any:
            return (
                "NO_TRADE",
                None,
                None,
                None,
                "SETUP_WRONG_WAY",
            )
        if code is not None:
            return ("NO_TRADE", None, None, None, code)
        return (
            "NO_TRADE",
            None,
            None,
            None,
            "NO_SETUP",
        )

    # ------------------------------------------------------------
    # 4. VALID 15M SETUP
    # ------------------------------------------------------------
    s = live[0]

    # Scalping score decision (paper profile): context score must clear
    # the profile minimum instead of every gate being mandatory.
    _bias_pts = (1.0 if bias_side == side else 0.0 if bias_side is None
                 else -1.0) if not p.get("bias_mandatory", True) else 0.0
    if getattr(s, "context_score", 0.0) + _bias_pts < float(p.get("min_context_score", 0.0)):
        return ("NO_TRADE", None, None, None, "LOW_CONTEXT_SCORE")
    # 5M trigger: displacement/CHoCH trigger OR quality lookback (paper);
    # strict profile keeps quality-only blocking.
    trigger_ok = bool(p.get("trigger_or_quality")) and trigger == side
    if p.get("require_5m_quality_gate", True) and not bool(quality) and not trigger_ok:
        return (
            "NO_TRADE",
            None,
            None,
            None,
            "WEAK_5M_CONFIRMATION",
        )


    # The 15M POI edge is the execution price
    action = (
        "BUY"
        if side == "bull"
        else "SELL"
    )

    return (
        action,
        s,
        side,
        s.entry_level,
        "OK",
    )

def gate_state(bias, trigger, setups, ts, quality=True, p=None, regime=None):
    """Show all conditions.

    5M trigger is informational only and never blocks a trade.
    The 5M quality gate (volume + close conviction on the entry bar) does.
    """
    p = p or profile_params()

    live_any = active_setups_at(
        setups,
        ts,
    )

    want = (
        "bull"
        if bias == "BULLISH"
        else "bear"
        if bias == "BEARISH"
        else None
    )

    live_side = (
        active_setups_at(setups, ts, want)
        if want
        else []
    )

    s = (
        live_side[0]
        if live_side
        else (
            live_any[0]
            if live_any
            else None
        )
    )

    action, _, _, _, code = _evaluate(
        bias,
        trigger,
        setups,
        ts,
        quality,
        p,
        regime,
    )

    return {
        "htf_bias_1h": bias,

        "setup_15m": bool(live_any),

        # A8 visibility: a waiting setup is shown, never counted live.
        "setup_state": (
            setup_state_at(s, ts) if s else
            (setup_state_at(classify_setup_blocker(setups, ts, want)[1], ts)
             if want and classify_setup_blocker(setups, ts, want)[1]
             else None)
        ),

        "setup_15m_waiting": bool(
            want and classify_setup_blocker(setups, ts, want)[0]
            == "AWAITING_RETEST"
        ),

        "setup_15m_side": (
            s.side
            if s
            else None
        ),

        # INFORMATION ONLY
        "trigger_5m": trigger or "none",

        "trigger_5m_role": "INFORMATION_ONLY",

        # BLOCKING
        "quality_5m": bool(quality),

        "quality_5m_role": (
            "BLOCKING"
            if p.get("require_5m_quality_gate", True)
            else "INFORMATION_ONLY"
        ),

        "liquidity_sweep": (
            bool(s.swept)
            if s
            else False
        ),

        "imbalance": (
            bool(s.imbalance)
            if s
            else False
        ),

        "order_block": (
            bool(
                s
                and s.poi_quality in (
                    "OB",
                    "OB+FVG",
                )
            )
        ),

        "fvg": (
            bool(s.has_fvg)
            if s
            else False
        ),

        "action": action,
        "strategy_profile": p.get("strategy_profile"),
        "poi_tier": getattr(s, "poi_tier", None) if s else None,
        "context_score": getattr(s, "context_score", None) if s else None,
        "structure_confirmed": bool(getattr(s, "structure_confirmed", False)) if s else False,

        "blocker": code,

        "blocker_text": BLOCKERS.get(
            code,
            code,
        ),
    }
