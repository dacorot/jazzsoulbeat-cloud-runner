from __future__ import annotations

import os
import unittest
from unittest.mock import Mock, patch

from scripts.music_producer_agent import (
    build_provenance,
    predict_with_free_capacity_retry,
)


class FreeCapacityRetryTests(unittest.TestCase):
    def test_provenance_binds_run_repository_revision_and_audio_hash(self):
        with patch.dict(os.environ, {
            "GITHUB_RUN_ID": "12345",
            "GITHUB_REPOSITORY": "dacorot/jazzsoulbeat-cloud-runner",
            "GITHUB_SHA": "abc123",
        }, clear=False):
            result = build_provenance("soft-jazz", "a" * 64)
        self.assertEqual(result["exact_id"], "ace-step:12345:soft-jazz")
        self.assertEqual(result["object_id"], "dacorot/jazzsoulbeat-cloud-runner:ace-step:soft-jazz")
        self.assertEqual(result["object_version"], "abc123")
        self.assertEqual(result["file_sha256"], "a" * 64)
        self.assertEqual(result["origin"], "owner_authorized_ai_generated")
        self.assertTrue(result["free_only"])
        self.assertEqual(result["source_run_id"], "12345")

    def test_transient_no_gpu_retries_with_bounded_backoff(self):
        client = Mock()
        client.predict.side_effect = [
            RuntimeError("No GPU was available after 60s."),
            RuntimeError("No GPU was available after 60s."),
            {"audio": "generated"},
        ]
        sleeps = []
        result, failure, attempts = predict_with_free_capacity_retry(
            client, [], sleep=sleeps.append
        )
        self.assertEqual(result, {"audio": "generated"})
        self.assertEqual(failure, "")
        self.assertEqual(attempts, 3)
        self.assertEqual(sleeps, [60, 120])
        self.assertEqual(client.predict.call_count, 3)

    def test_quota_exhaustion_does_not_retry(self):
        client = Mock()
        client.predict.side_effect = RuntimeError("ZeroGPU quota exceeded")
        sleeps = []
        result, failure, attempts = predict_with_free_capacity_retry(
            client, [], sleep=sleeps.append
        )
        self.assertIsNone(result)
        self.assertIn("quota exceeded", failure.lower())
        self.assertEqual(attempts, 1)
        self.assertEqual(sleeps, [])

    def test_rate_limit_does_not_retry(self):
        client = Mock()
        client.predict.side_effect = RuntimeError("HTTP 429 rate limit")
        sleeps = []
        result, failure, attempts = predict_with_free_capacity_retry(
            client, [], sleep=sleeps.append
        )
        self.assertIsNone(result)
        self.assertIn("429", failure)
        self.assertEqual(attempts, 1)
        self.assertEqual(sleeps, [])


if __name__ == "__main__":
    unittest.main()
