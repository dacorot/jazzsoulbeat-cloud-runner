#!/usr/bin/env python3
"""Build two private two-hour videos from hash-bound approved audio.

This is an operational delivery builder, not an approval agent. It consumes only
ledger entries already marked eligible for video assembly, uses distinct tracks
between the two videos, and requires both a scene and an effect asset.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import argparse
import os
import sys
from pathlib import Path

from scripts.audio_mix import build_crossfaded_audio

def _agent_root() -> Path:
    candidates = []
    if os.environ.get("JSB_AGENT_ROOT"):
        candidates.append(Path(os.environ["JSB_AGENT_ROOT"]))
    candidates.extend((Path.cwd() / "agent", Path(__file__).resolve().parents[1] / "agent",
                       Path(__file__).resolve().parents[2] / "jazzsoulbeat-agent-master"))
    for candidate in candidates:
        if (candidate / "continuity_manifest.py").is_file():
            return candidate.resolve()
    raise ImportError("continuity_manifest_unavailable: set JSB_AGENT_ROOT to the agent checkout")

AGENT_ROOT = _agent_root()
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))
from continuity_manifest import attach_artifact, validate_manifest, write_manifest


ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "music-production/approval_ledger.json"
OUT = ROOT / "music-production/generated/two-video-delivery-2026-11-23"
LEARNING_LOG = ROOT / "music-production/learning/production_cycles.jsonl"
AGENT = AGENT_ROOT
TARGET = 7200.0
SCENES = sorted((AGENT / "assets/visual-agents/autumn_coffeehouse/motion-v2").glob("scene-*.mp4"))
EFFECTS = [
    AGENT / "assets/visual-agents/jazz_soul_beat_motion/rain.mp4",
    AGENT / "assets/visual-agents/jazz_soul_beat_motion/steam.mp4",
]


def duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def choose(rows: list[dict], start: int) -> tuple[list[dict], int]:
    picked, total, cursor = [], 0.0, start
    while total < TARGET:
        if cursor >= len(rows):
            raise RuntimeError("not_enough_non_repeating_approved_audio")
        row = rows[cursor]
        path = Path(row["artifact"])
        if not path.is_file():
            cursor += 1
            continue
        picked.append(row)
        total += float(row.get("duration_seconds") or 0)
        cursor += 1
    return picked, cursor


def render(index: int, tracks: list[dict], scene: Path, effect: Path,
           continuity_manifest: Path) -> dict:
    manifest = json.loads(Path(continuity_manifest).read_text(encoding="utf-8"))
    valid, reasons = validate_manifest(manifest, require_artifact=False)
    if not valid:
        raise RuntimeError("continuity_manifest_blocked:" + ",".join(reasons))
    if len(manifest.get("tracks", [])) != len(tracks):
        raise RuntimeError("continuity_manifest_track_count_mismatch")
    for selected, declared in zip(tracks, manifest["tracks"]):
        if (Path(str(selected["artifact"])).resolve() != Path(declared["file"]).resolve()
                or selected.get("artifact_sha256") != declared.get("sha256")):
            raise RuntimeError("continuity_manifest_track_hash_or_order_mismatch")
    plans = [item["plan"] for item in manifest["transitions"]]
    folder = OUT / f"video-{index:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    audio = folder / f"jazz-soul-beat-{index:02d}-2h.mp3"
    video = folder / f"jazz-soul-beat-{index:02d}-2h.mp4"
    build_crossfaded_audio([Path(row["artifact"]) for row in tracks], audio, TARGET,
                           transition_plans=plans, continuity_manifest=continuity_manifest)
    chunks = []
    for start in range(0, int(TARGET), 900):
        length = min(900, int(TARGET) - start)
        chunk = folder / f"chunk-{start:04d}.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-y", "-loglevel", "error",
            "-stream_loop", "-1", "-i", str(scene),
            "-stream_loop", "-1", "-i", str(effect), "-ss", str(start),
            "-i", str(audio), "-t", str(length),
            "-filter_complex",
            "[0:v]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setpts=PTS-STARTPTS[s];"
            "[1:v]scale=1920:1080,format=yuv420p,setpts=PTS-STARTPTS[e];"
            "[s][e]blend=all_mode=screen:all_opacity=0.18:shortest=1[v]",
            "-map", "[v]", "-map", "2:a:0", "-r", "2", "-c:v", "libx264",
            "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-b:a", "192k", "-movflags", "+faststart", str(chunk),
        ], check=True)
        chunks.append(chunk)
    list_file = folder / "chunks.txt"
    list_file.write_text("".join(f"file '{chunk.resolve().as_posix()}'\n" for chunk in chunks), encoding="utf-8")
    subprocess.run([
        "ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "concat",
        "-safe", "0", "-i", str(list_file), "-c", "copy", "-movflags", "+faststart", str(video),
    ], check=True)
    actual = duration(video)
    if abs(actual - TARGET) > 3:
        raise RuntimeError(f"duration_mismatch:{video}:{actual}")
    manifest = attach_artifact(manifest, video)
    write_manifest(manifest, continuity_manifest)
    return {
        "video": str(video.relative_to(ROOT)), "audio": str(audio.relative_to(ROOT)),
        "duration_seconds": actual, "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
        "track_count": len(tracks), "track_hashes": [row["artifact_sha256"] for row in tracks],
        "scene": str(scene.relative_to(AGENT)), "effect": str(effect.relative_to(AGENT)),
    }


def main(continuity_manifest_dir: Path) -> None:
    ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
    rows = [row for row in ledger["requests"].values()
            if row.get("artifact_kind") == "audio"
            and row.get("status") == "RIGHTS_VERIFIED_PENDING_PRIVATE_UPLOAD"
            and row.get("eligible_for_video_assembly") is True
            and Path(str(row.get("artifact", ""))).suffix.lower() == ".mp3"]
    rows.sort(key=lambda row: row["request_id"])
    if len(rows) < 60 or len(SCENES) < 2 or not all(path.is_file() for path in EFFECTS):
        raise SystemExit("blocked: two videos require approved audio plus two scenes and two effects")
    first, cursor = choose(rows, 0)
    second, _ = choose(rows, cursor)
    manifest_paths = [Path(continuity_manifest_dir) / "video-01.json",
                      Path(continuity_manifest_dir) / "video-02.json"]
    if not all(path.is_file() for path in manifest_paths):
        raise SystemExit("blocked: continuity manifests video-01.json and video-02.json are required")
    if set(row["artifact_sha256"] for row in first) & set(row["artifact_sha256"] for row in second):
        raise RuntimeError("cross_video_track_repetition")
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {
        "status": "PRIVATE_REVIEW_CANDIDATE", "publication": "NOT_PUBLISHED",
        "contract": {
            "target_duration_seconds": TARGET,
            "minimum_unique_approved_tracks": 500,
            "scene_effect_validation": "PENDING_VISUAL_QA",
        },
        # Technical compositing is complete, but the visual gate remains open
        # until a human or visual-QA agent checks masks, seams and occlusions.
        "scene_effects_validated": False,
        "target_seconds_each": TARGET, "no_track_repetition_between_videos": True,
        "videos": [render(1, first, SCENES[0], EFFECTS[0], manifest_paths[0]),
                   render(2, second, SCENES[1], EFFECTS[1], manifest_paths[1])],
    }
    (OUT / "delivery-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    learning = {
        "cycle_id": "production-2026-11-23-video-01-02",
        "pdca": {
            "plan": "Render two private 2-hour candidates with disjoint approved audio, distinct scenes and distinct effects.",
            "do": "Completed two chunked FFmpeg renders from hash-bound ledger entries.",
            "check": {
                "videos": len(manifest["videos"]),
                "durations": [round(item["duration_seconds"], 3) for item in manifest["videos"]],
                "unique_video_hashes": len({item["sha256"] for item in manifest["videos"]}),
                "track_repetition_between_videos": False,
                "scene_effect_visual_qa": "PENDING",
            },
            "act": "Keep publication and final approval blocked; review the two outputs and update the next render profile from observed defects.",
        },
        "observations": [
            "The current compositor produces a technical scene/effect composite but does not prove localized masks or loop quality.",
            "The two videos use disjoint approved audio selections, creating a clean comparison baseline.",
        ],
        "next_cycle_changes": [
            "Inspect first and last frames of every scene/effect loop.",
            "Reject or repair any effect crossing furniture, cup edges, window mullions or other locked objects.",
            "Promote only after visual QA writes a hash-bound report for each scene/effect pair.",
        ],
        "human_review_required": True,
        "publication": "DISABLED",
    }
    LEARNING_LOG.parent.mkdir(parents=True, exist_ok=True)
    with LEARNING_LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(learning, ensure_ascii=False) + "\n")
    print(json.dumps({"status": manifest["status"], "videos": len(manifest["videos"]),
                      "track_count": sum(item["track_count"] for item in manifest["videos"])}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--continuity-manifest-dir", type=Path, required=True)
    main(parser.parse_args().continuity_manifest_dir)
