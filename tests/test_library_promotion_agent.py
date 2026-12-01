import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.library_promotion_agent import BASELINE_PATH, promote


class LibraryPromotionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.receipt = Path(self.temp.name) / "quality-receipt.json"
        self.addCleanup(self.temp.cleanup)

    def candidate(self, **overrides):
        artifact = Path(self.temp.name) / "blue.mp3"
        artifact.write_bytes(b"synthetic approved audio")
        artifact_sha256 = hashlib.sha256(artifact.read_bytes()).hexdigest()
        dimensions = {name: {"improved": True} for name in (
            "composition", "harmony", "groove", "instrumentation", "realism",
            "continuity", "technical_audio", "listener_experience")}
        self.receipt.write_text(json.dumps({
            "evaluator_id": "music_quality_evaluator",
            "human_approval": False,
            "independence_attestation": {
                "evaluator_id": "music_quality_evaluator",
                "worker_id": "cloud-audio-worker-1",
                "authenticated": True,
                "audio_accessed": True,
                "cloud_runtime_attested": True,
                "analysis_ref": "cloud://evals/eval-blue-1",
            },
            "decision": "APPROVED_IMPROVED",
            "baseline_sha256": "0d72197346c8eb3b13c0bb3ac8e440ca99d0ffb1c882023bf74216d510eda26b",
            "candidate_sha256": artifact_sha256,
            "criteria_sha256": hashlib.sha256(BASELINE_PATH.read_bytes()).hexdigest(),
            "improvement_evidence": {"evaluation_id": "eval-blue-1", "dimensions": dimensions},
        }), encoding="utf-8")
        row = {
            "decision": "ELIGIBLE_FOR_LIBRARY", "rights_verified": True,
            "eligible_for_video_assembly": True, "title": "Blue Hour",
            "artist": "Artist", "artifact": str(artifact),
            "artifact_sha256": artifact_sha256, "duration_seconds": 240,
            "license_name": "CC BY 4.0", "source_url": "https://example.test/blue",
            "attribution": "Artist — CC BY 4.0",
            "quality_status": "APPROVED_IMPROVED",
            "baseline_sha256": "0d72197346c8eb3b13c0bb3ac8e440ca99d0ffb1c882023bf74216d510eda26b",
            "improvement_evidence": {
                "evaluation_id": "eval-blue-1",
                "dimensions": {name: {"improved": True} for name in (
                    "composition", "harmony", "groove", "instrumentation", "realism",
                    "continuity", "technical_audio", "listener_experience")},
            },
            "quality_evaluation_receipt": str(self.receipt),
        }
        row.update(overrides)
        return row

    def test_promotes_only_eligible_hash_bound_candidate(self):
        result = promote([self.candidate()])
        self.assertEqual(len(result["approved"]), 1)
        self.assertEqual(result["approved_seconds"], 240)

    def test_rejects_ambiguous_candidate(self):
        result = promote([self.candidate(decision="REJECTED_INCOMPLETE_RIGHTS")])
        self.assertEqual(result["approved"], [])
        self.assertIn("rights_decision_not_eligible", result["rejected"][0]["reasons"])

    def test_rejects_duplicate_hash(self):
        result = promote([self.candidate()], existing=[self.candidate()])
        self.assertEqual(result["approved"], [])
        self.assertIn("duplicate_artifact_hash", result["rejected"][0]["reasons"])

    def test_requires_explicit_non_human_quality_approval(self):
        candidate = self.candidate()
        payload = json.loads(self.receipt.read_text(encoding="utf-8"))
        payload.pop("human_approval")
        self.receipt.write_text(json.dumps(payload), encoding="utf-8")
        result = promote([candidate])
        self.assertEqual(result["approved"], [])
        self.assertIn("human_music_approval_must_be_explicitly_false",
                      result["rejected"][0]["reasons"])

    def test_rejects_nominal_evaluator_without_independence_attestation(self):
        candidate = self.candidate()
        payload = json.loads(self.receipt.read_text(encoding="utf-8"))
        payload.pop("independence_attestation")
        self.receipt.write_text(json.dumps(payload), encoding="utf-8")
        result = promote([candidate])
        self.assertEqual(result["approved"], [])
        self.assertIn("independent_quality_attestation_required",
                      result["rejected"][0]["reasons"])

    def test_rejects_replaced_artifact_before_promotion(self):
        candidate = self.candidate()
        Path(candidate["artifact"]).write_bytes(b"substituted audio")
        result = promote([candidate])
        self.assertEqual(result["approved"], [])
        self.assertIn("candidate_artifact_hash_mismatch",
                      result["rejected"][0]["reasons"])

    def test_rejects_symlink_artifact_before_promotion(self):
        candidate = self.candidate()
        target = Path(self.temp.name) / "target.mp3"
        target.write_bytes(b"synthetic approved audio")
        Path(candidate["artifact"]).unlink()
        Path(candidate["artifact"]).symlink_to(target)
        result = promote([candidate])
        self.assertEqual(result["approved"], [])
        self.assertIn("candidate_artifact_hash_mismatch",
                      result["rejected"][0]["reasons"])


if __name__ == "__main__":
    unittest.main()
