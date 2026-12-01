import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "production_gate.py"
AGENT = Path("/home/dacorot/Work/Projects/jazzsoulbeat-agent-master")


class ProductionGateTests(unittest.TestCase):
    def run_gate(self, report, ledger, request_id, manifest=None):
        args = [sys.executable, str(SCRIPT), "--report", report, "--ledger", ledger,
                "--request-id", request_id, "--continuity-manifest", manifest or report]
        return subprocess.run(
            args, cwd=ROOT, text=True, capture_output=True,
            env={**__import__("os").environ, "JSB_AGENT_ROOT": str(AGENT)},
        )

    def test_pending_candidate_is_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "candidate.mp3"
            audio.write_bytes(b"audio")
            request_id = "request-1"
            (root / "ledger.json").write_text(json.dumps({"requests": {request_id: {
                "artifact_sha256": __import__("hashlib").sha256(b"audio").hexdigest(),
                "quality_approval": False, "creative_approval": False, "rights_verified": False,
                "eligible_for_video_assembly": False, "youtube_upload": "NOT_AUTHORIZED"
            }}}))
            (root / "report.json").write_text(json.dumps({"file": str(audio),
                "status": "generated_audio_pending_agent_evaluation"}))
            result = self.run_gate(root / "report.json", root / "ledger.json", request_id)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["status"], "BLOCKED")

    def test_all_independent_gates_are_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "candidate.mp3"
            audio.write_bytes(b"audio")
            digest = __import__("hashlib").sha256(b"audio").hexdigest()
            request_id = "request-1"
            complete = {"artifact_sha256": digest, "quality_approval": True, "creative_approval": True,
                        "rights_verified": True, "eligible_for_video_assembly": True,
                        "youtube_upload": "PRIVATE_ONLY_AUTHORIZED", "events": [{
                            "type": "rights_review", "decision": "verify",
                            "evidence_url": "https://example.test/rights",
                            "notes": "independent rights evidence",
                        }]}
            (root / "ledger.json").write_text(json.dumps({"requests": {request_id: complete}}))
            # The production report remains a technical, pending-review report;
            # human decisions live in the hash-bound ledger.
            (root / "report.json").write_text(json.dumps({"file": str(audio), "sha256": digest,
                "status": "generated_audio_pending_agent_evaluation",
                "creative_approval": False, "rights_verified": False,
                "eligible_for_video_assembly": False}))
            # A complete ledger without a continuity manifest is still blocked.
            result = self.run_gate(root / "report.json", root / "ledger.json", request_id)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)["status"], "BLOCKED")

    def test_relative_artifact_escape_is_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            request_id = "request-escape"
            (root / "ledger.json").write_text(json.dumps({"requests": {request_id: {}}}))
            (root / "report.json").write_text(json.dumps({
                "file": "../../outside/candidate.mp3",
                "status": "generated_audio_pending_agent_evaluation",
            }))
            result = self.run_gate(root / "report.json", root / "ledger.json", request_id)
            self.assertNotEqual(result.returncode, 0)
            output = json.loads(result.stdout)
            self.assertEqual(output["status"], "BLOCKED")
            self.assertIn("artifact_reference_invalid", output["reasons"])


if __name__ == "__main__":
    unittest.main()
