import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.build_video_review import prepare


class BuildVideoReviewTests(unittest.TestCase):
    def make_state(self, root: Path, approved: bool = True):
        audio = root / "audio.mp3"
        image = root / "scene.png"
        audio.write_bytes(b"approved audio")
        image.write_bytes(b"scene")
        digest = hashlib.sha256(audio.read_bytes()).hexdigest()
        request = {
            "artifact": str(audio), "artifact_sha256": digest, "artifact_kind": "audio",
            "quality_approval": approved, "creative_approval": approved, "rights_verified": approved,
            "eligible_for_video_assembly": approved,
        }
        ledger = root / "ledger.json"
        ledger.write_text(json.dumps({"schema_version": 1, "requests": {"audio-1": request}}), encoding="utf-8")
        return ledger, audio, image

    def test_requires_all_audio_gates(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger, audio, image = self.make_state(Path(directory), approved=False)
            with self.assertRaisesRegex(ValueError, "source_audio_quality_approval_missing"):
                prepare(ledger, "audio-1", image, Path(directory) / "review.mp4")

    def test_rejects_quality_flags_without_automatic_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ledger, audio, image = self.make_state(root, approved=True)
            with self.assertRaisesRegex(ValueError, "source_audio_automatic_quality_gate_missing"):
                prepare(ledger, "audio-1", image, root / "review.mp4")

    def test_rejects_replaced_audio_before_render(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ledger, audio, image = self.make_state(root, approved=True)
            audio.write_bytes(b"substituted audio")
            with patch("scripts.build_video_review._quality_gate", return_value=[]), \
                 patch("scripts.build_video_review.render") as render:
                with self.assertRaisesRegex(ValueError, "source_audio_hash_changed"):
                    prepare(ledger, "audio-1", image, root / "review.mp4")
            render.assert_not_called()

    def test_source_contains_portable_artifact_resolution(self):
        source = (Path(__file__).resolve().parents[1] / "scripts/build_video_review.py").read_text(encoding="utf-8")
        assert "resolve_repo_ref(audio_request[\"artifact\"])" in source

    def test_creates_pending_video_request_without_upload_authorization(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ledger, audio, image = self.make_state(root)
            output = root / "review.mp4"
            fake_report = {"video_sha256": "unused"}
            def fake_render(_audio, _image, target, _duration):
                target.write_bytes(b"review video")
                return fake_report
            with patch("scripts.build_video_review.render", side_effect=fake_render), \
                 patch("scripts.build_video_review._quality_gate", return_value=[]):
                result = prepare(ledger, "audio-1", image, output)
            state = json.loads(ledger.read_text())
            request = state["requests"][result["request_id"]]
            self.assertEqual(request["artifact_kind"], "video")
            self.assertFalse(request["creative_approval"])
            self.assertFalse(request["rights_verified"])
            self.assertFalse(request["private_upload_approval"])
            self.assertEqual(request["youtube_upload"], "NOT_AUTHORIZED")


if __name__ == "__main__":
    unittest.main()
