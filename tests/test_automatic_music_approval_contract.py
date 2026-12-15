from pathlib import Path


def test_active_producers_expose_explicit_non_human_music_gate():
    root = Path(__file__).resolve().parents[1]
    for name in ("music_producer_agent.py", "stable_audio3_producer.py", "diffrhythm2_producer.py"):
        text = (root / "scripts" / name).read_text(encoding="utf-8")
        assert '"human_music_approval_required": False' in text


def test_legacy_diagnostic_checks_automatic_quality_state():
    text = (Path(__file__).resolve().parents[1] / ".github/workflows/music-producer.yml").read_text(encoding="utf-8")
    assert "generated_audio_pending_agent_evaluation" in text
    assert "PENDING_AUTOMATIC_QUALITY_EVALUATION" in text
    assert "PENDING_HUMAN_LISTENING" not in text
