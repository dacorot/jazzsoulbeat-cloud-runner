#!/usr/bin/env python3
"""Publish exactly one already-built artifact to the private Drive boundary.

This controller-side adapter deliberately does not use the broad Drive sync API.  It
stages one immutable release object in the Agent checkout, obtains a sealed
policy permit, appends the redacted decision record, and calls only
DriveStore.write_new_artifact().  It is intended for a cloud workflow, never
for local execution.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path


SHA256 = re.compile(r"^[0-9a-f]{64}$")
SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_cloud(environ=None) -> None:
    env = os.environ if environ is None else environ
    if env.get("GITHUB_ACTIONS") != "true" or env.get("CI") != "true":
        raise SystemExit("blocked: private artifact publication is cloud-only")


def _safe_identifier(value: str, label: str) -> str:
    if not SAFE_NAME.fullmatch(value or ""):
        raise SystemExit(f"blocked: invalid {label}")
    return value


def validate_receipt_path(receipt: Path, controller_root: Path | None = None) -> Path:
    root = (controller_root or Path.cwd()).resolve()
    receipt = Path(receipt)
    if receipt.is_symlink():
        raise SystemExit("blocked: persistence receipt cannot be a symlink")
    if not receipt.resolve().is_relative_to(root):
        raise SystemExit("blocked: persistence receipt escaped controller root")
    return receipt


def verify_private_root(store) -> None:
    """Read the destination boundary; never grant, revoke or change access."""
    folder = store.service.files().get(
        fileId=store.folder_id, fields="id,mimeType,trashed"
    ).execute()
    if folder.get("mimeType") != "application/vnd.google-apps.folder" or folder.get("trashed"):
        raise SystemExit("blocked: private root is not an active Drive folder")
    permissions = store.service.permissions().list(
        fileId=store.folder_id,
        fields="permissions(type,role,allowFileDiscovery)"
    ).execute().get("permissions", [])
    broad = [item.get("type") for item in permissions
             if item.get("type") in {"anyone", "domain"}]
    if broad:
        raise SystemExit("blocked: private root has broad Drive permissions")


def publish(source: Path, agent_root: Path, run_id: str, artifact_name: str,
            token_json: str, folder_id: str, expected_sha256: str) -> dict:
    require_cloud()
    source = Path(source)
    if not source.is_file() or source.is_symlink():
        raise SystemExit("blocked: source artifact must be a regular file")
    source = source.resolve()
    agent_root = agent_root.resolve()
    run_id = _safe_identifier(run_id, "run_id")
    artifact_name = _safe_identifier(artifact_name, "artifact_name")
    if not token_json.strip():
        raise SystemExit("blocked: DRIVE_TOKEN_JSON is required")
    if not folder_id.strip():
        raise SystemExit("blocked: PRIVATE_DRIVE_ROOT_ID is required")
    expected_sha256 = str(expected_sha256 or "").lower()
    if not SHA256.fullmatch(expected_sha256):
        raise SystemExit("blocked: expected artifact digest is required")
    controller_root = Path.cwd().resolve()
    generated_root = controller_root / "music-production" / "generated"
    if not source.is_relative_to(generated_root):
        raise SystemExit("blocked: source must be an output from music-production/generated")
    if source.suffix.lower() != ".mp4":
        raise SystemExit("blocked: private milestone persistence accepts MP4 video only")

    digest = sha256(source)
    if not SHA256.fullmatch(digest):
        raise SystemExit("blocked: source artifact digest unavailable")
    if digest != expected_sha256:
        raise SystemExit("blocked: source artifact does not match manifest digest")
    destination = agent_root / "output" / "releases" / run_id / artifact_name
    if destination.exists() or destination.is_symlink():
        raise SystemExit("blocked: private release destination already exists")
    if not destination.resolve().is_relative_to(agent_root):
        raise SystemExit("blocked: private release destination escaped agent root")

    # Import and execute the exact Agent commit checked out by the workflow.
    if str(agent_root) not in sys.path:
        sys.path.insert(0, str(agent_root))
    from drive_storage import DriveStore
    from policy_gateway import PolicyContext, append_decision, authorize

    allowlist = json.loads(
        (controller_root / "config" / "agent_ref_allowlist.json").read_text(encoding="utf-8")
    )
    skill_contract = allowlist["private_persistence_skill"]
    skill_id = str(skill_contract["skill_id"])
    skill_version = str(skill_contract["version"])
    skill_sha256 = str(skill_contract["sha256"])
    resource_path = f"output/releases/{run_id}/{artifact_name}"
    context = PolicyContext(
        action="drive_write_new_artifact",
        agent_id="jazzsoulbeat-cloud-runner",
        run_id=run_id,
        skill_id=skill_id,
        skill_version=skill_version,
        skill_sha256=skill_sha256,
        resource_path=resource_path,
        privacy="private",
        artifact_sha256=digest,
    )

    # policy_gateway.attest() resolves the Agent manifest from its current
    # working directory, so authorize from the isolated Agent checkout.
    previous_cwd = Path.cwd()
    try:
        os.chdir(agent_root)
        permit, decision = authorize(context, "drive_write_new_artifact")
    finally:
        os.chdir(previous_cwd)
    if permit is None:
        reasons = ",".join(str(item) for item in decision.get("reasons", []))
        raise SystemExit("blocked: private artifact policy denied:" + reasons)

    store = DriveStore.from_token_json(token_json, root=agent_root)
    store.folder_id = folder_id.strip()
    verify_private_root(store)
    append_decision(decision, root=agent_root)

    destination.parent.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(source, destination)
    if sha256(destination) != digest or destination.stat().st_size != source.stat().st_size:
        raise SystemExit("blocked: staged artifact hash or size mismatch")

    result = store.write_new_artifact(destination, run_id, artifact_name, permit=permit)
    result["source_sha256"] = digest
    result["decision_sha256"] = decision["decision_sha256"]
    result["skill_id"] = skill_id
    result["skill_version"] = skill_version
    result["skill_attestation_sha256"] = skill_sha256
    result["run_id"] = run_id
    result["artifact_name"] = artifact_name
    result["private_root_permissions_checked"] = True
    result["policy_ledger"] = "output/policy-decisions.jsonl"
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--agent-root", type=Path, required=True)
    parser.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", ""))
    parser.add_argument("--artifact-name", required=True)
    parser.add_argument("--receipt", type=Path, required=True,
                        help="Private local/cloud evidence path; never stdout")
    parser.add_argument("--expected-sha256", required=True,
                        help="Hash recorded by the preflight manifest")
    args = parser.parse_args()
    receipt = validate_receipt_path(args.receipt)
    if receipt.exists() or receipt.is_symlink():
        raise SystemExit("blocked: persistence receipt already exists")
    result = publish(
        args.source,
        args.agent_root,
        args.run_id,
        args.artifact_name,
        os.environ.get("DRIVE_TOKEN_JSON", ""),
        os.environ.get("PRIVATE_DRIVE_ROOT_ID", ""),
        args.expected_sha256,
    )
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True) + "\n",
                       encoding="utf-8")
    # Never emit the private Drive object ID or token-derived metadata to logs.
    print(json.dumps({
        "status": "PRIVATE_ARTIFACT_PERSISTED",
        "path": result["path"],
        "sha256": result["sha256"],
        "size": result["size"],
        "privacy": result["privacy"],
        "publication_status": result["publication_status"],
        "receipt": str(receipt),
    }, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
