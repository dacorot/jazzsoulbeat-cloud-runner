"""Read-only media identity checks. These do not judge visual quality."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import subprocess

SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def file_digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError("evidence_file_missing_or_symlink")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def probe_video(video: Path) -> dict:
    """Probe the actual video stream; never trust caller-supplied dimensions."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=codec_type,width,height:format=duration", "-of", "json", str(video)],
        check=True, capture_output=True, text=True, timeout=30,
    )
    data = json.loads(result.stdout)
    stream = data["streams"][0]
    width, height = stream["width"], stream["height"]
    duration = float(data["format"]["duration"])
    if (stream.get("codec_type") != "video" or type(width) is not int
            or type(height) is not int or min(width, height) <= 0
            or not math.isfinite(duration) or duration <= 0):
        raise ValueError("invalid_video_stream")
    return {"width": width, "height": height, "duration_seconds": duration}


def media_evidence(video: Path, expected_digest: str) -> tuple[dict, list[str]]:
    failures = []
    if not isinstance(expected_digest, str) or not SHA256.fullmatch(expected_digest):
        failures.append("video_digest_invalid")
    try:
        actual = file_digest(video)
        if video.stat().st_size == 0:
            failures.append("video_missing_or_empty")
    except (OSError, ValueError):
        return {}, failures + ["video_missing_or_empty"]
    if actual != expected_digest:
        failures.append("video_hash_mismatch")
    try:
        observed = probe_video(video)
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError):
        return {"video_sha256": actual}, failures + ["video_probe_failed"]
    return {**observed, "video_sha256": actual}, failures
