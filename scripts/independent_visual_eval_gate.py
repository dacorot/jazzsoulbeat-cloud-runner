#!/usr/bin/env python3
"""Validate independent cloud visual/effect evaluation evidence only."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _cloud_ref(value: object) -> bool:
    return str(value or "").strip().lower().startswith(("gs://", "s3://", "actions://"))


def _digest(value: object) -> str:
    return str(value or "").lower()


def _receipt_hash(bundle: dict) -> str:
    payload = dict(bundle)
    payload.pop("receipt_sha256", None)
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate(path: Path) -> dict:
    try:
        bundle = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        return {"status": "BLOCKED", "failures": [f"evidence_unreadable:{type(exc).__name__}"]}
    failures = []
    for field in ("candidate_sha256", "base_image_sha256", "effect_sha256"):
        if not SHA256.fullmatch(_digest(bundle.get(field))):
            failures.append(f"{field}_invalid")
    evaluator = str(bundle.get("evaluator_id", "")).strip()
    worker = str(bundle.get("worker_id", "")).strip()
    if not evaluator:
        failures.append("evaluator_id_missing")
    if not worker:
        failures.append("worker_id_missing")
    if evaluator and worker and evaluator == worker:
        failures.append("evaluator_worker_identity_overlap")
    for field in ("authenticated", "cloud_runtime_attested", "camera_locked", "localized_effect_verified", "forbidden_effects_absent"):
        if bundle.get(field) is not True:
            failures.append(f"{field}_not_attested")
    if bundle.get("decision") != "PASS":
        failures.append("visual_decision_not_pass")
    if not _cloud_ref(bundle.get("evidence_ref")):
        failures.append("visual_evidence_ref_not_cloud")
    if _digest(bundle.get("receipt_sha256")) != _receipt_hash(bundle):
        failures.append("receipt_hash_mismatch")
    return {"status": "PASS" if not failures else "BLOCKED", "failures": sorted(set(failures)), "evaluator_id": evaluator, "worker_id": worker}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    result = validate(args.bundle)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
