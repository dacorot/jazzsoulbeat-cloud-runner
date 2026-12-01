#!/usr/bin/env python3
"""Build the autumn coffee review video with real audio crossfades.

This script only creates a local review artifact. It never uploads or publishes.
"""
from __future__ import annotations

import subprocess
from pathlib import Path


AUDIO_DIR = Path("/home/dacorot/Work/Projects/jazzsoulbeat-agent-master/tracks/review/ci-run-44165388139/audio-review")
VIDEO = Path("/home/dacorot/Work/Projects/jazzsoulbeat-cloud-runner-main/music-production/visual-review/jazz-soul-beat-final-static-rain.mp4")
OUTPUT = Path("/home/dacorot/Work/Projects/jazzsoulbeat-cloud-runner-main/music-production/generated/jazz-soul-beat-video-01-autumn-coffee-crossfade-review.mp4")
CROSSFADE_SECONDS = 2.0
HISTORICAL_REVIEW_ONLY = True


def tracks() -> list[Path]:
    holiday_tokens = (
        "Nouvelle_Noel", "Deck_the_Halls", "Midnight_Clear", "Oh_Holy_Night",
        "Jingle_Bells", "We_Wish", "Christmas_Tree", "Up_on_a_Housetop",
        "Silent_Night", "Little_Town",
    )
    return [
        path for path in sorted(AUDIO_DIR.glob("*.mp3"))
        if not any(token in path.name for token in holiday_tokens)
    ]


def command(files: list[Path]) -> list[str]:
    if HISTORICAL_REVIEW_ONLY:
        raise RuntimeError("historical_review_assembler_disabled: use build_two_videos with continuity manifests")
    args = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(VIDEO)]
    for path in files:
        args.extend(["-i", str(path)])
    filters = []
    labels = []
    for index in range(len(files)):
        label = f"a{index}"
        filters.append(
            f"[{index + 1}:a]aresample=44100,"
            "silenceremove=start_periods=1:start_duration=0.15:start_threshold=-45dB:"
            "stop_periods=1:stop_duration=0.15:stop_threshold=-45dB,"
            f"asetpts=PTS-STARTPTS[{label}]"
        )
        labels.append(label)
    current = labels[0]
    for index, label in enumerate(labels[1:], start=1):
        output = f"xf{index}"
        filters.append(
            f"[{current}][{label}]acrossfade=d={CROSSFADE_SECONDS}:c1=tri:c2=tri[{output}]"
        )
        current = output
    args.extend([
        "-filter_complex", ";".join(filters),
        "-map", "0:v:0", "-map", f"[{current}]",
        "-t", "3600",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(OUTPUT),
    ])
    return args


def main() -> int:
    if HISTORICAL_REVIEW_ONLY:
        raise SystemExit("blocked: historical review assembler; use build_two_videos with continuity manifests")
    files = tracks()
    if len(files) != 21:
        raise SystemExit(f"Expected 21 general tracks, found {len(files)}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(command(files), check=True)
    print(f"Built local review artifact: {OUTPUT}")
    print(f"Tracks: {len(files)}; crossfade_seconds: {CROSSFADE_SECONDS}; boundary_silence_trim: enabled")
    print("Publication: DISABLED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
