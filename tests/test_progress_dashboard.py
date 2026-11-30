import json
import tempfile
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
        result = calculate({"areas":[{"id":"a","label":"A","weight":10,"milestones":[{"id":"x","weight":1,"status":"DONE"}]}]})
        self.assertEqual(result["weighted_progress_percent"], 10.0)
        self.assertEqual(result["areas"][0]["weighted_contribution"], 10.0)

    def test_unknown_status_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate({"areas":[{"id":"a","label":"A","weight":100,"milestones":[{"id":"x","weight":1,"status":"READY"}]}]})

    def test_real_evidence_file_has_blockers(self):
        payload=json.loads(Path("governance/progress_evidence.json").read_text(encoding="utf-8"))
        result=calculate(payload)
        self.assertEqual(result["verdict"],"NOT READY")
        self.assertGreaterEqual(result["weighted_progress_percent"],0)
        self.assertLess(result["weighted_progress_percent"],100)
        self.assertTrue(result["blocking_milestones"])

if __name__=="__main__":
    unittest.main()
