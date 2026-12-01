import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "approval_gate.py"


class ApprovalGateTests(unittest.TestCase):
    def quality_evidence(self, folder):
        path = folder / "quality.json"
        artifact = folder / "candidate.mp3"
        candidate_sha = __import__("hashlib").sha256(artifact.read_bytes()).hexdigest()
        baseline_path = ROOT / "config/music_quality_baseline.json"
        criteria_sha = __import__("hashlib").sha256(baseline_path.read_bytes()).hexdigest()
        path.write_text(json.dumps({
            "evaluator_id": "music_quality_evaluator",
            "human_approval": False,
            "independence_attestation": {
                "evaluator_id": "music_quality_evaluator",
                "worker_id": "cloud-audio-worker-test",
                "authenticated": True,
                "audio_accessed": True,
                "cloud_runtime_attested": True,
                "analysis_ref": "cloud://evals/eval-test",
            },
            "decision": "APPROVED_IMPROVED",
            "quality_status": "APPROVED_IMPROVED",
            "baseline_sha256": "0d72197346c8eb3b13c0bb3ac8e440ca99d0ffb1c882023bf74216d510eda26b",
            "candidate_sha256": candidate_sha,
            "criteria_sha256": criteria_sha,
            "improvement_evidence": {
                "evaluation_id": "eval-test",
                "dimensions": {name: {"improved": True} for name in (
                    "composition", "harmony", "groove", "instrumentation", "realism",
                    "continuity", "technical_audio", "listener_experience")},
            },
        }), encoding="utf-8")
        return path

    def run_cli(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            cwd=ROOT, text=True, capture_output=True, env=env,
        )

    def test_exact_hash_and_single_use_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            artifact = folder / "candidate.mp3"
            ledger = folder / "approval.json"
            artifact.write_bytes(b"original audio")
            quality = self.quality_evidence(folder)
            created = self.run_cli("create-request", "--artifact", artifact, "--ledger", ledger)
            self.assertEqual(created.returncode, 0, created.stderr)
            request_id = json.loads(created.stdout)["request_id"]
            self.assertTrue(request_id.startswith("r_"))
            approved = self.run_cli("automatic-quality", "--request-id", request_id,
                                    "--quality-evidence", quality, "--ledger", ledger)
            self.assertEqual(approved.returncode, 0, approved.stderr)
            reused = self.run_cli("automatic-quality", "--request-id", request_id,
                                  "--quality-evidence", quality, "--ledger", ledger)
            self.assertNotEqual(reused.returncode, 0)
            state = json.loads(ledger.read_text())
            request = state["requests"][request_id]
            self.assertFalse(request["human_approval"])
            self.assertTrue(request["creative_approval"])
            self.assertFalse(request["rights_verified"])
            self.assertEqual(request["youtube_upload"], "NOT_AUTHORIZED")

    def test_repo_quality_receipt_reference_is_portable(self):
        from scripts.approval_gate import _portable_receipt_ref
        self.assertEqual(_portable_receipt_ref(ROOT / "music-production/evidence/quality.json"),
                         "music-production/evidence/quality.json")

    def test_changed_artifact_and_unknown_reviewer_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            artifact = folder / "candidate.mp3"
            ledger = folder / "approval.json"
            artifact.write_bytes(b"original audio")
            quality = self.quality_evidence(folder)
            created = self.run_cli("create-request", "--artifact", artifact, "--ledger", ledger)
            request_id = json.loads(created.stdout)["request_id"]
            artifact.write_bytes(b"tampered audio")
            environment = {**os.environ, "JAZZ_SOUL_BEAT_REVIEWER_ID": "owner-1"}
            changed = self.run_cli("decide", "--request-id", request_id, "--artifact", artifact,
                                   "--reviewer-id", "owner-1", "--decision", "approve",
                                   "--ledger", ledger, env=environment)
            self.assertNotEqual(changed.returncode, 0)
            unknown = self.run_cli("decide", "--request-id", request_id, "--artifact", artifact,
                                   "--reviewer-id", "attacker", "--decision", "approve",
                                   "--ledger", ledger, env=environment)
            self.assertNotEqual(unknown.returncode, 0)

    def test_rights_review_requires_creative_approval_and_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            artifact = folder / "candidate.mp3"
            ledger = folder / "approval.json"
            artifact.write_bytes(b"original audio")
            quality = self.quality_evidence(folder)
            created = self.run_cli("create-request", "--artifact", artifact, "--ledger", ledger)
            request_id = json.loads(created.stdout)["request_id"]
            env = {**os.environ, "JAZZ_SOUL_BEAT_REVIEWER_ID": "owner-1",
                   "JAZZ_SOUL_BEAT_RIGHTS_REVIEWER_ID": "rights-1"}
            blocked = self.run_cli("rights-review", "--request-id", request_id,
                                   "--reviewer-id", "rights-1", "--decision", "verify",
                                   "--evidence-url", "https://example.test/license",
                                   "--notes", "reviewed", "--ledger", ledger, env=env)
            self.assertNotEqual(blocked.returncode, 0)

            approved = self.run_cli("automatic-quality", "--request-id", request_id,
                                    "--quality-evidence", quality, "--ledger", ledger)
            self.assertEqual(approved.returncode, 0, approved.stderr)
            no_https = self.run_cli("rights-review", "--request-id", request_id,
                                    "--reviewer-id", "rights-1", "--decision", "verify",
                                    "--evidence-url", "http://example.test/license",
                                    "--notes", "reviewed", "--ledger", ledger, env=env)
            self.assertNotEqual(no_https.returncode, 0)
            verified = self.run_cli("rights-review", "--request-id", request_id,
                                    "--reviewer-id", "rights-1", "--decision", "verify",
                                    "--evidence-url", "https://example.test/license",
                                    "--notes", "Human rights review completed.", "--ledger", ledger, env=env)
            self.assertEqual(verified.returncode, 0, verified.stderr)
            state = json.loads(ledger.read_text())["requests"][request_id]
            self.assertTrue(state["rights_verified"])
            self.assertTrue(state["eligible_for_video_assembly"])
            self.assertFalse(state["private_upload_approval"])

    def test_audio_rights_review_cannot_bypass_quality_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            artifact = folder / "candidate.mp3"
            ledger = folder / "approval.json"
            artifact.write_bytes(b"audio")
            digest = __import__("hashlib").sha256(b"audio").hexdigest()
            ledger.write_text(json.dumps({"schema_version": 1, "requests": {
                "r_audio": {"artifact": str(artifact), "artifact_sha256": digest,
                             "artifact_kind": "audio", "status": "CREATIVE_APPROVED_PENDING_RIGHTS",
                             "creative_approval": True, "quality_approval": False,
                             "rights_verified": False, "events": []}
            }}), encoding="utf-8")
            env = {**os.environ, "JAZZ_SOUL_BEAT_RIGHTS_REVIEWER_ID": "rights-1"}
            blocked = self.run_cli("rights-review", "--request-id", "r_audio",
                                   "--reviewer-id", "rights-1", "--decision", "verify",
                                   "--evidence-url", "https://example.test/license",
                                   "--notes", "reviewed", "--ledger", ledger, env=env)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("automatic_quality_approval_missing", blocked.stdout)

    def test_audio_creative_human_decision_is_rejected_even_if_state_is_tampered(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            artifact = folder / "candidate.mp3"
            ledger = folder / "approval.json"
            artifact.write_bytes(b"audio")
            digest = __import__("hashlib").sha256(b"audio").hexdigest()
            ledger.write_text(json.dumps({"schema_version": 1, "requests": {
                "r_audio": {"artifact": str(artifact), "artifact_sha256": digest,
                             "artifact_kind": "audio", "status": "PENDING_HUMAN_REVIEW",
                             "human_approval": False, "creative_approval": False,
                             "rights_verified": False, "events": []}
            }}), encoding="utf-8")
            env = {**os.environ, "JAZZ_SOUL_BEAT_REVIEWER_ID": "owner-1"}
            blocked = self.run_cli("decide", "--request-id", "r_audio", "--artifact", artifact,
                                   "--reviewer-id", "owner-1", "--decision", "approve",
                                   "--ledger", ledger, env=env)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("routine_audio_human_approval_disabled", blocked.stdout)

    def test_automatic_quality_rechecks_artifact_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            artifact = folder / "candidate.mp3"
            ledger = folder / "approval.json"
            artifact.write_bytes(b"original")
            quality = self.quality_evidence(folder)
            created = self.run_cli("create-request", "--artifact", artifact, "--ledger", ledger)
            request_id = json.loads(created.stdout)["request_id"]
            artifact.write_bytes(b"tampered")
            blocked = self.run_cli("automatic-quality", "--request-id", request_id,
                                   "--quality-evidence", quality, "--ledger", ledger)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("artifact_hash_changed", blocked.stdout)

    def test_audio_rights_review_revalidates_quality_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            artifact = folder / "candidate.mp3"
            ledger = folder / "approval.json"
            artifact.write_bytes(b"audio")
            digest = __import__("hashlib").sha256(b"audio").hexdigest()
            ledger.write_text(json.dumps({"schema_version": 1, "requests": {
                "r_audio": {"artifact": str(artifact), "artifact_sha256": digest,
                             "artifact_kind": "audio", "status": "CREATIVE_APPROVED_PENDING_RIGHTS",
                             "creative_approval": True, "quality_approval": True,
                             "quality_evaluation_receipt": str(folder / "missing-quality.json"),
                             "rights_verified": False, "events": []}
            }}), encoding="utf-8")
            env = {**os.environ, "JAZZ_SOUL_BEAT_RIGHTS_REVIEWER_ID": "rights-1"}
            blocked = self.run_cli("rights-review", "--request-id", "r_audio",
                                   "--reviewer-id", "rights-1", "--decision", "verify",
                                   "--evidence-url", "https://example.test/license",
                                   "--notes", "reviewed", "--ledger", ledger, env=env)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("automatic_quality_evidence_invalid", blocked.stdout)

    def test_private_upload_requires_the_rights_verified_state(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            artifact = folder / "video.mp4"
            ledger = folder / "approval.json"
            artifact.write_bytes(b"video")
            digest = __import__("hashlib").sha256(b"video").hexdigest()
            ledger.write_text(json.dumps({"schema_version": 1, "requests": {
                "r_video": {"artifact": str(artifact), "artifact_sha256": digest,
                            "artifact_kind": "video", "status": "CREATIVE_APPROVED_PENDING_RIGHTS",
                            "creative_approval": True, "rights_verified": True,
                            "eligible_for_video_assembly": True,
                            "private_upload_approval": False, "youtube_upload": "NOT_AUTHORIZED",
                            "events": []}
            }}), encoding="utf-8")
            from scripts.approval_gate import load, record_private_upload
            state = load(ledger)
            ok, reason, _ = record_private_upload(state, "r_video", artifact, "owner")
            self.assertFalse(ok)
            self.assertEqual(reason, "invalid_private_upload_state")

    def test_pending_raw_request_can_be_superseded_by_pending_master(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            raw = folder / "raw.wav"
            master = folder / "master.flac"
            ledger = folder / "approval.json"
            raw.write_bytes(b"raw")
            master.write_bytes(b"master")
            old_id = json.loads(self.run_cli("create-request", "--artifact", raw, "--ledger", ledger).stdout)["request_id"]
            new_id = json.loads(self.run_cli("create-request", "--artifact", master, "--ledger", ledger).stdout)["request_id"]
            result = self.run_cli("supersede", "--request-id", old_id,
                                  "--replacement-request-id", new_id, "--ledger", ledger)
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads(ledger.read_text())
            self.assertEqual(state["requests"][old_id]["status"], "SUPERSEDED")
            self.assertEqual(state["requests"][new_id]["status"], "PENDING_AUTOMATIC_QUALITY_EVALUATION")


if __name__ == "__main__":
    unittest.main()
