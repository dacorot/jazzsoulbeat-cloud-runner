#!/usr/bin/env python3
"""Report P0 input readiness without opening or processing media."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SHA40 = re.compile(r"^[0-9a-fA-F]{40}$")


def evaluate(agent_ref: str, allowlist_path: Path, continuity_eval: Path, audio_eval: Path,
             continuity_dir: Path, visual_dir: Path) -> dict:
    failures: list[str] = []
    if not SHA40.fullmatch(agent_ref):
        failures.append("agent_ref_not_immutable_sha")
    try:
        allowlist = json.loads(allowlist_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return {"status": "BLOCKED", "failures": [f"allowlist_unreadable:{type(exc).__name__}"]}
    if agent_ref not in allowlist.get("allowed_commits", []):
        failures.append("agent_ref_not_allowlisted")
    if agent_ref not in allowlist.get("cloud_validated_commits", []):
        failures.append("agent_ref_not_cloud_validated")
    required = {
        "continuity_evaluation": continuity_eval,
        "audio_evaluation": audio_eval,
        "continuity_video_01": continuity_dir / "video-01.json",
        "continuity_video_02": continuity_dir / "video-02.json",
        "visual_video_01": visual_dir / "video-01.json",
        "visual_video_02": visual_dir / "video-02.json",
    }
    for name, path in required.items():
        if not path.is_file():
            failures.append(f"{name}_missing")
    return {"status": "PASS" if not failures else "BLOCKED", "failures": sorted(set(failures))}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent-ref", required=True)
    parser.add_argument("--allowlist", type=Path, required=True)
    parser.add_argument("--continuity-evaluation", type=Path, required=True)
    parser.add_argument("--audio-evaluation", type=Path, required=True)
    parser.add_argument("--continuity-dir", type=Path, required=True)
    parser.add_argument("--visual-dir", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.agent_ref, args.allowlist, args.continuity_evaluation, args.audio_evaluation, args.continuity_dir, args.visual_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
