import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "agent"))
from first_party_music_gate import admit_manifest, evaluate_reference_baseline


SHA = "b" * 64


def track(exact_id="fixture-1", duration=300):
    return {
        "exact_id": exact_id,
        "object_id": "fixture-object-" + exact_id,
        "object_version": "v1",
        "origin": "human_composed_recorded",
        "creator": "ci-fixture-only",
        "contributors": [],
        "source_session": "ci-fixture-session",
        "created_at": "2026-11-30T00:00:00Z",
        "duration_seconds": duration,
        "file_sha256": SHA,
        "rights": {
            "ownership_verified": True,
            "contributors_verified": True,
            "samples_declared": True,
            "source_session_verified": True,
            "human_approval": True,
        },
    }


class FirstPartyRuntimeGateTests(unittest.TestCase):
    def test_missing_manifest_and_unverified_baseline_block(self):
        self.assertEqual(evaluate_reference_baseline({"status": "NOT_VERIFIED"})["status"], "BLOCKED")
        self.assertEqual(admit_manifest({"tracks": [track()]})["status"], "BLOCKED")

    def test_controlled_metadata_fixture_is_admitted_only_for_unit_behavior(self):
        result = admit_manifest(
            {"tracks": [track("a", 360), track("b", 360)]},
            minimum_seconds=600,
            maximum_seconds=800,
        )
        self.assertEqual(result["status"], "ADMITTED")
        self.assertEqual(result["admitted_seconds"], 720)


if __name__ == "__main__":
    unittest.main()
