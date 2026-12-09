import argparse
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import telegram_approval as poller
from scripts.approval_gate import load
import test_telegram_approval as existing_fixtures

try:  # The private agent provides the approval grant the poll depends on.
    import autonomy
except ImportError:  # pragma: no cover - the agent checkout is optional here.
    autonomy = None


@unittest.skipIf(
    autonomy is None,
    "requires the private agent checkout (agent/ on PYTHONPATH)",
)
class PollRetryContractTests(unittest.TestCase):
    def test_public_replay_after_sqlite_commit_persists_same_grant_once(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            fixtures = existing_fixtures.TelegramApprovalTests()
            artifact, ledger, request_id = fixtures.make_ledger(root)
            fixtures.prepare_private_uploaded(artifact, ledger, request_id)
            cursor = root / "cursor.txt"
            cursor.write_text("41\n")
            db = root / "agent.db"
            update = {"update_id": 41, "callback_query": {"id": "fixture", "from": {"id": "77"},
                      "data": poller.callback_data(request_id, "public")}}
            args = argparse.Namespace(ledger=[ledger], offset_file=cursor)
            with patch.dict(poller.os.environ, {"TELEGRAM_BOT_TOKEN": "fixture",
                 "JAZZ_SOUL_BEAT_TELEGRAM_REVIEWER_ID": "77"}), \
                 patch.object(poller, "_post_json", return_value={"result": [update]}) as api, \
                 patch.object(autonomy, "DB_PATH", db):
                with patch.object(poller, "save", side_effect=OSError("fixture ledger outage")):
                    poller.poll_once(args)
                self.assertEqual(cursor.read_text(), "41\n")
                self.assertEqual([c.args[1] for c in api.call_args_list], ["getUpdates"])
                with sqlite3.connect(db) as conn:
                    first = conn.execute("SELECT approval_id FROM human_approvals").fetchall()
                self.assertEqual(len(first), 1)
                self.assertNotIn("public_approval_id", load(ledger)["requests"][request_id])
                poller.poll_once(args)
                recorded = load(ledger)["requests"][request_id]
                self.assertEqual(recorded["public_approval_id"], first[0][0])
                self.assertEqual(cursor.read_text(), "42\n")
                cursor.write_text("41\n")
                poller.poll_once(args)
                with sqlite3.connect(db) as conn:
                    self.assertEqual(conn.execute("SELECT approval_id FROM human_approvals").fetchall(), first)
                self.assertEqual(load(ledger)["requests"][request_id], recorded)

    def test_uncommitted_authorized_callback_keeps_cursor_retriable(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _, ledger, request_id = existing_fixtures.TelegramApprovalTests().make_ledger(root)
            cursor = root / "cursor.txt"
            cursor.write_text("41\n")
            update = {"update_id": 41, "callback_query": {
                "id": "cb", "from": {"id": "77"},
                "data": poller.callback_data(request_id, "approve"),
            }}
            args = argparse.Namespace(ledger=[ledger], offset_file=cursor)
            with patch.dict(poller.os.environ, {"TELEGRAM_BOT_TOKEN": "fixture",
                 "JAZZ_SOUL_BEAT_TELEGRAM_REVIEWER_ID": "77"}), \
                 patch.object(poller, "_post_json", return_value={"result": [update]}) as api, \
                 patch.object(poller, "save", side_effect=OSError("storage unavailable")):
                poller.poll_once(args)
            self.assertEqual(load(ledger)["requests"][request_id]["status"], "PENDING_HUMAN_REVIEW")
            self.assertEqual(cursor.read_text(), "41\n")
            self.assertEqual([c.args[1] for c in api.call_args_list], ["getUpdates"])

    def test_idle_poll_does_not_create_a_cursor(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cursor = root / "not-created.txt"
            args = argparse.Namespace(ledger=[root / "not-read.json"], offset_file=cursor)
            with patch.dict(poller.os.environ, {"TELEGRAM_BOT_TOKEN": "fixture",
                 "JAZZ_SOUL_BEAT_TELEGRAM_REVIEWER_ID": "77"}), \
                 patch.object(poller, "_post_json", return_value={"result": []}), \
                 patch.object(poller, "apply_update", side_effect=AssertionError("no update")):
                self.assertEqual(poller.poll_once(args), 0)
            self.assertFalse(cursor.exists())

    def test_retry_stops_at_gap_and_replay_after_ledger_commit_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _, ledger, request_id = existing_fixtures.TelegramApprovalTests().make_ledger(root)
            cursor = root / "cursor.txt"
            cursor.write_text("40\n")
            def callback(n, reviewer):
                return {"update_id": n, "callback_query": {"id": str(n), "from": {"id": reviewer},
                        "data": poller.callback_data(request_id, "approve")}}
            update = callback(41, "77")
            later = callback(42, "88")
            unauthorized = callback(40, "88")
            args = argparse.Namespace(ledger=[ledger], offset_file=cursor)
            env = {"TELEGRAM_BOT_TOKEN": "fixture", "JAZZ_SOUL_BEAT_TELEGRAM_REVIEWER_ID": "77"}
            with patch.dict(poller.os.environ, env), \
                 patch.object(poller, "_post_json", return_value={"result": [later, update, unauthorized]}) as api, \
                 patch.object(poller, "save", side_effect=OSError("storage unavailable")):
                poller.poll_once(args)
            self.assertEqual(cursor.read_text(), "41\n")
            answers = [c.args[2]["callback_query_id"] for c in api.call_args_list if c.args[1] == "answerCallbackQuery"]
            self.assertEqual(answers, ["40"])
            with patch.dict(poller.os.environ, env), \
                 patch.object(poller, "_post_json", return_value={"result": [update, later]}):
                poller.poll_once(args)
                self.assertEqual(cursor.read_text(), "43\n")
                committed = load(ledger)
                self.assertEqual(committed["requests"][request_id]["status"], "CREATIVE_APPROVED_PENDING_RIGHTS")
                # Simulate stale durable cursor after durable ledger write.
                cursor.write_text("41\n")
                poller.poll_once(args)
            self.assertEqual(load(ledger), committed)
            self.assertEqual(cursor.read_text(), "43\n")
