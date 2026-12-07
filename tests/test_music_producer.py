"""ACE-Step adapter fault-injection: no network, no billing, no publication."""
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

SOURCE = Path(__file__).resolve().parents[1] / "scripts" / "music_producer_agent.py"


class ProducerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.previous_cwd = Path.cwd()
        os.chdir(self.temp.name)
        spec = importlib.util.spec_from_file_location("producer_under_test", SOURCE)
        self.producer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.producer)

    def tearDown(self):
        os.chdir(self.previous_cwd)
        self.temp.cleanup()

    def fake_client(self, *, api=True, result=None, error=None, captured=None):
        class Client:
            def __init__(self, *args, **kwargs):
                pass

            def view_api(self, return_format="dict"):
                if not api:
                    return {"named_endpoints": {"/obsolete": {}}}
                return {
                    "named_endpoints": {
                        "/generation_wrapper": {
                            "parameters": [
                                {
                                    "parameter_name": n,
                                    "parameter_has_default": True,
                                    "parameter_default": 180,
                                } for n in (
                                    "selected_model", "param_4", "param_5",
                                    "param_6", "param_7", "param_15",
                                    "param_16", "param_23",
                                )
                            ],
                        },
                    },
                }

            def predict(self, *args, **kwargs):
                if captured is not None:
                    captured.append((args, kwargs))
                if error is not None:
                    raise error
                return str(result)

        return patch.dict(sys.modules, {"gradio_client": SimpleNamespace(Client=Client)})

    def test_success_is_only_pending_review_not_rights_verified(self):
        source = Path(self.temp.name) / "external-output.mp3"
        source.write_bytes(b"faked audio bytes" * 9000)
        probe = {
            "format": {"duration": "240.02"},
            "streams": [{"codec_type": "audio"}],
        }
        with self.fake_client(result=source), patch.object(
            self.producer.subprocess, "run",
            return_value=subprocess.CompletedProcess(
                args=["ffprobe"], returncode=0, stdout=json.dumps(probe),
            ),
        ):
            self.assertEqual(self.producer.main(), 0)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "generated_audio_needs_human_review")
        self.assertIs(report["rights_verified"], False)
        self.assertIs(report["human_review_required"], True)
        self.assertEqual(report["publication_status"], "NOT_PUBLISHED")
        self.assertAlmostEqual(report["duration_actual_seconds"], 240.02)
        self.assertEqual(
            report["sha256"],
            hashlib.sha256((self.producer.AUDIO / "candidate.mp3").read_bytes()).hexdigest(),
        )

    def test_distinct_composition_slots_reach_actual_provider_arguments(self):
        source = Path(self.temp.name) / "fixture.mp3"
        source.write_bytes(b"mock fixture bytes" * 9000)
        probe = {"format": {"duration": "360"}, "streams": [{"codec_type": "audio"}]}
        captures, reports = [], []
        for slot in ("J01", "J02", "J03"):
            with patch.dict(os.environ, {"MUSIC_GENRE": "jazz", "MUSIC_BRIEF_ID": slot,
                                        "MUSIC_DURATION_SECONDS": "360", "MUSIC_CORRECTION": ""}), \
                 self.fake_client(result=source, captured=captures), \
                 patch.object(self.producer.subprocess, "run", return_value=subprocess.CompletedProcess(
                     args=["ffprobe"], returncode=0, stdout=json.dumps(probe))):
                self.assertEqual(self.producer.main(), 0)
            report = json.loads((self.producer.OUT / "production_report.json").read_text())
            self.assertEqual(report["composition_brief_id"], slot)
            self.assertEqual(len(report["planned_sections"]), 6)
            self.assertEqual(report["section_evaluation_status"], "PENDING_AUDIO_EVALUATION")
            self.assertIn("Section plan: " + "; ".join(report["planned_sections"]), captures[-1][0][1])
            self.assertTrue(report["genre_signature"])
            self.assertFalse(report["eligible_for_video_assembly"])
            self.assertEqual(report["prompt_sha256"], hashlib.sha256(report["prompt"].encode("utf-8")).hexdigest())
            reports.append(report)
        self.assertEqual(len(captures), 3)
        # Fake endpoint order: selected_model, prompt, lyrics, BPM, key, duration...
        self.assertEqual([c[0][3] for c in captures], [64, 68, 72])
        self.assertEqual([c[0][4] for c in captures], ["F major", "D minor", "E flat major"])
        self.assertEqual([c[0][5] for c in captures], [360, 360, 360])
        self.assertEqual([c[0][1] for c in captures], [r["prompt"] for r in reports])
        self.assertEqual(len({r["prompt_sha256"] for r in reports}), 3)

    def test_invalid_composition_id_blocks_before_provider(self):
        for slot, genre in (("J99", "jazz"), ("J01", "soul")):
            with self.subTest(slot=slot, genre=genre), patch.dict(
                    os.environ, {"MUSIC_GENRE": genre, "MUSIC_BRIEF_ID": slot}), \
                 patch.dict(sys.modules, {"gradio_client": None}):
                self.assertEqual(self.producer.main(), 1)
            report = json.loads((self.producer.OUT / "production_report.json").read_text())
            self.assertEqual(report["status"], "blocked_invalid_brief")

    def test_complete_feedback_reaches_provider_and_receipt(self):
        source = Path(self.temp.name) / "feedback-fixture.mp3"
        source.write_bytes(b"mock fixture bytes" * 9000)
        probe = {"format": {"duration": "360"}, "streams": [{"codec_type": "audio"}]}
        captures, reports = [], []
        for correction in ("Keep the bass warm; soften the sax attack.",
                           "Reduce sax brightness; preserve the bass and soft opening."):
            with patch.dict(os.environ, {"MUSIC_GENRE": "jazz", "MUSIC_BRIEF_ID": "J01",
                                        "MUSIC_DURATION_SECONDS": "360", "MUSIC_CORRECTION": correction}), \
                 self.fake_client(result=source, captured=captures), \
                 patch.object(self.producer.subprocess, "run", return_value=subprocess.CompletedProcess(
                     args=["ffprobe"], returncode=0, stdout=json.dumps(probe))):
                self.assertEqual(self.producer.main(), 0)
            report = json.loads((self.producer.OUT / "production_report.json").read_text())
            self.assertEqual(captures[-1][0][1], report["prompt"])
            self.assertTrue(report["prompt"].endswith(correction))
            self.assertEqual(report["correction_sha256"], hashlib.sha256(correction.encode("utf-8")).hexdigest())
            self.assertEqual(report["correction_characters"], len(correction))
            self.assertEqual(report["feedback_audio_effect_status"], "PENDING_AGENT_EVALUATION")
            self.assertFalse(report["creative_approval"])
            reports.append(report)
        self.assertEqual(reports[0]["composition_brief_id"], reports[1]["composition_brief_id"])
        self.assertEqual(reports[0]["base_prompt_sha256"], reports[1]["base_prompt_sha256"])
        self.assertNotEqual(reports[0]["prompt_sha256"], reports[1]["prompt_sha256"])
        self.assertNotEqual(reports[0]["correction_sha256"], reports[1]["correction_sha256"])

    def test_feedback_parent_requires_valid_lineage_before_provider(self):
        for parent, correction, slot in (("bad", "Soften sax", "J01"),
                                         ("a" * 64, "", "J01"),
                                         ("a" * 64, "Soften sax", "")):
            with self.subTest(parent=parent, correction=correction, slot=slot), \
                 patch.dict(os.environ, {"MUSIC_GENRE": "jazz", "MUSIC_BRIEF_ID": slot,
                                         "MUSIC_CORRECTION": correction,
                                         "MUSIC_FEEDBACK_PARENT_SHA256": parent}), \
                 patch.dict(sys.modules, {"gradio_client": None}):
                self.assertEqual(self.producer.main(), 1)
            report = json.loads((self.producer.OUT / "production_report.json").read_text())
            self.assertIn("feedback lineage requires", report["details"]["reason"])

    def test_feedback_parent_is_recorded_without_claiming_improvement(self):
        source = Path(self.temp.name) / "lineage-fixture.mp3"
        source.write_bytes(b"mock fixture bytes" * 9000)
        probe = {"format": {"duration": "360"}, "streams": [{"codec_type": "audio"}]}
        with patch.dict(os.environ, {"MUSIC_GENRE": "jazz", "MUSIC_BRIEF_ID": "J01",
                                    "MUSIC_DURATION_SECONDS": "360", "MUSIC_CORRECTION": "Soften sax",
                                    "MUSIC_FEEDBACK_PARENT_SHA256": "a" * 64}), \
             self.fake_client(result=source), \
             patch.object(self.producer.subprocess, "run", return_value=subprocess.CompletedProcess(
                 args=["ffprobe"], returncode=0, stdout=json.dumps(probe))):
            self.assertEqual(self.producer.main(), 0)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["feedback_parent_sha256"], "a" * 64)
        self.assertEqual(report["feedback_lineage_status"], "PENDING_INDEPENDENT_COMPARISON")
        self.assertFalse(report["creative_approval"])

    def test_identical_feedback_audio_is_not_an_improvement(self):
        source = Path(self.temp.name) / "same-audio.mp3"
        source.write_bytes(b"mock fixture bytes" * 9000)
        parent = hashlib.sha256(source.read_bytes()).hexdigest()
        probe = {"format": {"duration": "360"}, "streams": [{"codec_type": "audio"}]}
        with (
            patch.dict(os.environ, {"MUSIC_GENRE": "jazz", "MUSIC_BRIEF_ID": "J01",
                                    "MUSIC_DURATION_SECONDS": "360", "MUSIC_CORRECTION": "Soften sax",
                                    "MUSIC_FEEDBACK_PARENT_SHA256": parent}),
            self.fake_client(result=source),
            patch.object(self.producer.subprocess, "run", return_value=subprocess.CompletedProcess(
                args=["ffprobe"], returncode=0, stdout=json.dumps(probe))),
        ):
            self.assertEqual(self.producer.main(), 0)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["feedback_lineage_status"], "IDENTICAL_AUDIO_NO_IMPROVEMENT")
        self.assertEqual(report["feedback_audio_effect_status"], "IDENTICAL_AUDIO_NO_IMPROVEMENT")
        self.assertFalse(report["eligible_for_video_assembly"])

    def test_overlong_feedback_fails_before_provider_without_truncation(self):
        with patch.dict(os.environ, {"MUSIC_GENRE": "jazz", "MUSIC_BRIEF_ID": "J01",
                                    "MUSIC_DURATION_SECONDS": "360", "MUSIC_CORRECTION": "x" * 401}), \
             patch.dict(sys.modules, {"gradio_client": None}):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_invalid_brief")
        self.assertIn("refusing truncation", report["details"]["reason"])

    def test_corrupt_audio_fails_closed_and_removes_candidate(self):
        source = Path(self.temp.name) / "fake.mp3"
        source.write_bytes(b"not audio" * 20000)
        with self.fake_client(result=source), patch.object(
            self.producer.subprocess, "run",
            side_effect=subprocess.CalledProcessError(1, "ffprobe"),
        ):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_invalid_audio")
        self.assertFalse((self.producer.AUDIO / "candidate.mp3").exists())
        self.assertNotIn("rights_verified", report)

    def test_changed_endpoint_is_reported_not_guessed(self):
        with self.fake_client(api=False):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_api_changed")

    def test_provider_quota_is_recorded_without_fallback(self):
        with self.fake_client(
            error=RuntimeError(
                "You have exceeded your ZeroGPU quota (180s requested vs. 145s left). "
                "Try again in 9:02:23."
            )
        ):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_free_quota")
        self.assertEqual(report["cost_policy"], "free_only")
        self.assertIn("9:02:23", report["details"]["provider_retry_hint"])
        self.assertFalse(any(self.producer.AUDIO.iterdir()))

    def test_provider_rate_limit_fails_closed(self):
        with self.fake_client(error=RuntimeError("HTTP 429: rate limit exceeded")):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_rate_limit")
        self.assertEqual(report["cost_policy"], "free_only")

    def test_generation_failure_cannot_be_marked_as_success(self):
        with self.fake_client(error=TimeoutError("free space timed out")):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_generation")

    def test_free_space_model_not_initialized_is_diagnosed(self):
        with self.fake_client(
            result="❌ Model not fully initialized. Missing components: ['model', 'vae', 'text_tokenizer', 'text_encoder']"
        ):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_model_uninitialized")
        self.assertEqual(report["cost_policy"], "free_only")
        self.assertFalse(any(self.producer.AUDIO.iterdir()))

    def test_untrusted_urls_are_not_downloaded(self):
        with self.fake_client(result="http://169.254.169.254/latest/meta-data/"):
            self.assertEqual(self.producer.main(), 1)
        result = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(result["status"], "blocked_no_audio_file")
        self.assertFalse(any(self.producer.AUDIO.iterdir()))

    def test_invalid_category_fails_before_network(self):
        with patch.dict(os.environ, {"MUSIC_CATEGORY": "../unapproved"}, clear=False):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_invalid_brief")

    def test_too_short_track_fails_before_network(self):
        with patch.dict(os.environ, {"MUSIC_DURATION_SECONDS": "120"}, clear=False):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_invalid_brief")

    def test_success_still_cannot_be_assembled_without_human_review(self):
        source = Path(self.temp.name) / "approved-output.flac"
        source.write_bytes(b"faked media bytes" * 14000)
        probe = {"format": {"duration": "244"}, "streams": [{"codec_type": "audio"}]}
        with self.fake_client(result=source), patch.object(
            self.producer.subprocess, "run",
            return_value=subprocess.CompletedProcess(
                args=["ffprobe"], returncode=0, stdout=json.dumps(probe),
            ),
        ):
            self.assertEqual(self.producer.main(), 0)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["editorial_verdict"], "PENDING_HUMAN_LISTENING")
        self.assertIs(report["creative_approval"], False)
        self.assertIs(report["eligible_for_video_assembly"], False)
        self.assertEqual(report["category"], "coffee_time")

    def test_provider_device_mismatch_is_not_a_song(self):
        message = (
            "❌ Error: Expected all tensors to be on the same device, "
            "but got mat2 is on cpu, different from other tensors on cuda:0"
        )
        with self.fake_client(result=message):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_provider_device_mismatch")
        self.assertFalse(any(self.producer.AUDIO.iterdir()))

    def test_unapproved_backend_model_is_rejected_without_network(self):
        with patch.dict(os.environ, {"ACE_STEP_MODEL": "paid-proprietary-model"}, clear=False):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_invalid_brief")

    def test_wrong_duration_is_rejected(self):
        source = Path(self.temp.name) / "bad-duration.mp3"
        source.write_bytes(b"fake-data" * 15000)
        probe = {"format": {"duration": "4.0"}, "streams": [{"codec_type": "audio"}]}
        with self.fake_client(result=source), patch.object(
            self.producer.subprocess, "run",
            return_value=subprocess.CompletedProcess(
                args=["ffprobe"], returncode=0, stdout=json.dumps(probe),
            ),
        ):
            self.assertEqual(self.producer.main(), 1)
        report = json.loads((self.producer.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_invalid_audio")


class AudioProviderPolicyTests(unittest.TestCase):
    def test_stable_audio3_provider_is_blocked_without_network(self):
        source = Path(__file__).resolve().parents[1] / "scripts" / "stable_audio3_producer.py"
        spec = importlib.util.spec_from_file_location("stable_audio3_under_test", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            module.OUT = Path(folder) / "music-production"
            self.assertEqual(module.main(), 1)
            report = json.loads((module.OUT / "production_report.json").read_text())
        self.assertEqual(report["status"], "blocked_unapproved_provider")
        self.assertIs(report["network_attempted"], False)
        self.assertEqual(report["provider_approval"], "NOT_AUTHORIZED")

    def test_original_music_batch_never_falls_back_to_stable_audio3(self):
        source = Path(__file__).resolve().parents[1] / "scripts" / "run_original_music_batch.py"
        spec = importlib.util.spec_from_file_location("original_music_batch_under_test", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "music-production"
            module.ROOT = root
            module.STATE = root / "music-batch-state.json"
            module.BATCH = 1
            module.TARGET = 1

            def fake_run(command, **kwargs):
                self.assertIn("scripts.music_producer_agent", command)
                self.assertNotIn("scripts.stable_audio3_producer", command)
                root.mkdir(parents=True, exist_ok=True)
                (root / "production_report.json").write_text(
                    json.dumps({"status": "blocked_free_quota"}), encoding="utf-8"
                )
                return SimpleNamespace(returncode=1)

            with patch.object(module.subprocess, "run", side_effect=fake_run) as runner:
                self.assertEqual(module.main(), 0)
                self.assertEqual(runner.call_count, 1)
            state = json.loads(module.STATE.read_text(encoding="utf-8"))
            entry = state["entries"][0]
            self.assertEqual(entry["provider"], "ACE_STEP")
            self.assertEqual(entry["primary_provider_status"], "blocked_free_quota")
            self.assertEqual(entry["fallback_policy"], "DISABLED_STABLE_AUDIO3_NOT_APPROVED")
            self.assertFalse(entry["technical_candidate"])


if __name__ == "__main__":
    unittest.main()
