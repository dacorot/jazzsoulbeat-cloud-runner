#!/usr/bin/env python3
"""Independent verifier for the project agent contracts and instructions."""
from __future__ import annotations

import hashlib
import importlib
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = (
    "agent-template/README.md",
    "config/active_contract.json",
    "config/channel_agents.json",
    "config/pillar_contract.json",
    "config/music_quality_baseline.json",
)


def _agent_policy_path(root: Path) -> Path:
    configured = os.environ.get("JSB_AGENT_ROOT", "").strip()
    candidates = []
    if configured:
        candidates.append(Path(configured))
    candidates.extend((root / "agent", root.parent / "jazzsoulbeat-agent-master"))
    for candidate in candidates:
        path = candidate / "config/music_pdca_policy.json"
        if path.is_file():
            return path
    return candidates[0] / "config/music_pdca_policy.json" if candidates else root / "agent/config/music_pdca_policy.json"
REQUIRED_AGENTS = (
    "scripts.orchestrator_agent",
    "scripts.rights_decision_agent",
    "scripts.library_promotion_agent",
    "scripts.release_qa_agent",
    "scripts.video_assembly_agent",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root: Path = ROOT) -> dict:
    root = Path(root).resolve()
    policy_path = _agent_policy_path(root)
    required_paths = [(name, root / name) for name in REQUIRED_FILES]
    required_paths.append(("agent/config/music_pdca_policy.json", policy_path))
    missing = [name for name, path in required_paths if not path.is_file()]
    if missing:
        return {"status": "BLOCKED", "reason": "instruction_files_missing", "missing": missing}
    instruction_hashes = {name: _sha256(path) for name, path in required_paths}
    agents = []
    failures = []
    for module_name in REQUIRED_AGENTS:
        try:
            module = importlib.import_module(module_name)
            record = module.contract()
        except Exception as exc:  # noqa: BLE001 - verifier reports the failed agent
            failures.append(f"{module_name}:load_failed:{type(exc).__name__}")
            continue
        expected = module_name.rsplit(".", 1)[-1]
        if record.get("id") != expected:
            failures.append(f"{module_name}:contract_id_mismatch")
        if record.get("never_publish") is not True:
            failures.append(f"{module_name}:never_publish_missing")
        agents.append({"module": module_name, "contract": record})
    return {
        "status": "PASS" if not failures else "BLOCKED",
        "skill_id": "jsb-four-pillar-contract",
        "instruction_hashes": instruction_hashes,
        "agents": agents,
        "failures": failures,
    }


def write_receipt(path: Path, result: dict, *, cycle_id: str, contract_version: str) -> None:
    receipt = {**result, "cycle_id": cycle_id, "contract_version": contract_version}
    temporary = Path(path).with_suffix(Path(path).suffix + ".tmp")
    temporary.parent.mkdir(parents=True, exist_ok=True)
    temporary.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
