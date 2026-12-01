from pathlib import Path


def test_audit_modules_are_importable_as_scripts_package():
    import scripts.reconcile_project_state  # noqa: F401
    import scripts.run_five_audits  # noqa: F401


def test_five_audits_does_not_hardcode_capacity_threshold():
    text = (Path(__file__).resolve().parents[1] / "scripts/run_five_audits.py").read_text(encoding="utf-8")
    assert "minimum_approved_seconds" in text
    assert "required_seconds" in text
    assert "approved_hashes" in text
    assert "ledger_approved_unique_hashes" in text


def test_five_audits_reconciles_current_state_instead_of_stale_artifact():
    text = (Path(__file__).resolve().parents[1] / "scripts/run_five_audits.py").read_text(encoding="utf-8")
    assert "from reconcile_project_state import reconcile" in text
    assert "reconciliation = reconcile(runner_root, agent_root)" in text
    assert "reconciliation_ready = reconciliation.get(\"status\") == \"RECONCILED_READY\"" in text
    assert "state-reconciliation-2026-11-22.json" not in text
    assert "not _quality_gate(row)" in text
    assert 'return 0 if result["overall_status"] == "PASS" else 2' in text
    assert "inconsistent_eligibility_count" in text
