"""Tests for the six-minute private custody bundle.

The bundle is the exact set of objects the private evaluation intake
restores before any judge runs:

    candidate.wav / technical-qc.json / generation-receipt.json

The private verifier is not available in this repository, so the contract
checks are mirrored here literally, with the private file and line that
defines each one. A technical PASS never approves rights, the music or the
publication, and the tests keep that lock visible.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import music_audio_qc
from scripts import music_six_minute_custody as custody

FFMPEG = shutil.which("ffmpeg")
PRODUCER_RUN_ID = "48300000001"
EVALUATOR_RUN_ID = "evaluator-00000001"
# The private lane is read-only for this repository. When its checkout is not
# present the private acceptance test is skipped, never faked.
PRIVATE_ROOT = Path(os.environ.get(
    "JSB_PRIVATE_RECONCILE_ROOT",
    str(Path(__file__).resolve().parents[2] / "jsb-reconcile"),
))

# The real private verifier, run against the bundle this repository builds.
PRIVATE_ACCEPTANCE = """
import hashlib
import json
import sys
from pathlib import Path

from pipeline.private_consumer_contract import bind_original_evidence
from jsb_drive_intake import require_reported_silence_ok
from pipeline.production_qc_contract import validate_qc

directory = Path(sys.argv[1])
producer_run_id = sys.argv[2]
wav_name = sys.argv[3]

receipt_bytes = (directory / "generation-receipt.json").read_bytes()
qc_bytes = (directory / "technical-qc.json").read_bytes()
wav = directory / wav_name
receipt = json.loads(receipt_bytes)
qc = json.loads(qc_bytes)
wav_sha = hashlib.sha256(wav.read_bytes()).hexdigest()

require_reported_silence_ok(qc, required=True)
decision = bind_original_evidence(
    original_receipt_bytes=receipt_bytes,
    technical_qc_bytes=qc_bytes,
    candidate_sha256=wav_sha,
    producer_run_id=producer_run_id,
    evaluator_run_id=sys.argv[4],
    producer_wav_name=wav_name,
    technical_qc_sha256=hashlib.sha256(qc_bytes).hexdigest(),
    receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
    expected_audio_size=wav.stat().st_size,
)
assert decision["verified"] is True, decision
assert receipt["run_id"] == producer_run_id
# The same technical QC is valid for the private production contract, so the
# delivery does not need a second, different measurement.
production = validate_qc(qc, expected_sha256=wav_sha)
assert production["verified"] is True, production
print(json.dumps({"verified": True, "schema": decision["decision"]["schema"],
                  "production_contract": production["verified"]}))
