import hashlib
import json
from pathlib import Path

from scripts.private_release_preflight import validate


def _fixture(tmp_path: Path):
    contract = tmp_path / "contract.json"
    contract.write_text(json.dumps({
        "urgent_private_milestone": {
            "video_count": 2,
            "min_duration_seconds": 7200,
            "max_duration_seconds": 10800,
        }
    }), encoding="utf-8")
    visual = tmp_path / "visual.json"
    visual.write_text("visual evidence", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "publication": "NOT_PUBLISHED",
        "scene_effects_validated": True,
        "visual_qa_evidence": {"status": "PASS", "sha256": hashlib.sha256(visual.read_bytes()).hexdigest(),
                                "evidence_ref": "output/visual-qa/report.json"},
        "owner_release_approval": {"status": "APPROVED", "approval_sha256": "c" * 64,
                                    "evidence_ref": "output/release-approval.json"},
        "videos": [
            {"sha256": "a" * 64, "duration_seconds": 7200, "track_hashes": ["1" * 64]},
            {"sha256": "b" * 64, "duration_seconds": 10800, "track_hashes": ["2" * 64]},
        ],
    }), encoding="utf-8")
    return manifest, contract


def test_release_preflight_passes_only_with_visual_and_duration_evidence(tmp_path):
    manifest, contract = _fixture(tmp_path)
    assert validate(manifest, contract)["status"] == "PASS"


def test_release_preflight_blocks_technical_candidate_without_visual_qa(tmp_path):
    manifest, contract = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["scene_effects_validated"] = False
    payload.pop("visual_qa_evidence")
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = validate(manifest, contract)
    assert result["status"] == "BLOCKED"
    assert "visual_qa_not_validated" in result["failures"]


def test_release_preflight_blocks_invalid_video_hash(tmp_path):
    manifest, contract = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["videos"][1]["sha256"] = "not-a-sha256"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = validate(manifest, contract)
    assert result["status"] == "BLOCKED"
    assert "video_2_sha256_invalid" in result["failures"]


def test_release_preflight_blocks_track_reuse_between_videos(tmp_path):
    manifest, contract = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["videos"][1]["track_hashes"] = ["1" * 64]
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = validate(manifest, contract)
    assert result["status"] == "BLOCKED"
    assert "track_repetition_between_videos" in result["failures"]


def test_release_preflight_blocks_duplicate_video_hashes(tmp_path):
    manifest, contract = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["videos"][1]["sha256"] = payload["videos"][0]["sha256"]
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = validate(manifest, contract)
    assert result["status"] == "BLOCKED"
    assert "duplicate_video_hash" in result["failures"]


def test_release_preflight_blocks_invalid_owner_approval_hash(tmp_path):
    manifest, contract = _fixture(tmp_path)
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["owner_release_approval"]["approval_sha256"] = "invalid"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    result = validate(manifest, contract)
    assert result["status"] == "BLOCKED"
    assert "owner_release_approval_hash_missing" in result["failures"]
