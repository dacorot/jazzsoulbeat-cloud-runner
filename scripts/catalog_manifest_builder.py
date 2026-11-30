"""Metadata-only staged catalog manifest builder.

This module never opens, hashes, decodes, or analyzes audio bytes. It derives
counts and duration only from declared metadata and separates non-audio receipts.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Mapping

AUDIO_MIME_BY_SUFFIX = {
    ".mp3": {"audio/mpeg", "audio/mp3"},
    ".wav": {"audio/wav", "audio/x-wav", "audio/wave"},
    ".flac": {"audio/flac", "audio/x-flac"},
    ".m4a": {"audio/mp4", "audio/x-m4a"},
    ".ogg": {"audio/ogg", "application/ogg"},
    ".oga": {"audio/ogg", "application/ogg"},
    ".opus": {"audio/opus", "audio/ogg"},
    ".aac": {"audio/aac", "audio/x-hx-aac-adts"},
}
RECEIPT_SUFFIXES = {".json", ".csv", ".md", ".txt", ".yaml", ".yml"}
SIDECAR_SUFFIXES = {".part", ".tmp", ".sha256", ".license", ".receipt"}


def _duration(metadata: Mapping) -> float | None:
    for key in ("duration_seconds", "duration", "length"):
        value = metadata.get(key)
        if value in (None, ""):
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if number >= 0 else None
    return None


def classify_entry(relative_path: str, size: int, metadata: Mapping | None = None) -> dict:
    metadata = dict(metadata or {})
    suffix = Path(relative_path).suffix.casefold()
    declared_mime = str(metadata.get("mime_type") or metadata.get("mime") or "").casefold().strip()
    accepted_mimes = AUDIO_MIME_BY_SUFFIX.get(suffix)
    if accepted_mimes is None:
        reason = "metadata_receipt" if suffix in RECEIPT_SUFFIXES else (
            "sidecar" if suffix in SIDECAR_SUFFIXES else "unknown_extension"
        )
        return {
            "file": relative_path, "bytes": int(size), "mime_type": declared_mime,
            "classification": "metadata_receipt", "exclusion_reason": reason,
        }
    if declared_mime and declared_mime not in accepted_mimes:
        return {
            "file": relative_path, "bytes": int(size), "mime_type": declared_mime,
            "classification": "metadata_receipt",
            "exclusion_reason": "extension_mime_contradiction",
        }
    row = dict(metadata)
    row.update({
        "file": relative_path, "bytes": int(size),
        "mime_type": declared_mime or sorted(accepted_mimes)[0],
        "metadata_only": True,
        "audio_sha256": "",
        "audio_sha256_scope": "NOT_CALCULATED_NO_AUDIO_BYTES_READ",
        "duration_seconds": _duration(metadata),
        "eligible_for_production": False,
    })
    return row


def validate_manifest(manifest: Mapping) -> None:
    audio = list(manifest.get("audio_files") or [])
    receipts = list(manifest.get("metadata_receipts") or [])
    audio_names = {row.get("file") for row in audio}
    receipt_names = {row.get("file") for row in receipts}
    if audio_names & receipt_names:
        raise ValueError("metadata_receipt_appears_in_audio_files")
    if manifest.get("staged_track_count") != len(audio):
        raise ValueError("staged_track_count_mismatch")
    known = sum(float(row["duration_seconds"]) for row in audio
                if row.get("duration_seconds") is not None)
    if round(known, 2) != manifest.get("staged_duration_seconds"):
        raise ValueError("staged_duration_metadata_sum_mismatch")
    if manifest.get("eligible_track_count") != 0:
        raise ValueError("unverified_audio_marked_eligible")


def build_manifest(audio_root: Path, metadata_by_path: Mapping[str, Mapping] | None = None) -> dict:
    if not audio_root.is_dir():
        raise ValueError("audio_root_required")
    metadata_by_path = metadata_by_path or {}
    audio_files, receipts = [], []
    for path in sorted(audio_root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(audio_root).as_posix()
        entry = classify_entry(relative, path.stat().st_size,
                               metadata_by_path.get(relative, {}))
        if entry["classification"] == "metadata_receipt":
            receipts.append(entry)
        else:
            audio_files.append(entry)
    duration = round(sum(float(row["duration_seconds"]) for row in audio_files
                         if row.get("duration_seconds") is not None), 2)
    manifest = {
        "schema_version": 2,
        "mode": "METADATA_ONLY_NO_AUDIO_BYTES_READ",
        "audio_files": audio_files,
        "metadata_receipts": receipts,
        "staged_track_count": len(audio_files),
        "staged_duration_seconds": duration,
        "staged_duration_minutes": round(duration / 60, 2),
        "known_duration_count": sum(row.get("duration_seconds") is not None for row in audio_files),
        "eligible_track_count": 0,
        "eligible_duration_seconds": 0,
        "production_status": "BLOCKED_UNTIL_INDIVIDUAL_RIGHTS_EVIDENCE",
        "publication": "DISABLED",
    }
    validate_manifest(manifest)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio-root", type=Path, required=True)
    parser.add_argument("--metadata-json", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    metadata = json.loads(args.metadata_json.read_text(encoding="utf-8")) if args.metadata_json else {}
    result = build_manifest(args.audio_root, metadata)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "
", encoding="utf-8")
    print(json.dumps({
        "audio_files": result["staged_track_count"],
        "metadata_receipts": len(result["metadata_receipts"]),
        "duration_seconds": result["staged_duration_seconds"],
        "audio_bytes_read": False,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
