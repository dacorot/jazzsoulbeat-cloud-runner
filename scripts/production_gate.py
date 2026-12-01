#!/usr/bin/env python3
"""Final pre-assembly gate for an original track.

Technical QA and creative approval are necessary but not sufficient. This
gate requires the immutable artifact hash, an explicit rights record and the
hash-bound human ledger to agree before any video assembly is allowed. The
technical report remains a pending report; human decisions are not inferred
from or written into it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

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
from continuity_manifest import validate_manifest


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def evaluate(report_path: Path, ledger_path: Path, request_id: str,
             continuity_manifest_path: Path | None = None) -> dict:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    request = ledger.get("requests", {}).get(request_id)
    reasons = []
    artifact = Path(report.get("file", ""))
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
    if report.get("status") not in {"generated_audio_needs_human_review", "PASS_TECHNICAL_AUDIO_ONLY"}:
        reasons.append("report_not_a_verified_pending_audio_candidate")
    if not request or request.get("creative_approval") is not True:
        reasons.append("ledger_creative_approval_missing")
    if not request or request.get("rights_verified") is not True:
        reasons.append("ledger_rights_verification_missing")
    if not request or request.get("eligible_for_video_assembly") is not True:
        reasons.append("ledger_assembly_eligibility_missing")
    if request and request.get("youtube_upload") not in {"NOT_AUTHORIZED", "PRIVATE_ONLY_AUTHORIZED"}:
        reasons.append("unsafe_publication_state")
    if continuity_manifest_path is None:
        reasons.append("continuity_manifest_missing")
    else:
        valid, manifest_reasons = validate_manifest(continuity_manifest_path, artifact_path=artifact)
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
