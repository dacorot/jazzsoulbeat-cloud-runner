import json
import tempfile
import unittest
from pathlib import Path

from scripts.launch_video_audit import audit


class LaunchVideoAuditTests(unittest.TestCase):
    def test_launch_scope_is_one_video_and_preserves_final_two_video_goal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            (root / "music-production").mkdir()
            (root / "config/active_contract.json").write_text(json.dumps({
                "publication": "DISABLED",
                "launch_private_video": {"video_count": 1, "min_duration_seconds": 7200,
                                          "minimum_scenes_per_video": 1, "publication": "PRIVATE_ONLY"},
                "urgent_private_milestone": {"video_count": 2},
            }), encoding="utf-8")
            (root / "music-production/approval_ledger.json").write_text(
                json.dumps({"requests": {}}), encoding="utf-8")
            result = audit(root, root / "agent")
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["required_seconds"], 7200)
        self.assertTrue(result["final_two_video_milestone_unchanged"])

    def test_cli_source_is_fail_closed_for_blocked_result(self):
        source = (Path(__file__).resolve().parents[1] / "scripts/launch_video_audit.py").read_text(encoding="utf-8")
        assert 'raise SystemExit(0 if result["status"] == "PASS" else 2)' in source


if __name__ == "__main__":
    unittest.main()
