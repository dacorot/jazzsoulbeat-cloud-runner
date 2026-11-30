import json
import unittest
from pathlib import Path
from scripts.progress_dashboard import calculate

class ProgressDashboardTests(unittest.TestCase):
    def test_weighted_progress_and_blocking(self):
        payload={"areas":[
            {"id":"a","label":"A","weight":25,"milestones":[
                {"id":"done","weight":0.5,"status":"DONE"},
                {"id":"blocked","weight":0.5,"status":"BLOCKED"}]},
            {"id":"b","label":"B","weight":75,"milestones":[
                {"id":"partial","weight":1.0,"status":"PARTIAL"}]}
        ]}
        result=calculate(payload)
        self.assertEqual(result["weighted_progress_percent"],50.0)
        self.assertEqual(result["verdict"],"NOT READY")
        self.assertEqual(result["blocking_milestones"][0]["status"],"BLOCKED")

    def test_area_weights_are_preserved_in_contribution(self):
        payload={"areas":[{"id":"a","label":"A","weight":100,"milestones":[{"id":"x","weight":1,"status":"DONE"}]}]}
        result=calculate(payload)
        self.assertEqual(result["weighted_progress_percent"],100.0)
        self.assertEqual(result["areas"][0]["weighted_contribution"],100.0)
        self.assertEqual(result["verdict"],"READY")

    def test_done_without_evidence_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "evidence is required"):
            calculate({"areas":[{"id":"a","label":"A","weight":100,
                "milestones":[{"id":"x","weight":1,"status":"DONE"}]}]})

    def test_unknown_status_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate({"areas":[{"id":"a","label":"A","weight":100,"milestones":[{"id":"x","weight":1,"status":"READY"}]}]})

    def test_empty_areas_fail_closed(self):
        with self.assertRaises(ValueError):
            calculate({"areas":[]})

    def test_missing_milestones_fail_closed(self):
        with self.assertRaises(ValueError):
            calculate({"areas":[{"id":"a","label":"A","weight":100,"milestones":[]}]})

    def test_invalid_area_weights_fail_closed(self):
        for weights in ([0],[-1],[float("inf")],[10,10]):
            payload={"areas":[{"id":f"a{i}","label":"A","weight":w,"milestones":[{"id":"m","weight":1,"status":"DONE"}]} for i,w in enumerate(weights)]}
            with self.assertRaises(ValueError):
                calculate(payload)

    def test_invalid_milestone_weight_sum_fails_closed(self):
        with self.assertRaises(ValueError):
            calculate({"areas":[{"id":"a","label":"A","weight":100,"milestones":[{"id":"x","weight":0.4,"status":"DONE"}]}]})

    def test_partial_or_unknown_evidence_never_yields_ready(self):
        payload={"areas":[{"id":"a","label":"A","weight":100,"milestones":[{"id":"x","weight":1,"status":"PARTIAL"}]}]}
        self.assertEqual(calculate(payload)["verdict"],"NOT READY")

    def test_real_evidence_file_has_blockers(self):
        payload=json.loads(Path("governance/progress_evidence.json").read_text(encoding="utf-8"))
        result=calculate(payload)
        self.assertEqual(result["verdict"],"NOT READY")
        self.assertEqual(result["weighted_progress_percent"],35.0)
        self.assertLess(result["weighted_progress_percent"],100)
        self.assertTrue(result["blocking_milestones"])

if __name__=="__main__":
    unittest.main()
