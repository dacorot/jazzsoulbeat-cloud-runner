#!/usr/bin/env python3
"""Verify that a cloud run uses the authorized controller and Agent origins."""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


def origin(path: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), "remote", "get-url", "origin"],
        check=False, capture_output=True, text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _canonical_origin(value: str) -> str:
    return value.strip().rstrip("/").removesuffix(".git")


def audit(controller: Path, agent: Path, identity_path: Path) -> dict:
    identity = json.loads(Path(identity_path).read_text(encoding="utf-8"))
    observed = {"controller_origin": origin(controller), "agent_origin": origin(agent)}
    expected = {key: identity[key] for key in ("controller_origin", "agent_origin")}
    failures = [f"{key}_mismatch" for key in expected
                if _canonical_origin(observed[key]) != _canonical_origin(expected[key])]
    return {"status": "PASS" if not failures else "BLOCKED",
            "expected": expected, "observed": observed, "failures": failures}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--controller", type=Path, required=True)
    parser.add_argument("--agent", type=Path, required=True)
    parser.add_argument("--identity", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.controller, args.agent, args.identity)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
