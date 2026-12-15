"""Build continuous long-form audio with explicit crossfades.

Hard concatenation is not acceptable for a relaxation mix: it makes the next
track arrive as an audible cut and can create an abrupt rhythm or energy jump.
"""
from __future__ import annotations

import shutil
import subprocess
import copy
import json
from pathlib import Path

_VALIDATION_TOKEN = object()


class _ValidatedTransitionPlans(tuple):
    """Private type: plans can only enter the filter after manifest validation."""

    def __new__(cls, values, token=None):
        if token is not _VALIDATION_TOKEN:
            raise ValueError("validated_manifest_plans_required")
        return super().__new__(cls, values)


def _validated_plans(files, manifest_path, supplied_plans=None):
    if manifest_path is None:
        raise ValueError("continuity_manifest_required_at_mixer_boundary")
    try:
        from continuity_manifest import sha256_file, validate_manifest
    except ImportError as exc:
        raise ValueError("continuity_manifest_unavailable_at_mixer_boundary") from exc
    manifest_path = Path(manifest_path)
    try:
        valid, reasons = validate_manifest(manifest_path, require_artifact=False)
    except (OSError, ValueError, TypeError, AttributeError, json.JSONDecodeError) as exc:
        raise ValueError("continuity_manifest_blocked:manifest_structure_invalid") from exc
    if not valid:
        raise ValueError("continuity_manifest_blocked:" + ",".join(reasons))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    declared_tracks = manifest.get("tracks", [])
    if len(declared_tracks) != len(files):
        raise ValueError("continuity_manifest_track_count_mismatch")
    for index, (source, declared) in enumerate(zip(files, declared_tracks)):
        source = Path(source).resolve()
        if source != Path(declared.get("file", "")).resolve():
            raise ValueError(f"continuity_manifest_track_order_mismatch:{index}")
        if sha256_file(source) != declared.get("sha256"):
            raise ValueError(f"continuity_manifest_track_hash_mismatch:{index}")
    plans = tuple(copy.deepcopy(item["plan"]) for item in manifest["transitions"])
    if supplied_plans is not None and json.dumps(list(supplied_plans), sort_keys=True) != json.dumps(list(plans), sort_keys=True):
        raise ValueError("caller_transition_plans_do_not_match_manifest")
    return _ValidatedTransitionPlans(plans, _VALIDATION_TOKEN)


def _filter(track_count: int, transition_plans: list[dict]) -> str:
    if track_count < 1:
        raise ValueError("at_least_one_track_required")
    if track_count == 1:
        return "[0:a]anull[mix]"
    if not isinstance(transition_plans, _ValidatedTransitionPlans):
        raise ValueError("validated_manifest_plans_required")
    if len(transition_plans) != track_count - 1:
        raise ValueError("individual_transition_plan_required_for_each_boundary")
    inputs = []
    labels = []
    for index in range(track_count):
        label = f"a{index}"
        inputs.append(
            f"[{index}:a]aresample=44100,loudnorm=I=-16:TP=-1.5:LRA=11[{label}]"
        )
        labels.append(label)
    current = labels[0]
    for index, label in enumerate(labels[1:], start=1):
        plan = transition_plans[index - 1]
        fade_seconds = float(plan["crossfade_seconds"])
        curve = plan.get("curve", "tri")
        if fade_seconds <= 0 or not curve:
            raise ValueError("invalid_transition_plan")
        output = f"xf{index}"
        inputs.append(
            f"[{current}][{label}]acrossfade=d={fade_seconds:.3f}:"
            f"c1={curve}:c2={curve}[{output}]"
        )
        current = output
    inputs.append(f"[{current}]anull[mix]")
    return ";".join(inputs)


def build_crossfaded_audio(files: list[Path], output: Path,
                           target_seconds: float | None = None,
                           fade_seconds: float = 3.0,
                           transition_plans: list[dict] | None = None,
                           continuity_manifest: Path | None = None) -> None:
    if not files:
        raise ValueError("no_audio_files")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg_not_found")
    if fade_seconds <= 0:
        raise ValueError("fade_seconds_must_be_positive")
    if len(files) > 1:
        transition_plans = _validated_plans(files, continuity_manifest, transition_plans)
    command = [ffmpeg, "-nostdin", "-n", "-loglevel", "error"]
    for path in files:
        if not Path(path).is_file():
            raise FileNotFoundError(path)
        command.extend(["-i", str(Path(path).resolve())])
    command.extend([
        "-filter_complex", _filter(len(files), transition_plans),
        "-map", "[mix]", "-ar", "44100", "-ac", "2",
        "-c:a", "libmp3lame", "-b:a", "192k",
    ])
    if target_seconds is not None:
        command.extend(["-t", f"{float(target_seconds):.3f}"])
    output = Path(output)
    if output.exists():
        raise FileExistsError("audio_output_exists_no_overwrite")
    output.parent.mkdir(parents=True, exist_ok=True)
    command.append(str(output))
    subprocess.run(command, check=True)


__all__ = ["build_crossfaded_audio"]
