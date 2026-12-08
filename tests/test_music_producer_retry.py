from __future__ import annotations

import unittest
from unittest.mock import Mock

from scripts.music_producer_agent import predict_with_free_capacity_retry


class FreeCapacityRetryTests(unittest.TestCase):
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
