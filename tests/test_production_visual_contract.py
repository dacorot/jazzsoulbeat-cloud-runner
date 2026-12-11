"""Contract tests for the production visual audit.

The audit replaces a stale check that demanded 48 independent scenes from the
watchdog. Production renders one approved plate, so the audit has to verify
the real contract and must never let a channel banner pass as a video plate.
"""
import json
import os
from pathlib import Path

import pytest

from scripts.production_visual_contract import (
    LEGACY_SCENE_TARGET,
    VisualContractAuditError,
    audit,
    select_base_plate,
)

RUNNER_ROOT = Path(__file__).resolve().parents[1]
AGENT_MAIN = '''\
import os

def make():
    visual_provenance = {
        "status": "SINGLE_APPROVED_IMAGE",
        "scene_count": 1,
        "camera": "locked",
        "publication": "DISABLED",
    }
    video.make_video(visual_provenance, scene_profile="approved_single_image")
'''


def _write_image(path: Path, size=(1672, 941)) -> None:
    # Identity fixture, not generated media. Image decoding is stubbed below.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("non-media fixture: " + path.name).encode())


@pytest.fixture(autouse=True)
def fixture_dimensions(monkeypatch):
    monkeypatch.setattr("scripts.production_visual_contract._image_size", lambda _path: (1672, 941))


def _agent(tmp_path: Path, *, plate=True, cover=True, main_source=AGENT_MAIN) -> Path:
    agent = tmp_path / "agent"
    samples = agent / "assets" / "visual-agents" / "approved-style-samples" / "modernized_scenes"
    if plate:
        _write_image(samples / "late_night_jazz_lounge_v1.png")
    if cover:
        _write_image(samples / "channel_cover_v1.png")
    if plate:
        approved = samples / "late_night_jazz_lounge_v1.png"
        (samples / "README.md").write_text(
            f"- Asset: `{approved.name}`\n- SHA-256: `{_digest(approved)}`\n",
            encoding="utf-8",
        )
    (agent / "main.py").write_text(main_source, encoding="utf-8")
    return agent


