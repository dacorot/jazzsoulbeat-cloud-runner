"""Cryptographically verify JSB-C02 executor and zero-cost attestations.

This module is a fail-closed pre-audio gate. It never opens media, installs model
weights, or authorizes production by itself.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import jwt
from jwt import PyJWKClient


OIDC_ISSUER = "https://token.actions.githubusercontent.com"
OIDC_AUDIENCE = "https://github.com/dacorot/jazzsoulbeat-cloud-runner"
EXPECTED_REPOSITORY = "dacorot/jazzsoulbeat-cloud-runner"
EXPECTED_REPOSITORY_ID = "1449599257"
EXPECTED_AGENT_SHA = "06e61c0715d5ff3ab4c656226c5a63c0c97438e3"
OIDC_JWKS_URL = OIDC_ISSUER + "/.well-known/jwks"
ALLOWED_ALGORITHMS = ("RS256",)


def _required(env: dict[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise PermissionError(f"missing:{name}")
    return value


def _decode_oidc(token: str, env: dict[str, str]) -> dict[str, Any]:
    if token.count(".") != 2:
        raise ValueError("oidc_token_not_jwt")
    try:
        key = PyJWKClient(OIDC_JWKS_URL).get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            key=key,
            algorithms=list(ALLOWED_ALGORITHMS),
            audience=OIDC_AUDIENCE,
            issuer=OIDC_ISSUER,
            options={"require": ["exp", "nbf", "iss", "aud"]},
            leeway=0,
        )
    except jwt.PyJWTError as exc:
        raise PermissionError("oidc_signature_or_claim_validation_failed") from exc
    if not isinstance(claims, dict):
        raise PermissionError("oidc_claims_not_object")

    expected = {
        "repository": EXPECTED_REPOSITORY,
        "repository_id": EXPECTED_REPOSITORY_ID,
        "sha": _required(env, "GITHUB_SHA"),
        "run_id": _required(env, "GITHUB_RUN_ID"),
        "run_attempt": _required(env, "GITHUB_RUN_ATTEMPT"),
        "workflow_ref": _required(env, "JSB_ALLOWED_WORKFLOW_REF"),
        "workflow_sha": _required(env, "GITHUB_SHA"),
        "ref": _required(env, "GITHUB_REF"),
    }
    for name, value in expected.items():
        if str(claims.get(name, "")) != value:
            raise PermissionError(f"oidc_claim_mismatch:{name}")

    if claims.get("job_workflow_ref") not in (None, "", expected["workflow_ref"]):
        raise PermissionError("oidc_job_workflow_ref_mismatch")
    if claims.get("runner_environment") not in (None, "", "github-hosted"):
        raise PermissionError("oidc_runner_environment_mismatch")
    return claims


def _decode_cost(token: str, env: dict[str, str]) -> dict[str, Any]:
    public_key = _required(env, "JSB_COST_ATTESTATION_PUBLIC_KEY")
    if token.count(".") != 2:
        raise ValueError("cost_attestation_not_jwt")
    try:
        claims = jwt.decode(
            token,
            key=public_key,
            algorithms=list(ALLOWED_ALGORITHMS),
            audience=_required(env, "JSB_COST_ATTESTATION_AUDIENCE"),
            issuer=_required(env, "JSB_COST_ATTESTATION_ISSUER"),
            options={"require": ["exp", "nbf", "iss", "aud"]},
            leeway=0,
        )
    except jwt.PyJWTError as exc:
        raise PermissionError("cost_attestation_signature_or_claim_validation_failed") from exc
    if not isinstance(claims, dict):
        raise PermissionError("cost_attestation_claims_not_object")
    expected = {
        "repository": EXPECTED_REPOSITORY,
        "repository_id": EXPECTED_REPOSITORY_ID,
        "sha": _required(env, "GITHUB_SHA"),
        "run_id": _required(env, "GITHUB_RUN_ID"),
        "run_attempt": _required(env, "GITHUB_RUN_ATTEMPT"),
    }
    for name, value in expected.items():
        if str(claims.get(name, "")) != value:
            raise PermissionError(f"cost_claim_mismatch:{name}")
    if claims.get("currency") != "USD" or claims.get("incremental_cost_usd") != 0:
        raise PermissionError("cost_not_zero_usd")
    if claims.get("hard_stop") is not True:
        raise PermissionError("cost_hard_stop_missing")
    for name in ("resource", "reservation_id", "source"):
        if not str(claims.get(name, "")).strip():
            raise PermissionError(f"cost_claim_missing:{name}")
    return claims


def validate(token: str, cost_token: str, environ: dict[str, str] | None = None) -> dict[str, Any]:
    env = dict(os.environ if environ is None else environ)
    oidc = _decode_oidc(token, env)
    cost = _decode_cost(cost_token, env)
    if env.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise PermissionError("runner_environment_not_github_hosted")
    if env.get("RUNNER_OS") != "Linux" or env.get("RUNNER_ARCH") != "X64":
        raise PermissionError("runner_shape_not_supported")
    if env.get("JSB_AGENT_REF", "") != EXPECTED_AGENT_SHA:
        raise PermissionError("agent_checkpoint_not_approved")
    return {
        "status": "PASS",
        "oidc": {
            "issuer": oidc["iss"],
            "audience": oidc["aud"],
            "repository": oidc["repository"],
            "repository_id": oidc["repository_id"],
            "workflow_ref": oidc["workflow_ref"],
            "workflow_sha": oidc["workflow_sha"],
            "sha": oidc["sha"],
            "run_id": oidc["run_id"],
            "run_attempt": oidc["run_attempt"],
            "exp": oidc["exp"],
            "nbf": oidc["nbf"],
        },
        "cost": {
            "currency": cost["currency"],
            "incremental_cost_usd": cost["incremental_cost_usd"],
            "resource": cost["resource"],
            "reservation_id": cost["reservation_id"],
            "source": cost["source"],
            "hard_stop": cost["hard_stop"],
        },
        "agent_ref": EXPECTED_AGENT_SHA,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--token", required=True)
    parser.add_argument("--cost-token", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        result = validate(args.token, args.cost_token)
        Path(args.output).write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    except (PermissionError, ValueError, OSError) as exc:
        print(f"EXECUTOR_ATTESTATION_FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"status": result["status"], "agent_ref": result["agent_ref"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
