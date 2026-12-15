#!/usr/bin/env python3
"""Fail-closed validation for two independent audio-evaluation receipts.

This module validates evidence only. It never listens to or modifies audio and
never creates an approval. A producer cannot satisfy the gate by copying its
own report because evaluator, worker, peer and adjudicator identities must be
distinct and every receipt is bound to the same candidate, baseline and rubric.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha(value: object) -> str:
    return str(value or "").lower()


def validate(bundle_path: Path, baseline_path: Path) -> dict:
    failures: list[str] = []
    try:
        bundle = json.loads(Path(bundle_path).read_text(encoding="utf-8"))
        baseline = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        return {"status": "BLOCKED", "failures": [f"evidence_unreadable:{type(exc).__name__}"]}

    candidate = _sha(bundle.get("candidate_sha256"))
    baseline_sha = _sha(bundle.get("baseline_sha256"))
    criteria_sha = _sha(bundle.get("criteria_sha256"))
    if not SHA256.fullmatch(candidate):
        failures.append("candidate_sha256_invalid")
    if baseline_sha != _sha(baseline.get("reference_sha256")):
        failures.append("baseline_hash_mismatch")
    if criteria_sha != _digest(Path(baseline_path)):
        failures.append("criteria_hash_mismatch")
    if bundle.get("human_approval") is not False:
        failures.append("human_music_approval_must_be_explicitly_false")
    improvement = bundle.get("improvement_evidence")
    dimensions = improvement.get("dimensions") if isinstance(improvement, dict) else None
    if not isinstance(improvement, dict) or not str(improvement.get("evaluation_id", "")).strip():
        failures.append("strict_improvement_evidence_missing")
    required_dimensions = baseline.get("comparison_dimensions", [])
    if not isinstance(dimensions, dict):
        failures.append("strict_improvement_dimensions_missing")
    else:
        for dimension in required_dimensions:
            record = dimensions.get(dimension)
            if not isinstance(record, dict) or record.get("improved") is not True:
                failures.append(f"strict_improvement_dimension_not_proven:{dimension}")

    evaluations = bundle.get("evaluations")
    if not isinstance(evaluations, list) or len(evaluations) != 2:
        failures.append("exactly_two_evaluations_required")
        evaluations = evaluations if isinstance(evaluations, list) else []
    evaluator_ids = []
    worker_ids = []
    for index, evaluation in enumerate(evaluations):
        prefix = f"evaluation_{index + 1}"
        if not isinstance(evaluation, dict):
            failures.append(f"{prefix}_not_object")
            continue
        evaluator_id = str(evaluation.get("evaluator_id", "")).strip()
        worker_id = str(evaluation.get("worker_id", "")).strip()
        evaluator_ids.append(evaluator_id)
        worker_ids.append(worker_id)
        if not evaluator_id:
            failures.append(f"{prefix}_evaluator_id_missing")
        if not worker_id:
            failures.append(f"{prefix}_worker_id_missing")
        if evaluation.get("audio_capable") is not True:
            failures.append(f"{prefix}_audio_capability_unverified")
        if evaluation.get("authenticated") is not True:
            failures.append(f"{prefix}_identity_not_authenticated")
        if evaluation.get("audio_accessed") is not True:
            failures.append(f"{prefix}_audio_access_not_attested")
        if evaluation.get("cloud_runtime_attested") is not True:
            failures.append(f"{prefix}_cloud_runtime_not_attested")
        if not str(evaluation.get("source_run_id", "")).strip():
            failures.append(f"{prefix}_source_run_id_missing")
        if evaluation.get("audio_access_method") not in {"cloud_audio_reader", "ffmpeg_cloud_reader"}:
            failures.append(f"{prefix}_audio_access_method_invalid")
        if not str(evaluation.get("analysis_ref", "")).strip():
            failures.append(f"{prefix}_analysis_ref_missing")
        if not SHA256.fullmatch(_sha(evaluation.get("skill_attestation_sha256"))):
            failures.append(f"{prefix}_skill_attestation_missing")
        if not SHA256.fullmatch(_sha(evaluation.get("technical_qc_sha256"))):
            failures.append(f"{prefix}_technical_qc_binding_missing")
        if not isinstance(evaluation.get("criterion_scores"), dict) or not evaluation.get("criterion_scores"):
            failures.append(f"{prefix}_criterion_scores_missing")
        if not isinstance(evaluation.get("critical_failures"), list):
            failures.append(f"{prefix}_critical_failures_missing")
        if not isinstance(evaluation.get("evidence_refs"), list) or not all(
                str(ref).strip() for ref in evaluation.get("evidence_refs", [])):
            failures.append(f"{prefix}_evidence_refs_missing")
        if not str(evaluation.get("receipt_ref", "")).strip():
            failures.append(f"{prefix}_receipt_ref_missing")
        if _sha(evaluation.get("candidate_sha256")) != candidate:
            failures.append(f"{prefix}_candidate_hash_mismatch")
        if _sha(evaluation.get("baseline_sha256")) != baseline_sha:
            failures.append(f"{prefix}_baseline_hash_mismatch")
        if _sha(evaluation.get("criteria_sha256")) != criteria_sha:
            failures.append(f"{prefix}_criteria_hash_mismatch")
        if evaluation.get("decision") != "PASS":
            failures.append(f"{prefix}_not_pass")
        if evaluation.get("critical_failure") is not False:
            failures.append(f"{prefix}_critical_failure_not_cleared")
        if not SHA256.fullmatch(_sha(evaluation.get("receipt_sha256"))):
            failures.append(f"{prefix}_receipt_hash_missing")
    if len(evaluator_ids) != len(set(evaluator_ids)):
        failures.append("duplicate_evaluator_identity")
    if len(worker_ids) != len(set(worker_ids)):
        failures.append("duplicate_worker_identity")
    if set(evaluator_ids) & set(worker_ids):
        failures.append("evaluator_worker_identity_overlap")

    peer = bundle.get("peer_review")
    peer_id = ""
    if not isinstance(peer, dict) or peer.get("status") != "PASS":
        failures.append("peer_review_not_pass")
    else:
        peer_id = str(peer.get("reviewer_id", "")).strip()
        if not peer_id or peer_id in set(evaluator_ids) | set(worker_ids):
            failures.append("peer_reviewer_not_independent")
        if peer.get("authenticated") is not True:
            failures.append("peer_reviewer_not_authenticated")
        if _sha(peer.get("candidate_sha256")) != candidate:
            failures.append("peer_candidate_hash_mismatch")
        if _sha(peer.get("criteria_sha256")) != criteria_sha:
            failures.append("peer_criteria_hash_mismatch")

    adjudication = bundle.get("adjudication")
    adjudicator = ""
    if not isinstance(adjudication, dict) or adjudication.get("decision") != "APPROVED_IMPROVED":
        failures.append("adjudication_not_approved_improved")
    else:
        adjudicator = str(adjudication.get("adjudicator_id", "")).strip()
        if not adjudicator or adjudicator in set(evaluator_ids) | set(worker_ids):
            failures.append("adjudicator_not_independent")
        if adjudication.get("authenticated") is not True:
            failures.append("adjudicator_not_authenticated")
        if adjudication.get("critical_failure_veto") is not False:
            failures.append("critical_failure_veto_not_cleared")
        if _sha(adjudication.get("candidate_sha256")) != candidate:
            failures.append("adjudication_candidate_hash_mismatch")
        if _sha(adjudication.get("baseline_sha256")) != baseline_sha:
            failures.append("adjudication_baseline_hash_mismatch")
        if _sha(adjudication.get("criteria_sha256")) != criteria_sha:
            failures.append("adjudication_criteria_hash_mismatch")
    if peer_id and adjudicator and peer_id == adjudicator:
        failures.append("peer_adjudicator_identity_overlap")

    return {
        "status": "PASS" if not failures else "BLOCKED",
        "candidate_sha256": candidate,
        "baseline_sha256": baseline_sha,
        "criteria_sha256": criteria_sha,
        "evaluator_ids": evaluator_ids,
        "worker_ids": worker_ids,
        "failures": sorted(set(failures)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    args = parser.parse_args()
    result = validate(args.bundle, args.baseline)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
