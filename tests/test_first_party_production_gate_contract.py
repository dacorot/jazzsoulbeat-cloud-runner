import unittest
from pathlib import Path


class FirstPartyProductionGateContractTests(unittest.TestCase):
    def setUp(self):
        self.workflow = Path(".github/workflows/private-cloud-agent.yml").read_text(encoding="utf-8")

    def test_workflow_uses_cloud_validated_agent_and_real_gate_tests(self):
        self.assertIn("ref: fe77613c46071d64afcdab45463876ea8c09e0a6", self.workflow)
        self.assertIn("test_first_party_music_gate.py", self.workflow)
        self.assertIn("test_first_party_production_gate_runtime.py", self.workflow)
        self.assertIn("first_party_music_gate.py", self.workflow)
        self.assertIn("config/first_party_production_manifest.json", self.workflow)

    def test_workflow_is_fail_closed_and_has_no_legacy_side_effects(self):
        self.assertIn('if [[ ! -f "$manifest" ]]; then', self.workflow)
        self.assertIn("BLOCKED_NO_FIRST_PARTY_MANIFEST", self.workflow)
        self.assertIn("exit 2", self.workflow)
        forbidden = (
            "DRIVE_TOKEN_JSON", "drive-pull-library", "drive-pull-growth-batch",
            "drive-push-library", "drive-push-visual-assets", "drive-push-production",
            "library-status", "content-catalog", "data/agent.db",
            "promote-library", "main.py make", "youtube_upload.py",
            "YOUTUBE_TOKEN_JSON", "CLOUDFLARE_API_TOKEN",
        )
        for token in forbidden:
            self.assertNotIn(token, self.workflow, token)

    def test_workflow_has_no_production_or_publication_path(self):
        self.assertNotIn("Build an evergreen or seasonal video", self.workflow)
        self.assertNotIn("Upload exact approved artifact privately to YouTube", self.workflow)
        self.assertNotIn("workflow_run:", self.workflow)
        self.assertIn("Metadata-only preflight", self.workflow)


if __name__ == "__main__":
    unittest.main()
