import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.private_artifact_publisher import publish, validate_receipt_path, verify_private_root


SOURCE = Path(__file__).resolve().parents[1] / "scripts/private_artifact_publisher.py"
WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/build-two-private-videos.yml"


class _Request:
    def __init__(self, payload):
        self.payload = payload

    def execute(self):
        return self.payload


class _Files:
    def get(self, **_kwargs):
        return _Request({"id": "folder", "mimeType": "application/vnd.google-apps.folder", "trashed": False})


class _Permissions:
    def __init__(self, permissions):
        self.permissions = permissions

    def list(self, **_kwargs):
        return _Request({"permissions": self.permissions})


class _Service:
    def __init__(self, permissions):
        self.files = lambda: _Files()
        self.permissions = lambda: _Permissions(permissions)


class _Store:
    folder_id = "folder"

    def __init__(self, permissions):
        self.service = _Service(permissions)


class PrivateArtifactPublisherContractTests(unittest.TestCase):
    def test_publisher_is_cloud_only_and_uses_single_artifact_writer(self):
        text = SOURCE.read_text(encoding="utf-8")
        self.assertIn("GITHUB_ACTIONS", text)
        self.assertIn("CI", text)
        self.assertIn("write_new_artifact", text)
        self.assertNotIn("DriveStore.push", text)
        self.assertNotIn("mutate_original_drive", text)
        self.assertIn('privacy="private"', text)
        self.assertIn("output/releases/", text)
        self.assertIn("destination.exists()", text)
        self.assertIn("shutil.copyfile", text)
        self.assertIn("skill_attestation_sha256", text)
        self.assertIn("--receipt", text)
        self.assertIn("Never emit the private Drive object ID", text)
        self.assertIn("music-production/generated", text)
        self.assertIn("MP4 video only", text)
        self.assertIn("permissions().list", text)
        self.assertIn("broad Drive permissions", text)
        self.assertIn("private_root_permissions_checked", text)
        self.assertIn("validate_receipt_path", text)
        self.assertLess(text.index("receipt = validate_receipt_path(args.receipt)"),
                        text.index("result = publish("))
        self.assertLess(text.index("persistence receipt already exists"),
                        text.index("result = publish("))
        self.assertIn("expected_sha256", text)
        self.assertIn("source artifact does not match manifest digest", text)

    def test_workflow_requires_private_destination_and_records_each_upload(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        for required in ("PRIVATE_DRIVE_ROOT_ID", "DRIVE_TOKEN_JSON",
                         "private_artifact_publisher.py", "private-video-01.json",
                         "private-video-02.json", "private_release_preflight.py"):
            self.assertIn(required, text)
        self.assertEqual(text.count("--expected-sha256"), 2)

    def test_private_root_readback_accepts_user_permissions_only(self):
        verify_private_root(_Store([{"type": "user", "role": "owner"}]))

    def test_private_root_readback_blocks_broad_permissions(self):
        with self.assertRaisesRegex(SystemExit, "broad Drive permissions"):
            verify_private_root(_Store([{"type": "anyone", "role": "reader"}]))

    def test_publish_rejects_source_symlink_before_drive_access(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generated = root / "music-production" / "generated"
            generated.mkdir(parents=True)
            target = generated / "real.mp4"
            target.write_bytes(b"synthetic video")
            link = generated / "linked.mp4"
            link.symlink_to(target)
            with patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "CI": "true"}, clear=True), \
                 patch("pathlib.Path.cwd", return_value=root):
                with self.assertRaisesRegex(SystemExit, "source artifact must be a regular file"):
                    publish(link, root / "agent", "run-1", "video.mp4", "token", "folder", "0" * 64)

    def test_receipt_path_cannot_escape_controller_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(SystemExit, "escaped controller root"):
                validate_receipt_path(root.parent / "outside.json", root)

    def test_receipt_path_cannot_be_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.json"
            target.write_text("synthetic", encoding="utf-8")
            link = root / "receipt.json"
            link.symlink_to(target)
            with self.assertRaisesRegex(SystemExit, "receipt cannot be a symlink"):
                validate_receipt_path(link, root)
