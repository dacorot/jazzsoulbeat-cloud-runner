#!/usr/bin/env python3
"""Build the private custody bundle of a six-minute original candidate.

The private evaluation intake restores exactly three objects and verifies
them before any judge ever sees the audio:

``candidate.wav``
    44.1 or 48 kHz, 16-bit, stereo, exactly 360.000 seconds.
``technical-qc.json``
    The objective QC measured over that WAV, including loudness, true peak
    and the longest silence.
``generation-receipt.json``
    The binding of both against the WAV: the run identity, the generation
    task, the digests of every object and the QC itself.

This module never approves rights, never approves the music and never
publishes. A technical PASS only proves that the file is measurable and
reproducible. The musical verdict belongs to the agent evaluation, and the
human listening belongs to publication and delivery.

The conversion is a real cloud-side conversion with FFmpeg. When FFmpeg is
missing, or when the master is not close enough to six minutes, the module
fails closed and writes no bundle.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from scripts import music_audio_qc

TARGET_DURATION_SECONDS = 360.0
# The private intake refuses a candidate that reports a silence of five
# seconds or more, so the custody measurement uses that ceiling.
MAX_LONG_SILENCE_SECONDS = music_audio_qc.PRIVATE_INTAKE_MAX_LONG_SILENCE_SECONDS
# A master may only be short by this much before the lane refuses it: a
# padded track is a different piece of music, not the same one.
MAX_PADDING_SECONDS = 2.0
ALLOWED_SAMPLE_RATES = (44100, 48000)
WAV_NAME = "candidate.wav"
TECHNICAL_QC_NAME = "technical-qc.json"
GENERATION_RECEIPT_NAME = "generation-receipt.json"
PENDING_STATES = {
    "generated_audio_pending_agent_evaluation",
    "generated_audio_needs_human_review",
}


class CustodyError(ValueError):
    """Raised when the custody bundle cannot be built without guessing."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def require_tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise CustodyError(f"required_tool_missing:{name}")
    return found


def probe_audio(path: Path) -> dict:
    """Measure one audio stream with FFprobe."""
    require_tool("ffprobe")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration:stream=codec_type,codec_name,sample_rate,channels",
         "-of", "json", str(path)],
        check=True, capture_output=True, text=True, timeout=120,
    )
    media = json.loads(result.stdout)
    streams = [s for s in media.get("streams", []) if s.get("codec_type") == "audio"]
    if len(streams) != 1:
        raise CustodyError("expected_exactly_one_audio_stream")
    duration = float(media.get("format", {}).get("duration", 0))
    if not math.isfinite(duration) or duration <= 0:
        raise CustodyError("source_duration_invalid")
    return {
        "duration_seconds": duration,
        "sample_rate": int(streams[0].get("sample_rate", 0)),
        "channels": int(streams[0].get("channels", 0)),
        "codec_name": streams[0].get("codec_name", ""),
    }


def convert_to_wav(source: Path, target: Path, *, target_duration: float,
                   max_padding_seconds: float = MAX_PADDING_SECONDS) -> dict:
    """Derive the delivery WAV with FFmpeg and prove its exact length."""
    require_tool("ffmpeg")
    source = Path(source)
    target = Path(target)
    probe = probe_audio(source)
    source_duration = probe["duration_seconds"]
    deficit = target_duration - source_duration
    if deficit > max_padding_seconds:
        raise CustodyError(
            f"master_too_short_for_six_minutes:{source_duration:.3f}"
        )
    sample_rate = probe["sample_rate"] if probe["sample_rate"] in ALLOWED_SAMPLE_RATES else 44100
    command = [
        require_tool("ffmpeg"), "-nostdin", "-v", "error", "-y",
        "-i", str(source),
        "-map", "0:a:0", "-vn", "-sn", "-dn",
        "-map_metadata", "-1",
        # apad only fills the tail that the master is missing; `-t` then cuts
        # the result at the exact contracted length.
        "-af", "apad",
        "-t", f"{target_duration:.3f}",
        "-ar", str(sample_rate),
        "-ac", "2",
        "-c:a", "pcm_s16le",
        "-f", "wav",
        str(target),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=900)
    if result.returncode != 0:
        target.unlink(missing_ok=True)
        raise CustodyError(f"ffmpeg_conversion_failed:{result.stderr[-300:]}")
    measured = probe_audio(target)
    if abs(measured["duration_seconds"] - target_duration) > 0.001:
        target.unlink(missing_ok=True)
        raise CustodyError(
            f"wav_duration_not_exact:{measured['duration_seconds']:.6f}"
        )
    if measured["sample_rate"] != sample_rate or measured["channels"] != 2:
        target.unlink(missing_ok=True)
        raise CustodyError("wav_stream_format_unexpected")
    if measured["codec_name"] != "pcm_s16le":
        target.unlink(missing_ok=True)
        raise CustodyError(f"wav_codec_not_pcm_s16le:{measured['codec_name']}")
    version = subprocess.run(
        [require_tool("ffmpeg"), "-version"], check=True, capture_output=True,
        text=True, timeout=60,
    ).stdout.splitlines()[0]
    return {
        "tool": version,
        "generation_master_sha256": sha256_file(source),
        "generation_master_bytes": source.stat().st_size,
        "generation_master_duration_seconds": round(source_duration, 3),
        "generation_master_sample_rate": probe["sample_rate"],
        "generation_master_channels": probe["channels"],
        "sample_rate": measured["sample_rate"],
        "channels": measured["channels"],
        "sample_format": "s16",
        "target_duration_seconds": target_duration,
        "padding_seconds": round(max(0.0, deficit), 3),
    }


