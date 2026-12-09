from __future__ import annotations

from pathlib import Path
import unittest
import yaml


WORKFLOWS_DIR = Path(__file__).resolve().parents[1] / ".github" / "workflows"
PRIVATE_REPOSITORY = "dacorot/jazzsoulbeat-agent"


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

    def test_private_agent_checkouts_use_an_explicit_scoped_credential(self):
        """Every private checkout authenticates explicitly and pins the host key.

        The classic personal access token that was used here expired with its
        thirty day lifetime and took every private workflow down at the same
        time. The credential is now a read-only deploy key, and an SSH
        checkout without a pinned host key would be open to interception.
        """
        checked = 0
        for path in sorted(WORKFLOWS_DIR.glob("*.yml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            for job in (data.get("jobs") or {}).values():
                for step in job.get("steps") or []:
                    with_block = step.get("with") or {}
                    repository = str(with_block.get("repository", ""))
                    if PRIVATE_REPOSITORY not in repository and "agent_repository" not in repository:
                        continue
                    checked += 1
                    with self.subTest(workflow=path.name, step=step.get("name")):
                        token = str(with_block.get("token", ""))
                        ssh_key = str(with_block.get("ssh-key", ""))
                        self.assertTrue(
                            token or ssh_key,
                            "a private checkout needs an explicit credential",
                        )
                        if ssh_key:
                            self.assertIn(
                                "github.com ssh-ed25519",
                                str(with_block.get("ssh-known-hosts", "")),
                                "an SSH checkout must pin the GitHub host key",
                            )
        self.assertGreater(checked, 0)


if __name__ == "__main__":
    unittest.main()
