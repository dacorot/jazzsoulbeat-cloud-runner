#!/usr/bin/env python3
"""Turn creation-gate results into a hash-bound feedback record."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def record(gate_paths: list[Path], output: Path) -> dict:
    results = [json.loads(path.read_text(encoding="utf-8")) for path in gate_paths]
    defects = sorted({failure for result in results for failure in result.get("failures", [])})
    status = "PASS" if results and not defects and all(result.get("status") == "PASS" for result in results) else "BLOCKED"
    payload = {
        "cycle_type": "creation_pipeline",
        "observations": [f"Evaluated {len(results)} per-video creation gate result(s)."],
        "defects": defects,
        "corrections_applied": [],
        "regression_status": status if status == "PASS" else "BLOCKED_PENDING_CORRECTION",
        "next_action": "Apply the root-cause correction, rerun the cloud gate, and retain the new receipt hashes." if defects else "Continue with the next authorized cloud production cycle.",
        "gate_result_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in gate_paths},
        "status": status,
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = record(args.gate, args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
