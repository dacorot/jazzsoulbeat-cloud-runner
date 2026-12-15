import json
from pathlib import Path


def test_longform_capacity_reads_active_audio_contract():
    root = Path(__file__).resolve().parents[1]
    contract = json.loads((root / "config/active_contract.json").read_text(encoding="utf-8"))["audio"]
    text = (root / "scripts/longform_library_agent.py").read_text(encoding="utf-8")
    assert "active_audio_contract_unavailable" in text
    assert "minimum_approved_seconds" in text
    assert "minimum_unique_tracks" in text
    assert contract["minimum_unique_tracks"] == 500
    assert contract["minimum_approved_seconds"] == 36000
    milestone = json.loads((root / "config/active_contract.json").read_text(encoding="utf-8"))["urgent_private_milestone"]
    urgent = (root / "scripts/urgent_milestone_audit.py").read_text(encoding="utf-8")
    assert "re.fullmatch(r\"[0-9a-f]{64}\"" in urgent
    assert milestone["video_count"] * milestone["min_duration_seconds"] == 14400
