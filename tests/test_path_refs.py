from pathlib import Path

from scripts.path_refs import portable_repo_ref, resolve_repo_ref


def test_relative_artifact_reference_resolves_from_repository_root():
    resolved = resolve_repo_ref("music-production/generated/candidate.mp3")
    assert resolved == Path(__file__).resolve().parents[1] / "music-production/generated/candidate.mp3"


def test_repository_artifact_reference_is_portable():
    root = Path(__file__).resolve().parents[1]
    assert portable_repo_ref(root / "music-production/generated/candidate.mp3") == \
        "music-production/generated/candidate.mp3"
