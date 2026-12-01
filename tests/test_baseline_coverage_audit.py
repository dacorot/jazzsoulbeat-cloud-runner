import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.baseline_coverage_audit import audit


class BaselineCoverageAuditTests(unittest.TestCase):
    def test_empty_receipt_is_not_baseline_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ledger = root / "ledger.json"
            receipt = root / "receipt.json"
            receipt.write_text("{}", encoding="utf-8")
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps({
                "policy_id": "test-policy",
                "reference_title": "Moonlit Coffeehouse",
                "reference_sha256": "a" * 64,
            }), encoding="utf-8")
            ledger.write_text(json.dumps({"requests": {"r1": {
                "artifact_kind": "audio", "quality_approval": True,
                "quality_evaluation_receipt": str(receipt),
            }}}), encoding="utf-8")
            result = audit(ledger, baseline)
        self.assertEqual(result["approved_audio_count"], 0)
        self.assertEqual(result["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
