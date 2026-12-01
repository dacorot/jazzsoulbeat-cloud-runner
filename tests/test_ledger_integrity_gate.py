import json
import tempfile
from pathlib import Path

from scripts.ledger_integrity_gate import audit


def test_assembly_eligibility_without_quality_or_rights_is_blocked():
    with tempfile.TemporaryDirectory() as directory:
        ledger = Path(directory) / "ledger.json"
        ledger.write_text(json.dumps({"requests": {"r": {
            "eligible_for_video_assembly": True,
            "quality_approval": False,
            "rights_verified": True,
        }}}), encoding="utf-8")
        result = audit(ledger)
    assert result["status"] == "BLOCKED"
    assert result["inconsistent_eligibility_count"] == 1


def test_consistent_pending_rows_do_not_trigger_invariant_gate():
    with tempfile.TemporaryDirectory() as directory:
        ledger = Path(directory) / "ledger.json"
        ledger.write_text(json.dumps({"requests": {"r": {
            "eligible_for_video_assembly": False,
            "quality_approval": False,
            "rights_verified": False,
        }}}), encoding="utf-8")
        result = audit(ledger)
    assert result["status"] == "PASS"


def test_audio_quality_flag_with_invalid_receipt_is_blocked():
    with tempfile.TemporaryDirectory() as directory:
        ledger = Path(directory) / "ledger.json"
        ledger.write_text(json.dumps({"requests": {"r": {
            "artifact_kind": "audio", "quality_approval": True,
            "quality_evaluation_receipt": str(Path(directory) / "empty.json"),
        }}}), encoding="utf-8")
        Path(directory, "empty.json").write_text("{}", encoding="utf-8")
        result = audit(ledger)
    assert result["status"] == "BLOCKED"
    assert result["invalid_quality_approval_count"] == 1


def test_eligible_artifact_hash_mismatch_is_blocked():
    with tempfile.TemporaryDirectory() as directory:
        artifact = Path(directory) / "candidate.mp3"
        artifact.write_bytes(b"current")
        ledger = Path(directory) / "ledger.json"
        ledger.write_text(json.dumps({"requests": {"r": {
            "eligible_for_video_assembly": True,
            "quality_approval": True,
            "rights_verified": True,
            "artifact": str(artifact),
            "artifact_sha256": "0" * 64,
        }}}), encoding="utf-8")
        result = audit(ledger)
    assert result["status"] == "BLOCKED"
    assert result["artifact_hash_mismatch_count"] == 1
