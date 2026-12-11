import hashlib
import json
from unittest.mock import patch

from scripts.visual_quality_gate import inspect


def _provenance(video):
    return {
        "approved_image_sha256": "a" * 64,
        "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
        "motion_profile": "approved_plate_coffee_steam",
        "camera": "locked",
        "scene_count": 1,
        "publication": "DISABLED",
    }


def _config():
    return {
        "minimum_resolution": [1920, 1080],
        "allowed_effect_profiles": ["approved_plate_coffee_steam"],
        "required_provenance": ["approved_image_sha256", "video_sha256", "motion_profile", "camera", "scene_count"],
        "hard_rules": {"scene_count": 1, "camera": "locked", "publication": "DISABLED", "no_full_frame_particle_overlay": True, "no_camera_motion": True},
    }


def test_professional_visual_contract_passes(tmp_path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"render")
    with patch("scripts.visual_media_evidence.probe_video", return_value={
        "width": 2560, "height": 1440, "duration_seconds": 20,
    }):
        result = inspect(video, _provenance(video), width=2560, height=1440, config=_config())
    assert result["status"] == "PASS"
    assert result["technical_contract_verified"] is True
    assert result["professional_effects"] is False


def test_bad_effect_is_quarantined(tmp_path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"render")
    provenance = _provenance(video)
    provenance["motion_profile"] = "full_frame_particle_overlay"
    result = inspect(video, provenance, width=2560, height=1440, config=_config())
    assert result["status"] == "FAIL"
    assert "unapproved_effect_profile" in result["failures"]


def test_text_is_not_video_even_with_matching_hash_and_declared_dimensions(tmp_path):
    video = tmp_path / "video.mp4"
    video.write_text("not media")
    result = inspect(video, _provenance(video), width=2560, height=1440, config=_config())
    assert result["status"] == "FAIL"
    assert "video_probe_failed" in result["failures"]


def test_probe_dimensions_cannot_be_overridden_by_the_caller(tmp_path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fixture, probe stubbed")
    with patch("scripts.visual_media_evidence.probe_video", return_value={
        "width": 640, "height": 360, "duration_seconds": 20,
    }):
        result = inspect(video, _provenance(video), width=2560, height=1440, config=_config())
    assert "declared_dimensions_mismatch" in result["failures"]
    assert "resolution_below_professional_minimum" in result["failures"]


def test_image_digest_must_be_a_real_sha256(tmp_path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fixture, probe stubbed")
    provenance = {**_provenance(video), "approved_image_sha256": "image-hash"}
    result = inspect(video, provenance, width=2560, height=1440, config=_config())
    assert "approved_image_digest_invalid" in result["failures"]
