"""Execute the actual persistence shell with a harmless fake Python command."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
SENTINEL = "PRIVATE_DRIVE_IDENTIFIER_SENTINEL"


class MusicWorkflowPrivacyTests(unittest.TestCase):
    def setUp(self):
        workflow = yaml.safe_load(
            (ROOT / ".github/workflows/music-producer.yml").read_text()
        )
        self.steps = workflow["jobs"]["produce"]["steps"]
        self.persist = next(
            step for step in self.steps
            if step.get("name") == "Persist original-music result and diagnostics to private Drive"
        )

    def run_persistence(self, code):
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / "python"
            executable.write_text(
                '#!/bin/sh\n'
                'printf "%s\\n" "$*" >> "$CALL_LOG"\n'
                f'echo "{SENTINEL}"\n'
                f'echo "{SENTINEL}" >&2\n'
                'exit "$FAKE_EXIT"\n'
            )
            executable.chmod(0o700)
            calls = Path(directory) / "calls"
            result = subprocess.run(
                ["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c",
                 self.persist["run"]],
                env={**os.environ, "PATH": directory + os.pathsep + os.environ["PATH"],
                     "CALL_LOG": str(calls), "FAKE_EXIT": str(code)},
                capture_output=True, text=True,
            )
            self.assertEqual(calls.read_text().splitlines(),
                             ["main.py drive-push-original-music"])
            self.assertNotIn(SENTINEL, result.stdout + result.stderr)
            return result

    def test_success_hides_both_streams_and_retains_private_persistence(self):
        result = self.run_persistence(0)
        self.assertEqual(result.returncode, 0)
        self.assertIn("completed", result.stdout)

    def test_failure_hides_both_streams_and_preserves_exit_status(self):
        for code in (1, 23, 127):
            with self.subTest(code=code):
                result = self.run_persistence(code)
                self.assertEqual(result.returncode, code)
                self.assertIn("withheld", result.stderr)

    def test_no_verbose_drive_status_or_public_audio_upload(self):
        self.assertEqual(self.persist["if"], "always()")
        self.assertEqual(self.persist["working-directory"], "agent")
        self.assertIn("secrets.DRIVE_TOKEN_JSON",
                      self.persist["env"]["DRIVE_TOKEN_JSON"])
        for step in self.steps:
            self.assertNotIn("drive-status", step.get("run", ""))
            if "actions/upload-artifact@" in step.get("uses", ""):
                for path in step["with"]["path"].splitlines():
                    self.assertTrue(path.endswith(".json"), path)

    def test_readiness_does_not_synthesize_custody_media(self):
        workflow = yaml.safe_load(
            (ROOT / ".github/workflows/agent-readiness.yml").read_text()
        )
        scripts = "\n".join(
            step.get("run", "")
            for step in workflow["jobs"]["readiness"]["steps"]
        )
        for module in ("music_audio_qc", "visual_motion_agent", "music_six_minute_custody"):
            self.assertIn(f"--ignore=tests/test_{module}.py", scripts)

    def test_private_adapter_qa_never_claims_real_media_validation(self):
        workflow = yaml.safe_load(
            (ROOT / ".github/workflows/qa-music-producer.yml").read_text()
        )
        scripts = "\n".join(
            step.get("run", "")
            for step in workflow["jobs"]["private-contract"]["steps"]
        )
        self.assertIn("tests.test_private_metadata_contract", scripts)
        self.assertNotIn("SixMinuteCustodyTests", scripts)
        self.assertIn("not a PASS", scripts)

    def test_development_review_filters_synthetic_scene_tests(self):
        workflow = yaml.safe_load(
            (ROOT / ".github/workflows/development-agents-supervisor.yml").read_text()
        )
        script = next(
            step["run"] for step in workflow["jobs"]["review"]["steps"]
            if step.get("name") == "Run bounded development-agent review"
        )
        self.assertIn("tests/test_scene_factory.py|", script)
        self.assertIn('safe_tests+=("$test_path")', script)
        self.assertIn('python -m pytest -q "${safe_tests[@]}"', script)


if __name__ == "__main__":
    unittest.main()
