import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from scripts.approval_gate import load, save, record_private_upload_receipt
from scripts.telegram_approval import (
    apply_update, build_review_message, callback_data, parse_callback, find_request_ledger,
)


class TelegramApprovalTests(unittest.TestCase):
    def make_ledger(self, root: Path):
        artifact = root / "candidate.mp4"
        artifact.write_bytes(b"candidate-video")
        request_id = "request_ABC123"
        ledger = root / "ledger.json"
        save(ledger, {"schema_version": 1, "requests": {request_id: {
            "request_id": request_id,
            "artifact": str(artifact),
            "artifact_sha256": hashlib.sha256(b"candidate-video").hexdigest(),
            "artifact_kind": "video",
            "status": "PENDING_HUMAN_REVIEW",
            "creative_approval": False,
            "rights_verified": False,
            "eligible_for_video_assembly": False,
            "qa_status": "PENDING",
            "youtube_upload": "NOT_AUTHORIZED",
            "events": [],
        }}})
        return artifact, ledger, request_id

    def prepare_private_uploaded(self, artifact, ledger, request_id):
        state = load(ledger)
        request = state["requests"][request_id]
        request.update({
            "status": "RIGHTS_VERIFIED_PENDING_PRIVATE_UPLOAD",
            "creative_approval": True,
            "rights_verified": True,
            "eligible_for_video_assembly": True,
            "qa_status": "PASS",
        })
        ok, reason, result = record_private_upload_receipt(
            state, request_id, artifact, "video_ABC123",
            hashlib.sha256(artifact.read_bytes()).hexdigest(),
            "private", "d" * 64,
        )
        self.assertTrue(ok, reason)
        save(ledger, state)
        return result

    def test_telegram_request_is_routed_to_its_own_ledger(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "first.json"
            second = root / "second.json"
            save(first, {"schema_version": 1, "requests": {"request_A": {"request_id": "request_A"}}})
            save(second, {"schema_version": 1, "requests": {"request_B": {"request_id": "request_B"}}})
            self.assertEqual(find_request_ledger([first, second], "request_B"), second)
            self.assertIsNone(find_request_ledger([first, second], "missing"))
            save(second, {"schema_version": 1, "requests": {"request_A": {"request_id": "request_A"}}})
            with self.assertRaisesRegex(ValueError, "duplicate_request_id"):
                find_request_ledger([first, second], "request_A")

    def test_callback_is_strict_and_private_callback_is_obsolete(self):
        value = callback_data("request_ABC123", "approve")
        self.assertLessEqual(len(value.encode()), 64)
        self.assertEqual(parse_callback(value), ("request_ABC123", "approve"))
        with self.assertRaises(ValueError):
            callback_data("request_ABC123", "private")
        with self.assertRaises(ValueError):
            parse_callback("jsb1:request_ABC123:private")

    def test_telegram_identity_and_hash_are_checked(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact, ledger, request_id = self.make_ledger(Path(directory))
            update = {"callback_query": {"from": {"id": 77},
                      "data": callback_data(request_id, "approve")}}
            unauthorized = apply_update(update, ledger, "88")
            self.assertEqual(unauthorized["reason"], "telegram_identity_not_authorized")
            artifact.write_bytes(b"tampered")
            tampered = apply_update(update, ledger, "77")
            self.assertEqual(tampered["reason"], "artifact_hash_changed")

    def test_authorized_decision_stays_creative_only(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact, ledger, request_id = self.make_ledger(Path(directory))
            request = load(ledger)["requests"][request_id]
            caption, markup = build_review_message(request, request_id)
            self.assertIn(request["artifact_sha256"], caption)
            self.assertIn("callback_data", markup["inline_keyboard"][0][0])
            update = {"callback_query": {"from": {"id": 77},
                      "data": callback_data(request_id, "approve")}}
            result = apply_update(update, ledger, "77")
            self.assertTrue(result["creative_approval"])
            state = load(ledger)["requests"][request_id]
            self.assertFalse(state["rights_verified"])
            self.assertFalse(state["eligible_for_video_assembly"])
            self.assertEqual(state["youtube_upload"], "NOT_AUTHORIZED")

    def test_private_upload_receipt_requires_rights_and_qa(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact, ledger, request_id = self.make_ledger(Path(directory))
            state = load(ledger)
            request = state["requests"][request_id]
            request.update({
                "creative_approval": True, "rights_verified": True,
                "eligible_for_video_assembly": True,
                "status": "RIGHTS_VERIFIED_PENDING_PRIVATE_UPLOAD",
            })
            ok, reason, _ = record_private_upload_receipt(
                state, request_id, artifact, "video_ABC123",
                hashlib.sha256(artifact.read_bytes()).hexdigest(),
                "private", "d" * 64,
            )
            self.assertFalse(ok)
            self.assertEqual(reason, "qa_not_passed")
            request["qa_status"] = "PASS"
            ok, reason, result = record_private_upload_receipt(
                state, request_id, artifact, "video_ABC123",
                hashlib.sha256(artifact.read_bytes()).hexdigest(),
                "private", "d" * 64,
            )
            self.assertTrue(ok, reason)
            self.assertEqual(result["status"], "PRIVATE_UPLOADED_PENDING_PUBLIC_REVIEW")
            self.assertEqual(request["youtube_upload"], "UPLOADED_PRIVATE")

    def test_rights_verified_before_private_upload_exposes_no_telegram_action(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact, ledger, request_id = self.make_ledger(Path(directory))
            state = load(ledger)
            request = state["requests"][request_id]
            request.update({
                "creative_approval": True, "rights_verified": True,
                "eligible_for_video_assembly": True, "qa_status": "PASS",
                "status": "RIGHTS_VERIFIED_PENDING_PRIVATE_UPLOAD",
            })
            _, markup = build_review_message(request, request_id)
            buttons = [button["text"] for row in markup["inline_keyboard"] for button in row]
            self.assertEqual(buttons, [])

    def test_public_approval_requires_private_receipt_and_binds_exact_video_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact, ledger, request_id = self.make_ledger(Path(directory))
            self.prepare_private_uploaded(artifact, ledger, request_id)
            request = load(ledger)["requests"][request_id]
            caption, markup = build_review_message(request, request_id)
            self.assertIn("video_ABC123", caption)
            self.assertIn(request["artifact_sha256"], caption)
            buttons = [button["text"] for row in markup["inline_keyboard"] for button in row]
            self.assertEqual(buttons, ["Approve PUBLIC release"])

            granter = Mock(return_value="telegram-approval-123")
            update = {"callback_query": {"from": {"id": 77},
                      "data": callback_data(request_id, "public")}}
            result = apply_update(update, ledger, "77", approval_granter=granter)
            self.assertEqual(result["status"], "PUBLIC_APPROVED_PENDING_SCHEDULE")
            self.assertEqual(result["approval_id"], "telegram-approval-123")
            granter.assert_called_once()
            args, kwargs = granter.call_args
            self.assertEqual(args, (request["artifact_sha256"], "77"))
            self.assertEqual(kwargs, {"request_id": request_id, "video_id": "video_ABC123",
                                      "receipt_sha256": "d" * 64})
            final = load(ledger)["requests"][request_id]
            self.assertEqual(final["public_approval_artifact_sha256"], request["artifact_sha256"])
            self.assertEqual(final["public_approval_video_id"], "video_ABC123")
            self.assertEqual(final["youtube_upload"], "PUBLIC_APPROVED_PENDING_SCHEDULE")

    def test_public_approval_fails_if_video_artifact_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact, ledger, request_id = self.make_ledger(Path(directory))
            self.prepare_private_uploaded(artifact, ledger, request_id)
            artifact.write_bytes(b"modified video")
            update = {"callback_query": {"from": {"id": 77},
                      "data": callback_data(request_id, "public")}}
            result = apply_update(update, ledger, "77", approval_granter=Mock())
            self.assertEqual(result["reason"], "artifact_hash_changed")

    def test_public_approval_fails_if_private_receipt_is_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact, ledger, request_id = self.make_ledger(Path(directory))
            state = load(ledger)
            request = state["requests"][request_id]
            request.update({
                "creative_approval": True, "rights_verified": True,
                "eligible_for_video_assembly": True, "qa_status": "PASS",
                "status": "PRIVATE_UPLOADED_PENDING_PUBLIC_REVIEW",
            })
            save(ledger, state)
            update = {"callback_query": {"from": {"id": 77},
                      "data": callback_data(request_id, "public")}}
            result = apply_update(update, ledger, "77", approval_granter=Mock())
            self.assertEqual(result["reason"], "public_schedule_gates_incomplete")


if __name__ == "__main__":
    unittest.main()
