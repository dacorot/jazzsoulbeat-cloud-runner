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
      - run: ${{ secrets.DRIVE_TOKEN_JSON }}
""")
            row=audit(root)["workflows"][0]
            self.assertEqual(row["push_scope"],"NOT VERIFIED")
            self.assertEqual(row["permission_status"],"BLOCKED")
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
            self.assertEqual(row["permission_status"],"PASS")
            self.assertEqual(row["drive_effects"],[])

    def test_missing_permissions_are_not_verified(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.write_workflow(root,"missing.yml","""name: missing
on:
  workflow_dispatch:
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - run: echo test
""")
            row=audit(root)["workflows"][0]
            self.assertEqual(row["permissions"],"NOT DECLARED")
            self.assertEqual(row["permission_status"],"NOT VERIFIED")
            self.assertEqual(audit(root)["task_matrix"]["A07"]["status"],"NOT VERIFIED")

    def test_write_permissions_are_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.write_workflow(root,"write.yml","""name: write
on:
  workflow_dispatch:
permissions:
  contents: read
  id-token: write
jobs:
  check:
    runs-on: ubuntu-latest
""")
            row=audit(root)["workflows"][0]
            self.assertEqual(row["permission_status"],"BLOCKED")

    def test_main_plus_wildcard_is_not_main_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.write_workflow(root,"wildcard.yml","""name: wildcard
on:
  push:
    branches: [main, release/*]
jobs:
  check:
    runs-on: ubuntu-latest
""")
            self.assertEqual(audit(root)["workflows"][0]["push_scope"],"UNSCOPED")

    def test_multiline_branch_filter_is_not_verified(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.write_workflow(root,"multiline.yml","""name: multiline
on:
  push:
    branches:
      - main
jobs:
  check:
    runs-on: ubuntu-latest
""")
            self.assertEqual(audit(root)["workflows"][0]["push_scope"],"NOT VERIFIED")

    def test_tags_only_push_is_not_verified(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.write_workflow(root,"tags.yml","""name: tags
on:
  push:
    tags: [v*]
jobs:
  check:
    runs-on: ubuntu-latest
""")
            self.assertEqual(audit(root)["workflows"][0]["push_scope"],"NOT VERIFIED")

    def test_absent_push_trigger_is_explicitly_safe(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.write_workflow(root,"dispatch.yml","""name: dispatch
on:
  workflow_dispatch:
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-latest
""")
            self.assertEqual(audit(root)["workflows"][0]["push_scope"],"NO_PUSH_TRIGGER")

    def test_inline_triggers_are_not_silently_ignored(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.write_workflow(root,"inline.yml",'''name: inline
on: [push, workflow_dispatch]
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-latest
''')
            row=audit(root)["workflows"][0]
            self.assertEqual(row["triggers"], ["push", "workflow_dispatch"])
            self.assertEqual(row["push_scope"], "NOT VERIFIED")

    def test_single_inline_trigger_is_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.write_workflow(root,"single.yml",'''name: single
on: push
jobs:
  check:
    runs-on: ubuntu-latest
''')
            row=audit(root)["workflows"][0]
            self.assertEqual(row["triggers"], ["push"])
            self.assertEqual(row["push_scope"], "NOT VERIFIED")

    def test_secret_inventory_never_exposes_secret_values(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_workflow(root, "secret.yml", """name: secret
on:
  workflow_dispatch:
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - run: echo ${{ secrets.DRIVE_TOKEN_JSON }}
""")
            report = audit(root)
            serialized = json.dumps(report)
            self.assertIn("DRIVE_TOKEN_JSON", serialized)
            self.assertNotIn("token-value", serialized)

    def test_task_matrix_has_exactly_fifty_tasks_and_fail_closed_verdict(self):
        with tempfile.TemporaryDirectory() as temp:
            report=audit(Path(temp))
            self.assertEqual(len(report["task_matrix"]),50)
            self.assertEqual(report["verdict"],"NOT VERIFIED")

if __name__=="__main__":
    unittest.main()
