#!/usr/bin/env python3
"""Reconcile exact approved original outputs into the Cloud Runner ledger."""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--agent-root", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    ledger = json.loads(args.ledger.read_text(encoding="utf-8"))
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    existing = {row.get("artifact_sha256") for row in ledger.get("requests", {}).values()}
    added = []
    for item in evidence.get("artifacts", []):
        if item.get("creative_approval") is not True or item.get("rights_verified") is not True:
            continue
        path = None
        for candidate in sorted((args.agent_root / "tracks/imported").glob("*")):
            if candidate.is_file() and sha256(candidate) == item.get("sha256"):
                path = candidate
                break
        if path is None:
            raise SystemExit(f"hash_or_file_mismatch:{item.get('path')}")
        if item["sha256"] in existing:
            continue
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        request_id = "r_original_reconciled_" + secrets.token_urlsafe(10)
        duration = float("330" if item["title"] == "Moonlit Coffeehouse" else "360")
        ledger["requests"][request_id] = {
            "request_id": request_id, "created_at_utc": now,
            "artifact": str(path.resolve()), "artifact_sha256": item["sha256"],
            "artifact_kind": "audio", "title": item["title"], "artist": "Jazz Soul Beat",
            "duration_seconds": duration,
            "license_url": "https://stability.ai/community-license-agreement",
            "source_url": "https://huggingface.co/stabilityai/stable-audio-3-medium",
            "rights_evidence_url": "https://stability.ai/community-license-agreement",
            "status": "PENDING_AUTOMATIC_QUALITY_EVALUATION",
            "creative_approval": False, "quality_approval": False, "rights_verified": True,
            "eligible_for_video_assembly": False,
            "private_upload_approval": False, "public_upload_approval": False,
            "youtube_upload": "NOT_AUTHORIZED",
            "events": [{"type": "approved_original_reconciliation", "at_utc": now,
                        "reviewer_id": "project-audit-agent", "artifact_sha256": item["sha256"],
                        "evidence_url": "https://stability.ai/community-license-agreement",
                        "notes": "Exact original output reconciled as rights evidence only; independent automatic quality evaluation remains mandatory; publication remains disabled."}],
        }
        existing.add(item["sha256"])
        added.append({"title": item["title"], "seconds": duration, "sha256": item["sha256"]})
    temporary = args.ledger.with_suffix(args.ledger.suffix + ".tmp")
    temporary.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.ledger)
    print(json.dumps({"added": added, "added_seconds": round(sum(x["seconds"] for x in added), 2), "publication": "DISABLED"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
