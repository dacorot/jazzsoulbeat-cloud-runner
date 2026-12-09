"""The second automated gate must approve nothing and certify no musical merit.

The gate sits between the technical QC and the musical evaluation of an
original candidate. It proves that the candidate is technically sound and
that rights, creative approval, video eligibility and publication are all
still locked, and it decides nothing about the music itself.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts import music_pre_review_gate as gate

ROOT = Path(__file__).resolve().parents[1]

BASE_REPORT = {
    "status": "generated_audio_pending_agent_evaluation",
    "editorial_verdict": "PENDING_AGENT_MUSICAL_EVALUATION",
    "genre_authenticity_status": "PENDING_AGENT_MUSICAL_EVALUATION",
    "quality_gate": "MUST_IMPROVE_APPROVED_BASELINE",
    "baseline_reference": "Moonlit Coffeehouse / run 45646476397",
    "genre": "jazz",
    "genre_signature": "extended harmony, comping, melodic improvisation",
    "creative_approval": False,
    "rights_verified": False,
    "eligible_for_video_assembly": False,
    "publication_status": "NOT_PUBLISHED",
}
TECHNICAL_QA = {"status": "PASS_TECHNICAL_AUDIO_ONLY"}


class PreEvaluationGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.report_path = self.folder / "production_report.json"
        self.technical_path = self.folder / "TECHNICAL_AUDIO_QA.json"
        self.output_path = self.folder / "PRE_EVALUATION_GATE.json"
        self.report = dict(BASE_REPORT)
        self.write()

    def write(self):
        self.report_path.write_text(json.dumps(self.report), encoding="utf-8")
        self.technical_path.write_text(json.dumps(TECHNICAL_QA), encoding="utf-8")

    def run_gate(self):
        return subprocess.run(
            [sys.executable, "-m", "scripts.music_pre_review_gate",
             "--report", str(self.report_path),
             "--technical-qa", str(self.technical_path),
             "--output", str(self.output_path)],
            cwd=ROOT, capture_output=True, text=True,
        )

    def outcome(self):
        return json.loads(self.output_path.read_text(encoding="utf-8"))

    def test_candidate_passes_into_the_evaluation_without_being_approved(self):
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stderr)
        outcome = self.outcome()
        self.assertEqual(outcome["status"], "PASS_SECOND_AUTOMATED_GATE")
        self.assertEqual(outcome["errors"], [])
        self.assertIs(outcome["agent_evaluation_required"], True)
        self.assertIs(outcome["human_review_required"], True)
        self.assertEqual(outcome["human_review_stage"], "PUBLICATION_AND_DELIVERY")
        self.assertIs(outcome["creative_approval"], False)
        self.assertIs(outcome["rights_verified"], False)
        self.assertIs(outcome["eligible_for_video_assembly"], False)

    def test_candidate_persisted_before_the_harmonization_still_passes(self):
        self.report["status"] = "generated_audio_needs_human_review"
        self.report["editorial_verdict"] = "PENDING_HUMAN_LISTENING"
        self.report["genre_authenticity_status"] = "PENDING_HUMAN_LISTENING"
        self.write()
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.outcome()["status"], "PASS_SECOND_AUTOMATED_GATE")

    def test_approved_candidate_is_not_accepted(self):
        self.report["status"] = "generated_audio_approved"
        self.write()
        result = self.run_gate()
        self.assertEqual(result.returncode, 1)
        self.assertIn("producer_status_not_pending_evaluation", self.outcome()["errors"])

    def test_missing_technical_qa_blocks(self):
        self.technical_path.write_text(json.dumps({"status": "BLOCKED"}), encoding="utf-8")
        result = self.run_gate()
        self.assertEqual(result.returncode, 1)
        self.assertIn("technical_gate_not_passed", self.outcome()["errors"])

    def test_creative_approval_blocks(self):
        self.report["creative_approval"] = True
        self.write()
        result = self.run_gate()
        self.assertEqual(result.returncode, 1)
        self.assertIn("creative_approval_must_remain_false", self.outcome()["errors"])

    def test_verified_rights_block(self):
        self.report["rights_verified"] = True
        self.write()
        result = self.run_gate()
        self.assertEqual(result.returncode, 1)
        self.assertIn("rights_must_remain_unverified", self.outcome()["errors"])

    def test_video_eligibility_blocks(self):
        self.report["eligible_for_video_assembly"] = True
        self.write()
        result = self.run_gate()
        self.assertEqual(result.returncode, 1)
        self.assertIn("video_eligibility_must_remain_false", self.outcome()["errors"])

    def test_publication_blocks(self):
        self.report["publication_status"] = "PUBLISHED"
        self.write()
        result = self.run_gate()
        self.assertEqual(result.returncode, 1)
        self.assertIn("publication_must_remain_disabled", self.outcome()["errors"])

    def test_blank_genre_signature_blocks(self):
        self.report["genre_signature"] = "   "
        self.write()
        result = self.run_gate()
        self.assertEqual(result.returncode, 1)
        self.assertIn("genre_signature_missing", self.outcome()["errors"])

    def test_unreadable_inputs_fail_closed(self):
        self.report_path.unlink()
        result = self.run_gate()
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any(item.startswith("cannot_read_gate_inputs") for item in self.outcome()["errors"]))

    def test_gate_module_exposes_both_pending_states(self):
        self.assertIn("generated_audio_pending_agent_evaluation", gate.PENDING_STATES)
        self.assertIn("generated_audio_needs_human_review", gate.PENDING_STATES)
        self.assertIn("PENDING_AGENT_MUSICAL_EVALUATION", gate.PENDING_VERDICTS)
        self.assertIn("PENDING_HUMAN_LISTENING", gate.PENDING_VERDICTS)
