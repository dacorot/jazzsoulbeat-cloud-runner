from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "scripts" / "stable_audio3_producer.py"


class StableAudio3ProducerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old = Path.cwd()
        os.chdir(self.temp.name)
        spec = importlib.util.spec_from_file_location("sa3_under_test", SOURCE)
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)

    def tearDown(self):
        os.chdir(self.old)
        self.temp.cleanup()

    def fake_client(self, result=None, api=True, error=None):
        class Client:
            def __init__(self, *args, **kwargs): pass
            def view_api(self, return_format="dict"):
                return {"named_endpoints": {"/infer": {}}} if api else {"named_endpoints": {"/obsolete": {}}}
            def predict(self, *args, **kwargs):
                if error: raise error
                return result
        return patch.dict(sys.modules, {"gradio_client": SimpleNamespace(Client=Client)})

    def probe(self, duration="360"):
        return subprocess.CompletedProcess(
            ["ffprobe"], 0,
            stdout=json.dumps({"format": {"duration": duration}, "streams": [{"codec_type": "audio", "sample_rate": "44100", "channels": 2}]}),
            stderr="",
        )

    def test_success_is_pending_and_hash_bound(self):
        source = Path(self.temp.name) / "sa3.wav"
        source.write_bytes(b"audio" * 30000)
        with self.fake_client(result=str(source)), patch.object(self.mod.subprocess, "run", return_value=self.probe()):
            self.assertEqual(self.mod.main(), 0)
        report = json.loads(Path("music-production/production_report.json").read_text())
        self.assertEqual(report["status"], "generated_audio_pending_agent_evaluation")
        self.assertFalse(report["creative_approval"])
        self.assertFalse(report["rights_verified"])
        self.assertEqual(report["sha256"], hashlib.sha256(Path(report["file"]).read_bytes()).hexdigest())
        self.assertEqual(report["model"], "medium")

    def test_api_change_fails_closed(self):
        with self.fake_client(api=False):
            self.assertEqual(self.mod.main(), 1)
        report = json.loads(Path("music-production/production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_api_changed")

    def test_invalid_duration_fails_before_network(self):
        with patch.dict(os.environ, {"MUSIC_DURATION_SECONDS": "120"}, clear=False), patch("builtins.__import__", side_effect=AssertionError("network import")):
            self.assertEqual(self.mod.main(), 1)
        report = json.loads(Path("music-production/production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_invalid_brief")

    def test_corrupt_audio_is_removed(self):
        source = Path(self.temp.name) / "bad.wav"
        source.write_bytes(b"not audio" * 30000)
        with self.fake_client(result=str(source)), patch.object(self.mod.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "ffprobe")):
            self.assertEqual(self.mod.main(), 1)
        report = json.loads(Path("music-production/production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_invalid_audio")
        self.assertFalse(Path("music-production/generated/candidate.wav").exists())

    def test_quota_is_blocked_without_fallback(self):
        with self.fake_client(error=RuntimeError("ZeroGPU quota exceeded")):
            self.assertEqual(self.mod.main(), 1)
        report = json.loads(Path("music-production/production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_free_quota")
        self.assertEqual(report["cost_policy"], "free_only")


if __name__ == "__main__":
    unittest.main()
