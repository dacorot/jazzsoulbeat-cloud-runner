#!/usr/bin/env python3
"""Archived Rainy Café prototype. Not an authorized production entry point.

This never opens, downloads, mixes, or attaches audio. It consumes the 13-block
sample timeline and editable SVG sources, then emits a silent visual review
video plus a short proof assembled from the full render at real boundaries.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

FPS = 30
WIDTH, HEIGHT = 1280, 720
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    return float(result.stdout.strip())


def drawtext(text: str, y: int, enable: str, size: int = 25) -> str:
    safe = text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    return (
        f"drawtext=fontfile='{FONT}':text='{safe}':x=42:y={y}:fontsize={size}:"
        f"fontcolor=white:borderw=2:bordercolor=black@0.65:enable='{enable}'"
    )


def scene_png(svg: Path, png: Path) -> None:
    run(["rsvg-convert", "-w", str(WIDTH), "-h", str(HEIGHT), "-o", str(png), str(svg)])


def render_block(block: list[int], starts: list[int], source_dir: Path, out_dir: Path) -> Path:
    scene, first_track, last_track, start_sample, end_sample = block
    start_frame = round(start_sample / 44100 * FPS)
    end_frame = round(end_sample / 44100 * FPS)
    frames = end_frame - start_frame
    duration = frames / FPS
    svg = sorted(source_dir.glob(f"block-{scene:02d}-*.svg"))[0]
    png = out_dir / f"scene-{scene:02d}.png"
    segment = out_dir / f"segment-{scene:02d}.mp4"
    scene_png(svg, png)
    local_starts = [round(starts[i - 1] / 44100 * FPS) - start_frame for i in range(first_track, last_track + 1)]
    filters = [
        # Even archived helpers must never reintroduce camera motion.
        "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
        drawtext(f"BLOQUE {scene:02d}  •  VIDEO B", 34, "1"),
    ]
    for offset, track in zip(local_starts, range(first_track, last_track + 1)):
        next_offset = (round(starts[track] / 44100 * FPS) - start_frame) if track < last_track else frames
        filters.append(drawtext(f"Pista {track:02d}  •  capítulo sincronizado", 650, f"between(t,{offset/FPS:.6f},{next_offset/FPS:.6f})", 22))
    if scene != 13:
        filters.append(f"fade=t=out:st={max(0, duration-0.333333):.6f}:d=0.333333")
    if scene == 1:
        filters.append("fade=t=in:st=0:d=0.333333")
    run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(png),
         "-frames:v", str(frames), "-vf", ",".join(filters), "-an", "-r", str(FPS),
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p", str(segment)])
    return segment


def concat(segments: list[Path], output: Path) -> None:
    listing = output.with_suffix(".concat.txt")
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in segments), encoding="utf-8")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-an", "-c", "copy", str(output)])


def make_proof(full: Path, starts: list[int], output: Path, tmp: Path) -> list[dict[str, float]]:
    points = [0, starts[3] / 44100, starts[5] / 44100]
    clips: list[Path] = []
    evidence = []
    for index, point in enumerate(points):
        clip = tmp / f"proof-{index:02d}.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(0, point-2):.6f}", "-i", str(full),
             "-t", "8", "-an", "-c", "copy", str(clip)])
        clips.append(clip)
        evidence.append({"absolute_time_seconds": point, "clip": clip.name})
    concat(clips, output)
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    parser.error(
        "archived_visual_prototype_not_authorized: use the current four-image "
        "direction, locked camera and independently reviewed weather masks; "
        "this 13-scene SVG prototype must not render a new master"
    )
    root = args.root
    timeline = json.loads((root / "assets/video-b/video-b-timeline.json").read_text())
    out = args.output or root / "output/video-b-visual"
    out.mkdir(parents=True, exist_ok=True)
    source_dir = root / "assets/video-b/scenes"
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(render_block, block, timeline["start_samples"], source_dir, out)
                   for block in timeline["blocks"]]
        segments = [future.result() for future in futures]
    full = out / "video-b-visual-2h02m44s.mp4"
    concat(segments, full)
    proof = out / "video-b-proof-first-three-blocks.mp4"
    proof_evidence = make_proof(full, timeline["start_samples"], proof, out)
    expected = timeline["total_samples"] / timeline["sample_rate_hz"]
    evidence = {
        "source": "assets/video-b/video-b-timeline.json",
        "audio_opened": False,
        "audio_modified": False,
        "fps": FPS,
        "expected_duration_seconds": expected,
        "rendered_duration_seconds": probe_duration(full),
        "full_sha256": sha256(full),
        "proof_sha256": sha256(proof),
        "proof_boundaries": proof_evidence,
        "segments": [{"scene": block[0], "file": segment.name, "sha256": sha256(segment)} for block, segment in zip(timeline["blocks"], segments)],
        "status": "RENDERED_VISUAL_ONLY_PENDING_AUDIO_AND_RIGHTS",
    }
    (out / "RENDER_EVIDENCE.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(evidence, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
