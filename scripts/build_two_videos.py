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

try:
    from scripts.audio_mix import build_crossfaded_audio
    from scripts.pillar_governance import validate_bundle
    from scripts.library_promotion_agent import _quality_gate
    from scripts.path_refs import resolve_repo_ref
except ModuleNotFoundError:  # Direct CLI execution from the repository root.
    from audio_mix import build_crossfaded_audio
    from pillar_governance import validate_bundle
    from library_promotion_agent import _quality_gate
    from path_refs import resolve_repo_ref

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
ACTIVE_CONTRACT = ROOT / "config/active_contract.json"
RUN_ID = os.getenv("GITHUB_RUN_ID", "").strip()
OUT = ROOT / "music-production/generated" / f"two-video-delivery-{RUN_ID or 'unbound'}"
LEARNING_LOG = ROOT / "music-production/learning/production_cycles.jsonl"
AGENT = AGENT_ROOT


def urgent_contract() -> dict:
    contract = json.loads(ACTIVE_CONTRACT.read_text(encoding="utf-8"))
    milestone = contract["urgent_private_milestone"]
    return {
        "video_count": int(milestone["video_count"]),
        "min_duration_seconds": float(milestone["min_duration_seconds"]),
        "max_duration_seconds": float(milestone["max_duration_seconds"]),
        "minimum_scenes_per_video": int(contract["visuals"]["minimum_scenes_per_video"]),
    }


try:
    _URGENT_CONTRACT = urgent_contract()
    TARGET = _URGENT_CONTRACT["min_duration_seconds"]
except (OSError, ValueError, TypeError, KeyError):
    TARGET = 0.0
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
        path = resolve_repo_ref(row["artifact"])
        if (not path.is_file() or path.is_symlink()
                or hashlib.sha256(path.read_bytes()).hexdigest() != row.get("artifact_sha256")):
            cursor += 1
            continue
        picked.append(row)
        total += float(row.get("duration_seconds") or 0)
        cursor += 1
    return picked, cursor


def has_separate_rights_evidence(row: dict) -> bool:
    for event in row.get("events", []):
        if (isinstance(event, dict) and event.get("type") == "rights_review"
                and event.get("decision") == "verify"
                and str(event.get("evidence_url", "")).startswith("https://")
                and str(event.get("notes", "")).strip()):
            return True
    return False


