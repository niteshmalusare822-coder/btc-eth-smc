"""Approved profile defaults (owner, 26 Dec 2026).

paper_measurable (dashboard default): sweep/structure/retest are scored
context, not mandatory gates; 1H bias and 5M quality remain mandatory.
strict: previous identity preserved selectable via STRATEGY_PROFILE.
"""
import mtf_engine as mtf


def test_paper_profile_context_gates_not_mandatory():
    p = mtf.profile_params("paper_measurable")
    assert p["require_liquidity_sweep"] is False
    assert p["require_structure_confirmation"] is False
    assert p["require_retest"] is False
    assert p["poi_mode"] == "parallel"
    assert p["tp_r_ladder"] == [1.0, 1.5, 2.0]
    assert p["risk_pct"] == 0.005
    assert p["quality_lookback"] == 3
    assert p["paper_only"] is True


def test_strict_profile_preserves_previous_identity():
    p = mtf.profile_params("strict")
    assert p["require_liquidity_sweep"] is True
    assert p["require_structure_confirmation"] is True
    assert p["require_retest"] is True
    assert p["poi_mode"] == "strict_overlap"
    assert p["tp_r_ladder"] == [1.5, 2.0, 3.0]
    assert p["quality_lookback"] == 1


def test_default_profile_is_paper_measurable():
    assert mtf.profile_name() == "paper_measurable"
    assert mtf.profile_name("strict") == "strict"
    assert mtf.profile_name("bogus") == "paper_measurable"


def test_regime_filter_is_disabled():
    assert mtf.profile_params()["require_trending_regime"] is False


def test_both_independent_poi_sources_remain_enabled():
    assert set(mtf.PARAMS["poi_sources"]) == {"ob", "fvg"}


def test_entry_safety_gates_remain_enabled():
    # 5M quality stays blocking in both profiles; bias stays mandatory
    # in decide(). Retest is context only in the paper profile.
    assert mtf.profile_params()["require_5m_quality_gate"] is True
    assert mtf.profile_params("strict")["require_5m_quality_gate"] is True
