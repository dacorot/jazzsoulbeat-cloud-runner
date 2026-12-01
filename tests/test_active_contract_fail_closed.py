from pathlib import Path


def test_contract_audits_fail_closed_instead_of_using_historical_defaults():
    root = Path(__file__).resolve().parents[1]
    deep = (root / "scripts/deep_project_audit.py").read_text(encoding="utf-8")
    reconcile = (root / "scripts/reconcile_project_state.py").read_text(encoding="utf-8")
    assert "active_contract_missing" in deep
    assert "active_contract_missing" in reconcile
    assert "DEFAULT_CONTRACT" not in deep
    assert "DEFAULT_CONTRACT" not in reconcile
    assert 'return 0 if result["overall_status"] == "PASS" else 2' in deep
    assert 'return 0 if result["status"] == "RECONCILED_READY" else 2' in reconcile
    assert "inconsistent_eligibility_count" in reconcile
