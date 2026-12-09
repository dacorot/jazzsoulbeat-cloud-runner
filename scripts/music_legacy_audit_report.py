#!/usr/bin/env python3
"""Complete a legacy production report so the objective QC can measure it.

The originals persisted in the private custody before the genre-signature
contract existed do not carry `genre_signature` nor
`genre_authenticity_status`, and the harmonized technical QC refuses them
before it measures a single sample. That leaves the first real originals
unaudited for the very reason that they are old.

This module completes only those two descriptive fields, and it takes both
of them from sources that belong to the record itself:

- the genre signature is the project's own canonical description of the
  category the report declares (`scripts.music_briefs.GENRE_SIGNATURES`);
- the genre authenticity state is the report's own editorial verdict, which
  is one of the two pending names.

Every added field is recorded in `legacy_audit_enrichment` together with its
source, so the audit trail shows exactly what was completed and why. The
module never changes an approval, a rights state or a publication state, it
never writes over the original report, and it never approves anything.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from scripts.music_briefs import GENRE_SIGNATURES

PENDING_VERDICTS = {
    "PENDING_AGENT_MUSICAL_EVALUATION",
    "PENDING_HUMAN_LISTENING",
}


class LegacyAuditError(ValueError):
    """Raised when a legacy report can not be completed without guessing."""


def complete_report(report: dict) -> tuple[dict, dict]:
    """Return the completed report and the record of what was completed."""
    if not isinstance(report, dict):
        raise LegacyAuditError("production_report_must_be_an_object")
    completed = dict(report)
    added: dict[str, dict] = {}

    signature = str(completed.get("genre_signature") or "").strip()
    if not signature:
        category = completed.get("category")
        if not isinstance(category, str) or category not in GENRE_SIGNATURES:
            raise LegacyAuditError("legacy_report_has_no_known_category_signature")
        completed["genre_signature"] = GENRE_SIGNATURES[category]
        added["genre_signature"] = {
            "value_source": "scripts.music_briefs.GENRE_SIGNATURES",
            "value_key": category,
            "reason": "the legacy record predates the genre-signature contract",
        }

    authenticity = str(completed.get("genre_authenticity_status") or "").strip()
    if not authenticity:
        verdict = completed.get("editorial_verdict")
        if verdict not in PENDING_VERDICTS:
            raise LegacyAuditError("legacy_report_has_no_pending_editorial_verdict")
        completed["genre_authenticity_status"] = verdict
        added["genre_authenticity_status"] = {
            "value_source": "editorial_verdict",
            "value_key": "editorial_verdict",
            "reason": "the legacy record named the same pending state under another field",
        }

    enrichment = {
        "schema": "jsb.legacy-audit-report-enrichment.v1",
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "added_fields": added,
        "rights_verified": False,
        "creative_approval": False,
        "eligible_for_video_assembly": False,
        "publication_status": "NOT_PUBLISHED",
        "note": (
            "Only descriptive fields were completed so the objective QC can "
            "measure the audio. No approval, rights or publication state was "
            "changed and the original record stays untouched."
        ),
    }
    completed["legacy_audit_enrichment"] = enrichment
    return completed, enrichment


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(json.dumps({
            "status": "BLOCKED_LEGACY_AUDIT_REPORT",
            "error": f"cannot_read_production_report:{exc}"[:300],
        }, ensure_ascii=False))
        return 1
    try:
        completed, enrichment = complete_report(report)
    except LegacyAuditError as exc:
        print(json.dumps({
            "status": "BLOCKED_LEGACY_AUDIT_REPORT",
            "error": str(exc)[:300],
            "creative_approval": False,
            "rights_verified": False,
            "publication_status": "NOT_PUBLISHED",
        }, ensure_ascii=False))
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(completed, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(json.dumps({
        "status": "LEGACY_AUDIT_REPORT_COMPLETED",
        "output": str(args.output),
        "added_fields": sorted(enrichment["added_fields"]),
        "creative_approval": False,
        "rights_verified": False,
        "publication_status": "NOT_PUBLISHED",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
