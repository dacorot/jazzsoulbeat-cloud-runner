import json
from pathlib import Path

from scripts.assemble_creation_pipeline_receipts import build_receipt


def _delivery():
    return {
        "run_id": "run-1", "scene_effects_validated": True,
        "music_quality": {"decision": "APPROVED_IMPROVED"},
        "music_rights": {"status": "VERIFIED", "evidence_ref": "gs://private/rights.json"},
        "release_evidence_ref": "gs://private/release.json",
        "videos": [{"sha256": "3" * 64, "duration_seconds": 7200, "track_hashes": ["6" * 64], "scenes": ["scene-1"], "effect": "rain"}],
        "visual_qa_evidence": {"status": "PASS", "camera": "locked", "effect_profile": "rain", "base_image_sha256": "4" * 64, "effect_sha256": "5" * 64, "evaluator_id": "visual-evaluator", "worker_id": "visual-worker", "evidence_ref": "gs://private/visual.json"},
    }


def test_receipt_bridge_preserves_passable_stage_contract():
    result = build_receipt(_delivery(), {"status": "PASS", "evidence_ref": "gs://private/audio.json"}, {p: {"status": "PASS", "evidence_ref": f"gs://private/{p}.json"} for p in ("feedback_loop", "agent_evals", "guardrails", "skill_enforcement")}, 0, "actions://run-1")
    assert [stage["name"] for stage in result["stages"]] == ["music", "image_effects", "video"]
    assert all(stage["status"] == "PASS" for stage in result["stages"])
    assert all(len(stage["receipt_sha256"]) == 64 for stage in result["stages"])


def test_receipt_bridge_does_not_upgrade_pending_visual_qa():
    delivery = _delivery()
    delivery["scene_effects_validated"] = False
    result = build_receipt(delivery, {"status": "PASS", "evidence_ref": "gs://private/audio.json"}, {}, 0, "actions://run-1")
    assert result["stages"][1]["status"] == "BLOCKED"


def test_pillar_summary_is_the_authoritative_status():
    result = build_receipt(_delivery(), {"status": "PASS", "evidence_ref": "gs://private/audio.json"}, {p: {"status": "PASS", "evidence_ref": f"actions://run-1/pillars/{p}.json"} for p in ("feedback_loop", "agent_evals", "guardrails", "skill_enforcement")}, 0, "actions://run-1")
    assert all(item["status"] == "PASS" for item in result["pillar_evidence"].values())
