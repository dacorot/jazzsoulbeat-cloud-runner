from pathlib import Path
import hashlib
import json

from scripts.private_persistence_preflight import audit


def test_storage_without_caller_blocks(tmp_path: Path):
    (tmp_path / "drive_storage.py").write_text(
        "class DriveStore:\n    def write_new_artifact(self):\n        pass\n",
        encoding="utf-8",
    )
    result = audit(tmp_path)
    assert result["status"] == "BLOCKED"
    assert "private_artifact_writer_not_integrated" in result["failures"]


def test_integrated_writer_passes_static_preflight(tmp_path: Path):
    (tmp_path / "drive_storage.py").write_text(
        "class DriveStore:\n    def write_new_artifact(self):\n        pass\n",
        encoding="utf-8",
    )
    (tmp_path / "release.py").write_text(
        "def persist(store):\n    return store.write_new_artifact()\n",
        encoding="utf-8",
    )
    assert audit(tmp_path)["status"] == "PASS"


def test_documentation_reference_does_not_count_as_integration(tmp_path: Path):
    (tmp_path / "drive_storage.py").write_text(
        "class DriveStore:\n    def write_new_artifact(self):\n        pass\n",
        encoding="utf-8",
    )
    (tmp_path / "README.py").write_text(
        "# write_new_artifact() is planned\n",
        encoding="utf-8",
    )
    assert audit(tmp_path)["status"] == "BLOCKED"


def test_controller_integration_is_explicitly_audited(tmp_path: Path):
    controller = tmp_path / "controller"
    controller.mkdir()
    skill_dir = tmp_path / "skills" / "contracts"
    skill_dir.mkdir(parents=True)
    skill_bytes = json.dumps({
        "scope": ["drive_write_new_artifact"],
        "prohibited_actions": ["mutate_original_drive"],
    }).encode()
    skill_sha = hashlib.sha256(skill_bytes).hexdigest()
    (skill_dir / "private-persistence.json").write_bytes(skill_bytes)
    (controller / "config").mkdir()
    (controller / "config" / "agent_ref_allowlist.json").write_text(json.dumps({
        "private_persistence_skill": {
            "skill_id": "jsb.private-persistence",
            "version": "1.0.0",
            "sha256": skill_sha,
        }
    }), encoding="utf-8")
    (tmp_path / "skills" / "manifest.json").write_text(json.dumps({
        "skills": [{
            "skill_id": "jsb.private-persistence",
            "version": "1.0.0",
            "path": "skills/contracts/private-persistence.json",
            "sha256": skill_sha,
        }]
    }), encoding="utf-8")
    (tmp_path / "drive_storage.py").write_text(
        "class DriveStore:\n    def write_new_artifact(self):\n        pass\n",
        encoding="utf-8",
    )
    (controller / "publisher.py").write_text(
        "def persist(store):\n    return store.write_new_artifact()\n",
        encoding="utf-8",
    )
    result = audit(tmp_path, controller)
    assert result["status"] == "PASS"


def test_pinned_skill_file_digest_mismatch_blocks(tmp_path: Path):
    controller = tmp_path / "controller"
    (controller / "config").mkdir(parents=True)
    (controller / "config" / "agent_ref_allowlist.json").write_text(json.dumps({
        "private_persistence_skill": {
            "skill_id": "jsb.private-persistence",
            "version": "1.0.0",
            "sha256": "a" * 64,
        }
    }), encoding="utf-8")
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "manifest.json").write_text(json.dumps({
        "skills": [{
            "skill_id": "jsb.private-persistence",
            "version": "1.0.0",
            "path": "skills/contracts/private-persistence.json",
            "sha256": "a" * 64,
        }]
    }), encoding="utf-8")
    skill_path = tmp_path / "skills" / "contracts"
    skill_path.mkdir()
    (skill_path / "private-persistence.json").write_text(json.dumps({
        "scope": ["drive_write_new_artifact"],
        "prohibited_actions": ["mutate_original_drive"],
    }), encoding="utf-8")
    (tmp_path / "drive_storage.py").write_text(
        "class DriveStore:\n    def write_new_artifact(self):\n        pass\n",
        encoding="utf-8",
    )
    (tmp_path / "release.py").write_text(
        "def persist(store):\n    return store.write_new_artifact()\n",
        encoding="utf-8",
    )
    result = audit(tmp_path, controller)
    assert result["status"] == "BLOCKED"
    assert "private_persistence_skill_file_digest_mismatch" in result["failures"]


def test_preflight_source_scan_prunes_non_source_trees(tmp_path: Path):
    (tmp_path / "drive_storage.py").write_text(
        "class DriveStore:\n    def write_new_artifact(self):\n        pass\n",
        encoding="utf-8",
    )
    output = tmp_path / "output"
    output.mkdir()
    (output / "ignored.py").write_text("not source", encoding="utf-8")
    result = audit(tmp_path)
    assert result["status"] == "BLOCKED"
    assert "private_artifact_writer_not_integrated" in result["failures"]
