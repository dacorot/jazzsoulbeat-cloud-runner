import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "pillar_governance.py"


def test_missing_bundle_fails_closed():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--bundle", str(ROOT / "does-not-exist")],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 2
    assert json.loads(result.stdout)["status"] == "BLOCKED"
