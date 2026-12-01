"""Promote only hash-bound, rights-eligible candidates into the private library."""
from __future__ import annotations

import json
import hashlib
from pathlib import Path

try:
    from scripts.path_refs import resolve_repo_ref
except ModuleNotFoundError:  # direct execution
    from path_refs import resolve_repo_ref

ROOT = Path(__file__).resolve().parents[1]
BASELINE_PATH = ROOT / "config/music_quality_baseline.json"

REQUIRED = ("title", "artist", "artifact", "artifact_sha256", "duration_seconds",
            "license_name", "source_url", "attribution")


def contract() -> dict:
    return {"id": "library_promotion_agent", "pdca": True,
            "requires_rights_decision": True, "deduplicates_by_hash": True,
            "private_library_only": True, "never_publish": True}


def _quality_gate(candidate: dict) -> list[str]:
    artifact = resolve_repo_ref(candidate.get("artifact", ""))
    expected_artifact_sha = str(candidate.get("artifact_sha256") or "").lower()
    if (not artifact.is_file() or artifact.is_symlink()
            or hashlib.sha256(artifact.read_bytes()).hexdigest() != expected_artifact_sha):
        return ["candidate_artifact_hash_mismatch"]
    try:
        baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["music_quality_baseline_unavailable"]
    receipt_path = candidate.get("quality_evaluation_receipt")
    if receipt_path:
        receipt_path = resolve_repo_ref(receipt_path)
    receipt = None
    if not receipt_path or not Path(str(receipt_path)).is_file():
        return ["independent_quality_evaluation_receipt_required"]
    try:
        receipt = json.loads(Path(str(receipt_path)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["independent_quality_evaluation_receipt_unreadable"]
    evidence = receipt.get("improvement_evidence")
    reasons = []
    if receipt.get("human_approval") is not False:
        reasons.append("human_music_approval_must_be_explicitly_false")
    if receipt.get("evaluator_id") != "music_quality_evaluator":
        reasons.append("independent_quality_evaluator_required")
    attestation = receipt.get("independence_attestation")
    if not isinstance(attestation, dict):
        reasons.append("independent_quality_attestation_required")
    else:
        worker_id = str(attestation.get("worker_id", "")).strip()
        evaluator_id = str(attestation.get("evaluator_id", receipt.get("evaluator_id", ""))).strip()
        if evaluator_id != receipt.get("evaluator_id"):
            reasons.append("quality_attestation_evaluator_mismatch")
        if not worker_id:
            reasons.append("quality_attestation_worker_missing")
        if worker_id and worker_id == evaluator_id:
            reasons.append("quality_evaluator_worker_identity_overlap")
        if attestation.get("authenticated") is not True:
            reasons.append("quality_evaluator_identity_not_authenticated")
        if attestation.get("audio_accessed") is not True:
            reasons.append("quality_evaluator_audio_access_not_attested")
        if attestation.get("cloud_runtime_attested") is not True:
            reasons.append("quality_evaluator_cloud_runtime_not_attested")
        if not str(attestation.get("analysis_ref", "")).strip():
            reasons.append("quality_evaluator_analysis_ref_missing")
    if receipt.get("decision") != baseline["required_state_for_new_song"]:
        reasons.append("music_quality_not_approved_improved")
    if receipt.get("baseline_sha256") != baseline["reference_sha256"]:
        reasons.append("music_quality_baseline_hash_mismatch")
    if receipt.get("candidate_sha256") != candidate.get("artifact_sha256"):
        reasons.append("music_quality_candidate_hash_mismatch")
    if receipt.get("criteria_sha256") != _baseline_hash():
        reasons.append("music_quality_criteria_hash_mismatch")
    if not isinstance(evidence, dict) or not evidence.get("evaluation_id"):
        reasons.append("music_quality_improvement_evidence_missing")
    dimensions = evidence.get("dimensions") if isinstance(evidence, dict) else None
    required = baseline.get("comparison_dimensions", [])
    if not isinstance(dimensions, dict):
        reasons.append("music_quality_dimensions_missing")
    else:
        for name in required:
            record = dimensions.get(name)
            if not isinstance(record, dict) or record.get("improved") is not True:
                reasons.append(f"music_quality_dimension_not_improved:{name}")
    return sorted(set(reasons))


def _baseline_hash() -> str:
    return hashlib.sha256(BASELINE_PATH.read_bytes()).hexdigest()


def promote(candidates: list[dict], existing: list[dict] | None = None) -> dict:
    existing = existing or []
    used_hashes = {str(row.get("artifact_sha256")) for row in existing if row.get("artifact_sha256")}
    used_sources = {str(row.get("source_url")) for row in existing if row.get("source_url")}
    approved, rejected = [], []
    for candidate in candidates:
        missing = [field for field in REQUIRED if not str(candidate.get(field, "")).strip()]
        if candidate.get("decision") != "ELIGIBLE_FOR_LIBRARY" or candidate.get("rights_verified") is not True:
            missing.append("rights_decision_not_eligible")
        if candidate.get("eligible_for_video_assembly") is not True:
            missing.append("assembly_eligibility_missing")
        missing.extend(_quality_gate(candidate))
        digest = str(candidate.get("artifact_sha256", ""))
        source = str(candidate.get("source_url", ""))
        if digest in used_hashes:
            missing.append("duplicate_artifact_hash")
        if source and source in used_sources:
            missing.append("duplicate_source_url")
        if missing:
            rejected.append({"title": candidate.get("title", ""),
                             "reasons": sorted(set(missing))})
            continue
        row = {field: candidate[field] for field in REQUIRED}
        row.update({"rights_verified": True, "eligible_for_video_assembly": True,
                    "publication": "DISABLED"})
        approved.append(row)
        used_hashes.add(digest)
        used_sources.add(source)
    return {"agent_id": "library_promotion_agent", "approved": approved,
            "rejected": rejected, "approved_seconds": round(sum(float(x["duration_seconds"]) for x in approved), 2),
            "publication": "DISABLED", "pdca_next_action": "Re-run after the next rights-audit batch."}


def promote_file(candidates_path: Path, library_path: Path, report_path: Path) -> dict:
    candidates = json.loads(candidates_path.read_text(encoding="utf-8"))
    existing = json.loads(library_path.read_text(encoding="utf-8")) if library_path.exists() else []
    result = promote(candidates, existing)
    merged = existing + result["approved"]
    library_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    library_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result
