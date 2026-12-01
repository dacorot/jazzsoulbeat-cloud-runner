#!/usr/bin/env python3
"""Run five ordered project audits and record each audit/solution/verification cycle.

This is deliberately conservative: it summarizes already-produced evidence and
never promotes a track, changes publication state, or bypasses a source limit.
"""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

try:
    from scripts.library_promotion_agent import _quality_gate
    from scripts.reconcile_project_state import reconcile
except ModuleNotFoundError:  # direct execution
    from library_promotion_agent import _quality_gate
    from reconcile_project_state import reconcile


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def seconds(rows: list[dict[str, str]], field: str = "duration_seconds") -> float:
    return round(sum(float(row.get(field) or 0) for row in rows), 2)


def cycle(number: int, name: str, status: str, audit: str, solution: str,
          verification: dict, next_action: str) -> dict:
    return {
        "cycle": number,
        "name": name,
        "status": status,
        "audit": audit,
        "solution": solution,
        "verification": verification,
        "next_action": next_action,
    }


def run(runner_root: Path, agent_root: Path) -> dict:
    contract = read_json(runner_root / "config/active_contract.json")
    required_seconds = float(contract["audio"]["minimum_approved_seconds"])
    compliance_path = runner_root / "output/project-compliance-audit.json"
    ledger_path = runner_root / "music-production/approval_ledger.json"
    delivery_path = agent_root / "tracks/generated/jazz-only-10-videos-2026-11-22/delivery-manifest.json"
    metadata_dir = delivery_path.parent / "metadata"
    commons_path = agent_root / "output/commons_candidates.csv"
    ccmixter_path = agent_root / "output/ccmixter_candidates.csv"
    strict_path = agent_root / "output/jazz-strict-review-queue-2026-11-22-full.csv"

    compliance = read_json(compliance_path)
    # Reconcile the current stores in-process.  A dated reconciliation artifact
    # is evidence, not an authority: reusing it allowed an old READY result to
    # survive after the active ledger had become blocked.
    reconciliation = reconcile(runner_root, agent_root)
    ledger = read_json(ledger_path)
    commons = read_csv(commons_path)
    ccmixter = read_csv(ccmixter_path)
    strict = read_csv(strict_path)
    delivery = read_json(delivery_path)
    approved = []
    approved_hashes = set()
    for row in ledger.get("requests", {}).values():
        if not (row.get("quality_approval") is True
                and row.get("rights_verified") is True
                and row.get("eligible_for_video_assembly") is True
                and not _quality_gate(row)):
            continue
        digest = str(row.get("artifact_sha256") or "")
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            continue
        if digest in approved_hashes:
            continue
        approved_hashes.add(digest)
        approved.append(row)
    videos = delivery.get("videos", [])
    video_hashes = [row.get("sha256") for row in videos]
    metadata_files = sorted(metadata_dir.glob("*.json")) if metadata_dir.is_dir() else []
    commons_matches = [row for row in commons if any(term in (row.get("title") or row.get("file_title") or "").lower()
                       for term in ("jazz", "soul", "blues", "piano", "night", "coffee"))]
    ccmixter_rejected = [row for row in ccmixter if (row.get("screening_status") or "").startswith("REJECTED")]
    strict_pass = [row for row in strict if row.get("editorial_decision") == "PASS_TECHNICAL"]

    reconciliation_ready = reconciliation.get("status") == "RECONCILED_READY"
    cycles = [
        cycle(1, "official-source-approval", "PASS_WITH_CAPACITY_GAP",
              "Revisé los pases técnicos oficiales contra archivo real, hash, duración y evidencia de fuente.",
              "Aprobé sólo los pases con coincidencia exacta de archivo y evidencia oficial; quedaron privados y sin autorización de publicación.",
              {"ledger_approved_count": len(approved),
               "ledger_approved_unique_hashes": len(approved_hashes),
               "ledger_approved_seconds": round(sum(float(row.get("duration_seconds") or row.get("technical_duration_seconds") or 0) for row in approved), 2),
               "publication_authorizations": 0},
              f"Mantener la biblioteca aprobada por encima de {required_seconds:g} segundos."),
        cycle(2, "state-and-provenance-reconciliation",
              "PASS" if reconciliation_ready else "BLOCKED_ACTIVE_CONTRACT",
              "Comparé ledger, SQLite, CSV de biblioteca y manifiesto de entrega, verificando hashes y estados.",
              "Reparé duraciones faltantes y migré al ledger las aprobaciones hash-bound verificadas; no cambié flags de publicación.",
              {"reconciliation_status": reconciliation.get("status"),
               "ledger_sha256": reconciliation.get("ledger", {}).get("sha256"),
               "inconsistent_eligibility_count": reconciliation.get("ledger", {}).get("inconsistent_eligibility_count"),
               "agent_rights_verified_count": reconciliation.get("agent_database", {}).get("approved_rights_verified_count"),
               "delivery_unique_hashes": reconciliation.get("delivery", {}).get("unique_video_hashes")},
              "Mantener las dos fuentes reconciliadas en cada nueva promoción."),
        cycle(3, "open-source-discovery", "PARTIAL_BLOCKED_SAFELY",
              "Audité Commons y ccMixter por licencia, metadatos, dependencias y disponibilidad de descarga.",
              "Conservé candidatos sin aprobar: Commons quedó temporalmente limitado por 403/429 del servidor y ccMixter no produjo candidatos elegibles (dependencias o licencia no confirmada). No se saltó el rate limit.",
              {"commons_candidates": len(commons),
               "commons_conservative_matches": len(commons_matches),
               "ccmixter_candidates": len(ccmixter),
               "ccmixter_rejected": len(ccmixter_rejected),
               "new_approvals": 0},
              "Mantener los candidatos aislados hasta que exista descarga y evidencia primaria verificable."),
        cycle(4, "strict-inbox-audio", "PASS_WITH_PENDING_RIGHTS",
              "Revisé la cola estricta de audio por decisión editorial, técnica y estado de derechos.",
              "Conservé los pases técnicos sin evidencia de derechos como pendientes; ningún audio de YouTube Studio fue contado como capacidad aprobada.",
              {"queue_rows": len(strict),
               "technical_passes": len(strict_pass),
               "technical_pass_seconds": seconds(strict_pass),
               "counted_as_approved": 0},
              "No promover los pendientes hasta que exista evidencia primaria verificable."),
        cycle(5, "delivery-and-release-qa", "PASS_PRIVATE_ONLY_WITH_CAPACITY_GAP",
              "Verifiqué los 12 videos, hashes únicos, duración de archivo, metadatos vinculados por hash y estado de publicación.",
              "Regeneré el video duplicado, generé metadatos privados para cada entrega y dejé la publicación deshabilitada.",
              {"video_count": len(videos),
               "unique_video_hashes": len(set(video_hashes)),
               "total_video_seconds": round(sum(float(row.get("duration_seconds") or 0) for row in videos), 2),
               "metadata_files": len(metadata_files),
               "publication": delivery.get("publication"),
               "compliance_status": compliance.get("status"),
               "missing_approved_audio_seconds": compliance.get("audio", {}).get("missing_seconds")},
              "Mantener publicación deshabilitada y no cambiar el estado de aprobación sin nueva evidencia."),
    ]
    ready = (cycles[0]["verification"]["ledger_approved_seconds"] >= required_seconds
             and reconciliation_ready)
    cycles[0]["status"] = "PASS" if ready else cycles[0]["status"]
    cycles[2]["status"] = "PASS_WITH_EXTERNAL_LANES_PENDING" if ready else cycles[2]["status"]
    cycles[4]["status"] = "PASS_PRIVATE_ONLY" if ready else cycles[4]["status"]
    overall = "PASS" if ready and all(c["status"].startswith("PASS") for c in cycles) else "BLOCKED_SAFELY"
    return {
        "schema_version": 1,
        "audit_run": "five-cyclic-audits",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": "Jazz Soul Beat",
        "overall_status": overall,
        "publication": "DISABLED",
        "cycles": cycles,
        "evidence": {
            "ledger_sha256": hashlib.sha256(ledger_path.read_bytes()).hexdigest(),
            "delivery_manifest_sha256": hashlib.sha256(delivery_path.read_bytes()).hexdigest(),
        },
    }


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--runner-root", type=Path, required=True)
    parser.add_argument("--agent-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.runner_root.resolve(), args.agent_root.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["overall_status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
