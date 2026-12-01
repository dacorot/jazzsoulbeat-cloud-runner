#!/usr/bin/env python3
"""Read-only readiness audit for the one-video launch contract.

This audit does not decode, render, upload or approve media.  It keeps the
first-video launch gate separate from the final two-video capacity contract.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

try:
    from scripts.library_promotion_agent import _quality_gate
    from scripts.path_refs import resolve_repo_ref
except ModuleNotFoundError:  # direct execution
    from library_promotion_agent import _quality_gate
    from path_refs import resolve_repo_ref


def audit(root: Path, agent_root: Path | None = None) -> dict:
    root = Path(root).resolve()
    contract = json.loads((root / "config/active_contract.json").read_text(encoding="utf-8"))
    launch = contract["launch_private_video"]
    ledger_path = root / "music-production/approval_ledger.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.is_file() else {"requests": {}}
    approved = []
    hashes = set()
    for request in ledger.get("requests", {}).values():
        if request.get("artifact_kind") != "audio":
            continue
        if not all(request.get(field) is True for field in (
                "quality_approval", "rights_verified", "eligible_for_video_assembly")):
            continue
        if _quality_gate(request):
            continue
        digest = str(request.get("artifact_sha256") or "")
        artifact = resolve_repo_ref(request.get("artifact", ""))
        if (not re.fullmatch(r"[0-9a-f]{64}", digest)
                or digest in hashes or not artifact.is_file()):
            continue
        hashes.add(digest)
        approved.append(request)
    approved_seconds = sum(float(row.get("duration_seconds") or row.get("technical_duration_seconds") or 0)
                          for row in approved)
    agent = (Path(agent_root).resolve() if agent_root else root.parent / "jazzsoulbeat-agent-master")
    scenes = sorted((agent / "assets/visual-agents/autumn_coffeehouse/motion-v2").glob("scene-*.mp4"))
    effects = [agent / "assets/visual-agents/jazz_soul_beat_motion/rain.mp4",
               agent / "assets/visual-agents/jazz_soul_beat_motion/steam.mp4"]
    visual_reviews = []
    review_dir = root / "music-production/visual-review"
    for review_path in sorted(review_dir.glob("*.review.json")) if review_dir.is_dir() else []:
        try:
            visual_reviews.append(json.loads(review_path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    visual_approval = any(
        review.get("status") == "CREATIVE_APPROVED_PRIVATE_ASSEMBLY"
        and review.get("creative_approval") is True
        and review.get("publication") == "DISABLED"
        and review.get("youtube_upload") == "NOT_AUTHORIZED"
        for review in visual_reviews
    )
    required_seconds = float(launch["min_duration_seconds"])
    checks = {
        "approved_audio_capacity": approved_seconds >= required_seconds,
        "approved_audio_hashes": bool(approved),
        "distinct_scenes": len(scenes) >= int(launch["minimum_scenes_per_video"]),
        "validated_effect_assets_present": all(path.is_file() for path in effects),
        "visual_approval_evidence": visual_approval,
        "private_only": contract.get("publication") == "DISABLED" and launch.get("publication") == "PRIVATE_ONLY",
    }
    return {
        "audit": "launch_private_video",
        "status": "PASS" if all(checks.values()) else "BLOCKED",
        "checks": checks,
        "approved_unique_tracks": len(approved),
        "approved_seconds": round(approved_seconds, 2),
        "required_seconds": required_seconds,
        "scene_count": len(scenes),
        "required_scene_count": int(launch["minimum_scenes_per_video"]),
        "visual_review_count": len(visual_reviews),
        "final_two_video_milestone_unchanged": contract["urgent_private_milestone"]["video_count"] == 2,
        "publication": "DISABLED",
    }


if __name__ == "__main__":
    result = audit(Path.cwd())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["status"] == "PASS" else 2)
