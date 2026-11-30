import json
import tempfile
import unittest
from pathlib import Path
from scripts.cloud_governance_audit import audit

class CloudGovernanceAuditTests(unittest.TestCase):
    def write_workflow(self, root: Path, name: str, body: str) -> None:
        path = root/".github"/"workflows"/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")

    def test_reports_unscoped_push_and_side_effects(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.write_workflow(root,"unsafe.yml","""name: unsafe
on:
  push:
  workflow_run:
permissions:
  contents: write
jobs:
  go:
    runs-on: ubuntu-latest
    steps:
      - run: python main.py drive-push
      - run: ffmpeg -i input.mp3 output.mp4
      - run: rm -rf output
      - run: \${{ secrets.DRIVE_TOKEN_JSON }}
""")
            row=audit(root)["workflows"][0]
            self.assertEqual(row["push_scope"],"UNSCOPED")
            self.assertIn("drive-push",row["drive_effects"])
            self.assertIn("rm -rf",row["destructive_terms"])
            self.assertEqual(row["secret_names_only"],["DRIVE_TOKEN_JSON"])
            self.assertNotIn("secret-value",json.dumps(row))

    def test_read_only_scoped_workflow_is_classified(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.write_workflow(root,"safe.yml","""name: safe
on:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - run: echo read-only
""")
            row=audit(root)["workflows"][0]
            self.assertEqual(row["push_scope"],"main-only-or-absent")
            self.assertEqual(row["permissions"],"contents: read")
            self.assertEqual(row["drive_effects"],[])

    def test_secret_inventory_never_exposes_secret_values(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_workflow(root, "secret.yml", """name: secret\non:\n  workflow_dispatch:\njobs:\n  check:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ${{ secrets.DRIVE_TOKEN_JSON }}\n""")
            report = audit(root)
            serialized = json.dumps(report)
            self.assertIn("DRIVE_TOKEN_JSON", serialized)
            self.assertNotIn("token-value", serialized)

    def test_task_matrix_has_exactly_thirty_tasks_and_fail_closed_verdict(self):
        with tempfile.TemporaryDirectory() as temp:
            report=audit(Path(temp))
            self.assertEqual(len(report["task_matrix"]),30)
            self.assertEqual(report["verdict"],"NOT VERIFIED")

if __name__=="__main__":
    unittest.main()
