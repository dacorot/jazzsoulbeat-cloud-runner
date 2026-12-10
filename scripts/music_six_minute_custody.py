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
# The delivery also satisfies the ceilings of the private production
# contract: the longest silence inside the track and the silence of the
# tail are measured apart, and both are refused when they are longer than
# the private contract allows. The technical QC of the delivery is then
# valid for the private evaluation intake and for the private production
# contract at the same time.
MAX_INTERNAL_SILENCE_SECONDS = music_audio_qc.PRIVATE_MAX_INTERNAL_SILENCE_SECONDS
MAX_TAIL_SILENCE_SECONDS = music_audio_qc.PRIVATE_MAX_TAIL_SILENCE_SECONDS
ALLOWED_SAMPLE_RATES = (44100, 48000)
# A model master fades in and fades out, so the file it returns is longer
# than the music it contains: the digital silence at both edges is measured
# and removed, and the delivery is the first exactly six minutes of the
# music that is left. The threshold is the one the silence contract uses.
SILENCE_THRESHOLD_DB = -42.0
SILENCE_EDGE_DETECTION_SECONDS = 0.5
# A silence that touches an edge of the file is an edge of the content.
SILENCE_EDGE_TOLERANCE_SECONDS = 0.1
# The cut at the end of the delivery is closed with a short fade, so the
# exact length does not end with a click. It is a technical edge, it does
# not change the musical content, and it stays well under the silence
# ceiling.
EDGE_FADE_SECONDS = 0.5
# The delivery contract of the project. A raw model master can arrive hotter
# than the contract allows, so the custody WAV is gain staged into it with a
# single linear attenuation: no compression, no limiting and no change of
# the musical content. The raw master keeps its own measured numbers in the
# receipt, and the objective QC measures the delivered WAV.
DELIVERY_TARGET_LUFS = -18.0
# The delivery target keeps a small margin over the contract, and the
# contract itself is the fallback when the margin would push the loudness
# under its floor.
DELIVERY_TARGET_TRUE_PEAK_DBTP = -1.5
DELIVERY_CONTRACT_TRUE_PEAK_DBTP = -1.0
DELIVERY_MIN_INTEGRATED_LUFS = -22.0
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


def delivery_gain_db(measurement: dict) -> float:
    """Return the linear attenuation that brings a master into the contract.

    The custody only ever attenuates: it never amplifies a model master, so
    the noise floor of the generation is not lifted. Nothing is compressed
    and nothing is limited: the waveform keeps its shape and only its level
    changes.

    One gain has to satisfy three conditions at once: the true peak must
    stay under its ceiling, the integrated loudness must stay inside its
    window, and the gain may never be positive. The delivery target is used
    when it fits, and the smallest change that fits is used when it does
    not. A master that can not satisfy the contract with a single gain is
    refused instead of being forced into it.
    """
    integrated = float(measurement["integrated_lufs"])
    peak = float(measurement["true_peak_dbtp"])
    if integrated < DELIVERY_MIN_INTEGRATED_LUFS:
        raise CustodyError(f"master_too_quiet_for_delivery_contract:{integrated:.2f}")
    # The most attenuation the loudness floor allows.
    floor_gain = DELIVERY_MIN_INTEGRATED_LUFS - integrated
    # The attenuation that would land exactly on the delivery target.
    target_gain = DELIVERY_TARGET_LUFS - integrated
    for peak_ceiling in (DELIVERY_TARGET_TRUE_PEAK_DBTP, DELIVERY_CONTRACT_TRUE_PEAK_DBTP):
        # The least attenuation the peak ceiling allows, and never a gain.
        ceiling_gain = min(peak_ceiling - peak, 0.0)
        if ceiling_gain < floor_gain:
            continue
        return round(min(max(target_gain, floor_gain), ceiling_gain), 3)
    raise CustodyError(f"master_level_contract_conflict:{integrated:.2f},{peak:.2f}")


def detect_silence_segments(path: Path, duration: float) -> list[dict]:
    """Return every silence segment of a file, measured with the threshold
    of the silence contract."""
    analysis = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "info", "-i", str(path),
         "-map", "0:a:0", "-vn",
         "-af", (f"silencedetect=noise={SILENCE_THRESHOLD_DB}dB:"
                 f"d={SILENCE_EDGE_DETECTION_SECONDS}"),
         "-f", "null", "-"],
        capture_output=True, text=True, timeout=900,
    )
    if analysis.returncode != 0:
        raise CustodyError(f"silence_detection_failed:{analysis.stderr[-200:]}")
    text = analysis.stderr
    starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", text)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", text)]
    segments = []
    for index, start in enumerate(starts):
        end = ends[index] if index < len(ends) else duration
        segments.append({
            "start_seconds": round(start, 3),
            "end_seconds": round(end, 3),
            "duration_seconds": round(max(0.0, end - start), 3),
        })
    return segments


