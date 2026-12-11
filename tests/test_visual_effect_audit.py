"""Receipt/identity fixtures only. No synthetic images or video are generated."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.visual_effect_audit import audit, record_feedback


def bundle(tmp_path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"not a real video; probe explicitly stubbed in receipt tests")
    mask = tmp_path / "mask.fixture"
    mask.write_bytes(b"opaque fixture representing a previously reviewed mask")
    digest = hashlib.sha256(video.read_bytes()).hexdigest()
    mask_digest = hashlib.sha256(mask.read_bytes()).hexdigest()
    provenance = {
        "camera": "locked", "video_sha256": digest, "approved_image_sha256": "a" * 64,
        "effect_manifest": {"effects": ["snow"], "mask_required": True,
                            "mask_status": "verified_scene_masks"},
    }
    report = {
        "producer": "fixture-producer", "execution_status": "RENDERED", "video_sha256": digest,
        "mask_bindings": [{"effect": "snow", "mask_path": mask.name, "mask_sha256": mask_digest,
                           "image_sha256": "a" * 64}],
        "motion_review": {
            "reviewer": "fixture-reviewer", "status": "PASS", "video_sha256": digest,
            "image_sha256": "a" * 64, "camera": "locked", "mask_sha256": [mask_digest],
            "occlusion_verified": True, "no_recognizable_short_loop": True,
            "evidence_ref": "fixture:motion", "checked_start_seconds": 0, "checked_end_seconds": 20,
        },
    }
    return video, provenance, report


@pytest.fixture
def probe():
    with patch("scripts.visual_media_evidence.probe_video", return_value={
        "width": 1920, "height": 1080, "duration_seconds": 20,
    }):
        yield


def test_matching_reviewed_weather_receipt_is_bound(tmp_path, probe):
    result = audit(*bundle(tmp_path))
    assert result["status"] == "PASS"
    assert result["publication"] == "DISABLED"
    assert "not_review_authority" in result["verification_scope"]


def test_text_file_is_rejected_without_probe_stub(tmp_path):
    result = audit(*bundle(tmp_path))
    assert result["status"] == "FAIL"
    assert "video_probe_failed" in result["failures"]


def test_changed_video_bytes_cannot_reuse_the_report(tmp_path, probe):
    video, provenance, report = bundle(tmp_path)
    video.write_bytes(b"changed")
    result = audit(video, provenance, report)
    assert "video_hash_mismatch" in result["failures"]
    assert "independent_exact_render_motion_review_missing" in result["failures"]


@pytest.mark.parametrize("effect", ["localized_coffee_steam", "window_reflections", "light_pulse", {}])
def test_decorative_animation_is_not_allowed(tmp_path, probe, effect):
    video, provenance, report = bundle(tmp_path)
    provenance["effect_manifest"]["effects"] = [effect]
    assert "unapproved_effect_profile" in audit(video, provenance, report)["failures"]


def test_folder_or_status_string_cannot_replace_mask_files(tmp_path, probe):
    video, provenance, report = bundle(tmp_path)
    report.pop("mask_bindings")
    assert "effect_mask_bindings_missing" in audit(video, provenance, report)["failures"]


@pytest.mark.parametrize("change", ["mask_bytes", "image_identity", "missing_mask"])
def test_masks_must_match_the_exact_plate_and_actual_bytes(tmp_path, probe, change):
    video, provenance, report = bundle(tmp_path)
    if change == "mask_bytes":
        (tmp_path / "mask.fixture").write_bytes(b"different mask")
    elif change == "image_identity":
        report["mask_bindings"][0]["image_sha256"] = "b" * 64
    else:
        report["mask_bindings"][0]["mask_path"] = "missing"
    assert "effect_mask_binding_invalid" in audit(video, provenance, report)["failures"]


@pytest.mark.parametrize("change", [
    {"reviewer": "fixture-producer"}, {"video_sha256": "b" * 64},
    {"occlusion_verified": False}, {"camera": "pan"},
    {"checked_end_seconds": 5}, {"checked_start_seconds": 1},
    {"checked_end_seconds": float("nan")}, {"evidence_ref": ""},
    {"no_recognizable_short_loop": False}, {"mask_sha256": []},
])
def test_bad_or_incomplete_motion_review_is_blocked(tmp_path, probe, change):
    video, provenance, report = bundle(tmp_path)
    report["motion_review"].update(change)
    assert "independent_exact_render_motion_review_missing" in audit(video, provenance, report)["failures"]


def test_clean_plate_still_requires_motion_review_not_a_safe_status_alone(tmp_path, probe):
    video, provenance, report = bundle(tmp_path)
    provenance["effect_manifest"].update(effects=[], mask_status="no_verified_scene_masks_no_effects")
    report.update(mask_status="no_verified_scene_masks_no_effects", mask_bindings=[])
    report["motion_review"]["mask_sha256"] = []
    assert audit(video, provenance, report)["status"] == "PASS"
    report.pop("motion_review")
    assert audit(video, provenance, report)["status"] == "FAIL"


def test_contract_feedback_does_not_train_itself_as_creative_approval(tmp_path, probe):
    result = audit(*bundle(tmp_path))
    feedback = tmp_path / "feedback.jsonl"
    record_feedback(feedback, result)
    row = json.loads(feedback.read_text())
    assert row["label"] is None
    assert row["video_sha256"] == result["video_sha256"]