def visual_selection_hash(scenes: list[Path], effect: Path) -> str:
    payload = {
        "scenes": [str(scene.relative_to(AGENT)) for scene in scenes],
        "effect": str(effect.relative_to(AGENT)),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def validate_visual_selection(evaluation_dir: Path, selections: list[tuple[list[Path], Path]]) -> None:
    for index, (scenes, effect) in enumerate(selections, start=1):
        path = Path(evaluation_dir) / f"video-{index:02d}.json"
        try:
            evidence = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SystemExit(f"blocked: visual evaluation unreadable for video {index}:{type(exc).__name__}")
        expected = visual_selection_hash(scenes, effect)
        if evidence.get("candidate_sha256") != expected:
            raise SystemExit(f"blocked: visual evaluation hash does not match selected scene/effect for video {index}")


def render(index: int, tracks: list[dict], scenes: list[Path], effect: Path,
           continuity_manifest: Path) -> dict:
    manifest = json.loads(Path(continuity_manifest).read_text(encoding="utf-8"))
    valid, reasons = validate_manifest(manifest, require_artifact=False)
    if not valid:
        raise RuntimeError("continuity_manifest_blocked:" + ",".join(reasons))
    if len(manifest.get("tracks", [])) != len(tracks):
        raise RuntimeError("continuity_manifest_track_count_mismatch")
    for selected, declared in zip(tracks, manifest["tracks"]):
        if (resolve_repo_ref(selected["artifact"]).resolve() != resolve_repo_ref(declared["file"]).resolve()
                or selected.get("artifact_sha256") != declared.get("sha256")):
            raise RuntimeError("continuity_manifest_track_hash_or_order_mismatch")
    plans = [item["plan"] for item in manifest["transitions"]]
    folder = OUT / f"video-{index:02d}"
    if folder.exists():
        raise RuntimeError("render_output_exists_no_overwrite")
    folder.mkdir(parents=True, exist_ok=False)
    audio = folder / f"jazz-soul-beat-{index:02d}-2h.mp3"
    video = folder / f"jazz-soul-beat-{index:02d}-2h.mp4"
    build_crossfaded_audio([Path(row["artifact"]) for row in tracks], audio, TARGET,
                           transition_plans=plans, continuity_manifest=continuity_manifest)
    chunks = []
    for chunk_index, start in enumerate(range(0, int(TARGET), 900)):
        length = min(900, int(TARGET) - start)
        chunk = folder / f"chunk-{start:04d}.mp4"
        scene = scenes[chunk_index % len(scenes)]
        subprocess.run([
            "ffmpeg", "-nostdin", "-n", "-loglevel", "error",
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
        "ffmpeg", "-nostdin", "-n", "-loglevel", "error", "-f", "concat",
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
        "scenes": [str(scene.relative_to(AGENT)) for scene in scenes],
        "effect": str(effect.relative_to(AGENT)),
    }


def main(continuity_manifest_dir: Path, pillar_evidence_dir: Path,
         continuity_evaluation: Path, visual_evaluation_dir: Path) -> None:
    if not RUN_ID:
        raise SystemExit("blocked: cloud GITHUB_RUN_ID is required for production")
    pillar_evidence = validate_bundle(pillar_evidence_dir)
    evaluation = json.loads(Path(continuity_evaluation).read_text(encoding="utf-8"))
    if evaluation.get("status") != "PASS":
        raise SystemExit("blocked: continuity parameter evaluation is not PASS")
    try:
        active_contract = json.loads(ACTIVE_CONTRACT.read_text(encoding="utf-8"))
        audio_contract = active_contract["audio"]
        minimum_unique_tracks = int(audio_contract["minimum_unique_tracks"])
        minimum_approved_seconds = float(audio_contract["minimum_approved_seconds"])
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise SystemExit("blocked: active audio contract unavailable:" + str(exc))
    if minimum_unique_tracks <= 0 or minimum_approved_seconds <= 0:
        raise SystemExit("blocked: active audio contract has invalid capacity thresholds")
    ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
    rows = []
    seen_track_hashes = set()
    for row in ledger["requests"].values():
        if not (row.get("artifact_kind") == "audio"
                and row.get("status") == "RIGHTS_VERIFIED_PENDING_PRIVATE_UPLOAD"
                and row.get("quality_approval") is True
                and row.get("rights_verified") is True
                and row.get("eligible_for_video_assembly") is True
                and has_separate_rights_evidence(row)
                and not _quality_gate(row)
                and resolve_repo_ref(row.get("artifact", "")).suffix.lower() == ".mp3"):
            continue
        digest = str(row.get("artifact_sha256") or "")
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            continue
        if digest in seen_track_hashes:
            continue
        seen_track_hashes.add(digest)
        rows.append(row)
    rows.sort(key=lambda row: row["request_id"])
    try:
        milestone = urgent_contract()
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise SystemExit("blocked: urgent private milestone contract unavailable:" + str(exc))
    required_milestone_seconds = milestone["video_count"] * milestone["min_duration_seconds"]
    if (len(rows) < milestone["video_count"]
            or sum(float(row.get("duration_seconds") or 0) for row in rows) < required_milestone_seconds):
        raise SystemExit("blocked: urgent milestone audio capacity is not demonstrated")
    required_scene_count = milestone["video_count"] * milestone["minimum_scenes_per_video"]
    if len(SCENES) < required_scene_count or not all(path.is_file() for path in EFFECTS):
        raise SystemExit(
            "blocked: two videos require approved audio plus "
            f"{required_scene_count} independent scenes and two effects"
        )
    first, cursor = choose(rows, 0)
    second, _ = choose(rows, cursor)
    manifest_paths = [Path(continuity_manifest_dir) / f"video-{index:02d}.json"
                      for index in range(1, milestone["video_count"] + 1)]
    if not all(path.is_file() for path in manifest_paths):
        raise SystemExit("blocked: continuity manifests video-01.json and video-02.json are required")
    if set(row["artifact_sha256"] for row in first) & set(row["artifact_sha256"] for row in second):
        raise RuntimeError("cross_video_track_repetition")
    scenes_first = SCENES[:milestone["minimum_scenes_per_video"]]
    scenes_second = SCENES[milestone["minimum_scenes_per_video"]:required_scene_count]
    validate_visual_selection(visual_evaluation_dir, [(scenes_first, EFFECTS[0]), (scenes_second, EFFECTS[1])])
    if OUT.exists() and any(OUT.iterdir()):
        raise SystemExit("blocked: render output already exists; overwrite is forbidden")
    OUT.mkdir(parents=True, exist_ok=False)
    manifest = {
        "run_id": RUN_ID,
        "status": "PRIVATE_REVIEW_CANDIDATE", "publication": "NOT_PUBLISHED",
        "contract": {
            "milestone": "urgent_private_milestone",
            "video_count": milestone["video_count"],
            "target_duration_seconds": TARGET,
            "urgent_milestone_minimum_unique_audio_seconds": required_milestone_seconds,
            "minimum_scenes_per_video": milestone["minimum_scenes_per_video"],
            "scene_count": required_scene_count,
            "library_wave_minimum_unique_approved_tracks": minimum_unique_tracks,
            "library_wave_minimum_approved_seconds": minimum_approved_seconds,
            "scene_effect_validation": "PENDING_VISUAL_QA",
            "required_pillars": ["feedback_loop", "agent_evals", "guardrails", "skill_enforcement"],
            "continuity_evaluation": {
                "file": str(Path(continuity_evaluation).resolve()),
                "sha256": hashlib.sha256(Path(continuity_evaluation).read_bytes()).hexdigest(),
            },
        },
        # Technical compositing is complete, but the visual gate remains open
        # until a human or visual-QA agent checks masks, seams and occlusions.
        "scene_effects_validated": False,
        "pillar_evidence": pillar_evidence,
        "target_seconds_each": TARGET, "no_track_repetition_between_videos": True,
        "videos": [render(1, first, scenes_first, EFFECTS[0], manifest_paths[0]),
                   render(2, second, scenes_second, EFFECTS[1], manifest_paths[1])],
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
    parser.add_argument("--pillar-evidence-dir", type=Path, required=True)
    parser.add_argument("--continuity-evaluation", type=Path, required=True)
    parser.add_argument("--visual-evaluation-dir", type=Path, required=True)
    args = parser.parse_args()
    main(args.continuity_manifest_dir, args.pillar_evidence_dir, args.continuity_evaluation, args.visual_evaluation_dir)