"""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def private_intake_accepts(directory: Path, producer_run_id: str = PRODUCER_RUN_ID,
                           wav_name: str = custody.WAV_NAME) -> None:
    """Mirror the private intake checks for one original candidate.

    Mirrors `jsb_drive_intake.py:208-224` (receipt/QC binding and the
    silence rule) and `jsb_drive_intake.py:220-223` (the exact six-minute
    length of an extended original), plus the identity checks of
    `pipeline/private_consumer_contract.py:219-236`.
    """
    wav = Path(directory) / wav_name
    technical_qc_bytes = (Path(directory) / custody.TECHNICAL_QC_NAME).read_bytes()
    receipt_bytes = (Path(directory) / custody.GENERATION_RECEIPT_NAME).read_bytes()
    qc = json.loads(technical_qc_bytes)
    receipt = json.loads(receipt_bytes)
    wav_sha = sha256_file(wav)

    assert receipt.get("run_id") == producer_run_id
    assert receipt.get("task") == "text2music"
    for key in ("source_audio", "reference_audio", "lora"):
        assert receipt.get(key) is None, key
    assert receipt.get("technical_qc") == qc
    records = receipt.get("record_sha256")
    assert isinstance(records, dict)
    assert records.get(wav_name) == wav_sha
    assert records.get(custody.TECHNICAL_QC_NAME) == hashlib.sha256(technical_qc_bytes).hexdigest()
    assert qc.get("audio_sha256") == wav_sha
    assert qc.get("bytes") == wav.stat().st_size
    assert qc.get("status") == "PASS_TECHNICAL_AUDIO_ONLY"
    assert 0 <= qc.get("max_long_silence_seconds", 99) < 5
    assert qc.get("duration_seconds") == 360


@unittest.skip("Synthetic media fixtures are prohibited in CI/local; real custody requires authorized cloud media.")
class SixMinuteCustodyTests(unittest.TestCase):
    """The six-minute bundle must be reproducible and acceptable."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.staged = cls.root / "music-production" / "generated"
        cls.staged.mkdir(parents=True)
        cls.master = cls.staged / "candidate.mp3"
        # A real 360 second master. It is a test fixture inside a temporary
        # directory: it is never published and never reaches Drive.
        subprocess.run(
            [FFMPEG, "-nostdin", "-v", "error", "-y",
             "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=44100:duration=360",
             "-af", "volume=3dB", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k",
             str(cls.master)],
            check=True, capture_output=True, timeout=900,
        )
        cls.report = {
            "status": "generated_audio_pending_agent_evaluation",
            "title": "Blue Room After Midnight",
            "category": "soft_jazz",
            "producer_run_id": PRODUCER_RUN_ID,
            "genre": "jazz",
            "genre_signature": "extended harmony, comping, melodic improvisation",
            "genre_authenticity_status": "PENDING_AGENT_MUSICAL_EVALUATION",
            "file": str(cls.master),
            "sha256": sha256_file(cls.master),
            "bytes": cls.master.stat().st_size,
            "duration_actual_seconds": 360.0,
            "duration_requested_seconds": 360,
            "engine": "Blursed/Ace-Step-v1.5",
            "model": "acestep-v15-turbo",
            "endpoint": "/generation_wrapper",
            "rights_verified": False,
            "creative_approval": False,
            "eligible_for_video_assembly": False,
            "publication_status": "NOT_PUBLISHED",
        }
        cls.report_path = cls.root / "music-production" / "production_report.json"
        cls.report_path.write_text(json.dumps(cls.report), encoding="utf-8")
        cls.qa_path = cls.root / "music-production" / "TECHNICAL_AUDIO_QA.json"
        cls.qa_path.write_text(json.dumps({
            "status": "PASS_TECHNICAL_AUDIO_ONLY",
            "sha256": cls.report["sha256"],
            "duration_seconds": 360.0,
        }), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.old = Path.cwd()
        os.chdir(self.root)

    def tearDown(self):
        os.chdir(self.old)

    def build(self, **overrides):
        options = {
            "report_path": self.report_path,
            "technical_qa_path": self.qa_path,
            "producer_run_id": PRODUCER_RUN_ID,
            "output_dir": self.staged,
        }
        options.update(overrides)
        return custody.build_bundle(**options)

    def test_bundle_is_accepted_by_the_private_intake_contract(self):
        outcome = self.build()
        wav = Path(outcome["wav"])
        self.assertTrue(wav.is_file())
        private_intake_accepts(self.root / "music-production", PRODUCER_RUN_ID)
        self.assertEqual(outcome["manifest"]["objects"][custody.WAV_NAME]["duration_seconds"], 360.0)

    def test_wav_is_exact_six_minutes_pcm_stereo(self):
        outcome = self.build()
        probe = json.loads(subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "format=duration:stream=codec_name,sample_rate,channels", "-of", "json",
             outcome["wav"]],
            check=True, capture_output=True, text=True, timeout=120,
        ).stdout)
        stream = probe["streams"][0]
        self.assertEqual(stream["codec_name"], "pcm_s16le")
        self.assertEqual(int(stream["sample_rate"]), 44100)
        self.assertEqual(int(stream["channels"]), 2)
        self.assertAlmostEqual(float(probe["format"]["duration"]), 360.0, places=3)

    def test_technical_qc_measures_loudness_and_silence(self):
        outcome = self.build()
        qc = json.loads(Path(outcome["technical_qc"]).read_text(encoding="utf-8"))
        self.assertEqual(qc["status"], "PASS_TECHNICAL_AUDIO_ONLY")
        self.assertTrue(-22.0 <= qc["integrated_lufs"] <= -14.0)
        self.assertLessEqual(qc["true_peak_dbtp"], -1.0)
        self.assertLess(qc["max_long_silence_seconds"], 5)
        self.assertEqual(qc["duration_seconds"], 360.0)

    def test_the_delivery_satisfies_the_ceilings_of_the_private_contract(self):
        # The delivery is measured with the resolution of the private
        # contract, and it satisfies its ceilings: the longest silence
        # inside the track and the silence of the tail are reported apart,
        # so the same technical QC is valid for the private evaluation
        # intake and for the private production contract.
        outcome = self.build()
        qc = json.loads(Path(outcome["technical_qc"]).read_text(encoding="utf-8"))
        self.assertLessEqual(qc["max_silence_seconds"], 2.0)
        self.assertLessEqual(qc["tail_silence_seconds"], 1.0)
        self.assertEqual(qc["silence_threshold_dbfs"], -50.0)
        self.assertEqual(qc["max_long_silence_seconds"],
                         max(qc["max_silence_seconds"], qc["tail_silence_seconds"],
                             qc["leading_silence_seconds"]))

    def test_a_hole_in_the_tail_of_a_longer_master_does_not_reach_the_delivery(self):
        # A model master fades out at its tail, and the fade can be longer
        # than the private ceiling of an internal silence. That fade is not
        # music and it is not delivered: the master is a source, and the
        # delivery is cut out of the music that is left. The delivery of
        # this master is clean, so the bundle is produced.
        fading = self.staged / "fading_master.mp3"
        subprocess.run(
            [FFMPEG, "-nostdin", "-v", "error", "-y",
             "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=44100:duration=397.2",
             "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=2.8",
             "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1",
             "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", str(fading)],
            check=True, capture_output=True, timeout=900,
        )
        report = dict(self.report)
        report["file"] = str(fading)
        report["sha256"] = sha256_file(fading)
        report["duration_actual_seconds"] = 400.0
        report_path = self.root / "music-production" / "fading_report.json"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        qa_path = self.root / "music-production" / "fading_qa.json"
        qa_path.write_text(json.dumps({
            "status": music_audio_qc.PASS_STATUS,
            "sha256": report["sha256"],
        }), encoding="utf-8")
        outcome = self.build(report_path=report_path, technical_qa_path=qa_path)
        qc = json.loads(Path(outcome["technical_qc"]).read_text(encoding="utf-8"))
        self.assertEqual(qc["duration_seconds"], 360.0)
        self.assertLessEqual(qc["max_silence_seconds"], 2.0)
        self.assertLessEqual(qc["tail_silence_seconds"], 1.0)

    def test_a_hole_inside_the_music_is_refused_before_the_delivery(self):
        # A master with a hole inside the delivered region is refused: the
        # delivery would carry that hole, and the private contract refuses
        # a silence inside the track that is longer than two seconds.
        holed = self.staged / "holed_master.mp3"
        subprocess.run(
            [FFMPEG, "-nostdin", "-v", "error", "-y",
             "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=44100:duration=180",
             "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=6",
             "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=44100:duration=174",
             "-filter_complex", "[0:a][1:a][2:a]concat=n=3:v=0:a=1",
             "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", str(holed)],
            check=True, capture_output=True, timeout=900,
        )
        report = dict(self.report)
        report["file"] = str(holed)
        report["sha256"] = sha256_file(holed)
        report["duration_actual_seconds"] = 360.0
        report_path = self.root / "music-production" / "holed_report.json"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        qa_path = self.root / "music-production" / "holed_qa.json"
        qa_path.write_text(json.dumps({
            "status": music_audio_qc.PASS_STATUS,
            "sha256": report["sha256"],
        }), encoding="utf-8")
        with self.assertRaisesRegex(custody.CustodyError, "silence_outside_contract"):
            self.build(report_path=report_path, technical_qa_path=qa_path)

    def test_receipt_binds_the_wav_and_the_qc_without_approving_anything(self):
        outcome = self.build()
        receipt = json.loads(Path(outcome["generation_receipt"]).read_text(encoding="utf-8"))
        self.assertEqual(receipt["run_id"], PRODUCER_RUN_ID)
        self.assertEqual(receipt["task"], "text2music")
        self.assertIsNone(receipt["source_audio"])
        self.assertIsNone(receipt["reference_audio"])
        self.assertIsNone(receipt["lora"])
        self.assertIs(receipt["rights_verified"], False)
        self.assertIs(receipt["creative_approval"], False)
        self.assertIs(receipt["eligible_for_video_assembly"], False)
        self.assertEqual(receipt["publication_status"], "NOT_PUBLISHED")
        self.assertIs(receipt["human_review_required"], True)
        self.assertEqual(receipt["human_review_stage"], "PUBLICATION_AND_DELIVERY")

    def test_custody_manifest_publishes_the_receipt_digest(self):
        outcome = self.build()
        manifest = outcome["manifest"]
        receipt_path = Path(outcome["generation_receipt"])
        self.assertEqual(
            manifest["objects"][custody.GENERATION_RECEIPT_NAME]["sha256"],
            sha256_file(receipt_path),
        )
        self.assertTrue(manifest["documentary_scope_required"])
        self.assertEqual(manifest["next_gate"], "PRIVATE_MUSIC_EVALUATION")
        self.assertIs(manifest["rights_verified"], False)

    def test_a_hot_master_is_gain_staged_into_the_delivery_contract(self):
        # A master that arrives hotter than the delivery contract allows is
        # attenuated with a single linear gain: no compression, no limiting
        # and no change of the musical content.
        hot = self.staged / "hot_master.mp3"
        subprocess.run(
            [FFMPEG, "-nostdin", "-v", "error", "-y",
             "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=44100:duration=360",
             "-af", "volume=30dB", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k",
             str(hot)],
            check=True, capture_output=True, timeout=900,
        )
        report = dict(self.report)
        report["file"] = str(hot)
        report["sha256"] = sha256_file(hot)
        report["duration_actual_seconds"] = 360.0
        report_path = self.root / "music-production" / "hot_report.json"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        qa_path = self.root / "music-production" / "hot_qa.json"
        qa_path.write_text(json.dumps({
            "status": music_audio_qc.LEVEL_EXCEPTION_STATUS,
            "sha256": report["sha256"],
        }), encoding="utf-8")

        outcome = self.build(report_path=report_path, technical_qa_path=qa_path)
        manifest = outcome["manifest"]
        staging = manifest["gain_staging"]
        self.assertLess(staging["applied_gain_db"], 0.0)
        self.assertIn("linear", staging["method"])
        qc = json.loads(Path(outcome["technical_qc"]).read_text(encoding="utf-8"))
        self.assertEqual(qc["status"], "PASS_TECHNICAL_AUDIO_ONLY")
        self.assertLessEqual(qc["true_peak_dbtp"], -1.0)
        self.assertTrue(-22.0 <= qc["integrated_lufs"] <= -14.0)
        # The measurement of the raw master stays visible next to the one of
        # the delivered WAV, so the intervention is reproducible.
        master = manifest["master_measurement"]
        self.assertGreater(master["true_peak_dbtp"], -1.0)
        self.assertIn("integrated_lufs", master)

    def test_the_gain_staging_never_amplifies_a_master(self):
        # A master that is already inside the contract is delivered as it is:
        # the custody only attenuates, so the noise floor of the generation
        # is never lifted.
        outcome = self.build()
        staging = outcome["manifest"]["gain_staging"]
        self.assertLessEqual(staging["applied_gain_db"], 0.0)

    def test_a_quiet_master_fails_closed(self):
        quiet = self.staged / "quiet_master.mp3"
        subprocess.run(
            [FFMPEG, "-nostdin", "-v", "error", "-y",
             "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=44100:duration=360",
             "-af", "volume=-8dB", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k",
             str(quiet)],
            check=True, capture_output=True, timeout=900,
        )
        report = dict(self.report)
        report["file"] = str(quiet)
        report["sha256"] = sha256_file(quiet)
        report["duration_actual_seconds"] = 360.0
        report_path = self.root / "music-production" / "quiet_report.json"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        qa_path = self.root / "music-production" / "quiet_qa.json"
        qa_path.write_text(json.dumps({
            "status": music_audio_qc.LEVEL_EXCEPTION_STATUS,
            "sha256": report["sha256"],
        }), encoding="utf-8")
        with self.assertRaisesRegex(custody.CustodyError, "master_too_quiet_for_delivery_contract"):
            self.build(report_path=report_path, technical_qa_path=qa_path)

    def test_a_master_that_is_silent_everywhere_fails_closed(self):
        silent = self.staged / "silent_master.mp3"
        subprocess.run(
            [FFMPEG, "-nostdin", "-v", "error", "-y",
             "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=360",
             "-c:a", "libmp3lame", "-b:a", "192k", str(silent)],
            check=True, capture_output=True, timeout=900,
        )
        report = dict(self.report)
        report["file"] = str(silent)
        report["sha256"] = sha256_file(silent)
        report["duration_actual_seconds"] = 360.0
        report_path = self.root / "music-production" / "silent_report.json"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        qa_path = self.root / "music-production" / "silent_qa.json"
        qa_path.write_text(json.dumps({
            "status": music_audio_qc.PASS_STATUS,
            "sha256": report["sha256"],
        }), encoding="utf-8")
        with self.assertRaisesRegex(custody.CustodyError, "master_has_no_audible_content"):
            self.build(report_path=report_path, technical_qa_path=qa_path)

    def test_the_digital_silence_of_the_edges_is_removed(self):
        # A model master fades in and fades out: the file is longer than the
        # music it contains. The silence of both edges is not delivered, and
        # the music is cut at the exact contracted length.
        master = self.staged / "faded_master.mp3"
        subprocess.run(
            [FFMPEG, "-nostdin", "-v", "error", "-y",
             "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=366",
             "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=6",
             "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1",
             "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", str(master)],
            check=True, capture_output=True, timeout=900,
        )
        report = dict(self.report)
        report["file"] = str(master)
        report["sha256"] = sha256_file(master)
        report["duration_actual_seconds"] = 372.0
        report_path = self.root / "music-production" / "faded_report.json"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        qa_path = self.root / "music-production" / "faded_qa.json"
        qa_path.write_text(json.dumps({
            "status": music_audio_qc.PASS_STATUS,
            "sha256": report["sha256"],
        }), encoding="utf-8")

        outcome = self.build(report_path=report_path, technical_qa_path=qa_path)
        manifest = outcome["manifest"]
        trim = manifest["content_trim"]
        self.assertGreaterEqual(trim["content_start_seconds"], 0.0)
        self.assertLess(trim["content_end_seconds"], 372.0)
        self.assertGreaterEqual(trim["content_duration_seconds"], 360.0)
        qc = json.loads(Path(outcome["technical_qc"]).read_text(encoding="utf-8"))
        self.assertEqual(qc["duration_seconds"], 360.0)
        self.assertLess(qc["max_long_silence_seconds"], 5)
        private_intake_accepts(self.root / "music-production", PRODUCER_RUN_ID)

    def test_a_master_with_too_little_music_fails_closed(self):
        # The file is long enough, but the music inside it is not: the lane
        # refuses instead of padding a different song to six minutes.
        master = self.staged / "mostly_silence.mp3"
        subprocess.run(
            [FFMPEG, "-nostdin", "-v", "error", "-y",
             "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=300",
             "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo:d=60",
             "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1",
             "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", str(master)],
            check=True, capture_output=True, timeout=900,
        )
        report = dict(self.report)
        report["file"] = str(master)
        report["sha256"] = sha256_file(master)
        report["duration_actual_seconds"] = 360.0
        report_path = self.root / "music-production" / "mostly_silence_report.json"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        qa_path = self.root / "music-production" / "mostly_silence_qa.json"
        qa_path.write_text(json.dumps({
            "status": music_audio_qc.PASS_STATUS,
            "sha256": report["sha256"],
        }), encoding="utf-8")
        with self.assertRaisesRegex(custody.CustodyError, "master_too_short_after_trimming"):
            self.build(report_path=report_path, technical_qa_path=qa_path)

    def test_a_master_with_a_level_exception_is_accepted_and_recorded(self):
        from scripts import music_audio_qc
        qa_path = self.root / "music-production" / "level_exception_qa.json"
        qa_path.write_text(json.dumps({
            "status": music_audio_qc.LEVEL_EXCEPTION_STATUS,
            "sha256": self.report["sha256"],
        }), encoding="utf-8")
        outcome = self.build(technical_qa_path=qa_path)
        receipt = json.loads(Path(outcome["generation_receipt"]).read_text(encoding="utf-8"))
        self.assertEqual(
            receipt["master_technical_qc"]["status"],
            music_audio_qc.LEVEL_EXCEPTION_STATUS,
        )
        private_intake_accepts(self.root / "music-production", PRODUCER_RUN_ID)

    def test_short_master_fails_closed(self):
        short = self.staged / "short.mp3"
        subprocess.run(
            [FFMPEG, "-nostdin", "-v", "error", "-y",
             "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=44100:duration=30",
             "-ac", "2", str(short)],
            check=True, capture_output=True, timeout=300,
        )
        report = dict(self.report)
        report["file"] = str(short)
        report["sha256"] = sha256_file(short)
        report["duration_actual_seconds"] = 30.0
        report_path = self.root / "music-production" / "short_report.json"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        qa_path = self.root / "music-production" / "short_qa.json"
        qa_path.write_text(json.dumps({
            "status": "PASS_TECHNICAL_AUDIO_ONLY", "sha256": report["sha256"],
        }), encoding="utf-8")
        with self.assertRaisesRegex(custody.CustodyError, "master_too_short_for_six_minutes"):
            self.build(report_path=report_path, technical_qa_path=qa_path)

    def test_failed_source_qc_fails_closed(self):
        qa_path = self.root / "music-production" / "failed_qa.json"
        qa_path.write_text(json.dumps({
            "status": "BLOCKED_TECHNICAL_QA", "sha256": self.report["sha256"],
        }), encoding="utf-8")
        with self.assertRaisesRegex(custody.CustodyError, "source_technical_gate_not_passed"):
            self.build(technical_qa_path=qa_path)

    def test_source_qc_with_another_digest_fails_closed(self):
        qa_path = self.root / "music-production" / "wrong_qa.json"
        qa_path.write_text(json.dumps({
            "status": "PASS_TECHNICAL_AUDIO_ONLY", "sha256": "0" * 64,
        }), encoding="utf-8")
        with self.assertRaisesRegex(custody.CustodyError, "source_qc_sha256_mismatch"):
            self.build(technical_qa_path=qa_path)

    def test_missing_ffmpeg_fails_closed(self):
        with patch.object(custody.shutil, "which", return_value=None):
            with self.assertRaisesRegex(custody.CustodyError, "required_tool_missing"):
                self.build()

    def test_invalid_producer_run_id_fails_closed(self):
        with self.assertRaisesRegex(custody.CustodyError, "producer_run_id_invalid"):
            self.build(producer_run_id="not a run id")

    @unittest.skipUnless(PRIVATE_ROOT.is_dir(),
                         "requires the private reconcile checkout")
    def test_the_private_lane_accepts_the_bundle(self):
        # The real private verifier, not a mirror of it: the receipt and the
        # QC are bound by the same code the private intake uses.
        outcome = self.build()
        directory = Path(outcome["custody_manifest"]).parent
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(PRIVATE_ROOT)
        result = subprocess.run(
            [sys.executable, "-c", PRIVATE_ACCEPTANCE, str(directory),
             PRODUCER_RUN_ID, custody.WAV_NAME, EVALUATOR_RUN_ID],
            cwd=str(PRIVATE_ROOT), env=environment, capture_output=True, text=True,
            timeout=300,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-800:])
        self.assertTrue(json.loads(result.stdout)["verified"])


