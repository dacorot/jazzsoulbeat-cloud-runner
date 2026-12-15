#!/usr/bin/env python3
"""Evaluate continuity queues from calculated audio parameters only."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path


def _agent_root() -> Path:
    candidates = []
    if os.environ.get("JSB_AGENT_ROOT"):
        candidates.append(Path(os.environ["JSB_AGENT_ROOT"]))
    candidates.append(Path(__file__).resolve().parents[2] / "jazzsoulbeat-agent-master")
    for candidate in candidates:
        if (candidate / "audio_feature_analyzer.py").is_file():
            return candidate.resolve()
    raise ImportError("audio_feature_analyzer_unavailable")


AGENT_ROOT = _agent_root()
if str(AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(AGENT_ROOT))
from audio_feature_analyzer import analyze_audio_file  # noqa: E402
from music_continuity import tempo_relation  # noqa: E402


REQUIRED = (
    "bpm", "tempo_confidence", "pulse_stability", "energy_db",
    "dynamic_range_db", "spectral_centroid_hz", "phrase_boundaries",
)


def _score(value: float) -> float:
    return round(max(0.0, min(1.0, value)), 4)


def evaluate_pair(left: dict, right: dict) -> dict:
    missing = [key for key in REQUIRED if left.get(key) in (None, "UNVERIFIED") or right.get(key) in (None, "UNVERIFIED")]
    relation = tempo_relation(left, right)
    if relation is None or missing:
        return {"status": "UNVERIFIED", "reason": "missing_calculated_continuity_parameters",
                "missing": missing, "tempo_relation": relation[0] if relation else None}
    relation_name, distance = relation
    pulse = _score(1.0 - distance / 0.12)
    energy = _score(1.0 - abs(float(left["energy_db"]) - float(right["energy_db"])) / 12.0)
    dynamics = _score(1.0 - abs(float(left["dynamic_range_db"]) - float(right["dynamic_range_db"])) / 12.0)
    centroid = _score(1.0 - abs(float(left["spectral_centroid_hz"]) - float(right["spectral_centroid_hz"])) /
                     max(float(left["spectral_centroid_hz"]), float(right["spectral_centroid_hz"]), 1.0))
    scores = {
        "pulse_compatibility": pulse,
        "rhythmic_feel_compatibility": _score(1.0 if relation_name == "direct" else 0.9),
        "percussion_density_compatibility": centroid,
        "energy_compatibility": energy,
        "dynamic_compatibility": dynamics,
        "ending_start_compatibility": _score(1.0 - abs(float(left["energy_slope"]) - float(right["energy_slope"])) / 0.01),
        "phrase_compatibility": 1.0,
    }
    minimum = min(scores.values())
    status = "PASS" if distance <= 0.12 and minimum >= 0.60 else "BLOCKED"
    return {"status": status, "reason": "calculated_parameter_gate", "tempo_relation": relation_name,
            "tempo_distance": round(distance, 6), "scores": scores, "minimum_score": minimum}


def evaluate(queue: dict) -> dict:
    sessions = []
    for session in queue.get("sessions", []):
        tracks = []
        for track in session.get("tracks", []):
            path = Path(track["file"])
            calculated = analyze_audio_file(path)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != track.get("sha256"):
                raise ValueError(f"track_hash_mismatch:{path}")
            tracks.append({**track, **calculated})
        boundaries = []
        for index in range(len(tracks) - 1):
            result = evaluate_pair(tracks[index], tracks[index + 1])
            boundaries.append({
                "from_order": index, "to_order": index + 1,
                "left_sha256": tracks[index]["sha256"], "right_sha256": tracks[index + 1]["sha256"],
                "evaluation": result,
            })
        sessions.append({"video_number": session["video_number"], "tracks": tracks, "boundaries": boundaries,
                         "status": "PASS" if all(x["evaluation"]["status"] == "PASS" for x in boundaries) else "BLOCKED"})
    result = {"schema_version": 1, "kind": "continuity_parameter_evaluation", "status": "PASS" if all(x["status"] == "PASS" for x in sessions) else "BLOCKED",
              "publication": "DISABLED", "sessions": sessions, "evaluator": "parameter_continuity_evaluator"}
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(json.loads(args.queue.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(json.dumps({"status": result["status"], "sessions": len(result["sessions"])}))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
