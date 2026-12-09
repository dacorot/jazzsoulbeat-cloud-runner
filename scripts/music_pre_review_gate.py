#!/usr/bin/env python3
"""Second automated gate before the musical evaluation of an original candidate.

The gate only proves that a candidate is technically sound and that nothing
about it has been approved: rights stay unverified, creative approval stays
false, video eligibility stays false and publication stays disabled.

It does not decide the musical merit. The next gate is the agent's musical
evaluation, which runs while the project is developed; the human listening
belongs to publication and delivery and is never replaced by this gate.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

REQUIRED_GENRES = {"jazz", "soul", "lofi"}

# The producer state names the gate that comes next. The legacy state stays
# valid so the candidates already persisted in private custody remain
# auditable; the canonical definition lives in `scripts/music_audio_qc.py`.
PENDING_STATES = {
    "generated_audio_pending_agent_evaluation",
    "generated_audio_needs_human_review",
}
PENDING_VERDICTS = {
    "PENDING_AGENT_MUSICAL_EVALUATION",
    "PENDING_HUMAN_LISTENING",
}

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--technical-qa", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    errors = []
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        technical = json.loads(args.technical_qa.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        errors.append(f"cannot_read_gate_inputs:{exc}")
        report, technical = {}, {}

    if technical.get("status") != "PASS_TECHNICAL_AUDIO_ONLY":
        errors.append("technical_gate_not_passed")
    if report.get("status") not in PENDING_STATES:
        errors.append("producer_status_not_pending_evaluation")
    if report.get("quality_gate") != "MUST_IMPROVE_APPROVED_BASELINE":
        errors.append("improvement_over_baseline_not_required")
    if report.get("baseline_reference") != "Moonlit Coffeehouse / run 45646476397":
        errors.append("baseline_reference_missing")
    if report.get("editorial_verdict") not in PENDING_VERDICTS:
        errors.append("editorial_evaluation_not_pending")
    if report.get("creative_approval") is not False:
        errors.append("creative_approval_must_remain_false")
    if report.get("rights_verified") is not False:
        errors.append("rights_must_remain_unverified")
    if report.get("eligible_for_video_assembly") is not False:
        errors.append("video_eligibility_must_remain_false")
    if report.get("publication_status") != "NOT_PUBLISHED":
        errors.append("publication_must_remain_disabled")
    if report.get("genre") not in REQUIRED_GENRES:
        errors.append("unsupported_or_missing_genre")
    if not str(report.get("genre_signature") or "").strip():
        errors.append("genre_signature_missing")
    if report.get("genre_authenticity_status") not in PENDING_VERDICTS:
        errors.append("genre_authenticity_must_remain_pending_evaluation")

    outcome = {
        "status": "PASS_SECOND_AUTOMATED_GATE" if not errors else "BLOCKED_PRE_EVALUATION_GATE",
        "checks": [
            "technical_audio_gate_passed",
            "improvement_over_baseline_declared_for_evaluation",
            "rights_and_publication_safety_lock",
            "genre_and_review_state_validated",
            "genre_authenticity_not_automatically_certified",
        ],
        "errors": errors,
        "agent_evaluation_required": True,
        "human_review_required": True,
        "human_review_stage": "PUBLICATION_AND_DELIVERY",
        "creative_approval": False,
        "rights_verified": False,
        "eligible_for_video_assembly": False,
        "verified_by": "music_pre_review_gate",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(outcome, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(outcome, ensure_ascii=False))
    return 0 if not errors else 1

if __name__ == "__main__":
    raise SystemExit(main())
