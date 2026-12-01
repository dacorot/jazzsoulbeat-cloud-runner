#!/usr/bin/env python3
"""Read-only readiness audit for the urgent two-video private milestone."""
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


def audit(root: Path) -> dict:
    root = Path(root).resolve()
    contract = json.loads((root / "config/active_contract.json").read_text(encoding="utf-8"))
    milestone = contract["urgent_private_milestone"]
    ledger_path = root / "music-production/approval_ledger.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.is_file() else {"requests": {}}
    approved = []
    hashes = set()
    for request in ledger.get("requests", {}).values():
        if request.get("artifact_kind") != "audio":
            continue
        if not all(request.get(field) is True for field in ("quality_approval", "rights_verified", "eligible_for_video_assembly")):
            continue
        if _quality_gate(request):
            continue
        digest = request.get("artifact_sha256")
        artifact = resolve_repo_ref(request.get("artifact", ""))
        if (not re.fullmatch(r"[0-9a-f]{64}", str(digest or ""))
                or digest in hashes or not artifact.is_file()):
            continue
        hashes.add(digest)
        approved.append(request)
    required_seconds = float(milestone["video_count"] * milestone["min_duration_seconds"])
    approved_seconds = sum(float(row.get("duration_seconds") or row.get("technical_duration_seconds") or 0) for row in approved)
    agent_root = root.parent / "jazzsoulbeat-agent-master"
    scenes = sorted((agent_root / "assets/visual-agents/autumn_coffeehouse/motion-v2").glob("scene-*.mp4"))
    effects = [agent_root / "assets/visual-agents/jazz_soul_beat_motion/rain.mp4",
               agent_root / "assets/visual-agents/jazz_soul_beat_motion/steam.mp4"]
    minimum_scenes_per_video = int(contract.get("visuals", {}).get("minimum_scenes_per_video", 8))
    required_scene_count = int(milestone["video_count"]) * minimum_scenes_per_video
    checks = {
        "approved_audio_capacity": approved_seconds >= required_seconds,
        "approved_audio_hashes": len(approved) >= 2,
        "distinct_scenes": len(scenes) >= required_scene_count,
        "validated_effect_assets_present": all(path.is_file() for path in effects),
        "private_only": contract.get("publication") == "DISABLED" and milestone.get("publication") == "PRIVATE_ONLY",
    }
    return {
        "audit": "urgent_private_milestone",
        "status": "PASS" if all(checks.values()) else "BLOCKED",
        "checks": checks,
        "approved_unique_tracks": len(approved),
        "approved_seconds": round(approved_seconds, 2),
        "required_seconds": required_seconds,
        "scene_count": len(scenes),
        "required_scene_count": required_scene_count,
        "effect_assets": [str(path) for path in effects if path.is_file()],
        "publication": "DISABLED",
    }
