"""Static contract: every checked-in GitHub Actions workflow must parse as YAML."""

from pathlib import Path
import unittest

import yaml


class WorkflowYamlContractTests(unittest.TestCase):
    def test_all_workflows_parse(self):
        root = Path(__file__).resolve().parents[1]
        workflows = sorted((root / ".github" / "workflows").glob("*.yml"))
        self.assertGreater(len(workflows), 0)
        for workflow in workflows:
            with self.subTest(workflow=workflow.name):
                yaml.safe_load(workflow.read_text(encoding="utf-8"))

    def test_two_video_integrity_gate_precedes_render(self):
        root = Path(__file__).resolve().parents[1]
        workflow = yaml.safe_load(
            (root / ".github" / "workflows" / "build-two-private-videos.yml")
            .read_text(encoding="utf-8")
        )
        jobs = workflow.get("jobs", {})
        steps = [step for job in jobs.values() for step in job.get("steps", [])]
        names = [step.get("name", "") for step in steps]
        self.assertLess(
            names.index("Enforce ledger eligibility invariants"),
            names.index("Render two private candidates with disjoint audio"),
        )

    def test_two_video_persistence_requires_three_stage_gate(self):
        root = Path(__file__).resolve().parents[1]
        text = (root / ".github/workflows/build-two-private-videos.yml").read_text(encoding="utf-8")
        self.assertIn("Assemble hash-bound three-stage creation receipts", text)
        self.assertIn("Enforce music to image-effects to private-video chain", text)
        self.assertLess(text.index("Enforce music to image-effects to private-video chain"), text.index("Persist video 01 as one private immutable artifact"))
        self.assertIn("scripts/assemble_creation_pipeline_receipts.py", text)
        self.assertIn("scripts/creation_pipeline_gate.py", text)
        self.assertIn("scripts/record_creation_gate_feedback.py", text)
        self.assertIn("Validate independent visual and effect evaluations", text)
        self.assertLess(text.index("Validate independent visual and effect evaluations"), text.index("Render two private candidates with disjoint audio"))
        self.assertIn("AUDIO_EVALUATION", text)
        self.assertIn("scripts/p0_input_preflight.py", text)
        self.assertIn("independent_audio_evaluation.json", text)
        self.assertLess(text.index("AUDIO_EVALUATION"), text.index("Render two private candidates with disjoint audio"))
        self.assertIn("Preserve three-stage gate evidence", text)
        self.assertIn("actions/upload-artifact@v4", text)

    def test_legacy_review_builder_cannot_bypass_canonical_gate(self):
        root = Path(__file__).resolve().parents[1]
        text = (root / ".github/workflows/build-first-review-video.yml").read_text(encoding="utf-8")
        self.assertIn("Block legacy builder outside the canonical creation pipeline", text)
        self.assertLess(text.index("Block legacy builder outside the canonical creation pipeline"), text.index("Generate 2–3 hour review video from approved real tracks"))

    def test_every_video_production_route_is_gated_or_explicitly_blocked(self):
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        private_agent = (root / "private-cloud-agent.yml").read_text(encoding="utf-8")
        self.assertIn("Block legacy single-video production path", private_agent)
        self.assertLess(private_agent.index("Block legacy single-video production path"), private_agent.index("Build an evergreen or seasonal video (never uploads)"))
        p0 = (root / "build-two-private-videos.yml").read_text(encoding="utf-8")
        self.assertLess(p0.index("Enforce music to image-effects to private-video chain"), p0.index("Persist video 01 as one private immutable artifact"))

    def test_p0_has_hard_four_hour_execution_budget(self):
        root = Path(__file__).resolve().parents[1]
        workflow = yaml.safe_load((root / ".github/workflows/build-two-private-videos.yml").read_text(encoding="utf-8"))
        self.assertEqual(workflow["jobs"]["preflight-and-render"]["timeout-minutes"], 240)


if __name__ == "__main__":
    unittest.main()