def _load_json(path: Path) -> dict:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CustodyError(f"cannot_read_json:{path.name}") from exc
    if not isinstance(value, dict):
        raise CustodyError(f"json_not_an_object:{path.name}")
    return value


def _assert_pending_source(report: dict, source: Path, source_qc: dict) -> None:
    if report.get("status") not in PENDING_STATES:
        raise CustodyError("producer_status_not_pending_evaluation")
    if report.get("rights_verified") is not False:
        raise CustodyError("rights_must_remain_unverified")
    if report.get("creative_approval") is not False:
        raise CustodyError("creative_approval_must_remain_false")
    if report.get("eligible_for_video_assembly") is not False:
        raise CustodyError("video_eligibility_must_remain_false")
    if report.get("publication_status") != "NOT_PUBLISHED":
        raise CustodyError("publication_must_remain_disabled")
    if not str(report.get("genre_signature") or "").strip():
        raise CustodyError("genre_signature_missing")
    if source_qc.get("status") != "PASS_TECHNICAL_AUDIO_ONLY":
        raise CustodyError("source_technical_gate_not_passed")
    if source_qc.get("sha256") != sha256_file(source):
        raise CustodyError("source_qc_sha256_mismatch")


def build_bundle(*, report_path: Path, technical_qa_path: Path, producer_run_id: str,
                 output_dir: Path, target_duration: float = TARGET_DURATION_SECONDS,
                 wav_name: str = WAV_NAME) -> dict:
    """Produce the WAV, the technical QC and the generation receipt."""
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", producer_run_id or ""):
        raise CustodyError("producer_run_id_invalid")
    report = _load_json(report_path)
    source_qc = _load_json(technical_qa_path)
    source = Path(report.get("file", ""))
    if not source.is_file() or source.is_symlink():
        raise CustodyError("generation_master_missing")
    _assert_pending_source(report, source, source_qc)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    # The technical QC only accepts audio inside the private staging folder,
    # so the conversion happens there and the finished WAV is then moved next
    # to its QC and its receipt: the custody bundle keeps the three objects
    # as siblings, exactly as the private intake restores them.
    bundle_dir = output_dir.parent
    staged_wav = output_dir / wav_name
    staged_wav.unlink(missing_ok=True)
    derivation = convert_to_wav(source, staged_wav, target_duration=target_duration)
    wav_sha = sha256_file(staged_wav)
    wav_bytes = staged_wav.stat().st_size
    measured = probe_audio(staged_wav)

    # The objective QC is measured over the WAV that the judges will restore,
    # never over the compressed master.
    wav_report = dict(report)
    wav_report.update({
        "file": str(staged_wav),
        "sha256": wav_sha,
        "bytes": wav_bytes,
        "duration_actual_seconds": measured["duration_seconds"],
        "custody_source_report": str(report_path),
    })
    wav_report_path = bundle_dir / "wav_production_report.json"
    wav_report_path.write_text(json.dumps(wav_report, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
    try:
        qc = music_audio_qc.verify_audio(
            wav_report_path, max_silence_seconds=MAX_LONG_SILENCE_SECONDS,
        )
    except (music_audio_qc.AudioQualityError, OSError, ValueError, TypeError, KeyError,
            subprocess.SubprocessError) as exc:
        staged_wav.unlink(missing_ok=True)
        raise CustodyError(f"wav_technical_qc_failed:{exc}") from exc
    if qc.get("duration_seconds") != target_duration:
        staged_wav.unlink(missing_ok=True)
        raise CustodyError(f"technical_qc_duration_not_exact:{qc.get('duration_seconds')}")

    wav_path = bundle_dir / wav_name
    staged_wav.replace(wav_path)

    technical_qc = dict(qc)
    technical_qc["audio_sha256"] = wav_sha
    technical_qc["bytes"] = wav_bytes
    technical_qc["duration_seconds"] = measured["duration_seconds"]
    technical_qc["technical_qc_scope"] = "PRIVATE_OFFLINE_CANDIDATE_EVALUATION"

    technical_qc_path = bundle_dir / TECHNICAL_QC_NAME
    technical_qc_path.write_text(json.dumps(technical_qc, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
    technical_qc_sha = sha256_file(technical_qc_path)

    receipt = {
        "schema": "jsb.original-candidate-generation-receipt.v1",
        "run_id": producer_run_id,
        "producer_run_id": producer_run_id,
        "task": "text2music",
        # The generation is a text-to-music task: no input recording, no
        # reference and no adapter were used.
        "source_audio": None,
        "reference_audio": None,
        "lora": None,
        "record_sha256": {
            wav_name: wav_sha,
            TECHNICAL_QC_NAME: technical_qc_sha,
        },
        "technical_qc": technical_qc,
        "audio_sha256": wav_sha,
        "bytes": wav_bytes,
        "duration_seconds": measured["duration_seconds"],
        "sample_rate": measured["sample_rate"],
        "channels": measured["channels"],
        "genre": report.get("genre"),
        "genre_signature": report.get("genre_signature"),
        "genre_authenticity_status": report.get("genre_authenticity_status"),
        "title": report.get("title"),
        "category": report.get("category"),
        "engine": report.get("engine"),
        "model": report.get("model"),
        "endpoint": report.get("endpoint"),
        "wav_derivation": derivation,
        "editorial_verdict": "PENDING_AGENT_MUSICAL_EVALUATION",
        "agent_evaluation_required": True,
        "human_review_required": True,
        "human_review_stage": "PUBLICATION_AND_DELIVERY",
        "creative_approval": False,
        "rights_verified": False,
        "eligible_for_video_assembly": False,
        "publication_status": "NOT_PUBLISHED",
        "rights_note": report.get("rights_note"),
        "model_card_url": report.get("model_card_url"),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    receipt_path = bundle_dir / GENERATION_RECEIPT_NAME
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")

    manifest = {
        "schema": "jsb.original-candidate-custody-manifest.v1",
        "producer_run_id": producer_run_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "objects": {
            wav_name: {
                "sha256": wav_sha,
                "bytes": wav_bytes,
                "duration_seconds": measured["duration_seconds"],
                "sample_rate": measured["sample_rate"],
                "channels": measured["channels"],
            },
            TECHNICAL_QC_NAME: {"sha256": technical_qc_sha, "bytes": technical_qc_path.stat().st_size},
            GENERATION_RECEIPT_NAME: {"sha256": sha256_file(receipt_path), "bytes": receipt_path.stat().st_size},
        },
        "technical_qc_status": technical_qc.get("status"),
        "integrated_lufs": technical_qc.get("integrated_lufs"),
        "true_peak_dbtp": technical_qc.get("true_peak_dbtp"),
        "max_long_silence_seconds": technical_qc.get("max_long_silence_seconds"),
        "next_gate": "PRIVATE_MUSIC_EVALUATION",
        "documentary_scope_required": True,
        "agent_evaluation_required": True,
        "human_review_required": True,
        "human_review_stage": "PUBLICATION_AND_DELIVERY",
        "creative_approval": False,
        "rights_verified": False,
        "eligible_for_video_assembly": False,
        "publication_status": "NOT_PUBLISHED",
    }
    manifest_path = bundle_dir / "custody-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    return {
        "wav": str(wav_path),
        "technical_qc": str(technical_qc_path),
        "generation_receipt": str(receipt_path),
        "custody_manifest": str(manifest_path),
        "manifest": manifest,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path("music-production/production_report.json"))
    parser.add_argument("--technical-qa", type=Path, default=Path("music-production/TECHNICAL_AUDIO_QA.json"))
    parser.add_argument("--producer-run-id", required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("music-production/generated"))
    parser.add_argument("--target-duration", type=float, default=TARGET_DURATION_SECONDS)
    parser.add_argument("--wav-name", default=WAV_NAME)
    args = parser.parse_args()
    try:
        outcome = build_bundle(
            report_path=args.report,
            technical_qa_path=args.technical_qa,
            producer_run_id=args.producer_run_id,
            output_dir=args.output_dir,
            target_duration=args.target_duration,
            wav_name=args.wav_name,
        )
    except (CustodyError, OSError, ValueError, TypeError, KeyError,
            subprocess.SubprocessError) as exc:
        bundle_dir = args.output_dir.parent
        blocked = {
            "status": "BLOCKED_SIX_MINUTE_CUSTODY",
            "error": str(exc)[:500],
            "creative_approval": False,
            "rights_verified": False,
            "eligible_for_video_assembly": False,
            "publication_status": "NOT_PUBLISHED",
            "human_review_required": True,
            "human_review_stage": "PUBLICATION_AND_DELIVERY",
        }
        blocked_path = bundle_dir / "custody-blocked.json"
        blocked_path.parent.mkdir(parents=True, exist_ok=True)
        blocked_path.write_text(json.dumps(blocked, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
        print(json.dumps(blocked, ensure_ascii=False))
        return 1
    print(json.dumps({
        "status": "CUSTODY_BUNDLE_READY",
        "wav": outcome["wav"],
        "technical_qc": outcome["technical_qc"],
        "generation_receipt": outcome["generation_receipt"],
        "custody_manifest": outcome["custody_manifest"],
        "audio_sha256": outcome["manifest"]["objects"][args.wav_name]["sha256"],
        "duration_seconds": outcome["manifest"]["objects"][args.wav_name]["duration_seconds"],
        "creative_approval": False,
        "rights_verified": False,
        "publication_status": "NOT_PUBLISHED",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
