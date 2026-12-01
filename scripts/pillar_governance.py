#!/usr/bin/env python3
"""Validate the evidence bundle required by Jazz Soul Beat's four pillars."""
from __future__ import annotations

import hashlib
import json
import os
import argparse
from pathlib import Path
from typing import Mapping


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "config/pillar_contract.json"
PILLAR_FILES = {
    "feedback_loop": "feedback_loop.json",
    "agent_evals": "agent_evals.json",
    "guardrails": "guardrails.json",
    "skill_enforcement": "skill_enforcement.json",
}


def load_contract(path: Path = CONTRACT_PATH) -> dict:
    contract = json.loads(Path(path).read_text(encoding="utf-8"))
    if contract.get("schema_version") != 1 or contract.get("project") != "Jazz Soul Beat":
        raise ValueError("pillar_contract_invalid")
    pillars = contract.get("pillars")
    if not isinstance(pillars, Mapping) or set(pillars) != set(PILLAR_FILES):
        raise ValueError("pillar_contract_incomplete")
    return contract


def _provided(value: object) -> bool:
    # Empty collections are meaningful evidence: an eval may have no failed
    # checks and a feedback cycle may have no defects. Strings still need text.
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def validate_bundle(directory: Path, *, contract_path: Path = CONTRACT_PATH) -> dict:
    """Return hash-bound validation evidence; raise on any missing pillar."""
    contract = load_contract(contract_path)
    directory = Path(directory).resolve()
    records, hashes = {}, {}
    failures = []
    for pillar, filename in PILLAR_FILES.items():
        path = directory / filename
        if not path.is_file():
            failures.append(f"{pillar}:evidence_missing")
            continue
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            failures.append(f"{pillar}:evidence_unreadable")
            continue
        required = contract["pillars"][pillar]
        missing = [field for field in required if not _provided(record.get(field))]
        if missing:
            failures.append(f"{pillar}:missing:{','.join(missing)}")
        if pillar == "guardrails":
            if record.get("publication") not in {"DISABLED", "PRIVATE_ONLY"}:
                failures.append("guardrails:unsafe_publication_state")
            if record.get("rights_status") not in {"VERIFIED", "PENDING_HUMAN_REVIEW"}:
                failures.append("guardrails:invalid_rights_status")
        if pillar == "feedback_loop":
            defects = record.get("defects")
            corrections = record.get("corrections_applied")
            regression = record.get("regression_status")
            if not isinstance(defects, list) or not isinstance(corrections, list):
                failures.append("feedback_loop:correction_fields_invalid")
            elif defects and (not corrections or regression != "PASS"):
                failures.append("feedback_loop:defect_without_correction_and_regression")
            elif not defects and regression != "PASS":
                failures.append("feedback_loop:clean_cycle_regression_not_pass")
        if pillar == "skill_enforcement" and record.get("compliance_status") != "PASS":
            failures.append("skill_enforcement:compliance_not_pass")
        if pillar == "agent_evals" and record.get("status") != "PASS":
            failures.append("agent_evals:status_not_pass")
        if pillar == "agent_evals":
            independent = record.get("independent_audio_evaluation")
            if not isinstance(independent, Mapping) or independent.get("status") != "PASS":
                failures.append("agent_evals:independent_audio_evaluation_not_pass")
            attestation = record.get("independence_attestation")
            if not isinstance(attestation, Mapping) or attestation.get("status") != "PASS":
                failures.append("agent_evals:independence_attestation_not_pass")
            else:
                evaluator_ids = attestation.get("evaluator_ids")
                worker_ids = attestation.get("worker_ids")
                if not isinstance(evaluator_ids, list) or not isinstance(worker_ids, list):
                    failures.append("agent_evals:independence_identity_lists_invalid")
                elif (not evaluator_ids or not worker_ids
                      or not all(isinstance(value, str) and value.strip() for value in evaluator_ids + worker_ids)
                      or len(evaluator_ids) != len(set(evaluator_ids))
                      or len(worker_ids) != len(set(worker_ids))
                      or set(evaluator_ids) & set(worker_ids)
                      or attestation.get("identities_disjoint") is not True):
                    failures.append("agent_evals:independence_identity_overlap")
        records[pillar] = record
        hashes[pillar] = hashlib.sha256(path.read_bytes()).hexdigest()
    if failures:
        raise ValueError("pillar_evidence_blocked:" + ";".join(failures))
    return {
        "schema_version": 1,
        "project": contract["project"],
        "pillars": {pillar: {"file": str((directory / PILLAR_FILES[pillar]).resolve()),
                              "sha256": hashes[pillar], "status": "PASS"}
                    for pillar in PILLAR_FILES},
        "publication": contract["publication"],
    }


def atomic_write(path: Path, value: Mapping[str, object]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the four-pillar evidence bundle.")
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = validate_bundle(args.bundle)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        payload = {"status": "BLOCKED", "reason": str(exc)}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"status": "PASS", **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
