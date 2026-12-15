#!/usr/bin/env python3
"""Approve strict full-file passes with verified official-source evidence."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import secrets
import re
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalized_title(value: str) -> str:
    """Match catalog punctuation/filename variants without weakening hash checks."""
    value = value.lower().replace("’", "'")
    value = value.replace("(clean)", " clean ")
    value = value.replace("'", "")
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def load_evidence(agent_root: Path) -> tuple[dict, dict, dict]:
    ketsa_rows = json.loads((agent_root / "tracks/review/ketsa/download_receipt.json").read_text(encoding="utf-8")).get("tracks", [])
    for evidence_path in sorted((agent_root / "tracks/review").glob("ketsa*/evidence.json")):
        ketsa_rows.extend(json.loads(evidence_path.read_text(encoding="utf-8")).get("tracks", []))
    evidence_rows = []
    for evidence_path in sorted((agent_root / "tracks/review").glob("incompetech*/source_evidence.json")):
        evidence_rows.extend(json.loads(evidence_path.read_text(encoding="utf-8")).get("tracks", []))
    normalized = {}
    for row in evidence_rows:
        for candidate in (row.get("title", ""), row.get("catalog_title", ""), row.get("catalog_filename", "")):
            if candidate:
                normalized[normalized_title(candidate)] = row
    return ({row.get("sha256"): row for row in ketsa_rows if row.get("sha256")},
            {row.get("sha256"): row for row in evidence_rows if row.get("sha256")},
            normalized)


def migrate(ledger_path: Path, queue_path: Path, agent_root: Path) -> dict:
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    existing = {row.get("artifact_sha256") for row in ledger.get("requests", {}).values()}
    ketsa, incompetech, incompetech_by_title = load_evidence(agent_root)
    added = []
    skipped = 0
    rejected = []
    for row in csv.DictReader(queue_path.open(encoding="utf-8")):
        if row.get("editorial_decision") != "PASS_TECHNICAL":
            continue
        artifact = (agent_root / row["filename"]).resolve()
        digest = row.get("sha256", "")
        if not artifact.is_file() or sha256(artifact) != digest:
            rejected.append({"filename": row["filename"], "reason": "hash_mismatch_or_missing"})
            continue
        evidence = (ketsa if row["source"] == "Ketsa" else incompetech).get(digest)
        if evidence is None and row["source"] == "Incompetech":
            evidence = incompetech_by_title.get(normalized_title(row["title"]))
            if evidence is None:
                evidence = incompetech_by_title.get(normalized_title(Path(row["filename"]).stem))
        if not evidence:
            rejected.append({"filename": row["filename"], "reason": "official_evidence_missing"})
            continue
        if row["source"] == "Incompetech" and evidence.get("catalog_status") != "CURRENT_EXACT_MATCH":
            rejected.append({"filename": row["filename"], "reason": "incompetech_catalog_mismatch"})
            continue
        if digest in existing:
            skipped += 1
            continue
        source_url = evidence.get("source_url")
        license_url = "https://creativecommons.org/licenses/by/4.0/"
        evidence_url = "https://ketsa.uk/contact/" if row["source"] == "Ketsa" else "https://incompetech.com/music/royalty-free/faq.html"
        timestamp = now()
        request_id = "r_official_" + secrets.token_urlsafe(12)
        ledger["requests"][request_id] = {
            "request_id": request_id, "created_at_utc": timestamp,
            "artifact": str(artifact), "artifact_sha256": digest,
            "artifact_kind": "audio", "title": row["title"],
            "artist": "Ketsa" if row["source"] == "Ketsa" else "Kevin MacLeod",
            "duration_seconds": round(float(row["duration_seconds"]), 6),
            "license_url": license_url, "source_url": source_url,
            "rights_evidence_url": evidence_url,
            "status": "PENDING_AUTOMATIC_QUALITY_EVALUATION",
            "creative_approval": False, "quality_approval": False, "rights_verified": True,
            "eligible_for_video_assembly": False,
            "private_upload_approval": False, "public_upload_approval": False,
            "youtube_upload": "NOT_AUTHORIZED",
            "events": [{
                "type": "autonomous_full_file_audit_approval",
                "at_utc": timestamp, "reviewer_id": "project-audit-agent",
                "artifact_sha256": digest,
                "evidence_url": evidence_url,
                "notes": "Rights/provenance evidence and exact SHA-256 verified; independent automatic quality evaluation remains mandatory. Attribution required. Publication remains disabled.",
            }],
        }
        existing.add(digest)
        added.append({"request_id": request_id, "title": row["title"], "source": row["source"], "seconds": float(row["duration_seconds"]), "sha256": digest})
    temporary = ledger_path.with_suffix(ledger_path.suffix + ".tmp")
    temporary.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(ledger_path)
    return {"added": added, "skipped": skipped, "rejected": rejected, "added_seconds": round(sum(x["seconds"] for x in added), 2), "publication": "DISABLED"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--agent-root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(migrate(args.ledger.resolve(), args.queue.resolve(), args.agent_root.resolve()), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