def content_bounds(segments: list[dict], duration: float) -> tuple[float, float]:
    """Return the bounds of the music inside a file.

    A model master fades in and fades out, so the file it returns carries a
    digital silence at both edges. That silence is not music and it is not
    delivered: the content starts after the leading one and ends before the
    trailing one. A silence that does not touch an edge of the file is part
    of the content and is never removed.
    """
    start = 0.0
    end = duration
    if segments and segments[0]["start_seconds"] <= SILENCE_EDGE_TOLERANCE_SECONDS:
        start = segments[0]["end_seconds"]
    if segments and segments[-1]["end_seconds"] >= duration - SILENCE_EDGE_TOLERANCE_SECONDS:
        end = min(end, segments[-1]["start_seconds"])
    if end <= start:
        raise CustodyError("master_has_no_audible_content")
    return start, end


def _run_ffmpeg(command: list[str], failure: str) -> None:
    result = subprocess.run(command, capture_output=True, text=True, timeout=900)
    if result.returncode != 0:
        raise CustodyError(f"{failure}:{result.stderr[-300:]}")


def convert_to_wav(source: Path, target: Path, *, target_duration: float,
                   max_padding_seconds: float = 0.0) -> dict:
    """Derive the delivery WAV with FFmpeg and prove its exact length.

    The conversion happens in three passes on purpose. The first pass
    decodes the master into the delivery format without touching its level.
    The second pass removes the digital silence at both edges of the file
    and cuts the music at the exact contracted length. The master is
    measured over the decoded signal, because the decoder of a compressed
    master can output samples above full scale while the analysis of the
    same file reports the clipped level: measuring and converting over the
    same samples is the only way for the numbers of the receipt to describe
    the file that is really delivered.

    The third pass applies one single linear gain to that signal. Nothing
    is compressed, nothing is limited and nothing is amplified.
    """
    require_tool("ffmpeg")
    source = Path(source)
    target = Path(target)
    probe = probe_audio(source)
    source_duration = probe["duration_seconds"]
    if source_duration < target_duration:
        raise CustodyError(
            f"master_too_short_for_six_minutes:{source_duration:.3f}"
        )
    sample_rate = probe["sample_rate"] if probe["sample_rate"] in ALLOWED_SAMPLE_RATES else 44100
    decoded = target.with_name(target.stem + ".decoded.wav")
    trimmed = target.with_name(target.stem + ".trimmed.wav")
    for scratch in (decoded, trimmed):
        scratch.unlink(missing_ok=True)
    target.unlink(missing_ok=True)
    try:
        decode_command = [
            require_tool("ffmpeg"), "-nostdin", "-v", "error", "-y",
            "-i", str(source),
            "-map", "0:a:0", "-vn", "-sn", "-dn",
            "-map_metadata", "-1",
            "-ar", str(sample_rate),
            "-ac", "2",
            "-c:a", "pcm_s16le",
            "-f", "wav",
            str(decoded),
        ]
        _run_ffmpeg(decode_command, "ffmpeg_decode_failed")
        decoded_probe = probe_audio(decoded)
        if decoded_probe["sample_rate"] != sample_rate or decoded_probe["channels"] != 2:
            raise CustodyError("wav_stream_format_unexpected")
        if decoded_probe["codec_name"] != "pcm_s16le":
            raise CustodyError(f"wav_codec_not_pcm_s16le:{decoded_probe['codec_name']}")

        segments = detect_silence_segments(decoded, decoded_probe["duration_seconds"])
        content_start, content_end = content_bounds(segments, decoded_probe["duration_seconds"])
        content_duration = content_end - content_start
        if content_duration < target_duration:
            raise CustodyError(
                f"master_too_short_after_trimming:{content_duration:.3f}"
            )

        trim_command = [
            require_tool("ffmpeg"), "-nostdin", "-v", "error", "-y",
            "-i", str(decoded),
            "-map", "0:a:0", "-vn", "-sn", "-dn",
            "-map_metadata", "-1",
            # The music is cut at the exact contracted length and the cut is
            # closed with a short fade, so the delivery does not end with a
            # click.
            "-af", (f"atrim=start={content_start:.6f}:"
                    f"end={content_start + target_duration:.6f},"
                    "asetpts=PTS-STARTPTS,"
                    f"afade=t=out:st={max(0.0, target_duration - EDGE_FADE_SECONDS):.3f}:"
                    f"d={EDGE_FADE_SECONDS:.3f}"),
            "-t", f"{target_duration:.3f}",
            "-ar", str(sample_rate),
            "-ac", "2",
            "-c:a", "pcm_s16le",
            "-f", "wav",
            str(trimmed),
        ]
        _run_ffmpeg(trim_command, "ffmpeg_trim_failed")
        trimmed_probe = probe_audio(trimmed)
        if abs(trimmed_probe["duration_seconds"] - target_duration) > 0.001:
            raise CustodyError(
                f"wav_duration_not_exact:{trimmed_probe['duration_seconds']:.6f}"
            )
        if trimmed_probe["sample_rate"] != sample_rate or trimmed_probe["channels"] != 2:
            raise CustodyError("wav_stream_format_unexpected")
        if trimmed_probe["codec_name"] != "pcm_s16le":
            raise CustodyError(f"wav_codec_not_pcm_s16le:{trimmed_probe['codec_name']}")

        source_measurement = music_audio_qc.measure_loudness(
            trimmed, trimmed_probe["duration_seconds"],
            sample_rate=trimmed_probe["sample_rate"],
        )
        gain_db = delivery_gain_db(source_measurement)

        gain_command = [
            require_tool("ffmpeg"), "-nostdin", "-v", "error", "-y",
            "-i", str(trimmed),
            "-map", "0:a:0", "-vn", "-sn", "-dn",
            "-map_metadata", "-1",
            "-af", f"volume={gain_db}dB",
            "-ar", str(sample_rate),
            "-ac", "2",
            "-c:a", "pcm_s16le",
            "-f", "wav",
            str(target),
        ]
        _run_ffmpeg(gain_command, "ffmpeg_gain_staging_failed")
    except Exception:
        target.unlink(missing_ok=True)
        raise
    finally:
        decoded.unlink(missing_ok=True)
        trimmed.unlink(missing_ok=True)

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
    delivery_measurement = music_audio_qc.measure_loudness(
        target, measured["duration_seconds"],
        sample_rate=measured["sample_rate"],
    )
    if not -22.0 <= delivery_measurement["integrated_lufs"] <= -14.0:
        target.unlink(missing_ok=True)
        raise CustodyError(
            f"delivery_loudness_outside_contract:{delivery_measurement['integrated_lufs']:.2f}"
        )
    if delivery_measurement["true_peak_dbtp"] > -1.0:
        target.unlink(missing_ok=True)
        raise CustodyError(
            f"delivery_true_peak_outside_contract:{delivery_measurement['true_peak_dbtp']:.2f}"
        )
    # The silence of the delivery is measured with the resolution of the
    # private contract, so the numbers of the receipt describe what the
    # private detector measures for the same bytes. A delivery with a hole
    # inside it, or with a long tail, is refused instead of being delivered.
    if delivery_measurement["max_silence_seconds"] > MAX_INTERNAL_SILENCE_SECONDS:
        target.unlink(missing_ok=True)
        raise CustodyError(
            f"delivery_internal_silence_outside_contract:{delivery_measurement['max_silence_seconds']:.3f}"
        )
    if delivery_measurement["tail_silence_seconds"] > MAX_TAIL_SILENCE_SECONDS:
        target.unlink(missing_ok=True)
        raise CustodyError(
            f"delivery_tail_silence_outside_contract:{delivery_measurement['tail_silence_seconds']:.3f}"
        )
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
        # The measurement is taken over the decoded delivery signal, so it
        # describes the samples that are really delivered.
        "generation_master_measurement": source_measurement,
        "sample_rate": measured["sample_rate"],
        "channels": measured["channels"],
        "sample_format": "s16",
        "target_duration_seconds": target_duration,
        "content_trim": {
            "silence_threshold_db": SILENCE_THRESHOLD_DB,
            "silence_segments": segments,
            "content_start_seconds": round(content_start, 3),
            "content_end_seconds": round(content_end, 3),
            "content_duration_seconds": round(content_duration, 3),
            "edge_fade_seconds": EDGE_FADE_SECONDS,
            "method": "the digital silence of both edges is removed and the music is cut at the contracted length",
        },
        "gain_staging": {
            "applied_gain_db": gain_db,
            "method": "single linear attenuation, no compression or limiting",
            "target_integrated_lufs": DELIVERY_TARGET_LUFS,
            "max_true_peak_dbtp": DELIVERY_TARGET_TRUE_PEAK_DBTP,
            "delivery_measurement": delivery_measurement,
        },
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
    # A master whose level is outside the delivery contract is still a
    # usable source: the custody brings it into the contract with a single
    # linear gain and records both measurements. Any other refusal of the
    # source (a missing file, a wrong digest, an excessive silence) is a
    # structural problem and stops the lane.
    accepted = (music_audio_qc.PASS_STATUS, music_audio_qc.LEVEL_EXCEPTION_STATUS)
    if source_qc.get("status") not in accepted:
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
            max_internal_silence_seconds=MAX_INTERNAL_SILENCE_SECONDS,
            max_tail_silence_seconds=MAX_TAIL_SILENCE_SECONDS,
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
        # The measurement of the raw model master is kept next to the
        # measurement of the delivered WAV, so the gain staging that joined
        # them is visible and reproducible.
        "master_technical_qc": source_qc,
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
        "master_measurement": derivation.get("generation_master_measurement"),
        "content_trim": derivation.get("content_trim"),
        "gain_staging": derivation.get("gain_staging"),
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
