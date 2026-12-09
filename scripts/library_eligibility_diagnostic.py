#!/usr/bin/env python3
"""Read-only eligibility diagnostic for the private music library.

The diagnostic reports what the private library actually contains. It never
downloads audio, never mutates a manifest, never approves rights and never
publishes. A technical or structural observation is not a musical approval:
the human listening belongs to publication and delivery and is never replaced
by this report.
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

# The states that name the gate that comes next. They stay valid so the
# originals already persisted in private custody remain auditable.
PENDING_STATES = {
    "generated_audio_pending_agent_evaluation",
    "generated_audio_needs_human_review",
}
APPROVED_STATES = {
    "approved",
    "admitted",
    "rights_verified",
}


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _library_rows(tracks_dir: Path) -> list[dict]:
    library = tracks_dir / "library.csv"
    if not library.is_file():
        return []
    try:
        with library.open("r", encoding="utf-8", newline="") as handle:
            return [dict(row) for row in csv.DictReader(handle)]
    except (OSError, csv.Error):
        return []


def _seconds(value: object) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return 0.0


def _is_truthy(value: object) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes"}


def collect(agent_root: Path) -> dict:
    """Describe the admitted tracks and the pending original candidates."""
    tracks_dir = agent_root / "tracks"
    rows = _library_rows(tracks_dir)
    admitted = []
    for row in rows:
        if not _is_truthy(row.get("rights_verified")):
            continue
        admitted.append({
            "title": row.get("title", ""),
            "genre": row.get("genre", ""),
            "duration_seconds": _seconds(row.get("duration_seconds") or row.get("duration")),
            "source": row.get("source", ""),
            "license": row.get("license", ""),
            "sha256": row.get("sha256", ""),
        })

    original_root = agent_root / "output" / "original-music"
    candidates = []
    if original_root.is_dir():
        for report_path in sorted(original_root.rglob("production_report.json")):
            report = _read_json(report_path)
            if not report:
                continue
            candidates.append({
                "run_id": report_path.parent.parent.name,
                "status": report.get("status", ""),
                "genre": report.get("genre", ""),
                "duration_seconds": _seconds(report.get("duration_actual_seconds")),
                "sha256": report.get("sha256", ""),
                "rights_verified": report.get("rights_verified"),
                "creative_approval": report.get("creative_approval"),
                "eligible_for_video_assembly": report.get("eligible_for_video_assembly"),
                "publication_status": report.get("publication_status", ""),
                "pending_evaluation": report.get("status") in PENDING_STATES,
                "approved_state": report.get("status") in APPROVED_STATES,
                "report_path": str(report_path.relative_to(agent_root)),
            })

    admitted_seconds = sum(item["duration_seconds"] for item in admitted)
    return {
        "schema": "jsb.library-eligibility-diagnostic.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "approved_rights_verified_count": len(admitted),
        "approved_rights_verified_seconds": round(admitted_seconds, 3),
        "library_rows_total": len(rows),
        "tracks": admitted,
        "recent_original_candidates": candidates,
        "rights_approved_by_this_report": 0,
        "audio_downloads": 0,
        "audio_modifications": 0,
        "publication": "DISABLED",
        "human_review_required": True,
        "human_review_stage": "PUBLICATION_AND_DELIVERY",
    }


def write_reports(report: dict, output: Path) -> tuple[Path, Path]:
    """Write the JSON report and its CSV companion.

    The output argument may point either at the JSON file or at the directory
    that must contain it, because both shapes appear in the cloud workflows.
    """
    output = Path(output)
    if output.suffix.lower() == ".json":
        json_path = output
        output_dir = output.parent
        csv_path = output_dir / (output.stem + ".csv")
    else:
        output_dir = output
        json_path = output_dir / "report.json"
        csv_path = output_dir / "report.csv"
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    fields = ["title", "genre", "duration_seconds", "source", "license", "sha256"]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in report["tracks"]:
            writer.writerow({key: item.get(key, "") for key in fields})
    return json_path, csv_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent-root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = collect(args.agent_root.resolve())
    json_path, csv_path = write_reports(report, args.output)
    print(json.dumps({
        "report": str(json_path),
        "csv": str(csv_path),
        "approved_rights_verified_count": report["approved_rights_verified_count"],
        "approved_rights_verified_seconds": report["approved_rights_verified_seconds"],
        "recent_original_candidates": len(report["recent_original_candidates"]),
        "rights_approved_by_this_report": 0,
        "publication": "DISABLED",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
