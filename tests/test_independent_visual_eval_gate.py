import hashlib
import json

from scripts.independent_visual_eval_gate import validate


def _bundle():
    value = {"candidate_sha256": "1" * 64, "base_image_sha256": "2" * 64, "effect_sha256": "3" * 64, "evaluator_id": "visual-evaluator", "worker_id": "visual-worker", "authenticated": True, "cloud_runtime_attested": True, "camera_locked": True, "localized_effect_verified": True, "forbidden_effects_absent": True, "decision": "PASS", "evidence_ref": "gs://private/visual-eval.json"}
    value["receipt_sha256"] = hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return value


def test_independent_visual_evaluation_passes():
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "visual.json"
        path.write_text(json.dumps(_bundle()), encoding="utf-8")
        assert validate(path)["status"] == "PASS"


def test_visual_evaluator_worker_overlap_blocks():
    import tempfile
    from pathlib import Path
    data = _bundle()
    data["worker_id"] = data["evaluator_id"]
    data.pop("receipt_sha256")
    data["receipt_sha256"] = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "visual.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        result = validate(path)
        assert result["status"] == "BLOCKED"
        assert "evaluator_worker_identity_overlap" in result["failures"]
