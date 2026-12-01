#!/usr/bin/env python3
"""Final pre-assembly gate for an original track.

Technical QA and automatic creative approval are necessary but not sufficient.
This gate requires the immutable artifact hash, an independent quality receipt,
an explicit rights record and the hash-bound ledger to agree before assembly.
Human music approval is never inferred or accepted.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

try:
    from scripts.library_promotion_agent import _quality_gate
    from scripts.path_refs import resolve_repo_ref
except ModuleNotFoundError:  # Direct CLI execution from the repository root.
    from library_promotion_agent import _quality_gate
    from path_refs import resolve_repo_ref

def _agent_root() -> Path:
    candidates = []
    if os.environ.get("JSB_AGENT_ROOT"):
        candidates.append(Path(os.environ["JSB_AGENT_ROOT"]))
    candidates.extend((
        Path.cwd() / "agent",
        Path(__file__).resolve().parents[1] / "agent",
        Path(__file__).resolve().parents[2] / "jazzsoulbeat-agent-master",
    ))
    for candidate in candidates:
        if (candidate / "continuity_manifest.py").is_file():
            return candidate.resolve()
    raise ImportError("continuity_manifest_unavailable: set JSB_AGENT_ROOT to the agent checkout")

AGENT_ROOT = _agent_root()
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def has_separate_rights_evidence(request: dict) -> bool:
    return any(
        isinstance(event, dict)
        and event.get("type") == "rights_review"
        and event.get("decision") == "verify"
        and str(event.get("evidence_url", "")).startswith("https://")
        and str(event.get("notes", "")).strip()
        for event in request.get("events", [])
    )


def evaluate(report_path: Path, ledger_path: Path, request_id: str,
             continuity_manifest_path: Path | None = None) -> dict:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    request = ledger.get("requests", {}).get(request_id)
    reasons = []
    try:
        artifact = resolve_repo_ref(report.get("file", ""))
    except ValueError:
        artifact = Path("__invalid_artifact_reference__")
        reasons.append("artifact_reference_invalid")
    if not request:
        reasons.append("review_request_not_found")
    if not artifact.is_file():
        reasons.append("artifact_missing")
    current_hash = sha256(artifact) if artifact.is_file() else None
    expected_hash = request.get("artifact_sha256") if request else None
    if current_hash != expected_hash:
        reasons.append("artifact_hash_mismatch")
    if report.get("sha256") and report["sha256"] != current_hash:
        reasons.append("report_hash_mismatch")
    if report.get("status") not in {"generated_audio_pending_agent_evaluation", "PENDING_AGENT_MUSICAL_EVALUATION", "PASS_TECHNICAL_AUDIO_ONLY"}:
        reasons.append("report_not_a_verified_pending_audio_candidate")
    if not request or request.get("quality_approval") is not True:
        reasons.append("ledger_automatic_quality_approval_missing")
    else:
        quality_reasons = _quality_gate(request)
        reasons.extend("quality:" + reason for reason in quality_reasons)
    if not request or request.get("rights_verified") is not True:
        reasons.append("ledger_rights_verification_missing")
    elif not has_separate_rights_evidence(request):
        reasons.append("separate_rights_evidence_missing")
    if not request or request.get("eligible_for_video_assembly") is not True:
        reasons.append("ledger_assembly_eligibility_missing")
    if request and request.get("youtube_upload") not in {"NOT_AUTHORIZED", "PRIVATE_ONLY_AUTHORIZED"}:
        reasons.append("unsafe_publication_state")
    if continuity_manifest_path is None:
        reasons.append("continuity_manifest_missing")
    else:
        try:
            from continuity_manifest import validate_manifest
            valid, manifest_reasons = validate_manifest(continuity_manifest_path, artifact_path=artifact)
        except Exception as exc:  # noqa: BLE001 - the gate must report BLOCKED as JSON
            valid, manifest_reasons = False, [f"manifest_unreadable:{type(exc).__name__}"]
        if not valid:
            reasons.extend("continuity:" + reason for reason in manifest_reasons)
    return {
        "status": "ELIGIBLE_FOR_VIDEO_ASSEMBLY" if not reasons else "BLOCKED",
        "request_id": request_id,
        "artifact": str(artifact),
        "artifact_sha256": current_hash,
        "reasons": reasons,
        "youtube_publication": "DISABLED",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--request-id", required=True)
    parser.add_argument("--continuity-manifest", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.report, args.ledger, args.request_id, args.continuity_manifest)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "ELIGIBLE_FOR_VIDEO_ASSEMBLY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
