"""The six-minute custody lane must stay wired, private and fail closed.

The lane generates a real six-minute original in the cloud, derives the
delivery WAV, measures it, binds it into the custody bundle and persists it
in the private Drive. This repository is public, so the lane must never
publish the media itself, and it must never approve rights, the music or
the publication.
"""
from __future__ import annotations

import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "music-producer.yml"


def _workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _steps() -> list[dict]:
    jobs = _workflow().get("jobs") or {}
    steps = []
    for job in jobs.values():
        steps.extend(job.get("steps") or [])
    return steps


def _step(name: str) -> dict:
    for step in _steps():
        if step.get("name") == name:
            return step
    raise AssertionError(f"step not found: {name}")


class SixMinuteLaneTests(unittest.TestCase):
    """The dispatch contract of the lane."""

    def test_dispatch_offers_the_six_minute_length_and_the_genres(self):
        inputs = (_workflow().get(True) or _workflow().get("on")).get("workflow_dispatch", {})
        options = inputs.get("inputs", {})
        self.assertEqual(options["duration_seconds"]["options"], ["240", "360"])
        self.assertEqual(options["genre"]["options"], ["jazz", "soul", "lofi"])

    def test_only_an_explicit_dispatch_can_ask_for_six_minutes(self):
        text = _step("Resolve the production contract")["run"]
        self.assertIn('duration="${{ inputs.duration_seconds }}"', text)
        self.assertIn('if [ -z "$duration" ]; then duration="240"; fi', text)
        # The generation is asked for more than the delivery: the model fades
        # in and out, so the file it returns carries more digital silence
        # than music, and the custody cuts the music at the exact length.
        self.assertIn("MUSIC_DURATION_SECONDS=400", text)
        self.assertIn("MUSIC_DELIVERY_SECONDS=360", text)
        self.assertIn("MUSIC_DURATION_TOLERANCE_SECONDS=15", text)

    def test_the_generation_step_uses_the_resolved_contract(self):
        env = _step("Generate original instrumental through the free public ACE-Step Space").get("env") or {}
        self.assertNotIn("MUSIC_DURATION_SECONDS", env)
        self.assertNotIn("MUSIC_GENRE", env)

    def test_the_duration_assert_covers_the_six_minute_lane(self):
        text = _step("Require valid audio file and explicit pending-rights status")["run"]
        # The returned master has to be inside the tolerance of the request
        # that the producer itself recorded, so the two gates can never
        # disagree about what was asked for.
        self.assertIn('tolerance = float(report["duration_tolerance_seconds"])', text)
        self.assertIn("assert abs(duration - requested) <= tolerance", text)

    def test_the_custody_cuts_the_music_at_the_delivery_length(self):
        step = _step("Build the private six-minute custody bundle")
        self.assertIn('--target-duration "$MUSIC_DELIVERY_SECONDS"', step["run"])


class SixMinuteCustodyStepsTests(unittest.TestCase):
    """The custody bundle and the second gate."""

    def test_the_custody_bundle_is_built_only_for_the_six_minute_lane(self):
        step = _step("Build the private six-minute custody bundle")
        self.assertIn("steps.contract.outputs.duration == '360'", step["if"])
        self.assertIn("scripts.music_six_minute_custody", step["run"])
        self.assertIn("--producer-run-id", step["run"])
        for artefact in ("candidate.wav", "technical-qc.json",
                         "generation-receipt.json", "custody-manifest.json"):
            self.assertIn(f"test -s music-production/{artefact}", step["run"])

    def test_the_second_gate_runs_for_the_six_minute_lane(self):
        step = _step("Run the second automated gate before the musical evaluation")
        self.assertIn("steps.contract.outputs.duration == '360'", step["if"])
        self.assertIn("scripts.music_pre_review_gate", step["run"])
        # The gate reads the QC of the file the judges will restore: the
        # delivered WAV, not the raw model master.
        self.assertIn("--technical-qa music-production/technical-qc.json", step["run"])

    def test_the_master_level_is_measured_instead_of_blocking_the_lane(self):
        step = _step("Verify loudness, silence and SHA; keep editorial review pending")
        self.assertIn("--level-contract measure", step["run"])
        self.assertIn('if [ "${{ steps.contract.outputs.duration }}" = "360" ]', step["run"])
        # The master of the six-minute lane is longer than the delivery, so
        # the window of the duration belongs to the lane.
        self.assertIn("--max-duration-seconds", step["run"])

    def test_the_bundle_reaches_the_private_drive(self):
        copy_step = _step("Copy original-music report and audio into private output library")
        self.assertIn('agent/output/original-music/run-${{ github.run_id }}', copy_step["run"])
        push_step = _step("Persist original-music result and diagnostics to private Drive")
        self.assertIn("drive-push-original-music", push_step["run"])


class PublicExposureTests(unittest.TestCase):
    """This repository is public: the media must never leave as an artifact."""

    def test_no_audio_is_uploaded_as_a_workflow_artifact(self):
        workflows = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
        offenders = []
        for workflow_path in workflows:
            workflow = yaml.safe_load(workflow_path.read_text(encoding="utf-8"))
            for job in (workflow.get("jobs") or {}).values():
                for step in job.get("steps") or []:
                    if not str(step.get("uses", "")).startswith("actions/upload-artifact"):
                        continue
                    paths = str((step.get("with") or {}).get("path") or "")
                    for forbidden in ("*.mp3", "*.wav", "*.flac", "generated/*",
                                      "music-production/batch\n"):
                        if forbidden in paths:
                            offenders.append(f"{workflow_path.name}: {paths}")
        self.assertEqual(offenders, [], "public media artifact uploads are forbidden")

    def test_the_private_agent_is_checked_out_from_the_operational_lane(self):
        for step in _steps():
            with_step = step.get("with") or {}
            if with_step.get("repository") == "dacorot/jazzsoulbeat-agent":
                self.assertEqual(with_step.get("ref"), "fix/real-music-and-cinematic-motion")

    def test_the_lane_keeps_the_publication_gates_closed(self):
        text = "\n".join(str(step.get("run") or "") for step in _steps())
        # The lane does publish an audit artifact, but only JSON evidence: the
        # wording must not claim that no artifact exists at all.
        self.assertIn("No public media artifact", text)
        self.assertIn("JSON evidence only", text)
        self.assertNotIn("No public workflow artifact", text)


if __name__ == "__main__":
    unittest.main()
