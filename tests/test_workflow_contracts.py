from __future__ import annotations

from pathlib import Path
import re
import unittest
import yaml


WORKFLOWS_DIR = Path(__file__).resolve().parents[1] / ".github" / "workflows"
PRIVATE_REPOSITORY = "dacorot/jazzsoulbeat-agent"
# Every external action is referenced by its complete commit SHA. A floating
# tag can be moved by whoever owns it, and these workflows hold the Drive
# token, the Hugging Face token and the deploy key of the private agent.
PINNED_ACTION = re.compile(r"^uses:\s*([^\s@]+)@([0-9a-f]{40})(?:\s+#.*)?$")
EXTERNAL_ACTION = re.compile(r"^uses:\s*([^\s@]+)@([^\s#]+)")


class WorkflowContractTests(unittest.TestCase):
    def test_all_workflows_are_valid_yaml(self):
        files = sorted(WORKFLOWS_DIR.glob("*.yml"))
        self.assertGreater(len(files), 0)
        for path in files:
            with self.subTest(workflow=path.name):
                data = yaml.safe_load(path.read_text(encoding="utf-8"))
                self.assertIsInstance(data, dict)

    def test_every_external_action_is_pinned_to_a_complete_sha(self):
        """No workflow of this repository may use a floating action tag.

        The workflows of the runner hold the Drive token, the Hugging Face
        token, the Telegram bot token and the deploy key of the private
        agent. An action referenced by a tag can be moved by whoever owns
        that tag, so every reference is a complete commit SHA.
        """
        checked = 0
        for path in sorted(WORKFLOWS_DIR.glob("*.yml")):
            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped.startswith("uses:"):
                    continue
                match = EXTERNAL_ACTION.match(stripped)
                if match is None:
                    continue
                if match.group(1).startswith("./") or match.group(1).startswith("../"):
                    # A local workflow or action of this repository is part
                    # of the revision that is being checked out.
                    continue
                checked += 1
                with self.subTest(workflow=path.name, uses=stripped):
                    self.assertIsNotNone(
                        PINNED_ACTION.match(stripped),
                        f"{path.name} must pin {stripped} to a complete commit SHA",
                    )
        self.assertGreater(checked, 0)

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

    def test_the_visual_watchdog_never_dispatches_into_a_disabled_workflow(self):
        path = WORKFLOWS_DIR / "production-watchdog.yml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        steps = (data.get("jobs") or {}).get("watchdog", {}).get("steps", [])
        dispatch = next(step for step in steps
                        if step.get("name") == "Dispatch due private visual cycle")
        script = str(dispatch.get("run", ""))
        # The visual batch workflow was disabled by the operator, so a dispatch
        # attempt answers 422 and fails the watchdog every cycle. The watchdog
        # must read the state first, report it and skip the dispatch.
        self.assertIn("actions/workflows/visual-production-batch.yml\"", script)
        self.assertIn(".state // \"unknown\"", script)
        self.assertIn('if [[ "$workflow_state" != "active" ]]', script)
        self.assertIn("no dispatch attempted", script)
        self.assertLess(script.index('workflow_state" != "active"'),
                        script.index("/dispatches"))

    def test_visual_batches_persist_partial_results_before_failing_closed(self):
        path = WORKFLOWS_DIR / "visual-production-batch.yml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        steps = (data.get("jobs") or {}).get("produce", {}).get("steps", [])
        produce = next(step for step in steps if step.get("name") == "Produce original visual batch")
        persist = next(step for step in steps if step.get("name") == "Persist visual batch privately")
        enforce = next(step for step in steps if step.get("name") == "Enforce complete visual batch")

        self.assertEqual(produce.get("id"), "produce")
        self.assertIn("GITHUB_OUTPUT", str(produce.get("run", "")))
        self.assertIn("always()", str(persist.get("if", "")))
        self.assertIn("steps.produce.outputs.generated", str(persist.get("if", "")))
        self.assertIn("always()", str(enforce.get("if", "")))
        self.assertIn("partial visual batches were persisted privately", str(enforce.get("run", "")))


if __name__ == "__main__":
    unittest.main()
