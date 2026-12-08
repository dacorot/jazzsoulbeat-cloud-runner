from __future__ import annotations

from pathlib import Path
import unittest
import yaml


WORKFLOWS_DIR = Path(__file__).resolve().parents[1] / ".github" / "workflows"


class WorkflowContractTests(unittest.TestCase):
    def test_all_workflows_are_valid_yaml(self):
        files = sorted(WORKFLOWS_DIR.glob("*.yml"))
        self.assertGreater(len(files), 0)
        for path in files:
            with self.subTest(workflow=path.name):
                data = yaml.safe_load(path.read_text(encoding="utf-8"))
                self.assertIsInstance(data, dict)

    def test_reusable_workflows_do_not_declare_duplicate_top_level_concurrency(self):
        for path in sorted(WORKFLOWS_DIR.glob("*.yml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            triggers = data.get("on") if "on" in data else data.get(True)
            if isinstance(triggers, dict) and "workflow_call" in triggers:
                with self.subTest(workflow=path.name):
                    self.assertNotIn(
                        "concurrency",
                        data,
                        f"{path.name} must let caller workflows own top-level concurrency",
                    )


if __name__ == "__main__":
    unittest.main()
