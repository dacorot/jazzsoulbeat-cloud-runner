from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts.pillar_governance import validate_bundle


class FeedbackLoopGovernanceTests(unittest.TestCase):
    def test_defect_without_correction_blocks_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contract = root / "contract.json"
            contract.write_text(json.dumps({
                "schema_version": 1, "project": "Jazz Soul Beat",
                "pillars": {
                    "feedback_loop": ["cycle_id", "observations", "defects", "corrections_applied", "regression_status", "next_action"],
                    "agent_evals": ["eval_id", "checks", "status", "independent_audio_evaluation", "independence_attestation"],
                    "guardrails": ["rights_status", "publication", "artifact_hash"],
                    "skill_enforcement": ["skill_id", "instruction_hash", "contract_version", "compliance_status"],
                }, "publication": "DISABLED",
            }), encoding="utf-8")
            records = {
                "feedback_loop.json": {"cycle_id": "c", "observations": [], "defects": ["x"], "corrections_applied": [], "regression_status": "BLOCKED_PENDING_CORRECTION", "next_action": "fix"},
                "agent_evals.json": {"eval_id": "e", "checks": [], "status": "PASS", "independent_audio_evaluation": {"status": "PASS"}, "independence_attestation": {"status": "PASS", "evaluator_ids": ["evaluator-a"], "worker_ids": ["worker-a"], "identities_disjoint": True}},
                "guardrails.json": {"rights_status": "VERIFIED", "publication": "DISABLED", "artifact_hash": "x"},
                "skill_enforcement.json": {"skill_id": "s", "instruction_hash": "x", "contract_version": "1", "compliance_status": "PASS"},
            }
            for name, record in records.items():
                (root / name).write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "defect_without_correction"):
                validate_bundle(root, contract_path=contract)


if __name__ == "__main__":
    unittest.main()
