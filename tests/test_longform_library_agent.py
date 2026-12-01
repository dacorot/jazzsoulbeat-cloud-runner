import unittest
import tempfile
import hashlib
from unittest.mock import patch
from pathlib import Path

from scripts.longform_library_agent import plan


class LongformLibraryAgentTests(unittest.TestCase):
    def test_blocks_until_ten_hours_of_unique_approved_audio_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / "receipt.json"
            receipt.write_text("{}")
            ledger = {"requests": {
                "a": {"artifact_kind": "audio", "quality_approval": True,
                      "rights_verified": True, "eligible_for_video_assembly": True,
                      "quality_evaluation_receipt": str(receipt),
                      "artifact": "a.flac", "artifact_sha256": hashlib.sha256(b"a").hexdigest(), "duration_seconds": 360},
                "b": {"artifact_kind": "audio", "quality_approval": True,
                      "rights_verified": True, "eligible_for_video_assembly": True,
                      "quality_evaluation_receipt": str(receipt),
                      "artifact": "b.flac", "artifact_sha256": hashlib.sha256(b"b").hexdigest(), "duration_seconds": 330},
            }}
            with patch("scripts.longform_library_agent._quality_gate", return_value=[]):
                result = plan(ledger)
        self.assertEqual(result["status"], "BLOCKED_NEEDS_MORE_APPROVED_TRACKS")
        self.assertEqual(result["approved_seconds"], 690)
        self.assertTrue(result["no_track_repetition"])

    def test_ready_when_unique_approved_audio_reaches_ten_hour_target(self):
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / "receipt.json"
            receipt.write_text("{}")
            ledger = {"requests": {
                str(i): {"artifact_kind": "audio", "quality_approval": True,
                         "rights_verified": True, "eligible_for_video_assembly": True,
                         "quality_evaluation_receipt": str(receipt),
                         "artifact": f"{i}.flac", "artifact_sha256": hashlib.sha256(str(i).encode()).hexdigest(),
                         "duration_seconds": 120}
                for i in range(500)
            }}
            with patch("scripts.longform_library_agent._quality_gate", return_value=[]):
                self.assertEqual(plan(ledger)["status"], "READY_FOR_LONGFORM_ASSEMBLY")

    def test_duplicate_hashes_do_not_count_as_unique_tracks(self):
        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory) / "receipt.json"
            receipt.write_text("{}")
            digest = hashlib.sha256(b"same").hexdigest()
            ledger = {"requests": {
                "a": {"artifact_kind": "audio", "quality_approval": True,
                      "rights_verified": True, "eligible_for_video_assembly": True,
                      "quality_evaluation_receipt": str(receipt),
                      "artifact": "a.flac", "artifact_sha256": digest, "duration_seconds": 360},
                "b": {"artifact_kind": "audio", "quality_approval": True,
                      "rights_verified": True, "eligible_for_video_assembly": True,
                      "quality_evaluation_receipt": str(receipt),
                      "artifact": "b.flac", "artifact_sha256": digest, "duration_seconds": 360},
            }}
            with patch("scripts.longform_library_agent._quality_gate", return_value=[]):
                result = plan(ledger)
        self.assertEqual(result["approved_unique_tracks"], 1)


if __name__ == "__main__":
    unittest.main()
