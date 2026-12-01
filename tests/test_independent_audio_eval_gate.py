from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.independent_audio_eval_gate import validate


class IndependentAudioEvalGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.baseline = self.root / "baseline.json"
        self.baseline.write_text(json.dumps({
            "reference_sha256": "a" * 64,
            "required_state_for_new_song": "APPROVED_IMPROVED",
            "comparison_dimensions": ["composition", "harmony"],
        }), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _bundle(self):
        candidate = "b" * 64
        criteria = hashlib.sha256(self.baseline.read_bytes()).hexdigest()
        base = {
            "candidate_sha256": candidate,
            "baseline_sha256": "a" * 64,
            "criteria_sha256": criteria,
            "human_approval": False,
            "improvement_evidence": {
                "evaluation_id": "eval-bundle-1",
                "dimensions": {
                    "composition": {"improved": True},
                    "harmony": {"improved": True},
                },
            },
            "evaluations": [],
        }
        for index in (1, 2):
            base["evaluations"].append({
                "evaluator_id": f"evaluator-{index}",
                "worker_id": f"worker-{index}",
                "audio_capable": True,
                "authenticated": True,
                "audio_accessed": True,
                "cloud_runtime_attested": True,
                "source_run_id": f"run-{index}",
                "audio_access_method": "cloud_audio_reader",
                "analysis_ref": f"private-analysis-{index}",
                "skill_attestation_sha256": str(index) * 64,
                "technical_qc_sha256": str(index + 2) * 64,
                "criterion_scores": {"composition": 90, "harmony": 90},
                "critical_failures": [],
                "evidence_refs": [f"private-evidence-{index}"],
                "receipt_ref": f"private-receipt-{index}",
                "candidate_sha256": candidate,
                "baseline_sha256": "a" * 64,
                "criteria_sha256": criteria,
                "decision": "PASS",
                "critical_failure": False,
                "receipt_sha256": str(index) * 64,
            })
        base["peer_review"] = {
            "reviewer_id": "peer-1", "authenticated": True, "status": "PASS",
            "candidate_sha256": candidate, "criteria_sha256": criteria,
        }
        base["adjudication"] = {
            "adjudicator_id": "adjudicator-1", "authenticated": True, "decision": "APPROVED_IMPROVED",
            "critical_failure_veto": False, "candidate_sha256": candidate,
            "baseline_sha256": "a" * 64, "criteria_sha256": criteria,
        }
        return base

    def test_missing_bundle_is_not_an_approval(self):
        result = validate(self.root / "missing.json", self.baseline)
        self.assertEqual(result["status"], "BLOCKED")

    def test_duplicate_worker_is_blocked(self):
        bundle = self._bundle()
        bundle["evaluations"][1]["worker_id"] = bundle["evaluations"][0]["worker_id"]
        path = self.root / "bundle.json"
        path.write_text(json.dumps(bundle), encoding="utf-8")
        result = validate(path, self.baseline)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("duplicate_worker_identity", result["failures"])

    def test_complete_independent_bundle_passes(self):
        path = self.root / "bundle.json"
        path.write_text(json.dumps(self._bundle()), encoding="utf-8")
        result = validate(path, self.baseline)
        self.assertEqual(result["status"], "PASS")

    def test_missing_human_approval_declaration_blocks(self):
        bundle = self._bundle()
        bundle.pop("human_approval")
        path = self.root / "bundle.json"
        path.write_text(json.dumps(bundle), encoding="utf-8")
        result = validate(path, self.baseline)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("human_music_approval_must_be_explicitly_false", result["failures"])

    def test_evaluator_worker_identity_overlap_is_blocked(self):
        bundle = self._bundle()
        bundle["evaluations"][1]["worker_id"] = bundle["evaluations"][0]["evaluator_id"]
        path = self.root / "bundle.json"
        path.write_text(json.dumps(bundle), encoding="utf-8")
        result = validate(path, self.baseline)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("evaluator_worker_identity_overlap", result["failures"])

    def test_missing_strict_improvement_evidence_is_blocked(self):
        bundle = self._bundle()
        bundle.pop("improvement_evidence")
        path = self.root / "bundle.json"
        path.write_text(json.dumps(bundle), encoding="utf-8")
        result = validate(path, self.baseline)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("strict_improvement_evidence_missing", result["failures"])

    def test_peer_and_adjudicator_identity_overlap_is_blocked(self):
        bundle = self._bundle()
        bundle["adjudication"]["adjudicator_id"] = bundle["peer_review"]["reviewer_id"]
        path = self.root / "bundle.json"
        path.write_text(json.dumps(bundle), encoding="utf-8")
        result = validate(path, self.baseline)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("peer_adjudicator_identity_overlap", result["failures"])

    def test_invalid_evaluator_receipt_hash_is_blocked(self):
        bundle = self._bundle()
        bundle["evaluations"][0]["receipt_sha256"] = "not-a-sha256"
        path = self.root / "bundle.json"
        path.write_text(json.dumps(bundle), encoding="utf-8")
        result = validate(path, self.baseline)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("evaluation_1_receipt_hash_missing", result["failures"])


if __name__ == "__main__":
    unittest.main()
