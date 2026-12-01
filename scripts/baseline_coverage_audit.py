#!/usr/bin/env python3
"""Read-only audit of baseline evidence coverage in the approval ledger."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from scripts.library_promotion_agent import _quality_gate
except ModuleNotFoundError:  # direct execution
    from library_promotion_agent import _quality_gate


def audit(ledger_path: Path, baseline_path: Path) -> dict:
    ledger = json.loads(Path(ledger_path).read_text(encoding="utf-8"))
    baseline = json.loads(Path(baseline_path).read_text(encoding="utf-8"))
    reference_hash = baseline["reference_sha256"]
    approved = []
    for request_id, row in ledger.get("requests", {}).items():
        if (row.get("artifact_kind") != "audio"
                or row.get("quality_approval") is not True
                or _quality_gate(row)):
            continue
        approved.append({
            "request_id": request_id,
            "quality_status": row.get("quality_status"),
            "baseline_sha256": row.get("baseline_sha256"),
            "legacy": not row.get("quality_status") and not row.get("baseline_sha256"),
            "improved_evidence": bool(row.get("improvement_evidence")),
        })
    legacy = [row for row in approved if row["legacy"]]
    covered = [row for row in approved if row["quality_status"] == "APPROVED_IMPROVED"
               and row["baseline_sha256"] == reference_hash and row["improved_evidence"]]
    invalid = [row for row in approved if row not in legacy and row not in covered]
    return {
        "audit": "music_quality_baseline_coverage",
        "status": "PASS" if not invalid else "BLOCKED",
        "policy_id": baseline["policy_id"],
        "baseline_title": baseline["reference_title"],
        "baseline_sha256": reference_hash,
        "approved_audio_count": len(approved),
        "legacy_approved_count": len(legacy),
        "new_policy_covered_count": len(covered),
        "invalid_or_incomplete_count": len(invalid),
        "legacy_policy": "historical approval retained; no retroactive evidence invented",
        "publication": "DISABLED",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.ledger, args.baseline)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
