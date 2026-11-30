#!/usr/bin/env python3
"""Read-only static audit for workflow governance and evidence posture."""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
from typing import Any

TASKS = [*[f"A{i:02d}" for i in range(1, 11)], *[f"B{i:02d}" for i in range(11, 21)], *[f"C{i:02d}" for i in range(21, 31)], *[f"D{i:02d}" for i in range(1, 21)]]
SECRET_RE = re.compile(r"\$\{\{\s*secrets\.([A-Za-z0-9_]+)\s*\}\}")
TRIGGER_KEYS = ("push","pull_request","schedule","workflow_run","workflow_dispatch","repository_dispatch")
DRIVE_TERMS = ("drive-push","drive-pull","drive-status","DriveStore","googleapiclient")
MEDIA_TERMS = ("ffmpeg","ffprobe","audio","video","render","mix","mp3","mp4")
DESTRUCTIVE_TERMS = ("rm -rf","delete","purge","reset --hard","force=true")

def _workflow_files(root: Path) -> list[Path]:
    return sorted((root/".github"/"workflows").glob("*.y*ml"))

def _trigger_block(text: str) -> str:
    match = re.search(r"(?m)^on:\s*(.*)$", text)
    if not match:
        return ""
    inline = match.group(1).strip()
    if inline:
        return inline
    tail = text[match.end():]
    stop = re.search(r"(?m)^(?:permissions|env|defaults|jobs):\s*", tail)
    return tail[:stop.start()] if stop else tail

def _triggers(block: str) -> list[str]:
    inline = block.strip()
    if inline:
        if inline in TRIGGER_KEYS:
            return [inline]
        if inline.startswith("[") and inline.endswith("]"):
            return [key for key in TRIGGER_KEYS
                    if re.search(rf"(?<![A-Za-z0-9_-]){re.escape(key)}(?![A-Za-z0-9_-])", inline)]
    return [key for key in TRIGGER_KEYS if re.search(rf"(?m)^\s{{0,4}}{re.escape(key)}\s*:", block)]

def _push_scope(block: str, triggers: list[str]) -> str:
    if "push" not in triggers:
        return "NO_PUSH_TRIGGER"
    push = re.search(r"(?m)^\s{2}push\s*:\s*(?:\n|$)", block)
    if not push:
        return "NOT VERIFIED"
    tail = block[push.end():]
    stop = re.search(r"(?m)^\s{2}[A-Za-z_][A-Za-z0-9_-]*\s*:", tail)
    section = tail[:stop.start()] if stop else tail
    # Deliberately support only the unambiguous single-line allowlist.
    # Multiline YAML, tags filters, anchors, and expressions remain unverified.
    if re.search(r"(?m)^[ \t]{4}tags[ \t]*:", section):
        return "NOT VERIFIED"
    branch_lines = re.findall(r"(?m)^[ \t]{4}branches[ \t]*:[ \t]*(.*)$", section)
    if len(branch_lines) != 1:
        return "NOT VERIFIED"
    value = branch_lines[0].strip()
    if not value:
        return "NOT VERIFIED"
    if value in ("[main]", "['main']", '["main"]'):
        return "main-only-or-absent"
    if value.startswith("[") and "main" in value:
        return "UNSCOPED"
    return "UNSCOPED"

def _permission_info(text: str) -> tuple[str, str]:
    match = re.search(r"(?ms)^permissions:\s*\n(.*?)(?=^\S|\Z)", text)
    if not match:
        return "NOT DECLARED", "NOT VERIFIED"
    block = match.group(1)
    entries = re.findall(r"(?m)^\s{2}([A-Za-z0-9_-]+)\s*:\s*([A-Za-z]+)\s*$", block)
    if not entries:
        return "UNPARSEABLE", "NOT VERIFIED"
    summary = ", ".join(f"{key}: {value}" for key, value in entries)
    if any(value.lower() == "write" for _, value in entries):
        return summary, "BLOCKED"
    if all(value.lower() == "read" for _, value in entries):
        return summary, "PASS"
    return summary, "NOT VERIFIED"

def _secret_names(text: str) -> list[str]:
    return sorted(set(SECRET_RE.findall(text)))

