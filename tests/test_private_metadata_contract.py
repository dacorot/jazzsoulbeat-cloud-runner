"""Cross-repository compatibility, not a real-media or custody verification."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from scripts.music_audio_qc import MIN_SONG_DURATION


PRIVATE_ROOT = os.environ.get("JSB_PRIVATE_RECONCILE_ROOT")
SCRIPT = """
import json, sys
from pipeline.production_qc_contract import MIN_SECONDS, validate_qc
request = json.load(sys.stdin)
assert MIN_SECONDS == request["public_minimum"], "public_private_duration_floor_mismatch"
try:
    result = validate_qc(request["qc"], expected_sha256="a" * 64)
except ValueError as error:
    print(json.dumps({"accepted": False, "reason": str(error)}))
else:
    print(json.dumps({"accepted": result["verified"] is True}))
"""


@unittest.skipUnless(PRIVATE_ROOT, "requires read-only private checkout; never fake its verifier")
class PrivateMetadataContractTests(unittest.TestCase):
    def validate(self, **changes):
        receipt = {
            "status": "PASS_TECHNICAL_AUDIO_ONLY", "sha256": "a" * 64,
            "duration_seconds": 360.0, "integrated_lufs": -18.0,
            "true_peak_dbtp": -2.0, "max_silence_seconds": 0.0,
            "tail_silence_seconds": 0.0, "genre": "jazz",
        }
        receipt.update(changes)
        result = subprocess.run(
            [sys.executable, "-c", SCRIPT], cwd=Path(PRIVATE_ROOT),
            input=json.dumps({"public_minimum": MIN_SONG_DURATION, "qc": receipt}),
            capture_output=True, text=True, check=True,
        )
        return json.loads(result.stdout)

    def test_inclusive_floor_and_six_minute_metadata(self):
        for duration in (MIN_SONG_DURATION, 360.0):
            with self.subTest(duration=duration):
                self.assertTrue(self.validate(duration_seconds=duration)["accepted"])
        self.assertFalse(self.validate(duration_seconds=MIN_SONG_DURATION - .001)["accepted"])

    def test_rejects_substitution_and_bad_measurements(self):
        for changes in (
            {"sha256": "b" * 64}, {"true_peak_dbtp": 0.0},
            {"max_silence_seconds": 2.001}, {"tail_silence_seconds": 1.001},
            {"status": "TECHNICAL_AUDIO_MEASURED_LEVEL_OUTSIDE_CONTRACT"},
        ):
            with self.subTest(changes=changes):
                self.assertFalse(self.validate(**changes)["accepted"])


if __name__ == "__main__":
    unittest.main()
