import hashlib
import json
from pathlib import Path

from scripts.creation_pipeline_gate import validate


ROOT = Path(__file__).resolve().parents[1]


def _stage(name, artifact_hash, **extra):
    stage = {"name": name, "status": "PASS", "artifact_ref": f"gs://private/{name}/receipt.json", "artifact_sha256": artifact_hash}
    stage.update(extra)
    payload = dict(stage)
    stage["receipt_sha256"] = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return stage


def _manifest():
    music_hash = "1" * 64
    image_hash = "2" * 64
    video_hash = "3" * 64
    music = _stage("music", music_hash, quality_decision="APPROVED_IMPROVED", human_approval=False, rights_status="VERIFIED", independent_evaluation_status="PASS", independent_evaluation_ref="gs://private/evidence/audio-eval.json", rights_evidence_ref="gs://private/evidence/rights.json")
    image = _stage("image_effects", image_hash, input_artifact_sha256=music_hash, camera="locked", effect_profile="rain", base_image_sha256="4" * 64, effect_sha256="5" * 64, visual_qa={"status": "PASS", "independent_status": "PASS", "candidate_sha256": image_hash, "stage_artifact_sha256": image_hash, "evaluator_id": "visual-evaluator", "worker_id": "visual-worker", "evidence_ref": "gs://private/evidence/visual-qa.json"})
    video = _stage("video", video_hash, input_artifact_sha256=image_hash, duration_seconds=7200, publication="PRIVATE_ONLY", unique_track_hashes=["6" * 64, "7" * 64], release_evidence_ref="gs://private/evidence/release.json")
    return {"pipeline_id": "p-1", "cloud_run_id": "run-1", "execution": "CLOUD_ONLY", "publication": "PRIVATE_ONLY", "stages": [music, image, video], "pillar_evidence": {p: {"status": "PASS", "evidence_ref": f"gs://private/evidence/{p}.json"} for p in ("feedback_loop", "agent_evals", "guardrails", "skill_enforcement")}}


def test_three_stage_chain_passes_with_hash_bound_receipts(tmp_path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(_manifest()), encoding="utf-8")
    result = validate(manifest, ROOT / "config/creation_pipeline_contract.json")
    assert result["status"] == "PASS", result


def test_music_cannot_skip_independent_improvement(tmp_path):
    data = _manifest()
    data["stages"][0]["quality_decision"] = "APPROVED"
    data["stages"][0].pop("receipt_sha256")
    data["stages"][0]["receipt_sha256"] = hashlib.sha256(json.dumps(data["stages"][0], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = validate(path, ROOT / "config/creation_pipeline_contract.json")
    assert result["status"] == "BLOCKED"
    assert "music_not_strictly_improved_over_baseline" in result["failures"]


def test_video_cannot_follow_unvalidated_visual_stage(tmp_path):
    data = _manifest()
    data["stages"][1]["visual_qa"] = {"status": "PENDING"}
    data["stages"][1].pop("receipt_sha256")
    data["stages"][1]["receipt_sha256"] = hashlib.sha256(json.dumps(data["stages"][1], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = validate(path, ROOT / "config/creation_pipeline_contract.json")
    assert result["status"] == "BLOCKED"
    assert "image_effects_qa_not_pass" in result["failures"]


def test_visual_evaluator_cannot_be_the_render_worker(tmp_path):
    data = _manifest()
    data["stages"][1]["visual_qa"]["worker_id"] = "visual-evaluator"
    data["stages"][1].pop("receipt_sha256")
    data["stages"][1]["receipt_sha256"] = hashlib.sha256(json.dumps(data["stages"][1], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = validate(path, ROOT / "config/creation_pipeline_contract.json")
    assert result["status"] == "BLOCKED"
    assert "image_effects_qa_evaluator_worker_overlap" in result["failures"]


def test_local_media_paths_cannot_enter_the_cloud_pipeline(tmp_path):
    data = _manifest()
    data["stages"][2]["artifact_ref"] = "/tmp/video.mp4"
    data["stages"][2].pop("receipt_sha256")
    data["stages"][2]["receipt_sha256"] = hashlib.sha256(json.dumps(data["stages"][2], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = validate(path, ROOT / "config/creation_pipeline_contract.json")
    assert result["status"] == "BLOCKED"
    assert "video_artifact_ref_must_be_cloud" in result["failures"]


def test_unbounded_https_references_cannot_be_treated_as_private(tmp_path):
    data = _manifest()
    data["stages"][0]["artifact_ref"] = "https://public.example/song.flac"
    data["stages"][0].pop("receipt_sha256")
    data["stages"][0]["receipt_sha256"] = hashlib.sha256(json.dumps(data["stages"][0], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = validate(path, ROOT / "config/creation_pipeline_contract.json")
    assert result["status"] == "BLOCKED"
    assert "music_artifact_ref_must_be_cloud" in result["failures"]


def test_contract_points_to_existing_stage_implementations():
    contract = json.loads((ROOT / "config/creation_pipeline_contract.json").read_text(encoding="utf-8"))
    references = contract["music"]["producer_scripts"] + [contract["music"]["evaluation_gate"], contract["music"]["rights_gate"], contract["image_effects"]["producer_script"], contract["image_effects"]["render_validator"], contract["image_effects"]["visual_contract"], contract["image_effects"]["evaluation_gate"], contract["video"]["builder_script"], contract["video"]["private_release_gate"]]
    assert all((ROOT / reference).is_file() for reference in references), references


def test_stage_order_is_not_advisory(tmp_path):
    data = _manifest()
    data["stages"] = [data["stages"][1], data["stages"][0], data["stages"][2]]
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = validate(path, ROOT / "config/creation_pipeline_contract.json")
    assert result["status"] == "BLOCKED"
    assert "stage_order_must_be_music_image_effects_video" in result["failures"]


def test_receipt_mutation_is_blocked(tmp_path):
    data = _manifest()
    data["stages"][0]["rights_status"] = "PENDING_HUMAN_REVIEW"
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = validate(path, ROOT / "config/creation_pipeline_contract.json")
    assert result["status"] == "BLOCKED"
    assert "music_receipt_hash_mismatch" in result["failures"]


def test_video_track_identifiers_must_be_sha256(tmp_path):
    data = _manifest()
    data["stages"][2]["unique_track_hashes"] = ["not-a-sha"]
    data["stages"][2].pop("receipt_sha256")
    data["stages"][2]["receipt_sha256"] = hashlib.sha256(json.dumps(data["stages"][2], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = validate(path, ROOT / "config/creation_pipeline_contract.json")
    assert result["status"] == "BLOCKED"
    assert "video_track_hash_invalid" in result["failures"]


def test_visual_evaluation_for_another_selection_is_blocked(tmp_path):
    data = _manifest()
    data["stages"][1]["visual_qa"]["candidate_sha256"] = "9" * 64
    data["stages"][1].pop("receipt_sha256")
    data["stages"][1]["receipt_sha256"] = hashlib.sha256(json.dumps(data["stages"][1], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    result = validate(path, ROOT / "config/creation_pipeline_contract.json")
    assert result["status"] == "BLOCKED"
    assert "image_effects_candidate_hash_not_bound" in result["failures"]
