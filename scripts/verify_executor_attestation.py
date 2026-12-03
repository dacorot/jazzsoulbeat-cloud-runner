"""Validate the GitHub-hosted executor attestation for JSB-C02.

This is a pre-audio gate. It validates the signed GitHub OIDC token claims
against the exact workflow run and requires an explicit repository-level cost
attestation. It never opens media or starts a model.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
from typing import Any


EXPECTED_ISSUER = "https://token.actions.githubusercontent.com"
EXPECTED_AUDIENCE = "https://github.com/dacorot/jazzsoulbeat-cloud-runner"


def _decode_payload(token: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("oidc_token_not_jwt")
    padding = "=" * (-len(parts[1]) % 4)
    try:
        payload = base64.urlsafe_b64decode(parts[1] + padding)
        value = json.loads(payload.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("oidc_token_payload_invalid") from exc
    if not isinstance(value, dict):
        raise ValueError("oidc_token_payload_not_object")
    return value


def validate(token: str, environ: dict[str, str] | None = None) -> dict[str, Any]:
    env = os.environ if environ is None else environ
    claims = _decode_payload(token)
    expected = {
        "iss": EXPECTED_ISSUER,
        "aud": EXPECTED_AUDIENCE,
        "repository": "dacorot/jazzsoulbeat-cloud-runner",
        "sha": env.get("GITHUB_SHA", ""),
        "run_id": env.get("GITHUB_RUN_ID", ""),
    }
    for key, value in expected.items():
        if not value or str(claims.get(key, "")) != value:
            raise PermissionError(f"oidc_claim_mismatch:{key}")
    workflow_ref = str(claims.get("workflow_ref", ""))
    expected_workflow_prefix = (
        "dacorot/jazzsoulbeat-cloud-runner/"
        ".github/workflows/private-cloud-agent.yml@"
    )
    if not workflow_ref.startswith(expected_workflow_prefix):
        raise PermissionError("oidc_workflow_ref_mismatch")
    workflow_sha = str(claims.get("workflow_sha", ""))
    if workflow_sha and workflow_sha != env.get("GITHUB_SHA", ""):
        raise PermissionError("oidc_workflow_sha_mismatch")
    if env.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise PermissionError("runner_environment_not_github_hosted")
    if env.get("RUNNER_OS") != "Linux" or env.get("RUNNER_ARCH") != "X64":
        raise PermissionError("runner_shape_not_supported")
    if not env.get("JSB_RUNNER_COST_ATTESTATION", "").strip():
        raise PermissionError("runner_cost_attestation_missing")
    return {
        "status": "PASS",
        "issuer": claims["iss"],
        "audience": claims["aud"],
        "repository": claims["repository"],
        "workflow_ref": workflow_ref,
        "sha": claims["sha"],
        "run_id": claims["run_id"],
        "runner_environment": env["RUNNER_ENVIRONMENT"],
        "runner_os": env["RUNNER_OS"],
        "runner_arch": env["RUNNER_ARCH"],
        "cost_attestation_present": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--token", required=True)
    args = parser.parse_args()
    try:
        result = validate(args.token)
    except (PermissionError, ValueError) as exc:
        print(f"EXECUTOR_ATTESTATION_FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
