#!/usr/bin/env python3
"""Fail-closed ledger invariant gate for production assembly.

An entry cannot claim assembly eligibility unless automatic quality approval and
rights verification are both true. This is a read-only check; it never repairs
historical rows or changes approval state.
"""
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


def audit(ledger_path: Path) -> dict:
    try:
        ledger = json.loads(Path(ledger_path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        return {"status": "BLOCKED", "reason": f"ledger_unreadable:{type(exc).__name__}",
                "inconsistent_eligibility_count": 0, "invalid_quality_approval_count": 0,
                "publication": "DISABLED"}
    requests = ledger.get("requests", {})
    if not isinstance(requests, dict):
        return {"status": "BLOCKED", "reason": "ledger_requests_not_object",
                "inconsistent_eligibility_count": 0, "invalid_quality_approval_count": 0,
                "publication": "DISABLED"}
    count = sum(
        row.get("eligible_for_video_assembly") is True
        and (row.get("quality_approval") is not True or row.get("rights_verified") is not True)
        for row in requests.values() if isinstance(row, dict)
    )
    invalid_quality = sum(
        row.get("artifact_kind") == "audio"
        and row.get("quality_approval") is True
        and bool(_quality_gate(row))
        for row in requests.values() if isinstance(row, dict)
    )
    artifact_hash_mismatches = 0
    for row in requests.values():
        if not isinstance(row, dict) or row.get("eligible_for_video_assembly") is not True:
            continue
        artifact = resolve_repo_ref(row.get("artifact", ""))
        expected = str(row.get("artifact_sha256") or "")
        if (not artifact.is_file() or artifact.is_symlink()
                or hashlib.sha256(artifact.read_bytes()).hexdigest() != expected):
            artifact_hash_mismatches += 1
    return {
        "status": "PASS" if count == 0 and invalid_quality == 0 and artifact_hash_mismatches == 0 else "BLOCKED",
        "inconsistent_eligibility_count": count,
        "invalid_quality_approval_count": invalid_quality,
        "artifact_hash_mismatch_count": artifact_hash_mismatches,
        "request_count": len(requests),
        "publication": "DISABLED",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.ledger)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
