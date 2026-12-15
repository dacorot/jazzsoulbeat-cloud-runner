from pathlib import Path


def test_library_growth_reads_active_audio_contract():
    text = (Path(__file__).resolve().parents[1] / "scripts/library_growth_agent.py").read_text(encoding="utf-8")
    assert "minimum_approved_seconds" in text
    assert "minimum_unique_tracks" in text
    assert "active_audio_contract_unavailable" in text
