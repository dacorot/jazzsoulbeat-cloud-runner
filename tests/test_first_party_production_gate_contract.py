import unittest
from pathlib import Path


class FirstPartyProductionGateContractTests(unittest.TestCase):
    def test_workflow_uses_cloud_validated_agent_commit_and_bounded_gate(self):
        workflow = Path(".github/workflows/private-cloud-agent.yml").read_text(encoding="utf-8")
        self.assertIn("ref: fe77613c46071d64afcdab45463876ea8c09e0a6", workflow)
        self.assertIn("Evaluate bounded first-party admission gate", workflow)
        self.assertIn("first_party_music_gate.py", workflow)
        self.assertIn("config/first_party_production_manifest.json", workflow)
        self.assertNotIn("Block unbounded production until a rights-approved subset exists", workflow)
        self.assertNotIn("drive-pull-library", workflow)
        self.assertNotIn("python main.py scan", workflow)

    def test_gate_is_fail_closed_when_manifest_is_absent(self):
        workflow = Path(".github/workflows/private-cloud-agent.yml").read_text(encoding="utf-8")
        self.assertIn('if [[ ! -f "$manifest" ]]; then', workflow)
        self.assertIn("exit 1", workflow)
        self.assertIn("publication", workflow)


if __name__ == "__main__":
    unittest.main()
