#!/usr/bin/env python3
"""Assemble per-video creation-pipeline receipts from cloud metadata.

This bridge never opens media. It converts the delivery manifest, continuity
evaluation and pillar bundle into receipts consumed by
``creation_pipeline_gate.py``. Missing or pending evidence is preserved as a
BLOCKED stage instead of being upgraded to PASS.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def _sha_payload(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _stage(name: str, artifact_ref: str, artifact_sha256: str, **fields) -> dict:
    stage = {"name": name, "status": "PASS", "artifact_ref": artifact_ref, "artifact_sha256": artifact_sha256, **fields}
    stage["receipt_sha256"] = _sha_payload(stage)
    return stage


def build_receipt(delivery: dict, evaluation: dict, pillars: dict, index: int, artifact_prefix: str, visual_evidence: dict | None = None) -> dict:
    video = delivery.get("videos", [])[index]
    track_hashes = video.get("track_hashes", [])
    music_selection_hash = _sha_payload({"track_hashes": track_hashes})
    visual_selection_hash = _sha_payload({"scenes": video.get("scenes", []), "effect": video.get("effect", "")})
    quality = delivery.get("music_quality", {}) or {"decision": evaluation.get("adjudication", {}).get("decision")}
    guardrails = pillars.get("guardrails", {})
    rights = delivery.get("music_rights", {}) or {
        "status": guardrails.get("rights_status"),
        "evidence_ref": guardrails.get("evidence_ref", ""),
    }
    visual = visual_evidence if visual_evidence is not None else delivery.get("visual_qa_evidence", {})
    music_pass = evaluation.get("status") == "PASS" and quality.get("decision") == "APPROVED_IMPROVED" and rights.get("status") == "VERIFIED"
    visual_pass = delivery.get("scene_effects_validated") is True and visual.get("status") == "PASS" and visual.get("candidate_sha256") == visual_selection_hash
    stages = [
        _stage("music", f"{artifact_prefix}/video-{index + 1:02d}/music-selection.json", music_selection_hash,
               quality_decision=quality.get("decision"), human_approval=False,
               rights_status=rights.get("status"), independent_evaluation_status=evaluation.get("status"),
               independent_evaluation_ref=f"{artifact_prefix}/audio-evaluation.json", rights_evidence_ref=rights.get("evidence_ref", "")),
        _stage("image_effects", f"{artifact_prefix}/video-{index + 1:02d}/visual-selection.json", visual_selection_hash,
               input_artifact_sha256=music_selection_hash, camera=visual.get("camera", ""),
               effect_profile=visual.get("effect_profile", video.get("effect", "")),
               base_image_sha256=visual.get("base_image_sha256", ""), effect_sha256=visual.get("effect_sha256", ""),
               visual_qa={"status": visual.get("status"), "independent_status": visual.get("independent_status", ""), "evaluator_id": visual.get("evaluator_id", ""),
                          "worker_id": visual.get("worker_id", ""), "candidate_sha256": visual.get("candidate_sha256", ""), "stage_artifact_sha256": visual_selection_hash, "evidence_ref": visual.get("evidence_ref", "")}),
        _stage("video", f"{artifact_prefix}/video-{index + 1:02d}/video.mp4", str(video.get("sha256", "")).lower(),
               input_artifact_sha256=visual_selection_hash, duration_seconds=video.get("duration_seconds"),
               publication="PRIVATE_ONLY", unique_track_hashes=track_hashes,
               release_evidence_ref=delivery.get("release_evidence_ref", "")),
    ]
    if not music_pass:
        stages[0]["status"] = "BLOCKED"
    if not visual_pass:
        stages[1]["status"] = "BLOCKED"
    # Recompute after status changes so the receipt is always self-consistent.
    for stage in stages:
        stage["receipt_sha256"] = _sha_payload({k: v for k, v in stage.items() if k != "receipt_sha256"})
    pillar_evidence = {}
    for pillar in ("feedback_loop", "agent_evals", "guardrails", "skill_enforcement"):
        record = pillars.get(pillar, {})
        pillar_evidence[pillar] = {"status": record.get("status", "BLOCKED"), "evidence_ref": record.get("evidence_ref", "")}
    return {
        "pipeline_id": f"{delivery.get('run_id', 'delivery')}:video-{index + 1:02d}",
        "cloud_run_id": str(delivery.get("run_id", "")), "execution": "CLOUD_ONLY", "publication": "PRIVATE_ONLY",
        "stages": stages, "pillar_evidence": pillar_evidence,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery-manifest", type=Path, required=True)
    parser.add_argument("--audio-evaluation", type=Path, required=True)
    parser.add_argument("--pillar-evidence", type=Path, required=True)
    parser.add_argument("--visual-evaluation-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--artifact-prefix", required=True)
    args = parser.parse_args()
    delivery = json.loads(args.delivery_manifest.read_text(encoding="utf-8"))
    if not isinstance(delivery.get("videos"), list) or len(delivery["videos"]) != 2:
        raise SystemExit("blocked: exactly two video delivery records are required")
    evaluation = json.loads(args.audio_evaluation.read_text(encoding="utf-8"))
    summary_path = args.pillar_evidence / "bundle-summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    pillars = {}
    for name in ("feedback_loop", "agent_evals", "guardrails", "skill_enforcement"):
        summary_record = summary.get("pillars", {}).get(name, {})
        guardrails_record = {}
        if name == "guardrails":
            path = args.pillar_evidence / "guardrails.json"
            guardrails_record = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        pillars[name] = {
            "status": summary_record.get("status", "BLOCKED") if summary.get("status") == "PASS" else "BLOCKED",
            "evidence_ref": f"{args.artifact_prefix}/pillars/{name}.json" if summary.get("status") == "PASS" else "",
            "rights_status": guardrails_record.get("rights_status"),
        }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    # Preserve the exact metadata bundle consumed by the gate as private
    # Actions evidence. No audio is copied or opened here.
    (args.output_dir / "audio-evaluation.json").write_text(
        json.dumps(evaluation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    results = []
    for index in range(len(delivery.get("videos", []))):
        path = args.output_dir / f"video-{index + 1:02d}.json"
        visual_path = args.visual_evaluation_dir / f"video-{index + 1:02d}.json"
        visual = json.loads(visual_path.read_text(encoding="utf-8")) if visual_path.is_file() else {}
        receipt = build_receipt(delivery, evaluation, pillars, index, args.artifact_prefix, visual)
        path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        results.append({"path": str(path), "pipeline_id": receipt["pipeline_id"]})
    print(json.dumps({"status": "RECEIPTS_ASSEMBLED", "receipts": results}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
