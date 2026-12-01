import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.relocate_review_paths import relocate


class RelocateReviewPathsTests(unittest.TestCase):
    def test_relocation_preserves_hash_and_writes_portable_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "controller" / "music-production"
            destination = root / "agent" / "output" / "original-music" / "run-1"
            source.mkdir(parents=True)
            destination.mkdir(parents=True)
            agent_root = root / "agent"
            audio = source / "generated" / "candidate.mp3"
            audio.parent.mkdir()
            audio.write_bytes(b"review audio")
            staged_audio = destination / "generated" / "candidate.mp3"
            staged_audio.parent.mkdir()
            staged_audio.write_bytes(audio.read_bytes())
            receipt = source / "evaluations" / "quality.json"
            receipt.parent.mkdir()
            receipt.write_text('{"decision": "APPROVED_IMPROVED"}', encoding="utf-8")
            staged_receipt = destination / "evaluations" / "quality.json"
            staged_receipt.parent.mkdir()
            staged_receipt.write_bytes(receipt.read_bytes())
            digest = hashlib.sha256(audio.read_bytes()).hexdigest()
            ledger = destination / "approval_ledger.json"
            ledger.write_text(json.dumps({"schema_version": 1, "requests": {
                "request-1": {"artifact": str(audio), "artifact_sha256": digest,
                              "quality_evaluation_receipt": str(receipt), "events": []}
            }}), encoding="utf-8")
            report = destination / "production_report.json"
            report.write_text(json.dumps({"file": "music-production/generated/candidate.mp3",
                                          "sha256": digest}), encoding="utf-8")

            result = relocate(ledger, source, destination, agent_root, report)
            self.assertEqual(result["status"], "RELOCATED")
            state = json.loads(ledger.read_text())
            self.assertEqual(state["requests"]["request-1"]["artifact"],
                             "output/original-music/run-1/generated/candidate.mp3")
            self.assertEqual(state["requests"]["request-1"]["quality_evaluation_receipt"],
                             "output/original-music/run-1/evaluations/quality.json")
            self.assertEqual(json.loads(report.read_text())["file"],
                             "output/original-music/run-1/generated/candidate.mp3")

    def test_relocation_blocks_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            destination.mkdir()
            source_file = source / "candidate.mp3"
            target_file = destination / "candidate.mp3"
            source_file.write_bytes(b"original")
            target_file.write_bytes(b"tampered")
            ledger = destination / "ledger.json"
            ledger.write_text(json.dumps({"requests": {"r": {
                "artifact": str(source_file),
                "artifact_sha256": hashlib.sha256(source_file.read_bytes()).hexdigest(),
            }}}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                relocate(ledger, source, destination, root)

    def test_relocation_blocks_missing_declared_quality_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            destination = root / "destination"
            source.mkdir()
            destination.mkdir()
            source_file = source / "candidate.mp3"
            source_file.write_bytes(b"original")
            target_file = destination / "candidate.mp3"
            target_file.write_bytes(source_file.read_bytes())
            ledger = destination / "ledger.json"
            ledger.write_text(json.dumps({"requests": {"r": {
                "artifact": str(source_file),
                "artifact_sha256": hashlib.sha256(source_file.read_bytes()).hexdigest(),
                "quality_evaluation_receipt": str(source / "missing.json"),
            }}}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "relocated artifact is missing"):
                relocate(ledger, source, destination, root)


if __name__ == "__main__":
    unittest.main()
