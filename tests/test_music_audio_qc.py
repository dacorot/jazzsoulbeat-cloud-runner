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
    def test_song_minimum_is_two_minutes_fifty_seconds(self):
        self.assertEqual(qc.MIN_SONG_DURATION, 170.0)

    def test_duration_floor_is_inclusive_without_rounding(self):
        for duration, accepted in (("169.999", False), ("170.0", True), ("172.0", True)):
            self.report["duration_actual_seconds"] = float(duration)
            self.save()
            with self.subTest(duration=duration), self.fake_media(duration=duration):
                if accepted:
                    self.assertEqual(qc.verify_audio(self.record)["duration_seconds"], float(duration))
                else:
                    with self.assertRaises(qc.AudioQualityError):
                        qc.verify_audio(self.record)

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

    def fake_media(self, valid=True, silence=False, lufs="-18.0", true_peak="-2.0",
                   duration="180.0", silence_events=""):
        probe = {
            "streams": [{"codec_type": "audio", "sample_rate": "44100", "channels": 2}],
            "format": {"duration": duration},
        }
        measurements = (
            "mean_volume: -17.0 dB\n"
            "max_volume: -1.5 dB\n"
            f"  I: {lufs} LUFS\n"
            f"  Peak: {true_peak} dBFS"
        )
        if silence:
            measurements += "\nsilence_start: 13.5\nsilence_end: 38.5"
        if silence_events:
            measurements += "\n" + silence_events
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

    def test_the_level_deviation_is_refused_when_the_contract_is_enforced(self):
        with self.fake_media(true_peak="0.0"):
            with self.assertRaises(qc.AudioLevelContractError) as caught:
                qc.verify_audio(self.record, level_contract="enforce")
        self.assertIn("True peak exceeds contract", str(caught.exception))
        self.assertEqual(caught.exception.details["true_peak_dbtp"], 0.0)

    def test_the_level_deviation_is_recorded_when_the_level_is_only_measured(self):
        # The six-minute lane measures the level of the raw master instead of
        # refusing it, because the custody brings it into the contract with a
        # single linear gain. The record keeps its own status, so the
        # deviation can never be read as a pass.
        with self.fake_media(true_peak="0.0"):
            report = qc.verify_audio(self.record, level_contract="measure")
        self.assertEqual(report["status"], qc.LEVEL_EXCEPTION_STATUS)
        self.assertNotEqual(report["status"], qc.PASS_STATUS)
        self.assertFalse(report["level_contract_enforced"])
        self.assertIn("True peak exceeds contract", report["level_exception"]["errors"][0])
        self.assertIs(report["creative_approval"], False)
        self.assertIs(report["rights_verified"], False)
        self.assertIs(report["eligible_for_video_assembly"], False)

    def test_a_measured_level_inside_the_contract_is_a_pass(self):
        with self.fake_media(lufs="-18.0", true_peak="-2.0"):
            report = qc.verify_audio(self.record, level_contract="measure")
        self.assertEqual(report["status"], qc.PASS_STATUS)
        self.assertNotIn("level_exception", report)

    def test_the_duration_window_belongs_to_the_lane(self):
        # The auditions keep the historical window. The six-minute lane
        # measures a longer master, because the delivery is cut out of it.
        self.report["duration_actual_seconds"] = 400.0
        self.save()
        with self.fake_media(duration="400.0"):
            with self.assertRaisesRegex(qc.AudioQualityError, "Invalid song duration"):
                qc.verify_audio(self.record)
        with self.fake_media(duration="400.0"):
            report = qc.verify_audio(self.record, max_duration_seconds=415.0)
        self.assertEqual(report["status"], "PASS_TECHNICAL_AUDIO_ONLY")
        self.assertEqual(report["duration_seconds"], 400.0)

    def test_the_silence_is_measured_with_the_resolution_of_the_private_contract(self):
        # The measurement never depends on the ceiling under test. The
        # historical detector reported only the silences that were at least
        # as long as the ceiling, so a hole shorter than the ceiling was
        # invisible and the report said that the file had no silence.
        captured = []

        def fake(command, timeout=120):
            captured.append(command)
            return subprocess.CompletedProcess(
                [], 0, stdout="",
                stderr=("mean_volume: -17.0 dB\nmax_volume: -1.5 dB\n"
                        "  I: -18.0 LUFS\n  Peak: -2.0 dBFS"),
            )

        with patch.object(qc, "run_media_command", side_effect=fake):
            qc.measure_loudness(self.path, 180.0)
            qc.measure_loudness(self.path, 180.0)
        self.assertIn("silencedetect=noise=-50dB:d=0.15", " ".join(captured[0]))
        self.assertEqual(" ".join(captured[0]), " ".join(captured[1]))

    def test_a_hole_shorter_than_the_ceiling_is_measured_and_not_hidden(self):
        # A four second hole inside a track is shorter than the five second
        # ceiling of the private intake, so it is not refused by that
        # ceiling, but the report has to say that it exists.
        with self.fake_media(silence_events="silence_start: 40.0\nsilence_end: 44.0"):
            report = qc.verify_audio(self.record, max_silence_seconds=5.0)
        self.assertEqual(report["status"], "PASS_TECHNICAL_AUDIO_ONLY")
        self.assertEqual(report["max_silence_seconds"], 4.0)
        self.assertEqual(report["max_long_silence_seconds"], 4.0)
        self.assertEqual(report["tail_silence_seconds"], 0.0)
        self.assertEqual(report["leading_silence_seconds"], 0.0)
        self.assertEqual(report["silence_threshold_dbfs"], -50.0)

    def test_the_position_of_every_silence_is_reported_apart(self):
        with self.fake_media(silence_events=(
                "silence_start: 0.0\nsilence_end: 0.4\n"
                "silence_start: 40.0\nsilence_end: 41.5\n"
                "silence_start: 179.0\nsilence_end: 180.0")):
            report = qc.verify_audio(self.record, max_silence_seconds=5.0)
        self.assertEqual(report["leading_silence_seconds"], 0.4)
        self.assertEqual(report["max_silence_seconds"], 1.5)
        self.assertEqual(report["tail_silence_seconds"], 1.0)
        self.assertEqual(report["max_long_silence_seconds"], 1.5)

    def test_the_private_ceiling_refuses_a_hole_inside_the_track(self):
        with self.fake_media(silence_events="silence_start: 40.0\nsilence_end: 43.5"):
            with self.assertRaisesRegex(qc.AudioQualityError, "silence inside the track"):
                qc.verify_audio(self.record, max_silence_seconds=5.0,
                                max_internal_silence_seconds=2.0)

    def test_the_private_ceiling_refuses_a_long_tail(self):
        with self.fake_media(silence_events="silence_start: 178.0\nsilence_end: 180.0"):
            with self.assertRaisesRegex(qc.AudioQualityError, "tail silence"):
                qc.verify_audio(self.record, max_silence_seconds=5.0,
                                max_tail_silence_seconds=1.0)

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
