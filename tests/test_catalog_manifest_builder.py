import tempfile
import unittest
from pathlib import Path

from scripts.catalog_manifest_builder import (
    build_manifest, classify_entry, validate_manifest,
)


class CatalogManifestBuilderTests(unittest.TestCase):
    def test_allowlist_separates_audio_and_receipts_without_reading_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            audio_root = Path(root)
            for name in ("track.mp3", "receipt.json", "notes.csv", "README.md", "track.mp3.part"):
                (audio_root / name).touch()
            result = build_manifest(audio_root, {
                "track.mp3": {"duration_seconds": 123.5, "title": "Fixture metadata"},
            })
        self.assertEqual(result["staged_track_count"], 1)
        self.assertEqual(result["staged_duration_seconds"], 123.5)
        self.assertEqual(result["known_duration_count"], 1)
        self.assertEqual({row["file"] for row in result["metadata_receipts"]},
                         {"receipt.json", "notes.csv", "README.md", "track.mp3.part"})
        self.assertEqual(result["audio_files"][0]["audio_sha256"], "")
        self.assertFalse(result["audio_files"][0]["eligible_for_production"])

    def test_unknown_extension_is_not_audio(self):
        result = classify_entry("candidate.bin", 10, {"duration_seconds": 99})
        self.assertEqual(result["classification"], "metadata_receipt")
        self.assertEqual(result["exclusion_reason"], "unknown_extension")

    def test_mime_extension_contradiction_is_not_audio(self):
        result = classify_entry("candidate.mp3", 10, {"mime_type": "application/json", "duration": 88})
        self.assertEqual(result["classification"], "metadata_receipt")
        self.assertEqual(result["exclusion_reason"], "extension_mime_contradiction")

    def test_missing_duration_is_unknown_and_not_in_sum(self):
        with tempfile.TemporaryDirectory() as root:
            audio_root = Path(root)
            (audio_root / "known.mp3").touch()
            (audio_root / "unknown.mp3").touch()
            result = build_manifest(audio_root, {
                "known.mp3": {"duration_seconds": 60},
                "unknown.mp3": {},
            })
        self.assertEqual(result["staged_track_count"], 2)
        self.assertEqual(result["staged_duration_seconds"], 60.0)
        self.assertEqual(result["known_duration_count"], 1)

    def test_schema_rejects_receipt_contamination_and_count_mismatch(self):
        valid = {
            "audio_files": [{"file": "a.mp3", "duration_seconds": 10}],
            "metadata_receipts": [{"file": "r.json"}],
            "staged_track_count": 1, "staged_duration_seconds": 10.0,
            "eligible_track_count": 0,
        }
        validate_manifest(valid)
        contaminated = dict(valid)
        contaminated["audio_files"] = valid["audio_files"] + [{"file": "r.json", "duration_seconds": 0}]
        with self.assertRaisesRegex(ValueError, "metadata_receipt"):
            validate_manifest(contaminated)
        wrong_count = dict(valid)
        wrong_count["staged_track_count"] = 2
        with self.assertRaisesRegex(ValueError, "count_mismatch"):
            validate_manifest(wrong_count)


if __name__ == "__main__":
    unittest.main()
