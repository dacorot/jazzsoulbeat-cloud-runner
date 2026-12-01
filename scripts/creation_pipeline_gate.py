#!/usr/bin/env python3
"""Fail-closed metadata gate for the three-stage creation pipeline.

The gate does not open, decode, render, or upload media. Cloud producers and
evaluators provide hash-bound receipts; this module verifies that music,
image/effects, and video form one authorized chain in that order.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-f]{64}$")
STAGES = ("music", "image_effects", "video")


def _is_cloud_ref(value: object) -> bool:
    ref = str(value or "").strip().lower()
    return ref.startswith(("gs://", "s3://", "actions://"))


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _hash(value: object) -> str:
    return str(value or "").lower()


def _receipt_hash(receipt: dict) -> str:
    # The receipt binds metadata, not a local media file. Producers must
    # calculate this over the canonical JSON payload before writing the receipt.
    payload = dict(receipt)
    payload.pop("receipt_sha256", None)
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate(manifest_path: Path, contract_path: Path) -> dict:
    failures: list[str] = []
    try:
        manifest = _load(manifest_path)
        contract = _load(contract_path)
    except (OSError, ValueError, TypeError) as exc:
        return {"status": "BLOCKED", "failures": [f"evidence_unreadable:{type(exc).__name__}"]}

    if manifest.get("execution") != "CLOUD_ONLY":
        failures.append("execution_must_be_cloud_only")
    if manifest.get("publication") != "PRIVATE_ONLY":
        failures.append("pipeline_publication_must_be_private_only")
    if not str(manifest.get("pipeline_id", "")).strip():
        failures.append("pipeline_id_missing")
    if not str(manifest.get("cloud_run_id", "")).strip():
        failures.append("cloud_run_id_missing")

    stages = manifest.get("stages")
    by_name = {stage.get("name"): stage for stage in stages} if isinstance(stages, list) else {}
    if not isinstance(stages, list) or [stage.get("name") for stage in stages] != list(STAGES):
        failures.append("stage_order_must_be_music_image_effects_video")

    previous_hash = None
    for name in STAGES:
        stage = by_name.get(name)
        if not isinstance(stage, dict):
            failures.append(f"{name}_stage_missing")
            continue
        if stage.get("status") != "PASS":
            failures.append(f"{name}_stage_not_pass")
        if not _is_cloud_ref(stage.get("artifact_ref")):
            failures.append(f"{name}_artifact_ref_must_be_cloud")
        artifact_hash = _hash(stage.get("artifact_sha256"))
        if not SHA256.fullmatch(artifact_hash):
            failures.append(f"{name}_artifact_hash_invalid")
        receipt_hash = _hash(stage.get("receipt_sha256"))
        if receipt_hash != _receipt_hash(stage):
            failures.append(f"{name}_receipt_hash_mismatch")
        if previous_hash and stage.get("input_artifact_sha256") != previous_hash:
            failures.append(f"{name}_input_not_bound_to_previous_stage")
        previous_hash = artifact_hash

    music = by_name.get("music", {})
    music_contract = contract.get("music", {})
    if music.get("quality_decision") != music_contract.get("quality_decision"):
        failures.append("music_not_strictly_improved_over_baseline")
    if music.get("human_approval") is not music_contract.get("human_approval"):
        failures.append("music_human_approval_boundary_invalid")
    if music.get("rights_status") != music_contract.get("rights_status"):
        failures.append("music_rights_not_verified")
    if music.get("independent_evaluation_status") != music_contract.get("independent_evaluation_status"):
        failures.append("music_independent_evaluation_not_pass")
    if music_contract.get("independent_evaluation_ref_required") and not _is_cloud_ref(music.get("independent_evaluation_ref")):
        failures.append("music_independent_evaluation_ref_missing")
    if music_contract.get("rights_evidence_ref_required") and not _is_cloud_ref(music.get("rights_evidence_ref")):
        failures.append("music_rights_evidence_ref_missing")

    visual = by_name.get("image_effects", {})
    visual_contract = contract.get("image_effects", {})
    visual_qa = visual.get("visual_qa", {})
    if visual_qa.get("status") != visual_contract.get("qa_status"):
        failures.append("image_effects_qa_not_pass")
    if visual_qa.get("independent_status") != visual_contract.get("independent_evaluation_status"):
        failures.append("image_effects_independent_evaluation_not_pass")
    evaluator_id = str(visual_qa.get("evaluator_id", "")).strip()
    worker_id = str(visual_qa.get("worker_id", "")).strip()
    if visual_contract.get("qa_evaluator_required") and not evaluator_id:
        failures.append("image_effects_qa_evaluator_missing")
    if visual_contract.get("qa_worker_required") and not worker_id:
        failures.append("image_effects_qa_worker_missing")
    if visual_contract.get("qa_identities_must_differ") and evaluator_id and evaluator_id == worker_id:
        failures.append("image_effects_qa_evaluator_worker_overlap")
    if visual.get("camera") != visual_contract.get("camera"):
        failures.append("image_effects_camera_not_locked")
    if visual_qa.get("candidate_sha256") != _hash(visual_qa.get("stage_artifact_sha256")):
        failures.append("image_effects_candidate_hash_not_bound")
    if visual_contract.get("effect_profile_required") and not str(visual.get("effect_profile", "")).strip():
        failures.append("image_effect_profile_missing")
    if visual_contract.get("base_image_hash_required") and not SHA256.fullmatch(_hash(visual.get("base_image_sha256"))):
        failures.append("base_image_hash_missing")
    if visual_contract.get("effect_hash_required") and not SHA256.fullmatch(_hash(visual.get("effect_sha256"))):
        failures.append("effect_hash_missing")
    if visual_contract.get("qa_evidence_ref_required") and not _is_cloud_ref(visual_qa.get("evidence_ref")):
        failures.append("image_effects_qa_evidence_ref_missing")

    video = by_name.get("video", {})
    video_contract = contract.get("video", {})
    duration = video.get("duration_seconds")
    if not isinstance(duration, (int, float)) or not video_contract.get("min_duration_seconds", 0) <= duration <= video_contract.get("max_duration_seconds", 0):
        failures.append("video_duration_outside_contract")
    if video.get("publication") != video_contract.get("publication"):
        failures.append("video_publication_not_private")
    tracks = video.get("unique_track_hashes")
    if video_contract.get("unique_track_hashes_required") and (not isinstance(tracks, list) or not tracks or len(tracks) != len(set(tracks))):
        failures.append("video_track_repetition_or_missing_hashes")
    if isinstance(tracks, list) and any(not SHA256.fullmatch(_hash(track)) for track in tracks):
        failures.append("video_track_hash_invalid")
    if video_contract.get("release_evidence_ref_required") and not _is_cloud_ref(video.get("release_evidence_ref")):
        failures.append("video_release_evidence_ref_missing")
    pillars = manifest.get("pillar_evidence", {})
    for pillar in contract.get("required_pillars", []):
        record = pillars.get(pillar)
        if not isinstance(record, dict) or record.get("status") != "PASS":
            failures.append(f"pillar_not_pass:{pillar}")
        elif not _is_cloud_ref(record.get("evidence_ref")):
            failures.append(f"pillar_evidence_ref_must_be_cloud:{pillar}")
    return {
        "status": "PASS" if not failures else "BLOCKED",
        "pipeline_id": manifest.get("pipeline_id"),
        "stage_order": list(STAGES),
        "failures": sorted(set(failures)),
        "publication": "PRIVATE_ONLY",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--contract", type=Path, default=Path("config/creation_pipeline_contract.json"))
    args = parser.parse_args()
    result = validate(args.manifest, args.contract)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
