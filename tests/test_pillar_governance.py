import json
import tempfile
import unittest
from pathlib import Path

from scripts.pillar_governance import validate_bundle


def evidence():
    return {
        "feedback_loop": {"cycle_id": "cycle-1", "observations": ["x"], "defects": [], "corrections_applied": [], "regression_status": "PASS", "next_action": "y"},
        "agent_evals": {"eval_id": "eval-1", "checks": ["continuity"], "status": "PASS", "independent_audio_evaluation": {"status": "PASS"}, "independence_attestation": {"status": "PASS", "evaluator_ids": ["evaluator-a"], "worker_ids": ["worker-a"], "identities_disjoint": True}},
        "guardrails": {"rights_status": "VERIFIED", "publication": "PRIVATE_ONLY", "artifact_hash": "a" * 64},
        "skill_enforcement": {"skill_id": "production", "instruction_hash": "b" * 64, "contract_version": "1", "compliance_status": "PASS"},
    }


class PillarGovernanceTests(unittest.TestCase):
    def test_all_four_pillars_are_hash_bound(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for pillar, record in evidence().items():
                (root / f"{pillar}.json").write_text(json.dumps(record), encoding="utf-8")
            result = validate_bundle(root)
            self.assertEqual(set(result["pillars"]), set(evidence()))
            self.assertTrue(all(item["sha256"] for item in result["pillars"].values()))

    def test_missing_pillar_blocks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ValueError, "skill_enforcement:evidence_missing"):
                validate_bundle(root)

    def test_publication_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            records = evidence()
            records["guardrails"]["publication"] = "PUBLIC"
            for pillar, record in records.items():
                (root / f"{pillar}.json").write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unsafe_publication_state"):
                validate_bundle(root)

    def test_evaluator_worker_overlap_blocks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            records = evidence()
            records["agent_evals"]["independence_attestation"]["worker_ids"] = ["evaluator-a"]
            records["agent_evals"]["independence_attestation"]["identities_disjoint"] = False
            for pillar, record in records.items():
                (root / f"{pillar}.json").write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "independence_identity_overlap"):
                validate_bundle(root)

    def test_malformed_identity_values_block_without_crashing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            records = evidence()
            records["agent_evals"]["independence_attestation"]["evaluator_ids"] = [{"id": "bad"}]
            for pillar, record in records.items():
                (root / f"{pillar}.json").write_text(json.dumps(record), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "independence_identity_overlap"):
                validate_bundle(root)


if __name__ == "__main__":
    unittest.main()
