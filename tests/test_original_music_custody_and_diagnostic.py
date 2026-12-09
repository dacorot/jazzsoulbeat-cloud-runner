"""Regression tests for the failures that stopped the original-music journey.

Two real failures are covered here:

1. The private Drive restore of an original candidate returned an empty list
   because the checkout listed only the root of the managed folder while every
   original lives in a nested managed folder. The restore must be scoped to the
   exact logical prefix and must fail closed when nothing is found.
2. The read-only library eligibility diagnostic referenced a dependency lock
   and a report script that did not exist in the repository, so the job could
   never reach its evidence step.

No test here downloads audio, approves rights or publishes anything.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
DIAGNOSTIC = ROOT / "scripts" / "library_eligibility_diagnostic.py"


def _load_workflow(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def _steps_text(workflow: dict) -> str:
    jobs = workflow.get("jobs") or {}
    chunks = []
    for job in jobs.values():
        for step in job.get("steps") or []:
            chunks.append(str(step.get("run") or ""))
    return "\n".join(chunks)


class OriginalMusicCustodyRestoreTests(unittest.TestCase):
    """The audited original must be recoverable from the private Drive."""

    def test_audition_workflow_restores_with_a_scoped_prefix(self):
        workflow = _load_workflow("qa-real-original-audition.yml")
        text = _steps_text(workflow)
        self.assertIn("remote_prefixes", text)
        self.assertIn("output/original-music/run-43642680136/", text)

    def test_audition_workflow_fails_closed_when_the_restore_is_empty(self):
        workflow = _load_workflow("qa-real-original-audition.yml")
        text = _steps_text(workflow)
        self.assertIn("private_drive_restore_incomplete", text)
        self.assertIn("Path(item).is_file()", text)

    def test_audition_workflow_uses_a_revision_that_lists_nested_folders(self):
        workflow = _load_workflow("qa-real-original-audition.yml")
        refs = []
        for job in (workflow.get("jobs") or {}).values():
            for step in job.get("steps") or []:
                with_step = step.get("with") or {}
                if with_step.get("repository") == "dacorot/jazzsoulbeat-agent":
                    refs.append(with_step.get("ref"))
        self.assertTrue(refs)
        for ref in refs:
            self.assertEqual(
                ref,
                "fix/real-music-and-cinematic-motion",
                "the restore only works on the operational lane, whose Drive "
                "store walks nested managed folders",
            )

    def test_audition_completes_the_legacy_record_before_measuring_it(self):
        workflow = _load_workflow("qa-real-original-audition.yml")
        names = [
            step.get("name")
            for job in (workflow.get("jobs") or {}).values()
            for step in job.get("steps") or []
        ]
        complete = names.index("Complete the legacy audit report with the canonical genre signature")
        measure = names.index("Run independent FFprobe, spectral-level and silence QA")
        self.assertLess(complete, measure)
        text = _steps_text(workflow)
        self.assertIn("scripts.music_legacy_audit_report", text)
        self.assertIn("audited_production_report.json", text)

    def test_audition_states_the_verdict_and_never_approves_it(self):
        workflow = _load_workflow("qa-real-original-audition.yml")
        text = _steps_text(workflow)
        self.assertIn("Audit verdict:", text)
        self.assertIn("BLOCKED_TECHNICAL_QA", text)
        self.assertNotIn("PASS_TECHNICAL_AUDIO_ONLY\" ]", text)


class LibraryEligibilityDiagnosticTests(unittest.TestCase):
    """The read-only diagnostic must be runnable and must approve nothing."""

    def test_diagnostic_lockfile_exists(self):
        lock = ROOT / ".github" / "validation" / "requirements-diagnostic.lock"
        self.assertTrue(lock.is_file(), "the diagnostic lockfile is missing")
        content = lock.read_text(encoding="utf-8")
        self.assertIn("--hash=sha256:", content)
        self.assertNotIn("/tmp/", content)

    def test_diagnostic_lockfile_pins_every_requirement(self):
        source = ROOT / ".github" / "validation" / "requirements-diagnostic.in"
        lock = ROOT / ".github" / "validation" / "requirements-diagnostic.lock"
        required = []
        for line in source.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                name = line.split(">=")[0].split("==")[0].strip().lower()
                required.append(name.replace("_", "-"))
        content = lock.read_text(encoding="utf-8").lower()
        for name in required:
            self.assertIn(name, content, f"{name} is not pinned in the lockfile")

    def test_diagnostic_script_exists_and_compiles(self):
        self.assertTrue(DIAGNOSTIC.is_file(), "the diagnostic script is missing")
        ast.parse(DIAGNOSTIC.read_text(encoding="utf-8"))

    def test_diagnostic_never_approves_rights(self):
        source = DIAGNOSTIC.read_text(encoding="utf-8")
        tree = ast.parse(source)
        assignments = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
        ]
        for node in assignments:
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "rights_approved_by_this_report":
                    self.assertIsInstance(node.value, ast.Constant)
                    self.assertEqual(node.value.value, 0)
        self.assertNotIn("rights_verified = True", source)
        self.assertNotIn("publication\": \"PUBLISHED", source)

    def test_diagnostic_reports_library_and_candidates_without_mutating(self):
        spec = importlib.util.spec_from_file_location("library_eligibility_diagnostic", DIAGNOSTIC)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tracks").mkdir()
            (root / "tracks" / "library.csv").write_text(
                "title,genre,duration_seconds,source,license,sha256,rights_verified\n"
                "Approved One,jazz,240,original,CC0," + "a" * 64 + ",true\n"
                "Pending Two,soul,360,original,CC0," + "b" * 64 + ",false\n",
                encoding="utf-8",
            )
            candidate = root / "output" / "original-music" / "run-1"
            candidate.mkdir(parents=True)
            (candidate / "production_report.json").write_text(json.dumps({
                "status": "generated_audio_pending_agent_evaluation",
                "genre": "jazz",
                "duration_actual_seconds": 360.0,
                "sha256": "c" * 64,
                "rights_verified": False,
                "creative_approval": False,
                "eligible_for_video_assembly": False,
                "publication_status": "NOT_PUBLISHED",
            }), encoding="utf-8")
            report = module.collect(root)
            self.assertEqual(report["approved_rights_verified_count"], 1)
            self.assertEqual(report["approved_rights_verified_seconds"], 240.0)
            self.assertEqual(report["rights_approved_by_this_report"], 0)
            self.assertEqual(report["audio_downloads"], 0)
            self.assertEqual(report["publication"], "DISABLED")
            self.assertEqual(len(report["recent_original_candidates"]), 1)
            candidate_report = report["recent_original_candidates"][0]
            self.assertTrue(candidate_report["pending_evaluation"])
            self.assertFalse(candidate_report["approved_state"])
            self.assertIs(candidate_report["creative_approval"], False)

    def test_diagnostic_writes_json_and_csv_next_to_the_requested_output(self):
        spec = importlib.util.spec_from_file_location("library_eligibility_diagnostic", DIAGNOSTIC)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tracks").mkdir()
            (root / "tracks" / "library.csv").write_text(
                "title,genre,duration_seconds,source,license,sha256,rights_verified\n"
                "Approved One,jazz,240,original,CC0," + "a" * 64 + ",true\n",
                encoding="utf-8",
            )
            target = root / "diagnostics" / "report.json"
            json_path, csv_path = module.write_reports(module.collect(root), target)
            self.assertEqual(json_path, target)
            self.assertTrue(json_path.is_file())
            self.assertTrue(csv_path.is_file())
            self.assertIn("Approved One", csv_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
