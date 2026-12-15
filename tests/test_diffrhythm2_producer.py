import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class DiffRhythm2ProducerTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.cwd = os.getcwd()
        os.chdir(self.root)

    def tearDown(self):
        os.chdir(self.cwd)

    def test_unsupported_instrumental_category_fails_closed(self):
        import scripts.diffrhythm2_producer as producer
        with patch.dict(os.environ, {"MUSIC_CATEGORY": "coffee_time"}, clear=False):
            self.assertEqual(producer.main(), 1)
        report = json.loads(Path("music-production/production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_unsupported_category")
        self.assertFalse(report["creative_approval"])
        self.assertFalse(report["rights_verified"])

    def test_failure_never_enters_approval_state(self):
        import scripts.diffrhythm2_producer as producer
        fake_client = type("Client", (), {"__init__": lambda self, *a, **k: None,
            "predict": lambda self, *a, **k: ("not-audio.mp3",)})
        with patch.dict(os.environ, {"MUSIC_CATEGORY": "christian_jazz_worship"}, clear=False), \
             patch.dict(__import__("sys").modules, {"gradio_client": type("M", (), {"Client": fake_client})}):
            self.assertEqual(producer.main(), 1)
        report = json.loads(Path("music-production/production_report.json").read_text())
        self.assertFalse(report["creative_approval"])
        self.assertFalse(report["rights_verified"])
        self.assertEqual(report["publication_status"], "NOT_PUBLISHED")


if __name__ == "__main__":
    unittest.main()
