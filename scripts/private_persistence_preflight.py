#!/usr/bin/env python3
"""Fail-closed static preflight for the private artifact persistence boundary."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path


def _find_writer_call(roots: tuple[Path, ...], storage: Path) -> bool:
    excluded_dirs = {
        ".git", ".hg", ".venv", "venv", "__pycache__", ".pytest_cache",
        "node_modules", "output", "tracks", "music-production",
    }
    for root in roots:
        if not root.is_dir():
            continue
        for current, directories, filenames in os.walk(root):
            directories[:] = sorted(set(directories) - excluded_dirs)
            for filename in filenames:
                if not filename.endswith(".py"):
                    continue
                path = Path(current) / filename
                if path == storage:
                    continue
                source = path.read_text(encoding="utf-8", errors="replace")
                try:
                    tree = ast.parse(source, filename=str(path))
                except SyntaxError:
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call):
                        function = node.func
                        if ((isinstance(function, ast.Attribute) and function.attr == "write_new_artifact")
                                or (isinstance(function, ast.Name) and function.id == "write_new_artifact")):
                            return True
    return False


def _verify_pinned_skill(agent_root: Path, integration_root: Path) -> list[str]:
    contract_path = integration_root / "config" / "agent_ref_allowlist.json"
    manifest_path = agent_root / "skills" / "manifest.json"
    failures = []
    if not contract_path.is_file() or not manifest_path.is_file():
        return ["private_persistence_skill_contract_missing"]
    try:
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected = contract["private_persistence_skill"]
        matches = [item for item in manifest.get("skills", [])
                   if item.get("skill_id") == expected["skill_id"]]
        if len(matches) != 1:
            return ["private_persistence_skill_missing_or_ambiguous"]
        actual = matches[0]
        for field in ("skill_id", "version", "sha256"):
            if actual.get(field) != expected.get(field):
                failures.append("private_persistence_skill_" + field + "_mismatch")
        relative = str(actual.get("path", ""))
        skill_path = (agent_root / relative).resolve()
        if (not relative or skill_path.is_symlink()
                or not skill_path.is_file()
                or not skill_path.is_relative_to(agent_root)):
            failures.append("private_persistence_skill_file_invalid")
        else:
            actual_sha = hashlib.sha256(skill_path.read_bytes()).hexdigest()
            if actual_sha != expected.get("sha256"):
                failures.append("private_persistence_skill_file_digest_mismatch")
            skill_contract = json.loads(skill_path.read_text(encoding="utf-8"))
            if "drive_write_new_artifact" not in skill_contract.get("scope", []):
                failures.append("private_persistence_skill_action_missing")
            if not skill_contract.get("prohibited_actions"):
                failures.append("private_persistence_skill_prohibitions_missing")
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        failures.append("private_persistence_skill_contract_invalid")
    return failures


def audit(agent_root: Path, integration_root: Path | None = None) -> dict:
    agent_root = Path(agent_root).resolve()
    storage = agent_root / "drive_storage.py"
    if not storage.is_file():
        return {"status": "BLOCKED", "failures": ["drive_storage_missing"]}
    text = storage.read_text(encoding="utf-8")
    failures = []
    if "def write_new_artifact(" not in text:
        failures.append("single_artifact_writer_missing")
    roots = (agent_root,) if integration_root is None else (agent_root, Path(integration_root).resolve())
    caller_found = _find_writer_call(roots, storage)
    if not caller_found:
        failures.append("private_artifact_writer_not_integrated")
    if integration_root is not None:
        failures.extend(_verify_pinned_skill(agent_root, Path(integration_root).resolve()))
    return {"status": "PASS" if not failures else "BLOCKED",
            "agent_root": str(agent_root),
            "integration_root": str(Path(integration_root).resolve()) if integration_root else None,
            "failures": failures}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent-root", type=Path, required=True)
    parser.add_argument("--controller-root", type=Path)
    args = parser.parse_args()
    result = audit(args.agent_root, args.controller_root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
