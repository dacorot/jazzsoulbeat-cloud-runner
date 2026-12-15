import json
from pathlib import Path
from unittest.mock import patch

from scripts.repository_identity_audit import audit


def test_github_actions_origin_without_git_suffix_is_equivalent(tmp_path: Path):
    identity = tmp_path / "identity.json"
    identity.write_text(json.dumps({
        "controller_origin": "https://github.com/dacorot/jazzsoulbeat-cloud-runner.git",
        "agent_origin": "https://github.com/dacorot/jazzsoulbeat-agent.git",
    }), encoding="utf-8")
    with patch("scripts.repository_identity_audit.origin",
               side_effect=["https://github.com/dacorot/jazzsoulbeat-cloud-runner",
                            "https://github.com/dacorot/jazzsoulbeat-agent"]):
        result = audit(tmp_path / "controller", tmp_path / "agent", identity)
    assert result["status"] == "PASS"


def test_wrong_repository_remains_blocked(tmp_path: Path):
    identity = tmp_path / "identity.json"
    identity.write_text(json.dumps({
        "controller_origin": "https://github.com/dacorot/jazzsoulbeat-cloud-runner.git",
        "agent_origin": "https://github.com/dacorot/jazzsoulbeat-agent.git",
    }), encoding="utf-8")
    with patch("scripts.repository_identity_audit.origin",
               side_effect=["https://github.com/dacorot/other.git",
                            "https://github.com/dacorot/jazzsoulbeat-agent"]):
        result = audit(tmp_path / "controller", tmp_path / "agent", identity)
    assert result["status"] == "BLOCKED"
    assert result["failures"] == ["controller_origin_mismatch"]
