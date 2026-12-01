#!/usr/bin/env python3
"""Prepare hash-bound parameter-evaluation queues for two private videos."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

try:
    from scripts.library_promotion_agent import _quality_gate
    from scripts.path_refs import resolve_repo_ref
except ModuleNotFoundError:  # direct execution
    from library_promotion_agent import _quality_gate
    from path_refs import resolve_repo_ref


TARGET_SECONDS = 7200.0


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _select(rows: list[dict], start: int) -> tuple[list[dict], int]:
    selected, total, cursor = [], 0.0, start
    while total < TARGET_SECONDS:
        if cursor >= len(rows):
            raise ValueError("approved_audio_capacity_insufficient")
        row = rows[cursor]
        path = resolve_repo_ref(row.get("artifact", ""))
        if not path.is_file():
            cursor += 1
            continue
        selected.append({
            "request_id": row["request_id"],
            "file": str(path.resolve()),
            "sha256": row["artifact_sha256"],
            "title": row.get("title", ""),
            "artist": row.get("artist", ""),
            "duration_seconds": float(row.get("duration_seconds") or row.get("technical_duration_seconds") or 0),
        })
        total += selected[-1]["duration_seconds"]
        cursor += 1
    return selected, cursor


def prepare(ledger_path: Path, output: Path) -> dict:
    ledger = json.loads(Path(ledger_path).read_text(encoding="utf-8"))
    rows = []
    for request_id, row in ledger.get("requests", {}).items():
        if row.get("artifact_kind") != "audio":
            continue
        if not all(row.get(field) is True for field in ("quality_approval", "rights_verified", "eligible_for_video_assembly")):
            continue
        if _quality_gate(row):
            continue
        artifact = resolve_repo_ref(row.get("artifact", ""))
        digest = row.get("artifact_sha256")
        if artifact.is_file() and digest and _hash(artifact) == digest:
            rows.append({"request_id": request_id, **row})
    rows.sort(key=lambda row: row["request_id"])
    first, cursor = _select(rows, 0)
    second, _ = _select(rows, cursor)
    if set(row["sha256"] for row in first) & set(row["sha256"] for row in second):
        raise ValueError("cross_video_track_repetition")

    sessions = []
    for number, tracks in enumerate((first, second), 1):
        boundaries = []
        for index in range(len(tracks) - 1):
            left, right = tracks[index], tracks[index + 1]
            boundaries.append({
                "from_order": index,
                "to_order": index + 1,
                "left": {"file": left["file"], "sha256": left["sha256"]},
                "right": {"file": right["file"], "sha256": right["sha256"]},
                "status": "PENDING_AGENT_EVAL",
                "required_parameters": [
                    "tempo_and_pulse_compatibility", "rhythmic_feel", "energy_and_dynamic_curve",
                    "loudness_accumulation", "instrumentation_and_density", "phrase_and_entry_exit_points",
                    "transition_duration_and_curve", "audible_listening_result",
                ],
            })
        sessions.append({
            "video_number": number,
            "target_duration_seconds": TARGET_SECONDS,
            "tracks": tracks,
            "boundaries": boundaries,
            "status": "PENDING_AGENT_EVAL",
        })
    result = {
        "schema_version": 1,
        "kind": "continuity_parameter_evaluation_queue",
        "status": "PENDING_AGENT_EVAL",
        "publication": "DISABLED",
        "video_count": 2,
        "no_track_repetition_between_videos": True,
        "sessions": sessions,
        "instructions": "Evaluate every boundary from calculated audio parameters and hash-bound evidence; missing parameters remain UNVERIFIED and block assembly.",
    }
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(output)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = prepare(args.ledger, args.output)
    print(json.dumps({"status": result["status"], "sessions": len(result["sessions"]),
                      "boundaries": sum(len(x["boundaries"]) for x in result["sessions"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