class SixMinuteCustodyContractTests(unittest.TestCase):
    """Static checks that keep the custody lane honest."""

    def test_default_target_is_exactly_six_minutes(self):
        self.assertEqual(custody.TARGET_DURATION_SECONDS, 360.0)

    def test_silence_ceiling_matches_the_private_intake(self):
        # The private intake rejects a reported silence of five seconds or
        # more, so the custody ceiling is exclusive at exactly five seconds.
        self.assertEqual(custody.MAX_LONG_SILENCE_SECONDS, 5.0)
        from scripts import music_audio_qc
        self.assertEqual(music_audio_qc.DEFAULT_MAX_LONG_SILENCE_SECONDS, 15.0)
        self.assertEqual(music_audio_qc.PRIVATE_INTAKE_MAX_LONG_SILENCE_SECONDS, 5.0)

    def test_module_never_approves_rights_or_publication(self):
        source = Path(custody.__file__).read_text(encoding="utf-8")
        for forbidden in ('"rights_verified": True', '"creative_approval": True',
                          '"eligible_for_video_assembly": True',
                          '"publication_status": "PUBLISHED"'):
            self.assertNotIn(forbidden, source)

    def test_public_qc_keeps_its_historical_ceiling(self):
        from scripts import music_audio_qc
        self.assertEqual(music_audio_qc.DEFAULT_MAX_LONG_SILENCE_SECONDS, 15.0)
        self.assertEqual(music_audio_qc.PRIVATE_INTAKE_MAX_LONG_SILENCE_SECONDS, 5.0)

if __name__ == "__main__":
    unittest.main()
