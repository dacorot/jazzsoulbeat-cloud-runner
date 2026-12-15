from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.master_audio_candidate import master


class MasterAudioCandidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = Path.cwd()
        os.chdir(self.tmp.name)
        self.root = Path("music-production/generated")
        self.root.mkdir(parents=True)
        self.source = self.root / "raw.wav"
        self.source.write_bytes(b"raw audio" * 20000)
        self.report = Path("music-production/production_report.json")
        self.report.write_text(json.dumps({
            "status": "generated_audio_pending_agent_evaluation",
            "file": str(self.source),
            "sha256": hashlib.sha256(self.source.read_bytes()).hexdigest(),
            "creative_approval": False,
            "rights_verified": False,
            "eligible_for_video_assembly": False,
            "publication_status": "NOT_PUBLISHED",
        }), encoding="utf-8")

    def tearDown(self):
        os.chdir(self.old)
        self.tmp.cleanup()

    def test_master_retains_pending_state_and_source_hash(self):
        output = self.root / "master.flac"
        def fake_run(command, **kwargs):
            output_tmp = Path(command[-1])
            output_tmp.write_bytes(b"mastered audio" * 20000)
        with patch("scripts.master_audio_candidate.subprocess.run", side_effect=fake_run):
            result = master(self.report, output)
        self.assertEqual(result["source_audio_sha256"], hashlib.sha256(self.source.read_bytes()).hexdigest())
        self.assertFalse(result["creative_approval"])
        self.assertFalse(result["rights_verified"])
        saved = json.loads(self.report.read_text())
        self.assertEqual(saved["file"], str(output))
        self.assertEqual(saved["sha256"], hashlib.sha256(output.read_bytes()).hexdigest())

    def test_source_hash_tampering_blocks(self):
        self.source.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "source_audio_hash_changed"):
            master(self.report, self.root / "master.flac")

    def test_output_cannot_overwrite_source(self):
        with self.assertRaisesRegex(ValueError, "must_differ"):
            master(self.report, self.source)


if __name__ == "__main__":
    unittest.main()
