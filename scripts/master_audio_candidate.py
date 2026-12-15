#!/usr/bin/env python3
"""Create a lossless, bounded master from a pending model audio candidate.

Mastering changes only technical level; it never changes creative, rights or
YouTube state. The source hash is retained in the report for provenance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def master(report_path: Path, output: Path) -> dict:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report.get("status") != "generated_audio_pending_agent_evaluation":
        raise ValueError("source_report_not_pending_agent_evaluation")
    if report.get("creative_approval") is not False or report.get("rights_verified") is not False:
        raise ValueError("source_report_has_unexpected_approval_state")
    source = Path(report.get("file", ""))
    root = Path("music-production/generated").resolve()
    if not source.is_file() or source.is_symlink() or root not in source.resolve().parents:
        raise ValueError("source_audio_not_in_private_staging")
    source_hash = digest(source)
    if source_hash != report.get("sha256"):
        raise ValueError("source_audio_hash_changed")
    output = Path(output)
    if output.resolve() == source.resolve():
        raise ValueError("master_output_must_differ_from_source")
    if root not in output.resolve().parent.parents and output.resolve().parent != root:
        raise ValueError("master_output_not_in_private_staging")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Keep the codec suffix so FFmpeg can select the FLAC muxer; the final
    # replacement remains atomic and the temporary file is never reviewable.
    temporary = output.with_name(output.stem + ".tmp" + output.suffix)
    temporary.unlink(missing_ok=True)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg_required")
    subprocess.run([
        ffmpeg, "-nostdin", "-y", "-loglevel", "error", "-i", str(source),
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:linear=true",
        "-ar", "44100", "-ac", "2", "-c:a", "flac", str(temporary),
    ], check=True, timeout=600)
    if not temporary.is_file() or temporary.stat().st_size < 100_000:
        temporary.unlink(missing_ok=True)
        raise ValueError("master_output_missing_or_too_small")
    os.replace(temporary, output)
    updated = dict(report)
    updated["file"] = str(output)
    updated["sha256"] = digest(output)
    updated["bytes"] = output.stat().st_size
    updated["source_audio_file"] = str(source)
    updated["source_audio_sha256"] = source_hash
    updated["mastering"] = {
        "filter": "loudnorm=I=-16:TP=-1.5:LRA=11:linear=true",
        "codec": "FLAC",
        "sample_rate": 44100,
        "channels": 2,
        "creative_approval": False,
        "rights_verified": False,
    }
    report_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return updated


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = master(args.report, args.output)
    except (OSError, ValueError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "BLOCKED_MASTERING", "reason": str(exc)}, indent=2))
        return 2
    print(json.dumps({"status": "MASTERED_PENDING_AGENT_EVALUATION", "file": result["file"], "sha256": result["sha256"], "source_audio_sha256": result["source_audio_sha256"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
