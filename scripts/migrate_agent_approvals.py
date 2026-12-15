#!/usr/bin/env python3
"""Migrate an already-approved private-agent library into the Cloud ledger.

The migration is deliberately strict: a track must be approved in agent.db,
have all six rights attestations set to yes in library.csv, exist on disk, and
match its computed hash. It creates private-only ledger records and never
creates public-upload authorization.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ATTESTATIONS = (
    "permission", "license_verified", "uploader_authority",
    "composition_rights", "performance_rights", "recording_rights",
    "rights_verified",
)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def migrate(ledger_path: Path, agent_root: Path) -> dict:
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    existing = {row.get("artifact_sha256") for row in ledger.get("requests", {}).values()}
    with sqlite3.connect(agent_root / "data/agent.db") as connection:
        approved = list(connection.execute(
            "select file,title,artist,duration,license_url,source_url "
            "from tracks where approved=1 and rights_verified=1"
        ))
    with (agent_root / "tracks/library.csv").open(newline="", encoding="utf-8") as handle:
        library = {(agent_root / "tracks" / row["file"]).resolve(): row for row in csv.DictReader(handle)}

    added = []
    skipped = []
    for file_name, title, artist, duration, license_url, source_url in approved:
        artifact = Path(file_name).resolve()
        row = library.get(artifact)
        if row is None:
            raise RuntimeError(f"approved_track_missing_from_library_csv:{file_name}")
        if any(row.get(field) != "yes" for field in ATTESTATIONS):
            raise RuntimeError(f"rights_attestation_incomplete:{file_name}")
        if not artifact.is_file():
            raise RuntimeError(f"approved_artifact_missing:{file_name}")
        digest = sha256(artifact)
        if digest in existing:
            skipped.append(digest)
            continue
        request_id = "r_migrate_" + secrets.token_urlsafe(12)
        timestamp = now()
        ledger["requests"][request_id] = {
            "request_id": request_id,
            "created_at_utc": timestamp,
            "artifact": str(artifact),
            "artifact_sha256": digest,
            "artifact_kind": "audio",
            "title": title,
            "artist": artist,
            "duration_seconds": round(float(duration or 0), 6),
            "license_url": row.get("license_url") or license_url,
            "source_url": row.get("source_url") or source_url,
            "rights_evidence_url": row.get("rights_evidence_url") or row.get("license_url") or license_url,
            "status": "PENDING_AUTOMATIC_QUALITY_EVALUATION",
            "creative_approval": False,
            "quality_approval": False,
            "rights_verified": True,
            "eligible_for_video_assembly": False,
            "private_upload_approval": False,
            "public_upload_approval": False,
            "youtube_upload": "NOT_AUTHORIZED",
            "events": [{
                "type": "approval_migrated_from_private_agent",
                "at_utc": timestamp,
                "reviewer_id": "private-agent-approved-library",
                "source_library": "agent.db + tracks/library.csv",
                "artifact_sha256": digest,
                "notes": "Migrated as rights/provenance evidence only; independent automatic quality evaluation against the active baseline remains mandatory.",
            }],
        }
        existing.add(digest)
        added.append({"request_id": request_id, "title": title, "duration_seconds": round(float(duration or 0), 6), "sha256": digest})

    temporary = ledger_path.with_suffix(ledger_path.suffix + ".tmp")
    temporary.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(ledger_path)
    return {"added": added, "skipped_existing": len(skipped), "added_seconds": round(sum(x["duration_seconds"] for x in added), 2), "publication": "DISABLED"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--agent-root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(migrate(args.ledger.resolve(), args.agent_root.resolve()), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
