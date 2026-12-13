"""Research-gate defaults: permissive A/B baseline without removing entry safety."""
import mtf_engine as mtf


def test_liquidity_sweep_is_context_not_mandatory_gate():
    assert mtf.PARAMS["require_liquidity_sweep"] is False


def test_structure_confirmation_is_disabled_for_ab_baseline():
    assert mtf.PARAMS["require_structure_confirmation"] is False


def test_regime_filter_is_disabled_for_ab_baseline():
    assert mtf.PARAMS["require_trending_regime"] is False


def test_both_independent_poi_sources_remain_enabled():
    assert set(mtf.PARAMS["poi_sources"]) == {"ob", "fvg"}


def test_entry_safety_gates_remain_enabled():
    # Do not loosen retest or 5M candle-quality checks just to inflate signals.
    assert mtf.PARAMS["require_retest"] is True
    assert mtf.PARAMS["require_5m_quality_gate"] is True
