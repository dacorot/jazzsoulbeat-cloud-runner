from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/build-two-private-videos.yml"


def test_p0_workflow_requires_immutable_agent_sha_and_private_boundary():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "default: 50fad712b4801860a42c639b1555de710f298da4" in text
    assert "agent_ref is not in the independently validated allowlist" in text
    assert "agent_ref has no recorded cloud validation run" in text
    assert "PYTHONPATH: ${{ github.workspace }}/controller" in text
    assert "agent_ref must be an immutable 40-character commit SHA" in text
    assert "python scripts/repository_identity_audit.py" in text
    assert "review_artifact_gate.py" in text
    assert "policy_gateway.py" in text
    assert "drive_storage.py" in text
    assert "private_persistence_preflight.py" in text
    assert "ledger_integrity_gate.py" in text
    assert "prepare_pillar_evidence.py" in text
    assert "urgent-private-2/current" in text
    assert "python scripts/build_two_videos.py" in text
    assert "YouTube action or publication was attempted" in text
