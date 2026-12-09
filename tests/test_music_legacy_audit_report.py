"""The legacy originals must stay auditable without being approved.

The first real originals in the private custody predate the genre-signature
contract. The audit completes only the descriptive fields that the
harmonized technical QC needs, takes them from the record itself and leaves
the original file untouched.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import music_legacy_audit_report as legacy


class LegacyAuditReportTests(unittest.TestCase):
    """Only descriptive fields are completed, and the trail says so."""

    def setUp(self):
        self.legacy = {
            "status": "generated_audio_needs_human_review",
            "category": "coffee_time",
            "title": "Rain on the Café Window",
            "editorial_verdict": "PENDING_HUMAN_LISTENING",
            "duration_actual_seconds": 180.0,
            "rights_verified": False,
            "creative_approval": False,
            "eligible_for_video_assembly": False,
            "publication_status": "NOT_PUBLISHED",
        }

    def test_the_signature_comes_from_the_canonical_category_map(self):
        completed, enrichment = legacy.complete_report(self.legacy)
        self.assertEqual(
            completed["genre_signature"],
            legacy.GENRE_SIGNATURES["coffee_time"],
        )
        self.assertEqual(
            enrichment["added_fields"]["genre_signature"]["value_key"], "coffee_time",
        )

    def test_the_authenticity_state_is_the_record_own_pending_verdict(self):
        completed, enrichment = legacy.complete_report(self.legacy)
        self.assertEqual(completed["genre_authenticity_status"], "PENDING_HUMAN_LISTENING")
        self.assertEqual(
            enrichment["added_fields"]["genre_authenticity_status"]["value_source"],
            "editorial_verdict",
        )

    def test_a_modern_report_is_not_rewritten(self):
        modern = dict(self.legacy)
        modern["genre_signature"] = "extended harmony, comping, melodic improvisation"
        modern["genre_authenticity_status"] = "PENDING_AGENT_MUSICAL_EVALUATION"
        completed, enrichment = legacy.complete_report(modern)
        self.assertEqual(completed["genre_signature"], modern["genre_signature"])
        self.assertEqual(completed["genre_authenticity_status"],
                         modern["genre_authenticity_status"])
        self.assertEqual(enrichment["added_fields"], {})

    def test_an_unknown_category_fails_closed(self):
        report = dict(self.legacy)
        report["category"] = "unknown-lane"
        with self.assertRaisesRegex(legacy.LegacyAuditError, "known_category_signature"):
            legacy.complete_report(report)

    def test_a_missing_pending_verdict_fails_closed(self):
        report = dict(self.legacy)
        report.pop("editorial_verdict")
        with self.assertRaisesRegex(legacy.LegacyAuditError, "pending_editorial_verdict"):
            legacy.complete_report(report)

    def test_the_completion_never_approves_anything(self):
        completed, enrichment = legacy.complete_report(self.legacy)
        self.assertIs(completed["rights_verified"], False)
        self.assertIs(completed["creative_approval"], False)
        self.assertIs(completed["eligible_for_video_assembly"], False)
        self.assertEqual(completed["publication_status"], "NOT_PUBLISHED")
        self.assertIs(enrichment["rights_verified"], False)
        self.assertIs(enrichment["creative_approval"], False)

    def test_the_original_report_is_never_written_over(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "production_report.json"
            original.write_text(json.dumps(self.legacy), encoding="utf-8")
            output = root / "audited_production_report.json"
            import sys
            argv = sys.argv
            sys.argv = ["music_legacy_audit_report", "--report", str(original),
                        "--output", str(output)]
            try:
                self.assertEqual(legacy.main(), 0)
            finally:
                sys.argv = argv
            self.assertEqual(json.loads(original.read_text(encoding="utf-8")), self.legacy)
            completed = json.loads(output.read_text(encoding="utf-8"))
            self.assertIn("legacy_audit_enrichment", completed)


if __name__ == "__main__":
    unittest.main()
