import json
from pathlib import Path
import pytest

from scripts.assemble_creation_pipeline_receipts import build_receipt, _sha_payload


def _delivery():
    return {
        "run_id": "run-1", "scene_effects_validated": True,
        "music_quality": {"decision": "APPROVED_IMPROVED"},
        "music_rights": {"status": "VERIFIED", "evidence_ref": "gs://private/rights.json"},
        "release_evidence_ref": "gs://private/release.json",
        "videos": [{"sha256": "3" * 64, "duration_seconds": 7200, "track_hashes": ["6" * 64], "scenes": ["scene-1"], "effect": "rain"}],
        "visual_qa_evidence": {"status": "PASS", "independent_status": "PASS", "camera": "locked", "effect_profile": "rain", "base_image_sha256": "4" * 64, "effect_sha256": "5" * 64, "evaluator_id": "visual-evaluator", "worker_id": "visual-worker", "evidence_ref": "gs://private/visual.json"},
    }


def test_receipt_bridge_preserves_passable_stage_contract():
    delivery = _delivery()
    delivery["visual_qa_evidence"]["candidate_sha256"] = _sha_payload({"scenes": delivery["videos"][0]["scenes"], "effect": delivery["videos"][0]["effect"]})
    result = build_receipt(delivery, {"status": "PASS", "evidence_ref": "gs://private/audio.json"}, {p: {"status": "PASS", "evidence_ref": f"gs://private/{p}.json"} for p in ("feedback_loop", "agent_evals", "guardrails", "skill_enforcement")}, 0, "actions://run-1")
    assert [stage["name"] for stage in result["stages"]] == ["music", "image_effects", "video"]
    assert all(stage["status"] == "PASS" for stage in result["stages"])
    assert all(len(stage["receipt_sha256"]) == 64 for stage in result["stages"])


def test_receipt_bridge_does_not_upgrade_pending_visual_qa():
    delivery = _delivery()
    delivery["scene_effects_validated"] = False
    result = build_receipt(delivery, {"status": "PASS", "evidence_ref": "gs://private/audio.json"}, {}, 0, "actions://run-1")
    assert result["stages"][1]["status"] == "BLOCKED"


def test_pillar_summary_is_the_authoritative_status():
    delivery = _delivery()
    delivery["visual_qa_evidence"]["candidate_sha256"] = _sha_payload({"scenes": delivery["videos"][0]["scenes"], "effect": delivery["videos"][0]["effect"]})
    result = build_receipt(delivery, {"status": "PASS", "evidence_ref": "gs://private/audio.json"}, {p: {"status": "PASS", "evidence_ref": f"actions://run-1/pillars/{p}.json"} for p in ("feedback_loop", "agent_evals", "guardrails", "skill_enforcement")}, 0, "actions://run-1")
    assert all(item["status"] == "PASS" for item in result["pillar_evidence"].values())


def test_music_fields_are_derived_from_audio_adjudication_and_guardrails():
    delivery = _delivery()
    delivery["visual_qa_evidence"]["candidate_sha256"] = _sha_payload({"scenes": delivery["videos"][0]["scenes"], "effect": delivery["videos"][0]["effect"]})
    delivery.pop("music_quality")
    delivery.pop("music_rights")
    pillars = {p: {"status": "PASS", "evidence_ref": f"actions://run-1/{p}.json"} for p in ("feedback_loop", "agent_evals", "guardrails", "skill_enforcement")}
    pillars["guardrails"].update({"rights_status": "VERIFIED", "evidence_ref": "actions://run-1/guardrails.json"})
    result = build_receipt(delivery, {"status": "PASS", "adjudication": {"decision": "APPROVED_IMPROVED"}, "evidence_ref": "gs://private/audio.json"}, pillars, 0, "actions://run-1")
    assert result["stages"][0]["quality_decision"] == "APPROVED_IMPROVED"
    assert result["stages"][0]["rights_status"] == "VERIFIED"
    assert result["stages"][0]["independent_evaluation_ref"] == "actions://run-1/audio-evaluation.json"


def test_cli_boundary_requires_exactly_two_video_records(tmp_path):
    delivery = _delivery()
    delivery["videos"] = []
    path = tmp_path / "delivery.json"
    path.write_text(json.dumps(delivery), encoding="utf-8")
    with pytest.raises(SystemExit, match="exactly two video delivery records"):
        # Exercise the same boundary through the public CLI entrypoint without
        # creating media or invoking any cloud service.
        from scripts.assemble_creation_pipeline_receipts import main
        import sys
        old = sys.argv
        try:
            sys.argv = ["assemble", "--delivery-manifest", str(path), "--audio-evaluation", str(path), "--pillar-evidence", str(tmp_path), "--visual-evaluation-dir", str(tmp_path), "--output-dir", str(tmp_path / "out"), "--artifact-prefix", "actions://run"]
            main()
        finally:
            sys.argv = old
