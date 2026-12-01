from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_public_workflow_logs_do_not_emit_drive_ids_or_view_urls():
    workflows = (
        ROOT / ".github/workflows/build-jahzzar-audition.yml",
        ROOT / ".github/workflows/audit-approved-visual-references.yml",
        ROOT / ".github/workflows/build-first-video-review-clip.yml",
    )
    for workflow in workflows:
        text = workflow.read_text(encoding="utf-8")
        assert "drive.google.com/file/d/" not in text
        assert '"url": meta["webViewLink"]' not in text
        assert '"id": meta["id"]' not in text
    visual = workflows[1].read_text(encoding="utf-8")
    assert "19Ujsr_XC2ZDlDegrmDwKwfczM4wvIHcO" not in visual
    assert "17sZt8cCTGIDOnjuYp9soPqC_rA5apZcV" not in visual
    assert "JAZZ_SOUL_BEAT_REFERENCE_FOLDER_ID" in visual
    assert "JAZZ_SOUL_BEAT_SECONDARY_FOLDER_ID" in visual
    assert 'private_keys = {"id", "webViewLink", "parents", "owners"}' in visual
    assert "[redact(item) for item in inventory]" in visual
