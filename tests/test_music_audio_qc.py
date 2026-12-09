"""Independent audio signal checks must not approve music or rights."""
from __future__ import annotations
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import music_audio_qc as qc


class TechnicalAudioQATests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = Path.cwd()
        os.chdir(self.tmp.name)
        self.staged = Path("music-production/generated")
        self.staged.mkdir(parents=True)
        self.path = self.staged / "candidate.mp3"
        self.path.write_bytes(b"a valid-shape placeholder" * 12000)
        self.record = Path("music-production/production_report.json")
        self.report = {
            "status": "generated_audio_pending_agent_evaluation",
            "file": str(self.path),
            "sha256": hashlib.sha256(self.path.read_bytes()).hexdigest(),
            "duration_actual_seconds": 180.0,
            "rights_verified": False,
            "creative_approval": False,
            "eligible_for_video_assembly": False,
            "publication_status": "NOT_PUBLISHED",
            "genre": "jazz",
            "genre_signature": "extended harmony, comping, melodic improvisation",
            "genre_authenticity_status": "PENDING_AGENT_MUSICAL_EVALUATION",
        }
        self.save()

    def tearDown(self):
        os.chdir(self.old)
        self.tmp.cleanup()

    def save(self):
        self.record.write_text(json.dumps(self.report), encoding="utf-8")

    def fake_media(self, valid=True, silence=False, lufs="-18.0", true_peak="-2.0"):
        probe = {
            "streams": [{"codec_type": "audio", "sample_rate": "44100", "channels": 2}],
            "format": {"duration": "180.0"},
        }
        measurements = (
            "mean_volume: -17.0 dB\n"
            "max_volume: -1.5 dB\n"
            f"  I: {lufs} LUFS\n"
            f"  Peak: {true_peak} dBFS"
        )
        if silence:
            measurements += "\nsilence_start: 13.5\nsilence_end: 38.5"
        calls = [
            subprocess.CompletedProcess([], 0, stdout=json.dumps(probe), stderr=""),
            subprocess.CompletedProcess([], 0, stdout="", stderr=measurements),
        ]
        return patch.object(qc, "run_media_command", side_effect=calls)

    def test_valid_media_is_only_technically_passed(self):
        with self.fake_media():
            report = qc.verify_audio(self.record)
        self.assertEqual(report["status"], "PASS_TECHNICAL_AUDIO_ONLY")
        self.assertEqual(report["integrated_lufs"], -18.0)
        self.assertEqual(report["true_peak_dbtp"], -2.0)
        self.assertFalse(report["eligible_for_video_assembly"])
        self.assertFalse(report["creative_approval"])
        self.assertFalse(report["rights_verified"])
        self.assertEqual(report["editorial_verdict"], "PENDING_AGENT_MUSICAL_EVALUATION")
        self.assertIs(report["agent_evaluation_required"], True)
        self.assertIs(report["human_review_required"], True)
        self.assertEqual(report["human_review_stage"], "PUBLICATION_AND_DELIVERY")

    def test_candidates_persisted_before_the_harmonization_remain_auditable(self):
        # The originals already in private custody carry the legacy state.
        # `qa-real-original-audition.yml` recovers one of those reports and
        # runs this QC over it, so the legacy state must keep passing.
        self.report["status"] = "generated_audio_needs_human_review"
        self.report["genre_authenticity_status"] = "PENDING_HUMAN_LISTENING"
        self.save()
        with self.fake_media():
            report = qc.verify_audio(self.record)
        self.assertEqual(report["status"], "PASS_TECHNICAL_AUDIO_ONLY")
        self.assertEqual(report["editorial_verdict"], "PENDING_AGENT_MUSICAL_EVALUATION")

    def test_unknown_state_is_not_accepted(self):
        self.report["status"] = "generated_audio_approved"
        self.save()
        with self.assertRaisesRegex(qc.AudioQualityError, "pending the next evaluation gate"):
            qc.verify_audio(self.record)

    def test_lufs_and_true_peak_out_of_contract_block(self):
        with self.fake_media(lufs="-25.0"):
            with self.assertRaisesRegex(qc.AudioQualityError, "Integrated loudness outside contract"):
                qc.verify_audio(self.record)
        with self.fake_media(true_peak="-0.5"):
            with self.assertRaisesRegex(qc.AudioQualityError, "True peak exceeds contract"):
                qc.verify_audio(self.record)

    def test_missing_true_peak_blocks(self):
        probe = {
            "streams": [{"codec_type": "audio", "sample_rate": "44100", "channels": 2}],
            "format": {"duration": "180.0"},
        }
        with self.assertRaisesRegex(qc.AudioQualityError, "complete objective"):
            with patch.object(qc, "run_media_command", side_effect=[
                subprocess.CompletedProcess([], 0, stdout=json.dumps(probe), stderr=""),
                subprocess.CompletedProcess(
                    [], 0, stdout="",
                    stderr="mean_volume: -17.0 dB\nmax_volume: -1.5 dB",
                ),
            ]):
                qc.verify_audio(self.record)

    def test_blank_genre_signature_blocks(self):
        self.report["genre_signature"] = "   "
        self.save()
        with self.assertRaisesRegex(qc.AudioQualityError, "genre signature"):
            qc.verify_audio(self.record)

    def test_corrupted_file_checksum_blocks(self):
        self.path.write_bytes(self.path.read_bytes()+b"corrupted")
        with self.assertRaisesRegex(qc.AudioQualityError, "SHA-256"):
            qc.verify_audio(self.record)

    def test_previous_human_approval_field_blocks_auto_reuse(self):
        self.report["creative_approval"] = True
        self.save()
        with self.assertRaisesRegex(qc.AudioQualityError, "cannot be creatively approved"):
            qc.verify_audio(self.record)

    def test_excessive_silence_is_blocked(self):
        with self.fake_media(silence=True):
            with self.assertRaisesRegex(qc.AudioQualityError, "Excessive extended silence"):
                qc.verify_audio(self.record)

    def test_missing_audio_never_passes(self):
        self.path.unlink()
        with self.assertRaisesRegex(qc.AudioQualityError, "private staging"):
            qc.verify_audio(self.record)

    def test_extra_video_stream_blocks(self):
        probe = {
            "streams": [
                {"codec_type": "audio", "sample_rate": "44100", "channels": 2},
                {"codec_type": "video"},
            ],
            "format": {"duration": "180.0"},
        }
        with patch.object(qc, "run_media_command",
                          return_value=subprocess.CompletedProcess([], 0, stdout=json.dumps(probe), stderr="")):
            with self.assertRaisesRegex(qc.AudioQualityError, "one audio stream"):
                qc.verify_audio(self.record)

    def test_audio_outside_project_staging_blocks(self):
        outside = Path("music-production/unreviewed.mp3")
        outside.write_bytes(self.path.read_bytes())
        self.report["file"] = str(outside)
        self.save()
        with self.assertRaisesRegex(qc.AudioQualityError, "private staging"):
            qc.verify_audio(self.record)


if __name__ == "__main__":
    unittest.main()
