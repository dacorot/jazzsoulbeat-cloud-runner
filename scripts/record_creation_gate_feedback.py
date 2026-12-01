#!/usr/bin/env python3
"""Turn creation-gate results into a hash-bound feedback record."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

CORRECTION_BY_PREFIX = {
    "music_": "regenerate_music_candidate_and_repeat_independent_audio_evaluation",
    "image_effects_": "repair_visual_effect_receipt_and_repeat_independent_visual_evaluation",
    "base_image_": "replace_or_revalidate_approved_base_image",
    "effect_": "replace_or_revalidate_effect_asset",
    "video_": "rebuild_video_with_finite_audio_and_unique_tracks",
    "pillar_not_pass": "repair_pillar_evidence_and_run_non_regression_suite",
    "pillar_evidence_ref": "persist_pillar_evidence_in_private_cloud_artifact",
}


def _correction_plan(defects: list[str]) -> list[str]:
    plan = []
    for defect in defects:
        action = next((value for prefix, value in CORRECTION_BY_PREFIX.items() if defect.startswith(prefix)), "inspect_gate_failure_and_apply_root_cause_correction")
        if action not in plan:
            plan.append(action)
    return plan


def record(gate_paths: list[Path], output: Path) -> dict:
    results = [json.loads(path.read_text(encoding="utf-8")) for path in gate_paths]
    defects = sorted({failure for result in results for failure in result.get("failures", [])})
    status = "PASS" if results and not defects and all(result.get("status") == "PASS" for result in results) else "BLOCKED"
    payload = {
        "cycle_type": "creation_pipeline",
        "observations": [f"Evaluated {len(results)} per-video creation gate result(s)."],
        "defects": defects,
        "corrections_applied": [],
        "correction_plan": _correction_plan(defects),
        "regression_status": status if status == "PASS" else "BLOCKED_PENDING_CORRECTION",
        "next_action": "Apply the root-cause correction, rerun the cloud gate, and retain the new receipt hashes." if defects else "Continue with the next authorized cloud production cycle.",
        "gate_result_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in gate_paths},
        "status": status,
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = record(args.gate, args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
