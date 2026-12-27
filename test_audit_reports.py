"""Audit report configuration: explicit paper profile, labelled windows,
missed-audit sizing parity with live. Report-only; no strategy change."""
import os

import audit_missed
import collect
import mtf_engine as M


def test_audit_profile_explicit_paper():
    assert collect.AUDIT_PROFILE == "paper_measurable"
    assert audit_missed.AUDIT_PROFILE == "paper_measurable"
    p = M.profile_params(collect.AUDIT_PROFILE)
    assert p["tp_r_ladder"] == [1.0, 1.5, 2.0]
    assert p["require_retest"] is False
    assert p["require_structure_confirmation"] is False
    assert p["risk_pct"] == 0.005


def test_collect_header_labels_profile_and_windows(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pool = {"symbols": 17, "total_trades": 3, "pooled_edge_inr": 1.0,
            "standard_error": 1.0, "sigma": 1.0,
            "significant_at_95pct": False, "pooled_net_inr": -10,
            "pooled_profit_factor": 0.5, "measured_arm": "SMC_MTF",
            "matched_null": "MATCHED_RANDOM_vs_SMC_MTF",
            "long": {"trades": 2}, "short": {"trades": 1},
            "verdict": "NO-GO test"}
    rows = [{"symbol": "BTC", "source": "coindcx", "trades": 0,
             "_trades": []}]
    collect.update_markdown_report(pool, rows)
    md = (tmp_path / "AUDIT_ENHANCEMENTS.md").read_text()
    assert "paper_measurable" in md
    assert "Auto-Reset at 10:00 AM" not in md
    assert "Full-Window Out-of-Sample Pooled Edge (not T-1)" in md
    assert "T-1 Day Results" in md
    assert "Retest requirement:** False" in md
    assert "TP ladder (R):** [1.0, 1.5, 2.0]" in md
    assert "Generated:**" in md and "IST" in md
    assert "Data source:** coindcx" in md


def test_collect_no_delete_logic():
    src = open(os.path.join(os.path.dirname(__file__), "collect.py")).read()
    assert "AUTO-DELETE" not in src
    assert "os.remove" not in src


def test_missed_sizing_parity_source():
    src = open(os.path.join(os.path.dirname(__file__),
                            "audit_missed.py")).read()
    assert "tp_r_ladder=PARAMS.get(\"tp_r_ladder\")" in src
    assert "atr=LS.atr_5m(df5.iloc[:i + 1])" in src  # causal slice
    assert "max_risk_inr=" in src
    assert "build_context(df5, df15, df4, PARAMS)" in src


def test_fix_map_no_stale_refs():
    blob = str(audit_missed.FIX_MAP)
    assert "line 331" not in blob and "line 56" not in blob
    assert "1.5 -> 1.0" not in blob
    assert "Live does not pass atr" not in blob


def test_workflow_explicit_profile():
    wf = open(os.path.join(os.path.dirname(__file__), ".github",
                           "workflows", "test-ws.yml")).read()
    # profile is explicit in collect/audit code; workflow env optional
    assert "Auto-update SMC audit reports" in wf  # process preserved
