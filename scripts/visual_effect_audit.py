#!/usr/bin/env python3
"""Hard gate for declared, executed and reviewable visual effects."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

if __package__ in (None, ""):
    from visual_media_evidence import SHA256, file_digest, media_evidence
else:
    from scripts.visual_media_evidence import SHA256, file_digest, media_evidence

ALLOWED = {
    "snow",
    "rain",
    "fog",
    "natural_wind",
}


def audit(video: Path, provenance: dict, effect_report: dict) -> dict:
    failures = []
    observed, media_failures = media_evidence(video, provenance.get("video_sha256"))
    failures.extend(media_failures)
    effects = provenance.get("effect_manifest", {}).get("effects", [])
    mask_status = provenance.get("effect_manifest", {}).get("mask_status", "")
    # A clean locked plate is safer than an unmasked effect. Effects are
    # optional; any declared effect still requires a verified scene mask.
    if not effects and mask_status != "no_verified_scene_masks_no_effects":
        failures.append("empty_effect_manifest_without_safe_status")
    if not isinstance(effects, list) or any(not isinstance(effect, str) or effect not in ALLOWED for effect in effects):
        failures.append("unapproved_effect_profile")
        effects = []
    if provenance.get("camera") != "locked":
        failures.append("camera_not_locked")
    if provenance.get("effect_manifest", {}).get("mask_required") is not True:
        failures.append("effect_mask_not_required")
    if effect_report.get("execution_status") != "RENDERED":
        failures.append("effects_not_executed")
    if not effects and effect_report.get("mask_status") != "no_verified_scene_masks_no_effects":
        failures.append("empty_effect_report_without_safe_status")
    if effect_report.get("video_sha256") != provenance.get("video_sha256"):
        failures.append("effect_report_video_hash_mismatch")
    image_digest = provenance.get("approved_image_sha256")
    if not isinstance(image_digest, str) or not SHA256.fullmatch(image_digest):
        failures.append("approved_image_digest_invalid")
    # A folder name or status string never proves a mask exists for this plate.
    bindings = effect_report.get("mask_bindings")
    mask_digests = []
    if effects:
        if (mask_status != "verified_scene_masks" or not isinstance(bindings, list)
                or len(bindings) != len(effects)):
            failures.append("effect_mask_bindings_missing")
        else:
            bound_effects = []
            for binding in bindings:
                if not isinstance(binding, dict):
                    failures.append("effect_mask_binding_invalid")
                    continue
                bound_effects.append(binding.get("effect"))
                digest = binding.get("mask_sha256")
                try:
                    path = Path(binding["mask_path"])
                    if not path.is_absolute():
                        path = video.parent / path
                    valid = (isinstance(digest, str) and SHA256.fullmatch(digest)
                             and binding.get("image_sha256") == image_digest
                             and path.stat().st_size > 0 and file_digest(path) == digest)
                except (KeyError, TypeError, OSError, ValueError):
                    valid = False
                if not valid:
                    failures.append("effect_mask_binding_invalid")
                mask_digests.append(digest)
            if sorted(map(str, bound_effects)) != sorted(effects):
                failures.append("effect_mask_binding_mismatch")
    # Require a separately attributed exact-render review. This validates the
    # receipt's binding, not the identity/authority of a reviewer; the protected
    # consumer must authenticate that authority before any delivery.
    review = effect_report.get("motion_review")
    review_ok = isinstance(review, dict)
    if review_ok:
        start, end = review.get("checked_start_seconds"), review.get("checked_end_seconds")
        reviewer, producer = review.get("reviewer"), effect_report.get("producer")
        review_ok = (
            review.get("status") == "PASS"
            and isinstance(reviewer, str) and bool(reviewer.strip())
            and isinstance(producer, str) and bool(producer.strip()) and reviewer != producer
            and review.get("video_sha256") == observed.get("video_sha256")
            and review.get("image_sha256") == image_digest
            and review.get("camera") == "locked"
            and review.get("mask_sha256") == mask_digests
            and review.get("occlusion_verified") is True
            and review.get("no_recognizable_short_loop") is True
            and isinstance(review.get("evidence_ref"), str) and bool(review["evidence_ref"].strip())
            and type(start) in (int, float) and type(end) in (int, float)
            and math.isfinite(start) and math.isfinite(end) and start == 0
            and end >= observed.get("duration_seconds", float("inf"))
        )
    if not review_ok:
        failures.append("independent_exact_render_motion_review_missing")
    return {
        "status": "PASS" if not failures else "FAIL",
        "failures": failures,
        "effects": effects,
        "effects_verified": not failures,
        "video_sha256": observed.get("video_sha256"),
        "verification_scope": "media_and_review_receipt_binding_not_review_authority",
        "auditors_required": ["supervisor", "coordinator", "visual_director", "quality_auditor"],
        "publication": "DISABLED",
    }


def record_feedback(path: Path | None, result: dict) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    features = {
        "mask_verified": bool(result.get("effects_verified")),
        "effect_region_pass": not any("mask" in item or "effect" in item for item in result.get("failures", [])),
        "camera_locked": "camera_not_locked" not in result.get("failures", []),
        "no_full_frame_overlay": "full_frame_overlay" not in result.get("failures", []),
        "short_proof_pass": result.get("status") == "PASS",
        "human_review_pass": False,
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"features": features, "label": None,
                                  "video_sha256": result.get("video_sha256"),
                                  "scope": "contract_diagnostic_not_independent_training_label",
                                 "reason": ";".join(result.get("failures", [])) or "visual_audit_pass"}, ensure_ascii=False) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, required=True)
    parser.add_argument("--effect-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--feedback", type=Path, default=None)
    args = parser.parse_args()
    provenance = json.loads(args.provenance.read_text(encoding="utf-8"))
    effect_report = json.loads(args.effect_report.read_text(encoding="utf-8"))
    result = audit(args.video, provenance, effect_report)
    record_feedback(args.feedback, result)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
