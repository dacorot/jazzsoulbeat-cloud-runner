import unittest
from scripts.agent_evals_contract import evaluate, feedback_cycle, frozen_spec

class AgentEvalsFeedbackTests(unittest.TestCase):
    def test_missing_output_fails(self):
        result=evaluate("subject","evaluator",{"status":"PASS","result":"x"})
        self.assertEqual(result["status"],"FAIL")
        self.assertIn("missing_outputs:evidence",result["failures"])

    def test_same_agent_cannot_evaluate_itself(self):
        result=evaluate("same","same",{"status":"PASS","result":"x","evidence":"y"})
        self.assertEqual(result["status"],"FAIL")
        self.assertIn("evaluator_must_be_independent",result["failures"])

    def test_feedback_passes_only_after_bounded_reevaluation(self):
        result=feedback_cycle("subject","evaluator",[{"status":"BLOCKED","evidence":"x"},{"status":"PASS","result":"fixed","evidence":"hash"}])
        self.assertEqual(result["status"],"PASS")
        self.assertEqual(len(result["attempts"]),2)
        self.assertFalse(result["escalation"])

    def test_failed_feedback_escalates(self):
        result=feedback_cycle("subject","evaluator",[{"status":"BLOCKED","evidence":"x"}])
        self.assertEqual(result["status"],"ESCALATE")
        self.assertTrue(result["escalation"])

    def test_retry_limit_is_enforced(self):
        with self.assertRaises(ValueError):
            feedback_cycle("subject","evaluator",[{"status":"BLOCKED","evidence":"x"}]*4)

    def test_unsupported_ready_claim_fails_closed(self):
        result=evaluate("subject","evaluator",{"status":"BLOCKED","result":"READY","evidence":"none"})
        self.assertEqual(result["status"],"FAIL")
        self.assertTrue(any(item.startswith("unsupported_claim:") for item in result["failures"]))

    def test_spec_is_hash_bound(self):
        self.assertEqual(len(frozen_spec().sha256),64)

if __name__=="__main__":
    unittest.main()
