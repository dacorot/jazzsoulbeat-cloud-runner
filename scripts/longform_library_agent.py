#!/usr/bin/env python3
"""Check whether the approved audio library can support a 2–3 hour video."""
from __future__ import annotations

import argparse
import re
import json
import subprocess
from pathlib import Path

try:
    from scripts.library_promotion_agent import _quality_gate
    from scripts.path_refs import resolve_repo_ref
except ModuleNotFoundError:  # direct execution
    from library_promotion_agent import _quality_gate
    from path_refs import resolve_repo_ref


ROOT = Path(__file__).resolve().parents[1]
ACTIVE_CONTRACT = ROOT / "config/active_contract.json"
try:
    _AUDIO_CONTRACT = json.loads(ACTIVE_CONTRACT.read_text(encoding="utf-8"))["audio"]
    TARGET_SECONDS = int(_AUDIO_CONTRACT["minimum_approved_seconds"])
    MIN_UNIQUE_TRACKS = int(_AUDIO_CONTRACT["minimum_unique_tracks"])
except (OSError, ValueError, TypeError, KeyError):
    # Keep import diagnostics deterministic; readiness will report the blocked
    # contract rather than silently falling back to a weaker threshold.
    TARGET_SECONDS = 0
    MIN_UNIQUE_TRACKS = 0
MAX_TARGET_SECONDS = 43200


def media_duration(path: str) -> float:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", path],
            check=True, capture_output=True, text=True, timeout=30,
        )
        return float(result.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0.0


def plan(ledger: dict, target_seconds: int = TARGET_SECONDS) -> dict:
    if TARGET_SECONDS <= 0 or MIN_UNIQUE_TRACKS <= 0:
        raise ValueError("active_audio_contract_unavailable")
    if not TARGET_SECONDS <= target_seconds <= MAX_TARGET_SECONDS:
        raise ValueError("longform_target_must_be_between_10_and_12_hours")
    approved = []
    seen = set()
    for request_id, request in ledger.get("requests", {}).items():
        if request.get("artifact_kind") != "audio":
            continue
        if not all(request.get(field) is True for field in (
                "quality_approval", "rights_verified", "eligible_for_video_assembly")):
            continue
        if _quality_gate(request):
            continue
        artifact = str(resolve_repo_ref(request.get("artifact", "")))
        digest = str(request.get("artifact_sha256") or "")
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            continue
        if digest in seen:
            continue
        seen.add(digest)
        duration = request.get("duration_seconds")
        if duration is None:
            duration = request.get("technical_duration_seconds", 0)
        if not duration and resolve_repo_ref(artifact).is_file():
            duration = media_duration(artifact)
        approved.append({"request_id": request_id, "artifact": artifact,
                         "artifact_sha256": digest, "duration_seconds": float(duration or 0)})
    approved.sort(key=lambda row: row["request_id"])
    total = sum(row["duration_seconds"] for row in approved)
    unique_track_count = len(approved)
    missing = max(0.0, target_seconds - total)
    missing_tracks = max(0, MIN_UNIQUE_TRACKS - unique_track_count)
    ready = missing == 0 and missing_tracks == 0
    return {
        "agent_id": "longform_library_agent",
        "target_seconds": target_seconds,
        "approved_unique_tracks": len(approved),
        "minimum_unique_tracks": MIN_UNIQUE_TRACKS,
        "missing_unique_tracks": missing_tracks,
        "approved_seconds": round(total, 2),
        "missing_seconds": round(missing, 2),
        "status": "READY_FOR_LONGFORM_ASSEMBLY" if ready else "BLOCKED_NEEDS_MORE_APPROVED_TRACKS",
        "tracks": approved,
        "no_track_repetition": True,
        "publication": "DISABLED"
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-seconds", type=int, default=TARGET_SECONDS,
                        help="Approved unique-audio target in the 10–12 hour range (36000–43200 seconds).")
    args = parser.parse_args()
    result = plan(json.loads(args.ledger.read_text(encoding="utf-8")), args.target_seconds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "READY_FOR_LONGFORM_ASSEMBLY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
