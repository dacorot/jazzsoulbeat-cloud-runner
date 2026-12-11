"""Conservative technical-only QC for model-generated Jazz Soul Beat audio.

This cannot judge jazz musicianship, phrasing, taste, or rights. A technical
PASS never authorizes video assembly, uploading, or publication.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

MIN_SONG_DURATION = 170.0  # Current production skill: inclusive 2:50 per song.
MAX_SONG_DURATION = 370.0
# The private evaluation intake rejects a candidate that reports a silence of
# five seconds or more, so the custody lane measures with a stricter ceiling.
# The auditions keep the wider historical ceiling.
DEFAULT_MAX_LONG_SILENCE_SECONDS = 15.0
PRIVATE_INTAKE_MAX_LONG_SILENCE_SECONDS = 5.0
# The silence is measured with the resolution of the private contract, so the
# number of this report describes what the private detector measures. The
# historical detector reported only the silences that were at least as long
# as the ceiling under test, so a silence shorter than the ceiling was
# invisible: the report said that a file with a four second hole inside it
# had no silence at all. The ceiling now decides what is refused, and the
# measurement always describes the file.
SILENCE_DETECTION_THRESHOLD_DB = -50.0
SILENCE_DETECTION_WINDOW_SECONDS = 0.15
# The private production contract refuses a candidate whose longest silence
# inside the track is longer than this, or whose tail is longer than this.
# The delivery of the six-minute lane satisfies both, so its technical QC is
# valid for the private evaluation intake and for the private production
# contract at the same time.
PRIVATE_MAX_INTERNAL_SILENCE_SECONDS = 2.0
PRIVATE_MAX_TAIL_SILENCE_SECONDS = 1.0
# The status of a file that satisfies every technical contract, and the
# status of a structurally sound file whose level is outside the delivery
# contract. The second one is not a pass: it says that the level still has
# to be brought into the contract before the file is delivered.
PASS_STATUS = "PASS_TECHNICAL_AUDIO_ONLY"
LEVEL_EXCEPTION_STATUS = "TECHNICAL_AUDIO_MEASURED_LEVEL_OUTSIDE_CONTRACT"

# The producer state names the gate that comes next. The agent's musical
# evaluation runs while the project is being developed; the human listening
# belongs to publication and delivery. Both states stay valid because the
# originals already in private custody were produced before the change and
# must remain auditable: `qa-real-original-audition.yml` recovers one of
# those persisted reports and runs this very QC over it.
PENDING_STATES = {
    "generated_audio_pending_agent_evaluation",
    "generated_audio_needs_human_review",
}
PENDING_VERDICTS = {
    "PENDING_AGENT_MUSICAL_EVALUATION",
    "PENDING_HUMAN_LISTENING",
}

class AudioQualityError(ValueError):
    pass


class AudioLevelContractError(AudioQualityError):
    """Raised when a sound file sits outside the level contract.

    The level of a raw model master can be brought into the delivery
    contract with a single linear gain, without touching the musical
    content. The custody lane does exactly that and records both
    measurements, so this exception is recoverable and never hidden. Any
    other technical problem stays a plain ``AudioQualityError``.
    """

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.details = details or {}


def digest_file(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as source:
        for piece in iter(lambda: source.read(1024 * 1024), b""):
            sha.update(piece)
    return sha.hexdigest()


def run_media_command(command: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout)


def silence_profile(log: str, duration: float, sample_rate: float | None = None) -> dict:
    """Return the silence profile of a measured file.

    The three positions are measured apart: the longest silence inside the
    track, the silence at its tail and the silence at its head. A silence
    that touches an edge of the file is an edge of the content, and a
    silence that does not touch it is part of the content. The longest of
    the three is the number the private intake reads.

    The measurement never depends on the ceiling under test: it is always
    made with the resolution of the private contract, so the report
    describes the file and not the tolerance that is applied to it.
    """
    events = re.findall(r"\bsilence_(start|end):\s*(-?\d+(?:\.\d+)?)", log)
    eps = max(0.001, 2 / sample_rate) if sample_rate else 0.001
    pairs: list[tuple[float, float]] = []
    active: float | None = None
    for kind, raw in events:
        moment = float(raw)
        if not math.isfinite(moment) or moment < -eps or moment > duration + eps:
            raise AudioQualityError("Silence measurement timestamp is outside the audio.")
        moment = min(duration, max(0.0, moment))
        if kind == "start":
            if active is not None or (pairs and moment + eps < pairs[-1][1]):
                raise AudioQualityError("Silence measurement is not ordered.")
            active = moment
        else:
            if active is None or moment < active:
                raise AudioQualityError("Silence measurement is not paired.")
            pairs.append((active, moment))
            active = None
    if active is not None:
        pairs.append((active, duration))
    internal = max((end - start for start, end in pairs
                    if start > eps and end < duration - eps), default=0.0)
    tail = max((duration - start for start, end in pairs
                if end >= duration - eps), default=0.0)
    leading = max((end for start, end in pairs if start <= eps), default=0.0)
    return {
        "max_silence_seconds": round(internal, 6),
        "tail_silence_seconds": round(tail, 6),
        "leading_silence_seconds": round(leading, 6),
        "max_long_silence_seconds": round(max(internal, tail, leading), 6),
        "silence_threshold_dbfs": SILENCE_DETECTION_THRESHOLD_DB,
        "silence_detection_window_seconds": SILENCE_DETECTION_WINDOW_SECONDS,
    }


def measure_loudness(path: Path, duration: float = 0.0,
                     sample_rate: int | None = None) -> dict:
    """Measure the objective loudness and the silence of one file.

    The measurement is the same one the contract uses, so a caller can show
    what a master looked like before it was brought into the delivery
    contract. It never approves anything: it only describes the file.

    The silence is measured with the resolution of the private contract and
    with its threshold, so the numbers of this measurement are the numbers
    the private detector would report for the same bytes.
    """
    analysis = run_media_command([
        "ffmpeg", "-nostdin", "-v", "info", "-i", str(path),
        "-map", "0:a:0", "-vn",
        "-af", (f"volumedetect,silencedetect=noise={SILENCE_DETECTION_THRESHOLD_DB:g}dB:"
                f"d={SILENCE_DETECTION_WINDOW_SECONDS:g},ebur128=peak=true"),
        "-f", "null", "-",
    ], 180)
    text = analysis.stderr
    means = re.findall(r"mean_volume:\s*(-?[\d.]+) dB", text)
    maximum = re.findall(r"max_volume:\s*(-?[\d.]+) dB", text)
    integrated = re.findall(r"^\s*I:\s*(-?[\d.]+) LUFS\s*$", text, re.MULTILINE)
    true_peaks = re.findall(r"^\s*Peak:\s*(-?[\d.]+) dBFS\s*$", text, re.MULTILINE)
    if not means or not maximum or not integrated or not true_peaks:
        raise AudioQualityError("FFmpeg did not provide complete objective audio analysis.")
    return {
        "mean_level_db": float(means[-1]),
        "peak_level_db": float(maximum[-1]),
        "integrated_lufs": float(integrated[-1]),
        "true_peak_dbtp": float(true_peaks[-1]),
        **silence_profile(text, duration, sample_rate),
    }


def verify_audio(report_path: Path, *, max_silence_seconds: float = DEFAULT_MAX_LONG_SILENCE_SECONDS,
                 level_contract: str = "enforce",
                 min_duration_seconds: float = MIN_SONG_DURATION,
                 max_duration_seconds: float = MAX_SONG_DURATION,
                 max_internal_silence_seconds: float | None = None,
                 max_tail_silence_seconds: float | None = None) -> dict:
    """Measure one production report against the technical contract.

    ``level_contract="enforce"`` refuses a file whose level is outside the
    delivery contract. ``level_contract="measure"`` records that deviation
    instead of refusing it, and the record says so with its own status: the
    file was measured, it did not pass the level contract, and it still has
    to be brought into the contract before it is delivered. Every other
    technical problem is refused in both modes.

    The duration window belongs to the lane that asks for the measurement:
    the auditions keep the historical window, and the six-minute lane
    measures a longer master because the delivery is cut out of it.

    ``max_internal_silence_seconds`` and ``max_tail_silence_seconds`` are
    the ceilings of the private production contract. They are optional
    because the position of a silence is a property of the lane: a model
    master is allowed to fade out at its edges, because the custody removes
    that silence, but a delivery has to satisfy every private ceiling.
    """
    report_path = Path(report_path)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if not isinstance(report, dict):
        raise AudioQualityError("Production report must be a JSON object.")
    if level_contract not in ("enforce", "measure"):
        raise AudioQualityError("unknown_level_contract_mode")
    if report.get("status") not in PENDING_STATES:
        raise AudioQualityError("No successful model output pending the next evaluation gate.")
    if report.get("rights_verified") is not False:
        raise AudioQualityError("Unexpected rights status: rights must remain unapproved.")
    if report.get("creative_approval") is not False or report.get("eligible_for_video_assembly") is not False:
        raise AudioQualityError("Model output cannot be creatively approved automatically.")
    if report.get("publication_status") != "NOT_PUBLISHED":
        raise AudioQualityError("Report has invalid publication state.")
    if not str(report.get("genre_signature") or "").strip():
        raise AudioQualityError("Report is missing the explicit genre signature used for human comparison.")
    if report.get("genre_authenticity_status") not in PENDING_VERDICTS:
        raise AudioQualityError("Genre authenticity must remain pending evaluation.")

    # Input JSON is not trusted; ensure the audio is under the project staging directory.
    path = Path(report.get("file", ""))
    allowed_root = Path("music-production/generated").resolve()
    if not path.is_file() or path.is_symlink() or allowed_root not in path.resolve().parents:
        raise AudioQualityError("Audio must be a real regular file in the private staging directory.")
    if path.stat().st_size < 100_000:
        raise AudioQualityError("Audio is missing or suspiciously small.")
    checksum = digest_file(path)
    if report.get("sha256") != checksum:
        raise AudioQualityError("Audio SHA-256 differs from the producer manifest.")

    output = run_media_command([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,sample_rate,channels",
        "-of", "json", str(path),
    ], 45)
    media = json.loads(output.stdout)
    streams = media.get("streams", [])
    audio_streams = [x for x in streams if x.get("codec_type") == "audio"]
    if len(audio_streams) != 1 or len(streams) != 1:
        raise AudioQualityError("Expected one audio stream and no extra video or data streams.")
    sample_rate = int(audio_streams[0].get("sample_rate", 0))
    channels = int(audio_streams[0].get("channels", 0))
    duration = float(media.get("format", {}).get("duration", 0))
    if not math.isfinite(duration) or not min_duration_seconds <= duration <= max_duration_seconds:
        raise AudioQualityError(f"Invalid song duration: {duration!r}")
    if sample_rate < 22050 or channels not in (1, 2):
        raise AudioQualityError("Invalid sample rate or channel layout.")
    if abs(duration - float(report.get("duration_actual_seconds", 0))) > 1.0:
        raise AudioQualityError("Audio differs from probed duration in producer report.")

    measured = measure_loudness(path, duration, sample_rate=sample_rate)
    mean_db = measured["mean_level_db"]
    peak_db = measured["peak_level_db"]
    integrated_lufs = measured["integrated_lufs"]
    true_peak_dbtp = measured["true_peak_dbtp"]
    max_silence = measured["max_long_silence_seconds"]
    internal_silence = measured["max_silence_seconds"]
    tail_silence = measured["tail_silence_seconds"]
    if not -34.0 <= mean_db <= -8.0:
        raise AudioQualityError(f"Implausible average level {mean_db:.1f} dB.")
    if not -25.0 <= peak_db <= 1.0:
        raise AudioQualityError(f"Implausible sample peak level {peak_db:.1f} dB.")

    level_errors = []
    if not -22.0 <= integrated_lufs <= -14.0:
        level_errors.append(f"Integrated loudness outside contract: {integrated_lufs:.2f} LUFS.")
    if true_peak_dbtp > -1.0:
        level_errors.append(f"True peak exceeds contract: {true_peak_dbtp:.2f} dBTP.")
    level_exception = None
    if level_errors:
        details = {
            "integrated_lufs": integrated_lufs,
            "true_peak_dbtp": true_peak_dbtp,
            "recoverable_by": "single linear gain staging, without compression or limiting",
        }
        if level_contract == "enforce":
            raise AudioLevelContractError("; ".join(level_errors), details)
        level_exception = {"errors": level_errors, **details}
    if max_silence >= max_silence_seconds:
        raise AudioQualityError(f"Excessive extended silence: {max_silence:.1f}s.")
    if max_internal_silence_seconds is not None and internal_silence > max_internal_silence_seconds:
        raise AudioQualityError(
            f"Excessive extended silence inside the track: {internal_silence:.3f}s."
        )
    if max_tail_silence_seconds is not None and tail_silence > max_tail_silence_seconds:
        raise AudioQualityError(f"Excessive tail silence: {tail_silence:.3f}s.")

    record = {
        "status": PASS_STATUS if level_exception is None else LEVEL_EXCEPTION_STATUS,
        "sha256": checksum,
        "duration_seconds": round(duration, 3),
        "sample_rate": sample_rate,
        "channels": channels,
        "mean_level_db": mean_db,
        "peak_level_db": peak_db,
        "integrated_lufs": integrated_lufs,
        "true_peak_dbtp": true_peak_dbtp,
        "max_long_silence_seconds": round(max_silence, 6),
        "max_long_silence_allowed_seconds": round(max_silence_seconds, 3),
        # The position of every silence is reported apart, so the record
        # describes the file and not only the tolerance applied to it.
        "max_silence_seconds": round(internal_silence, 6),
        "tail_silence_seconds": round(tail_silence, 6),
        "leading_silence_seconds": round(measured["leading_silence_seconds"], 6),
        "silence_threshold_dbfs": SILENCE_DETECTION_THRESHOLD_DB,
        "silence_detection_window_seconds": SILENCE_DETECTION_WINDOW_SECONDS,
        "level_contract_enforced": level_contract == "enforce",
        "editorial_verdict": "PENDING_AGENT_MUSICAL_EVALUATION",
        "genre": report.get("genre"),
        "genre_signature": report.get("genre_signature"),
        "genre_authenticity_status": "PENDING_AGENT_MUSICAL_EVALUATION",
        "agent_evaluation_required": True,
        "human_review_required": True,
        "human_review_stage": "PUBLICATION_AND_DELIVERY",
        "creative_approval": False,
        "rights_verified": False,
        "eligible_for_video_assembly": False,
        "youtube_upload": "NOT_ATTEMPTED",
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    if level_exception is not None:
        record["level_exception"] = level_exception
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=Path("music-production/production_report.json"))
    parser.add_argument("--output", type=Path, default=Path("music-production/TECHNICAL_AUDIO_QA.json"))
    parser.add_argument(
        "--max-silence-seconds",
        type=float,
        default=DEFAULT_MAX_LONG_SILENCE_SECONDS,
        help="Fail when the measured long silence reaches this ceiling.",
    )
    parser.add_argument(
        "--level-contract",
        choices=("enforce", "measure"),
        default="enforce",
        help=(
            "enforce refuses a file whose level is outside the delivery contract; "
            "measure records that deviation instead, with its own status."
        ),
    )
    parser.add_argument(
        "--min-duration-seconds",
        type=float,
        default=MIN_SONG_DURATION,
        help="Refuse a file shorter than this. The window belongs to the lane.",
    )
    parser.add_argument(
        "--max-duration-seconds",
        type=float,
        default=MAX_SONG_DURATION,
        help="Refuse a file longer than this. The window belongs to the lane.",
    )
    parser.add_argument(
        "--max-internal-silence-seconds",
        type=float,
        default=None,
        help=(
            "Refuse a file whose longest silence inside the track is longer "
            "than this. The ceiling of the private production contract is "
            f"{PRIVATE_MAX_INTERNAL_SILENCE_SECONDS} seconds."
        ),
    )
    parser.add_argument(
        "--max-tail-silence-seconds",
        type=float,
        default=None,
        help=(
            "Refuse a file whose tail silence is longer than this. The ceiling "
            f"of the private production contract is {PRIVATE_MAX_TAIL_SILENCE_SECONDS} seconds."
        ),
    )
    args = parser.parse_args()
    try:
        outcome = verify_audio(
            args.report,
            max_silence_seconds=args.max_silence_seconds,
            level_contract=args.level_contract,
            min_duration_seconds=args.min_duration_seconds,
            max_duration_seconds=args.max_duration_seconds,
            max_internal_silence_seconds=args.max_internal_silence_seconds,
            max_tail_silence_seconds=args.max_tail_silence_seconds,
        )
        success = True
    except (AudioQualityError, OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        outcome = {
            "status": "BLOCKED_TECHNICAL_QA",
            "error": str(exc)[:700],
            "creative_approval": False,
            "rights_verified": False,
            "eligible_for_video_assembly": False,
            "youtube_upload": "NOT_ATTEMPTED",
        }
        details = getattr(exc, "details", None)
        if isinstance(details, dict) and details:
            outcome["level_measurement"] = details
        success = False
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(outcome, indent=2) + "\n", encoding="utf-8")
    # Keep failures diagnosable in hosted Actions logs without leaking file contents.
    if not success:
        print(json.dumps({
            "status": outcome.get("status"),
            "error": str(outcome.get("error", "unknown technical QC failure"))[:700],
            "creative_approval": False,
            "rights_verified": False,
            "eligible_for_video_assembly": False,
            "youtube_upload": "NOT_ATTEMPTED",
        }, ensure_ascii=False))
    else:
        print(json.dumps(outcome, ensure_ascii=False))
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