def audit(root: Path) -> dict[str, Any]:
    files = _workflow_files(root)
    records = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        block = _trigger_block(text)
        triggers = _triggers(block)
        permissions_text, permission_status = _permission_info(text)
        push_scoped = _push_scope(block, triggers)
        records.append({
            "path": path.relative_to(root).as_posix(),
            "triggers": triggers,
            "push_scope": push_scoped,
            "permissions": permissions_text,
            "permission_status": permission_status,
            "secret_names_only": _secret_names(text),
            "drive_effects": sorted({term for term in DRIVE_TERMS if term.casefold() in text.casefold()}),
            "media_effects": sorted({term for term in MEDIA_TERMS if term.casefold() in text.casefold()}),
            "destructive_terms": sorted({term for term in DESTRUCTIVE_TERMS if term.casefold() in text.casefold()}),
            "artifact_upload": "actions/upload-artifact@" in text,
            "workflow_run_dispatch": "workflow_run" in triggers or "repository_dispatch" in triggers,
        })
    task_matrix = {task: {"status":"NOT VERIFIED","evidence":"Static inventory emitted; behavioral cloud proof is required."} for task in TASKS}
    task_matrix["A01"] = {"status":"DONE","evidence":f"{len(files)} workflow files inventoried"}
    task_matrix["A02"] = {"status":"DONE","evidence":"Per-workflow Drive/media/destructive classification emitted"}
    task_matrix["A03"] = {"status":"DONE","evidence":"Trigger keys extracted from every workflow"}
    task_matrix["A04"] = {"status":"NOT VERIFIED","evidence":"Indirect trigger presence is reported; causal execution is not proven"}
    task_matrix["A05"] = {"status":"DONE" if all(r["push_scope"] in ("main-only-or-absent","NO_PUSH_TRIGGER") for r in records) else "BLOCKED","evidence":"Only exact single-branch main filters or absent push triggers pass; unsupported syntax is fail-closed"}
    task_matrix["A06"] = {"status":"NOT VERIFIED","evidence":"Drive command inventory only; path authorization requires workflow-specific review"}
    task_matrix["A07"] = {"status":"DONE" if records and all(r["permission_status"]=="PASS" for r in records) else ("BLOCKED" if any(r["permission_status"]=="BLOCKED" for r in records) else "NOT VERIFIED"),"evidence":"Missing/unparseable permissions are NOT VERIFIED; any write permission is BLOCKED"}
    task_matrix["A08"] = {"status":"DONE","evidence":"Only secret names are emitted; secret values are never read"}
    task_matrix["A09"] = {"status":"NOT VERIFIED","evidence":"Artifact upload presence reported; retention policy requires review"}
    task_matrix["A10"] = {"status":"DONE","evidence":"Static findings are machine-readable"}
    task_matrix["B11"] = {"status":"NOT VERIFIED","evidence":"Runner cannot prove private-agent gateway behavior"}
    task_matrix["B12"] = {"status":"NOT VERIFIED","evidence":"Static workflow scan cannot prove all runtime entry points"}
    task_matrix["B13"] = {"status":"DONE" if not any(r["destructive_terms"] for r in records) else "BLOCKED","evidence":"Destructive terms are enumerated"}
    task_matrix["B20"] = {"status":"DONE","evidence":"Matrix separates implementation, tests, and operation"}
    task_matrix["C26"] = {"status":"DONE","evidence":"Report is machine-readable and hashable by CI; no hash claimed until generated"}
    required = {
        "D01": ("MUSIC_SOURCE_POLICY.md", "Source policy document exists"),
        "D02": ("PERSISTENCE_DECISION.md", "Persistence decision document exists"),
        "D03": ("scripts/rights_provenance_agent.py", "Rights provenance component exists"),
        "D04": ("scripts/artifact_manifest.py", "Artifact manifest component exists"),
        "D05": ("scripts/export_video_approval.py", "Export approval component exists"),
        "D06": ("scripts/telegram_approval.py", "Human approval component exists"),
        "D07": ("scripts/visual_quality_gate.py", "Visual quality gate exists"),
        "D08": ("tests/test_export_video_approval.py", "Approval regression tests exist"),
        "D09": ("tests/test_artifact_manifest_agent.py", "Artifact regression tests exist"),
        "D10": ("tests/test_copyright_quarantine_agent.py", "Copyright quarantine tests exist"),
        "D11": ("AUTONOMY.md", "Autonomy policy exists"),
        "D12": ("ASSET_MANAGEMENT_POLICY.md", "Asset management policy exists"),
        "D13": ("PRIVATE_AGENT_PREFLIGHT_START.md", "Private agent contract exists"),
        "D14": ("README.md", "Repository contract exists"),
        "D15": ("requirements-dev.txt", "Development test dependency contract exists"),
        "D16": (".github/workflows/release-workflow-guardrails.yml", "Release guardrail workflow exists"),
        "D17": (".github/workflows/cloud-readonly-diagnostic.yml", "Cloud-only diagnostic workflow exists"),
        "D18": (".github/workflows/agent-readiness.yml", "Readiness workflow exists"),
        "D19": (".github/workflows/private-cloud-agent.yml", "Private cloud workflow exists"),
        "D20": ("scripts/check_release_workflow_safety.py", "Release static safety checker exists"),
    }
    for task, (relative, description) in required.items():
        path = root / relative
        task_matrix[task] = {"status":"PARTIAL" if path.is_file() else "BLOCKED","evidence":description if path.is_file() else f"Missing required path: {relative}"}
    return {"schema_version":1,"mode":"cloud_static_read_only","media_processing":"PROHIBITED","secret_values":"NOT_READ","workflow_count":len(files),"workflows":records,"task_matrix":task_matrix,"verdict":"NOT VERIFIED","note":"Presence of files is not treated as operational evidence."}

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = audit(args.root.resolve())
    payload = json.dumps(report, ensure_ascii=False, indent=2)+"\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    print(payload, end="")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
