#!/usr/bin/env python3
"""Relocate persisted review paths without changing the reviewed bytes.

GitHub runners are ephemeral. Review ledgers created in the controller can
contain runner-local paths, so the staged private-agent copy must receive
portable paths. Every relocation is hash-checked before the ledger is saved.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _portable_path(raw: str, source_root: Path, destination_root: Path,
                   relative_to: Path) -> tuple[Path, str]:
    candidate = Path(raw)
    if not candidate.is_absolute():
        direct = source_root / candidate
        # Reports generated from the repository root commonly use
        # ``music-production/...`` while ledgers usually use absolute paths.
        candidate = direct if direct.exists() else source_root.parent / candidate
    candidate = candidate.resolve()
    source_root = source_root.resolve()
    destination_root = destination_root.resolve()
    relative_to = relative_to.resolve()
    relative = candidate.relative_to(source_root)
    target = destination_root / relative
    if not target.is_file() or target.is_symlink():
        raise ValueError(f"relocated artifact is missing or unsafe: {target}")
    try:
        portable = target.relative_to(relative_to)
    except ValueError as exc:
        raise ValueError(f"relocated artifact is outside portable root: {target}") from exc
    return target, portable.as_posix()


def relocate(ledger_path: Path, source_root: Path, destination_root: Path,
             relative_to: Path, report_path: Path | None = None) -> dict:
    ledger_path = Path(ledger_path)
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    requests = ledger.get("requests")
    if not isinstance(requests, dict):
        raise ValueError("approval ledger requests must be an object")
    relocated = 0
    for request_id, request in requests.items():
        raw = request.get("artifact")
        expected = str(request.get("artifact_sha256", "")).strip()
        if not raw or not expected:
            raise ValueError(f"request {request_id} lacks artifact path or SHA-256")
        target, portable = _portable_path(raw, source_root, destination_root, relative_to)
        actual = sha256(target)
        if actual != expected:
            raise ValueError(f"request {request_id} hash mismatch after relocation")
        old = request["artifact"]
        request["artifact"] = portable
        raw_receipt = request.get("quality_evaluation_receipt")
        if raw_receipt:
            _, portable_receipt = _portable_path(
                str(raw_receipt), source_root, destination_root, relative_to
            )
            request["quality_evaluation_receipt"] = portable_receipt
        request.setdefault("events", []).append({
            "type": "artifact_path_relocated",
            "from": str(old),
            "to": portable,
            "artifact_sha256": actual,
            "quality_evaluation_receipt": request.get("quality_evaluation_receipt"),
            "at_utc": "workflow",
        })
        relocated += 1

    temporary = ledger_path.with_suffix(ledger_path.suffix + ".tmp")
    temporary.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(ledger_path)

    if report_path is not None and Path(report_path).is_file():
        report_path = Path(report_path)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        raw_report_file = report.get("file")
        if raw_report_file:
            report_target, portable_report = _portable_path(
                raw_report_file, source_root, destination_root, relative_to
            )
            if report.get("sha256") and sha256(report_target) != report["sha256"]:
                raise ValueError("production report hash mismatch after relocation")
            report["file"] = portable_report
            report.setdefault("path_relocations", []).append({
                "from": str(raw_report_file), "to": portable_report,
                "sha256": report.get("sha256"), "at_utc": "workflow",
            })
            temporary_report = report_path.with_suffix(report_path.suffix + ".tmp")
            temporary_report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary_report.replace(report_path)

    return {"status": "RELOCATED", "requests": relocated, "ledger": str(ledger_path)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--destination-root", type=Path, required=True)
    parser.add_argument("--relative-to", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(relocate(args.ledger, args.source_root, args.destination_root,
                                  args.relative_to, args.report), indent=2))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}, indent=2))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
