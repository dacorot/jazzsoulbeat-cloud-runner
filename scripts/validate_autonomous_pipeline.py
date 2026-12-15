#!/usr/bin/env python3
"""Validate the private agent's cloud-only orchestration without media or network."""
from __future__ import annotations
import argparse, json, subprocess, sys
from pathlib import Path

def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--agent", type=Path, required=True); args = parser.parse_args()
    script = args.agent / ".codex/skills/jazz-soul-beat/scripts/pipeline_dry_run.py"
    if not script.is_file(): print(json.dumps({"status": "BLOCKED", "reason": "private_agent_skill_missing"})); return 2
    result = subprocess.run([sys.executable, str(script)], cwd=args.agent, capture_output=True, text=True)
    print(result.stdout)
    if result.returncode: print(result.stderr, file=sys.stderr)
    return result.returncode

if __name__ == "__main__": raise SystemExit(main())
