from pathlib import Path

import pytest

from scripts.path_refs import portable_repo_ref, resolve_repo_ref


def test_relative_artifact_reference_resolves_from_repository_root():
    resolved = resolve_repo_ref("music-production/generated/candidate.mp3")
    assert resolved == Path(__file__).resolve().parents[1] / "music-production/generated/candidate.mp3"


def test_repository_artifact_reference_is_portable():
    root = Path(__file__).resolve().parents[1]
    assert portable_repo_ref(root / "music-production/generated/candidate.mp3") == \
        "music-production/generated/candidate.mp3"


def test_relative_reference_cannot_escape_repository():
    with pytest.raises(ValueError, match="repository_reference_escape"):
        resolve_repo_ref("../../outside/candidate.mp3")


def test_symlink_reference_cannot_escape_repository(tmp_path):
    root = Path(__file__).resolve().parents[1]
    link = root / ".path-ref-test-link"
    try:
        link.symlink_to(tmp_path, target_is_directory=True)
        with pytest.raises(ValueError, match="repository_reference_escape"):
            resolve_repo_ref(link.name + "/candidate.mp3")
    finally:
        link.unlink(missing_ok=True)


def test_internal_symlink_identity_is_preserved_for_downstream_guard():
    root = Path(__file__).resolve().parents[1]
    target = root / "tests" / ".path-ref-target"
    link = root / "tests" / ".path-ref-internal-link"
    target.write_bytes(b"synthetic")
    try:
        link.symlink_to(target)
        resolved = resolve_repo_ref("tests/.path-ref-internal-link")
        assert resolved.is_symlink()
    finally:
        link.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
