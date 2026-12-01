"""Resolve and serialize repository-relative artifact references."""
from __future__ import annotations

from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def resolve_repo_ref(value: object) -> Path:
    path = Path(str(value or ""))
    if path.is_absolute():
        return path
    candidate = REPOSITORY_ROOT / path
    resolved = candidate.resolve()
    try:
        resolved.relative_to(REPOSITORY_ROOT)
    except ValueError as exc:
        raise ValueError("repository_reference_escape") from exc
    return candidate


def portable_repo_ref(path: Path) -> str:
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(REPOSITORY_ROOT).as_posix()
    except ValueError:
        return str(resolved)
