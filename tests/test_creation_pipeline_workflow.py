from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/creation-pipeline-gate.yml"


def test_creation_pipeline_workflow_is_cloud_metadata_only():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "workflow_call:" in text
    assert "actions/download-artifact@v4" in text
    assert "scripts/creation_pipeline_gate.py" in text
    assert "config/creation_pipeline_contract.json" in text
    assert "actions/upload-artifact@v4" in text
    assert "ffmpeg" not in text.lower()
    assert "youtube" not in text.lower()