def _digest(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_audit_passes_with_an_approved_plate_and_the_production_profile(tmp_path):
    agent = _agent(tmp_path)
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "PASS"
    names = {check["name"] for check in report["checks"]}
    assert "production_profile_single_approved_plate" in names
    assert "agent_render_profile_matches" in names
    assert "render_quality_gate" in names


def test_channel_cover_is_never_selected_as_the_video_plate(tmp_path):
    agent = _agent(tmp_path, plate=False, cover=True)
    selected = select_base_plate(agent, environ={})
    assert selected is None
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "FAIL"
    failed = {check["name"] for check in report["checks"] if not check["passed"]}
    assert "approved_base_plate_selected" in failed


def test_explicit_override_is_used_and_never_a_cover(tmp_path):
    agent = _agent(tmp_path)
    chosen = agent / "assets" / "visual-agents" / "approved-style-samples" / "modernized_scenes" / "late_night_jazz_lounge_v1.png"
    selected = select_base_plate(agent, environ={"JSB_BACKGROUND_IMAGE": str(chosen)})
    assert selected is not None
    assert selected.resolve() == chosen.resolve()
    assert selected.name == "late_night_jazz_lounge_v1.png"


def test_tampered_plate_fails_the_integrity_check(tmp_path):
    agent = _agent(tmp_path)
    plate = agent / "assets" / "visual-agents" / "approved-style-samples" / "modernized_scenes" / "late_night_jazz_lounge_v1.png"
    (plate.parent / "README.md").write_text(
        f"- Asset: `{plate.name}`\n- SHA-256: {'0' * 64}\n", encoding="utf-8"
    )
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "FAIL"
    failed = {check["name"] for check in report["checks"] if not check["passed"]}
    assert "approved_base_plate_integrity" in failed


def test_recorded_digest_is_accepted_when_it_matches(tmp_path):
    agent = _agent(tmp_path)
    plate = agent / "assets" / "visual-agents" / "approved-style-samples" / "modernized_scenes" / "late_night_jazz_lounge_v1.png"
    (plate.parent / "README.md").write_text(
        f"- Asset: `{plate.name}`\n- SHA-256: {_digest(plate)}\n", encoding="utf-8"
    )
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "PASS"


def test_recorded_digest_is_read_from_the_own_section_only(tmp_path):
    agent = _agent(tmp_path)
    folder = agent / "assets" / "visual-agents" / "approved-style-samples" / "modernized_scenes"
    plate = folder / "late_night_jazz_lounge_v1.png"
    (folder / "README.md").write_text(
        "# Modernized scene reference\n\n"
        f"- Asset: `{plate.name}`\n"
        "- Purpose: visual reference for long-form scenes.\n"
        f"- SHA-256: `{_digest(plate)}`\n\n"
        "## Channel cover\n\n"
        "- Asset: `channel_cover_v1.png`\n"
        f"- SHA-256: `{'9' * 64}`\n",
        encoding="utf-8",
    )
    report = audit(agent, RUNNER_ROOT, run_id="1")
    detail = next(check for check in report["checks"] if check["name"] == "approved_base_plate_integrity")["detail"]
    assert detail["recorded_sha256"] == _digest(plate)
    assert report["status"] == "PASS"


def test_recorded_digest_of_another_asset_does_not_certify_this_one(tmp_path):
    agent = _agent(tmp_path)
    folder = agent / "assets" / "visual-agents" / "approved-style-samples" / "modernized_scenes"
    plate = folder / "late_night_jazz_lounge_v1.png"
    (folder / "README.md").write_text(
        "## Channel cover\n\n"
        "- Asset: `channel_cover_v1.png`\n"
        f"- SHA-256: `{'9' * 64}`\n\n"
        "## Scene\n\n"
        f"- Asset: `{plate.name}`\n"
        f"- SHA-256: `{_digest(plate)}`\n",
        encoding="utf-8",
    )
    report = audit(agent, RUNNER_ROOT, run_id="1")
    detail = next(check for check in report["checks"] if check["name"] == "approved_base_plate_integrity")["detail"]
    assert detail["recorded_sha256"] == _digest(plate)
    assert report["status"] == "PASS"


def test_agent_that_abandons_the_single_plate_profile_fails(tmp_path):
    agent = _agent(tmp_path, main_source="def make():\n    return {'scene_count': 8}\n")
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "FAIL"
    failed = {check["name"] for check in report["checks"] if not check["passed"]}
    assert "agent_render_profile_matches" in failed


def test_legacy_category_library_is_reported_without_gating_production(tmp_path):
    agent = _agent(tmp_path)
    scenes = agent / "assets" / "visual-agents" / "midnight_jazz_soul" / "scenes"
    scenes.mkdir(parents=True, exist_ok=True)
    (scenes / "SCENE_MANIFEST.json").write_text(
        json.dumps({"scenes": [{"file": f"scene_{index}.jpg"} for index in range(4)]}),
        encoding="utf-8",
    )
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "PASS"
    finding = next(item for item in report["findings"] if item["name"] == "legacy_category_library")
    assert finding["blocking"] is False
    assert finding["scenes"] == 4
    assert finding["target"] == LEGACY_SCENE_TARGET


def test_missing_agent_main_fails_closed(tmp_path):
    agent = tmp_path / "agent"
    _write_image(agent / "assets" / "visual-agents" / "approved-style-samples" / "modernized_scenes" / "late_night_jazz_lounge_v1.png")
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "FAIL"
    failed = {check["name"] for check in report["checks"] if not check["passed"]}
    assert "agent_render_profile_matches" in failed


def test_render_gate_rejects_a_render_with_camera_motion(tmp_path):
    agent = _agent(tmp_path)
    run_dir = agent / "output" / "20260101-000000"
    run_dir.mkdir(parents=True, exist_ok=True)
    video = run_dir / "video.mp4"
    video.write_bytes(b"render")
    provenance = {
        "approved_image_sha256": "a" * 64,
        "video_sha256": _digest(video),
        "motion_profile": "full_frame_particle_overlay",
        "camera": "panning",
        "scene_count": 1,
        "publication": "DISABLED",
    }
    (run_dir / "VISUAL_SCENE_PROVENANCE.json").write_text(json.dumps(provenance), encoding="utf-8")
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "FAIL"
    failed = {check["name"] for check in report["checks"] if not check["passed"]}
    assert "render_quality_gate" in failed


def test_render_without_its_master_fails_closed(tmp_path):
    agent = _agent(tmp_path)
    run_dir = agent / "output" / "20260101-000000"
    run_dir.mkdir(parents=True, exist_ok=True)
    provenance = {
        "approved_image_sha256": "a" * 64,
        "video_sha256": "c" * 64,
        "motion_profile": "locked_camera_no_unsafe_overlays",
        "camera": "locked",
        "scene_count": 1,
        "publication": "DISABLED",
    }
    (run_dir / "VISUAL_SCENE_PROVENANCE.json").write_text(json.dumps(provenance), encoding="utf-8")
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "FAIL"
    failed = {check["name"] for check in report["checks"] if not check["passed"]}
    assert "render_quality_gate" in failed


def test_missing_visual_motion_config_is_reported_as_an_error(tmp_path):
    agent = _agent(tmp_path)
    with pytest.raises(VisualContractAuditError):
        audit(agent, tmp_path / "empty-runner", run_id="1")


def test_missing_approval_digest_is_not_approval(tmp_path):
    agent = _agent(tmp_path)
    readme = next(agent.glob("assets/**/modernized_scenes/README.md"))
    readme.unlink()
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "FAIL"
    assert any(item["name"] == "approved_base_plate_integrity" and not item["passed"]
               for item in report["checks"])


def test_another_assets_digest_cannot_fill_a_missing_approval(tmp_path):
    agent = _agent(tmp_path)
    plate = next(agent.glob("assets/**/late_night_jazz_lounge_v1.png"))
    (plate.parent / "README.md").write_text(
        f"- Asset: `{plate.name}`\nNo approval digest yet.\n"
        f"- Asset: `channel_cover_v1.png`\n- SHA-256: `{_digest(plate)}`\n",
        encoding="utf-8",
    )
    report = audit(agent, RUNNER_ROOT, run_id="1")
    assert report["status"] == "FAIL"
