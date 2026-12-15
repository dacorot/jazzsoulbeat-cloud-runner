from pathlib import Path


def test_continuity_agent_is_lazy_imported_inside_blocking_gate():
    text = (Path(__file__).resolve().parents[1] / "scripts/production_gate.py").read_text(encoding="utf-8")
    assert "from continuity_manifest import validate_manifest" in text
    assert text.index("from continuity_manifest import validate_manifest") > text.index("try:")
