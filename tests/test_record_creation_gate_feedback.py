import json

from scripts.record_creation_gate_feedback import record


def test_feedback_record_preserves_defects_and_blocks_regression(tmp_path):
    gate = tmp_path / "video-01-gate.json"
    gate.write_text(json.dumps({"status": "BLOCKED", "failures": ["image_effects_qa_not_pass"]}), encoding="utf-8")
    output = tmp_path / "feedback.json"
    result = record([gate], output)
    assert result["status"] == "BLOCKED"
    assert result["defects"] == ["image_effects_qa_not_pass"]
    assert result["corrections_applied"] == []
    assert result["correction_plan"] == ["repair_visual_effect_receipt_and_repeat_independent_visual_evaluation"]
    assert result["regression_status"] == "BLOCKED_PENDING_CORRECTION"
    assert len(result["gate_result_sha256"][str(gate)]) == 64


def test_feedback_record_passes_only_when_all_gates_pass(tmp_path):
    gate = tmp_path / "video-01-gate.json"
    gate.write_text(json.dumps({"status": "PASS", "failures": []}), encoding="utf-8")
    result = record([gate], tmp_path / "feedback.json")
    assert result["status"] == "PASS"
    assert result["regression_status"] == "PASS"
