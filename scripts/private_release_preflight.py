#!/usr/bin/env python3
"""Validate a two-video manifest before private persistence.

This reads metadata only. It never opens, decodes or renders media. A technical
render is not a releasable private artifact until visual QA and the active
duration/uniqueness contract are evidenced.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


SHA256 = re.compile(r"^[0-9a-f]{64}$")


def validate(manifest_path: Path, contract_path: Path) -> dict:
    failures: list[str] = []
    try:
        manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
        contract = json.loads(Path(contract_path).read_text(encoding="utf-8"))
        urgent = contract["urgent_private_milestone"]
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return {"status": "BLOCKED", "failures": [f"manifest_or_contract_unreadable:{type(exc).__name__}"]}

    if manifest.get("publication") != "NOT_PUBLISHED":
        failures.append("publication_boundary_invalid")
    if manifest.get("scene_effects_validated") is not True:
        failures.append("visual_qa_not_validated")
    visual = manifest.get("visual_qa_evidence")
    if not isinstance(visual, dict) or visual.get("status") != "PASS":
        failures.append("visual_qa_evidence_missing")
    else:
        if not SHA256.fullmatch(str(visual.get("sha256", "")).lower()):
            failures.append("visual_qa_evidence_hash_missing")
        if not str(visual.get("evidence_ref", "")).strip():
            failures.append("visual_qa_evidence_ref_missing")
    owner = manifest.get("owner_release_approval")
    if not isinstance(owner, dict) or owner.get("status") != "APPROVED":
        failures.append("owner_release_approval_missing")
    else:
        if not SHA256.fullmatch(str(owner.get("approval_sha256", "")).lower()):
            failures.append("owner_release_approval_hash_missing")
        if not str(owner.get("evidence_ref", "")).strip():
            failures.append("owner_release_approval_ref_missing")

    videos = manifest.get("videos")
    if not isinstance(videos, list) or len(videos) != int(urgent["video_count"]):
        failures.append("exactly_two_video_manifests_required")
        videos = videos if isinstance(videos, list) else []
    hashes: list[str] = []
    tracks: list[str] = []
    for index, video in enumerate(videos):
        prefix = f"video_{index + 1}"
        if not isinstance(video, dict):
            failures.append(f"{prefix}_not_object")
            continue
        digest = str(video.get("sha256", "")).lower()
        if not SHA256.fullmatch(digest):
            failures.append(f"{prefix}_sha256_invalid")
        else:
            hashes.append(digest)
        try:
            seconds = float(video["duration_seconds"])
        except (KeyError, TypeError, ValueError):
            failures.append(f"{prefix}_duration_missing")
        else:
            if not float(urgent["min_duration_seconds"]) <= seconds <= float(urgent["max_duration_seconds"]):
                failures.append(f"{prefix}_duration_out_of_contract")
        track_hashes = video.get("track_hashes")
        if not isinstance(track_hashes, list) or not track_hashes:
            failures.append(f"{prefix}_track_hashes_missing")
        else:
            for track_hash in track_hashes:
                normalized = str(track_hash).lower()
                if not SHA256.fullmatch(normalized):
                    failures.append(f"{prefix}_track_hash_invalid")
                else:
                    tracks.append(normalized)
    if len(hashes) != len(set(hashes)):
        failures.append("duplicate_video_hash")
    if len(tracks) != len(set(tracks)):
        failures.append("track_repetition_between_videos")
    return {
        "status": "PASS" if not failures else "BLOCKED",
        "manifest_sha256": hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest()
        if Path(manifest_path).is_file() else "",
        "video_hashes": hashes,
        "failures": sorted(set(failures)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--contract", type=Path, required=True)
    args = parser.parse_args()
    result = validate(args.manifest, args.contract)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
