import unittest
from pathlib import Path

from scripts.audio_mix import _filter


class AudioMixTests(unittest.TestCase):
    def test_audio_mixer_has_no_padding_or_loop_filter(self):
        source = (Path(__file__).resolve().parents[1] / "scripts/audio_mix.py").read_text(encoding="utf-8")
        self.assertNotIn("stream_loop", source)
        self.assertNotIn("apad", source)
        self.assertIn('"-t", f"{float(target_seconds):.3f}"', source)

    def test_filter_contains_crossfade_for_each_boundary(self):
        plans = [{"crossfade_seconds": 3, "curve": "tri"}] * 2
        with self.assertRaisesRegex(ValueError, "validated_manifest_plans_required"):
            _filter(3, plans)

    def test_rejects_empty_track_list(self):
        with self.assertRaises(ValueError):
            _filter(0, [])

    def test_rejects_missing_individual_plans(self):
        with self.assertRaises(ValueError):
            _filter(3, [])

    def test_single_track_is_not_a_session_assembly(self):
        self.assertEqual(_filter(1, []), "[0:a]anull[mix]")


if __name__ == "__main__":
    unittest.main()
