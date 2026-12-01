import json

from scripts.p0_input_preflight import evaluate


def test_preflight_reports_cloud_validation_and_missing_input_failures(tmp_path):
    allowlist = tmp_path / "allowlist.json"
    allowlist.write_text(json.dumps({"allowed_commits": ["a" * 40], "cloud_validated_commits": []}), encoding="utf-8")
    result = evaluate("a" * 40, allowlist, tmp_path / "continuity.json", tmp_path / "audio.json", tmp_path / "continuity", tmp_path / "visual")
    assert result["status"] == "BLOCKED"
    assert "agent_ref_not_cloud_validated" in result["failures"]
    assert "audio_evaluation_missing" in result["failures"]


def test_preflight_passes_only_when_all_metadata_inputs_exist(tmp_path):
    allowlist = tmp_path / "allowlist.json"
    allowlist.write_text(json.dumps({"allowed_commits": ["a" * 40], "cloud_validated_commits": ["a" * 40]}), encoding="utf-8")
    continuity = tmp_path / "continuity"
    visual = tmp_path / "visual"
    continuity.mkdir()
    visual.mkdir()
    for directory in (continuity, visual):
        for name in ("video-01.json", "video-02.json"):
            (directory / name).write_text("{}", encoding="utf-8")
    continuity_eval = tmp_path / "continuity.json"
    audio_eval = tmp_path / "audio.json"
    continuity_eval.write_text("{}", encoding="utf-8")
    audio_eval.write_text("{}", encoding="utf-8")
    result = evaluate("a" * 40, allowlist, continuity_eval, audio_eval, continuity, visual)
    assert result["status"] == "PASS", result
