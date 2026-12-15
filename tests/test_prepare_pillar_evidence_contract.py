import subprocess
import sys
from pathlib import Path


def test_prepare_pillar_evidence_direct_cli_imports():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "scripts/prepare_pillar_evidence.py", "--help"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "--output" in result.stdout
