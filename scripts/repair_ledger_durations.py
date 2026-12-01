#!/usr/bin/env python3
"""Fill missing durations for already-approved, hash-bound ledger artifacts.

This repair changes no approval, rights, upload, or publication field. It only
adds a measured duration after verifying the artifact hash recorded in the
ledger.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

try:
    from scripts.path_refs import resolve_repo_ref
except ModuleNotFoundError:  # direct execution
    from path_refs import resolve_repo_ref


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def duration(path: Path) -> float:
    value = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", str(path),
    ], text=True).strip()
    return float(value)


def repair(ledger_path: Path) -> dict:
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    changed = []
    for request_id, request in ledger.get("requests", {}).items():
        if request.get("status") != "RIGHTS_VERIFIED_PENDING_PRIVATE_UPLOAD":
            continue
        if request.get("artifact_kind") != "audio" or request.get("duration_seconds") is not None:
            continue
        artifact = resolve_repo_ref(request["artifact"])
        if not artifact.is_file() or digest(artifact) != request.get("artifact_sha256"):
            raise RuntimeError(f"artifact_hash_or_file_invalid:{request_id}")
        measured = round(duration(artifact), 6)
        request["duration_seconds"] = measured
        request.setdefault("events", []).append({
            "type": "technical_duration_repaired",
            "duration_seconds": measured,
            "artifact_sha256": request["artifact_sha256"],
        })
        changed.append({"request_id": request_id, "duration_seconds": measured})
    temporary = ledger_path.with_suffix(ledger_path.suffix + ".tmp")
    temporary.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(ledger_path)
    return {"changed": changed, "publication": "DISABLED"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(repair(args.ledger.resolve()), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
