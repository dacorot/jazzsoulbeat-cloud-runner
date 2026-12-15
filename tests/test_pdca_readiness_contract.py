from pathlib import Path


def test_readiness_does_not_treat_broad_drive_sync_as_pdca_completion():
    text = (Path(__file__).resolve().parents[1] / "scripts/agent_readiness.py").read_text(encoding="utf-8")
    assert "pdca_finish_uses_disabled_broad_drive_sync" in text
    assert 'required_finish = ("pdca-do", "pdca-check", "pdca-act")' in text
