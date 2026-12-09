"""Exercise the pinned workflow's actual persist shell with a fake remote store."""
import argparse
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import telegram_approval as poller
from scripts.approval_gate import load, sha256
import test_telegram_approval as fixtures

try:  # The private agent provides the approval grant the poll depends on.
    import autonomy
except ImportError:  # pragma: no cover - the agent checkout is optional here.
    autonomy = None


YAML = Path(__file__).resolve().parents[1] / ".github/workflows/telegram-approval-poll.yml"
FILES = {
    "drive-push-state": "data/agent.db",
    "drive-push-original-music": "output/original-music/unit/ledger.json",
    "drive-push-telegram-state": "output/telegram/approval-offset.txt",
}
FAKE_MAIN = r'''
import os, pathlib, shutil, sqlite3, sys
cmd = sys.argv[1]
remote = pathlib.Path(os.environ["FIXTURE_REMOTE"])
with (remote / "attempts.txt").open("a") as f:
    f.write(cmd + "\n")
if os.environ.get("FIXTURE_FAIL") == cmd:
    raise OSError("fixture durable storage failure")
mapping = {
    "drive-push-state": "data/agent.db",
    "drive-push-original-music": "output/original-music/unit/ledger.json",
    "drive-push-telegram-state": "output/telegram/approval-offset.txt"
}
src = pathlib.Path(mapping[cmd])
dst = remote / src
dst.parent.mkdir(parents=True, exist_ok=True)
if cmd == "drive-push-state":
    tmp = dst.with_suffix(".tmp")
    with sqlite3.connect(src) as conn, sqlite3.connect(tmp) as snapshot:
        conn.backup(snapshot)
    tmp.replace(dst)
else:
    tmp = dst.with_suffix(".tmp")
    shutil.copyfile(src, tmp)
    tmp.replace(dst)
'''


@unittest.skipIf(
    autonomy is None,
    "requires the private agent checkout (agent/ on PYTHONPATH)",
)
class DurableWorkflowTest(unittest.TestCase):
    def test_three_failure_boundaries_take_a_fresh_runner_and_one_grant(self):
        block = YAML.read_text().split("name: Persist updated ledger and Telegram offset", 1)[1]
        _, bash = block.split("run: |", 1)
        bash = "\n".join(line[10:] if line.startswith(" " * 10) else line
                         for line in bash.strip("\n").splitlines())
        for bad in FILES:
            with self.subTest(failed_write=bad), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                remote = root / "remote"
                ledger = remote / FILES["drive-push-original-music"]
                cursor = remote / FILES["drive-push-telegram-state"]
                db = remote / FILES["drive-push-state"]
                ledger.parent.mkdir(parents=True)
                cursor.parent.mkdir(parents=True)
                f = fixtures.TelegramApprovalTests()
                video, generated_ledger, request_id = f.make_ledger(ledger.parent)
                self.assertEqual(ledger, generated_ledger)
                f.prepare_private_uploaded(video, ledger, request_id)
                cursor.write_text("41\n")
                update = {"update_id": 41, "callback_query": {"id": "fixture",
                          "from": {"id": "77"}, "data": poller.callback_data(request_id, "public")}}

                hashes = []
                for num, failure in enumerate([bad, ""]):
                    # A second job has no access to the first job's disk.
                    runner = root / f"runner-{num}"
                    runner.mkdir()
                    for rel in FILES.values():
                        source = remote / rel
                        if source.exists():
                            target = runner / rel
                            target.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copyfile(source, target)
                    (runner / "main.py").write_text(FAKE_MAIN)
                    (remote / "attempts.txt").write_text("")
                    env = {"TELEGRAM_BOT_TOKEN": "fixture", "JAZZ_SOUL_BEAT_TELEGRAM_REVIEWER_ID": "77"}
                    args = argparse.Namespace(ledger=[runner / ledger.relative_to(remote)],
                                              offset_file=runner / cursor.relative_to(remote))
                    with patch.dict(os.environ, env), patch.object(autonomy, "DB_PATH", runner / db.relative_to(remote)), \
                         patch.object(poller, "_post_json", return_value={"result": [update]}):
                        self.assertEqual(poller.poll_once(args), 0)
                    record = load(args.ledger[0])["requests"][request_id]
                    hashes.append(record["public_approval_id"])
                    self.assertEqual(record["public_approval_artifact_sha256"], sha256(video))
                    result = subprocess.run(["bash", "-e", "-c", bash], cwd=runner,
                        env={**os.environ, "FIXTURE_REMOTE": str(remote), "FIXTURE_FAIL": failure},
                        capture_output=True, text=True)
                    by_stage = list(FILES)
                    if failure:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertEqual(cursor.read_text(), "41\n", result.stderr)
                        by_stage = by_stage[:by_stage.index(failure) + 1]
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(cursor.read_text(), "42\n")
                    self.assertEqual((remote / "attempts.txt").read_text().splitlines(), by_stage)
                self.assertEqual(hashes[0], hashes[1])
                with sqlite3.connect(db) as conn:
                    self.assertEqual(conn.execute("SELECT approval_id FROM human_approvals").fetchall(),
                                     [(hashes[0],)])
                self.assertEqual(load(ledger)["requests"][request_id]["public_approval_id"], hashes[0])
