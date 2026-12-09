"""Contract tests for the Telegram review wiring.

The scheduled ``Jazz Soul Beat - Autonomy agents regression`` workflow has
verified this module since it was added, but the module itself was never
created: every daily run ended in ``ModuleNotFoundError`` and therefore
verified nothing at all.

These tests restore that missing guarantee at the level where it belongs, the
workflow wiring itself, and they pin the guarantees that the human review
channel depends on:

* the poll only runs when the whole Telegram/Drive/private-agent
  configuration is present, and it skips safely when it is not,
* the poll never publishes anything and never touches YouTube,
* a callback is applied to the single ledger that owns the request,
* an unauthorized identity is refused before any ledger is read,
* the private agent checkout never persists its credentials,
* the public publication workflow stays fail closed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts import telegram_approval

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS_DIR = ROOT / ".github" / "workflows"

POLL_WORKFLOW = "telegram-approval-poll.yml"
NOTIFY_WORKFLOWS = (
    "notify-existing-delivery-reviews.yml",
    "notify-existing-delivery-reviews-on-merge.yml",
    "build-approved-video-review.yml",
)
PUBLICATION_WORKFLOW = "schedule-approved-youtube-publication.yml"
PRIVATE_REPOSITORY = "dacorot/jazzsoulbeat-agent"
REQUIRED_SECRETS = (
    "TELEGRAM_BOT_TOKEN",
    "JAZZ_SOUL_BEAT_TELEGRAM_REVIEWER_ID",
    "JAZZ_SOUL_BEAT_TELEGRAM_CHAT_ID",
    "DRIVE_TOKEN_JSON",
)
REVIEWER_ID = "4242"


def load_workflow(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS_DIR / name).read_text(encoding="utf-8"))


def job_steps(data: dict) -> list[dict]:
    steps: list[dict] = []
    for job in data.get("jobs", {}).values():
        steps.extend(job.get("steps", []) or [])
    return steps


def step_text(step: dict) -> str:
    return yaml.safe_dump(step, sort_keys=True)


def private_credential_name(data: dict) -> str:
    """Name of the secret that authenticates the private agent checkout.

    The credential is a read-only deploy key now, but the wiring only has to
    guarantee that one private credential exists and that it is required
    before any privileged step runs.
    """
    for step in job_steps(data):
        with_block = step.get("with") or {}
        if with_block.get("repository") != PRIVATE_REPOSITORY:
            continue
        for key in ("ssh-key", "token"):
            value = str(with_block.get(key, ""))
            if "secrets." in value:
                return value.split("secrets.", 1)[1].split(" ", 1)[0].rstrip("}")
    raise AssertionError("no private agent checkout found")


class TelegramWorkflowWiringTests(unittest.TestCase):
    """The YAML wiring of the Telegram review workflows."""

    def test_poll_workflow_is_read_only_and_serialized(self):
        data = load_workflow(POLL_WORKFLOW)
        self.assertEqual(data.get("permissions"), {"contents": "read"})
        concurrency = data.get("concurrency", {})
        self.assertEqual(concurrency.get("group"), "jazz-soul-beat-shared-private-drive-state")
        self.assertFalse(concurrency.get("cancel-in-progress"))

    def test_poll_requires_every_secret_before_any_privileged_step(self):
        data = load_workflow(POLL_WORKFLOW)
        configured = "\n".join(
            str(job.get("env", {}).get("TELEGRAM_CONFIGURED", ""))
            for job in data.get("jobs", {}).values()
        )
        required = set(REQUIRED_SECRETS) | {private_credential_name(data)}
        for secret in required:
            with self.subTest(secret=secret):
                self.assertIn(f"secrets.{secret}", configured)
        for step in job_steps(data):
            if "secrets." not in step_text(step):
                continue
            with self.subTest(step=step.get("name")):
                self.assertIn(
                    "env.TELEGRAM_CONFIGURED == 'true'",
                    str(step.get("if", "")),
                    "a step that reads a secret must require the full configuration",
                )

    def test_poll_skips_safely_when_configuration_is_missing(self):
        data = load_workflow(POLL_WORKFLOW)
        skips = [
            step for step in job_steps(data)
            if "env.TELEGRAM_CONFIGURED != 'true'" in str(step.get("if", ""))
        ]
        self.assertEqual(len(skips), 1)
        self.assertNotIn("secrets.", step_text(skips[0]))
        self.assertNotIn("exit 1", str(skips[0].get("run", "")))

    def test_poll_never_publishes_or_uploads_publicly(self):
        text = yaml.safe_dump(load_workflow(POLL_WORKFLOW)).lower()
        for forbidden in ("youtube", "schedule_publication", "public_upload"):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, text)

    def test_poll_processes_only_bounded_callback_updates(self):
        data = load_workflow(POLL_WORKFLOW)
        polls = [
            step for step in job_steps(data)
            if "telegram_approval.py poll-once" in str(step.get("run", ""))
        ]
        self.assertEqual(len(polls), 1)
        run = str(polls[0].get("run", ""))
        self.assertIn("--ledger", run)
        self.assertIn("--offset-file", run)

    def test_private_agent_checkout_never_persists_credentials(self):
        for name in (POLL_WORKFLOW,) + NOTIFY_WORKFLOWS:
            data = load_workflow(name)
            for step in job_steps(data):
                with_block = step.get("with") or {}
                if with_block.get("repository") != PRIVATE_REPOSITORY:
                    continue
                with self.subTest(workflow=name, step=step.get("name")):
                    self.assertFalse(with_block.get("persist-credentials"))
                    self.assertTrue(str(with_block.get("ref", "")).strip())
                    self.assertTrue(
                        str(with_block.get("token", "")) or str(with_block.get("ssh-key", "")),
                        "the private checkout needs an explicit credential",
                    )
                    if with_block.get("ssh-key"):
                        self.assertIn(
                            "github.com ssh-ed25519",
                            str(with_block.get("ssh-known-hosts", "")),
                            "an SSH checkout must pin the GitHub host key",
                        )

    def test_notify_workflows_only_address_hash_bound_requests(self):
        for name in NOTIFY_WORKFLOWS:
            data = load_workflow(name)
            notifies = [
                step for step in job_steps(data)
                if "telegram_approval.py notify" in str(step.get("run", ""))
                or "notify_delivery_video_review.py" in str(step.get("run", ""))
            ]
            self.assertTrue(notifies, name)
            for step in notifies:
                run = str(step.get("run", ""))
                with self.subTest(workflow=name, step=step.get("name")):
                    self.assertIn("--request-id", run)
                    self.assertNotIn("--artifact", run)

    def test_public_publication_workflow_stays_fail_closed(self):
        data = load_workflow(PUBLICATION_WORKFLOW)
        steps = job_steps(data)
        guards = [step for step in steps if "::error::" in str(step.get("run", ""))]
        self.assertEqual(len(guards), 1)
        self.assertIn("exit 1", str(guards[0].get("run", "")))
        for step in steps:
            condition = str(step.get("if", ""))
            with self.subTest(step=step.get("name")):
                self.assertNotIn("always()", condition)
                self.assertNotIn("failure()", condition)


class TelegramPollWiringTests(unittest.TestCase):
    """The behaviour of the poll that the workflow actually runs."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.artifact = self.root / "candidate.mp4"
        self.artifact.write_bytes(b"candidate-video")
        self.sha256 = hashlib.sha256(b"candidate-video").hexdigest()
        self.request_id = "request_ABC123"

    def write_ledger(self, name: str, requests: dict | None = None) -> Path:
        path = self.root / name
        path.write_text(
            json.dumps({"schema_version": 1, "requests": requests if requests is not None else {}}),
            encoding="utf-8",
        )
        return path

    def owned_request(self) -> dict:
        return {self.request_id: {
            "request_id": self.request_id,
            "artifact": str(self.artifact),
            "artifact_sha256": self.sha256,
            "artifact_kind": "video",
            "status": "PENDING_HUMAN_REVIEW",
            "creative_approval": False,
            "rights_verified": False,
            "eligible_for_video_assembly": False,
            "qa_status": "PENDING",
            "youtube_upload": "NOT_AUTHORIZED",
            "events": [],
        }}

    def update(self, user_id: str = REVIEWER_ID, request_id: str | None = None) -> dict:
        return {"update_id": 5, "callback_query": {
            "id": "cb1",
            "from": {"id": user_id},
            "data": f"jsb1:{request_id or self.request_id}:approve",
        }}

    def poll(self, ledgers: list[Path], updates: list[dict]):
        offset = self.root / "offset.txt"
        offset.write_text("0\n", encoding="utf-8")
        args = argparse.Namespace(ledger=[str(path) for path in ledgers], offset_file=offset)
        calls: list[tuple[str, dict]] = []

        def fake_post(token, method, payload):
            calls.append((method, payload))
            if method == "getUpdates":
                return {"ok": True, "result": updates}
            return {"ok": True, "result": True}

        environment = {
            "TELEGRAM_BOT_TOKEN": "token",
            "JAZZ_SOUL_BEAT_TELEGRAM_REVIEWER_ID": REVIEWER_ID,
        }
        with patch.dict(os.environ, environment, clear=False), \
                patch.object(telegram_approval, "_post_json", side_effect=fake_post):
            code = telegram_approval.poll_once(args)
        return code, calls, offset

    def test_callback_is_applied_to_the_ledger_that_owns_the_request(self):
        owner = self.write_ledger("owner.json", self.owned_request())
        other = self.write_ledger("other.json")
        code, calls, offset = self.poll([other, owner], [self.update()])
        self.assertEqual(code, 0)
        state = json.loads(owner.read_text(encoding="utf-8"))
        self.assertTrue(state["requests"][self.request_id]["creative_approval"])
        self.assertEqual(json.loads(other.read_text(encoding="utf-8"))["requests"], {})
        self.assertEqual(offset.read_text(encoding="utf-8").strip(), "6")

    def test_poll_asks_telegram_only_for_callback_queries(self):
        owner = self.write_ledger("owner.json", self.owned_request())
        _, calls, _ = self.poll([owner], [self.update()])
        get_updates = [payload for method, payload in calls if method == "getUpdates"]
        self.assertEqual(len(get_updates), 1)
        self.assertEqual(get_updates[0]["allowed_updates"], ["callback_query"])

    def test_unauthorized_identity_never_reaches_a_ledger(self):
        owner = self.write_ledger("owner.json", self.owned_request())
        code, _, _ = self.poll([owner], [self.update(user_id="9999")])
        self.assertEqual(code, 0)
        state = json.loads(owner.read_text(encoding="utf-8"))
        self.assertFalse(state["requests"][self.request_id]["creative_approval"])

    def test_unknown_request_is_refused_without_touching_any_ledger(self):
        owner = self.write_ledger("owner.json", self.owned_request())
        code, _, _ = self.poll([owner], [self.update(request_id="request_UNKNOWN")])
        self.assertEqual(code, 0)
        state = json.loads(owner.read_text(encoding="utf-8"))
        self.assertFalse(state["requests"][self.request_id]["creative_approval"])

    def test_ambiguous_request_is_refused_instead_of_applied_to_an_arbitrary_ledger(self):
        first = self.write_ledger("first.json", self.owned_request())
        second = self.write_ledger("second.json", self.owned_request())
        code, _, _ = self.poll([first, second], [self.update()])
        self.assertEqual(code, 0)
        for path in (first, second):
            state = json.loads(path.read_text(encoding="utf-8"))
            self.assertFalse(state["requests"][self.request_id]["creative_approval"])

    def test_one_broken_update_does_not_block_the_queue(self):
        owner = self.write_ledger("owner.json", self.owned_request())
        broken = {"update_id": 4, "callback_query": {
            "id": "cb0", "from": {"id": REVIEWER_ID}, "data": "jsb1:bad-callback:approve"}}
        code, _, offset = self.poll([owner], [broken, self.update()])
        self.assertEqual(code, 0)
        state = json.loads(owner.read_text(encoding="utf-8"))
        self.assertTrue(state["requests"][self.request_id]["creative_approval"])
        self.assertEqual(offset.read_text(encoding="utf-8").strip(), "6")


if __name__ == "__main__":
    unittest.main()
