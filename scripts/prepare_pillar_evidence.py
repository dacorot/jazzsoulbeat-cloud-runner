#!/usr/bin/env python3
"""Create a truthful, hash-bound four-pillar evidence bundle for one cycle."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

try:
    from scripts.agent_readiness import audit as readiness_audit
    from scripts.pillar_governance import PILLAR_FILES, atomic_write, validate_bundle
    from scripts.project_compliance_audit import audit as compliance_audit
    from scripts.skill_enforcement import verify as skill_verify
    from scripts.urgent_milestone_audit import audit as urgent_audit
    from scripts.independent_audio_eval_gate import validate as independent_audio_eval
except ModuleNotFoundError:  # Direct CLI execution from the repository root.
    from agent_readiness import audit as readiness_audit
    from pillar_governance import PILLAR_FILES, atomic_write, validate_bundle
    from project_compliance_audit import audit as compliance_audit
    from skill_enforcement import verify as skill_verify
    from urgent_milestone_audit import audit as urgent_audit
    from independent_audio_eval_gate import validate as independent_audio_eval


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(root: Path, output: Path, cycle_id: str) -> dict:
    root = Path(root).resolve()
    output = Path(output).resolve()
    readiness = readiness_audit(root)
    compliance = compliance_audit(root)
    skill = skill_verify(root)
    urgent = urgent_audit(root)
    evaluation_bundle_path = root / "music-production/evaluations/independent_audio_evaluation.json"
    independent_eval = independent_audio_eval(
        evaluation_bundle_path, root / "config/music_quality_baseline.json"
    ) if evaluation_bundle_path.is_file() else {
        "status": "BLOCKED", "failures": ["independent_audio_evaluation_bundle_missing"]
    }
    failed_checks = [item["name"] for item in readiness["checks"] if item["status"] != "PASS"]
    contract_path = root / "config/active_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    baseline = json.loads((root / "config/music_quality_baseline.json").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    defects = failed_checks + [
        name for name, passed in compliance.get("checks", {}).items() if not passed
    ]
    records = {
        "feedback_loop": {
            "cycle_id": cycle_id,
            "observations": [
                "Readiness and project-compliance audits were executed locally.",
                "The urgent two-video builder remains gated before rendering.",
            ],
            "defects": sorted(set(defects)),
            "corrections_applied": [],
            "regression_status": "BLOCKED_PENDING_CORRECTION" if defects else "PASS",
            "next_action": "Resolve the first failing gate, rerun this evidence cycle, and retain both reports.",
            "recorded_at": now,
        },
        "agent_evals": {
            "eval_id": f"{cycle_id}:readiness",
            "checks": readiness["checks"],
            "status": "PASS" if urgent["status"] == "PASS" and independent_eval["status"] == "PASS" else "BLOCKED",
            "independent_audio_evaluation": independent_eval,
            "independence_attestation": {
                "status": independent_eval.get("status"),
                "evaluator_ids": independent_eval.get("evaluator_ids", []),
                "worker_ids": independent_eval.get("worker_ids", []),
                "identities_disjoint": not bool(
                    set(independent_eval.get("evaluator_ids", []))
                    & set(independent_eval.get("worker_ids", []))
                ),
            },
            "urgent_milestone": urgent,
            "final_12_video_readiness": readiness["technical_status"],
            "music_quality_baseline": {
                "title": baseline["reference_title"],
                "sha256": baseline["reference_sha256"],
                "required_state_for_new_song": baseline["required_state_for_new_song"],
            },
            "compliance_status": compliance["status"],
            "recorded_at": now,
        },
        "guardrails": {
            "rights_status": "VERIFIED" if compliance.get("checks", {}).get("audio_capacity") else "PENDING_HUMAN_REVIEW",
            "publication": contract.get("publication", "DISABLED"),
            "artifact_hash": _digest(contract_path),
            "blocked_reasons": sorted(set(defects)),
            "recorded_at": now,
        },
        "skill_enforcement": {
            "skill_id": "jsb-four-pillar-contract",
            "instruction_hash": _digest(root / "config/pillar_contract.json"),
            "contract_version": str(contract.get("contract_version", "unknown")),
            "compliance_status": skill["status"],
            "instruction_hashes": skill.get("instruction_hashes", {}),
            "agent_contracts": skill.get("agents", []),
            "reason": skill.get("failures", []),
            "recorded_at": now,
        },
    }
    output.mkdir(parents=True, exist_ok=True)
    for pillar, record in records.items():
        atomic_write(output / PILLAR_FILES[pillar], record)
    summary = {"cycle_id": cycle_id, "output": str(output), "pillars": {}, "status": "BLOCKED"}
    try:
        summary.update(validate_bundle(output))
        summary["status"] = "PASS"
    except ValueError as exc:
        summary["reason"] = str(exc)
    atomic_write(output / "bundle-summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cycle-id", required=True)
    args = parser.parse_args()
    result = prepare(args.root, args.output, args.cycle_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
