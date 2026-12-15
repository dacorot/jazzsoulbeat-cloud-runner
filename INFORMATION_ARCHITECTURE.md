# Jazz Soul Beat — Information Architecture

The project uses GitHub for code and workflows, private Drive for runtime state
and evidence, and YouTube as the canonical channel state. Active manifests are
the only production capacity; candidates and seasonal packages are reported
separately until hash-bound rights and creative gates pass.

## Music lifecycle

DISCOVERED -> DOWNLOADED_FOR_REVIEW -> RIGHTS_PENDING -> CREATIVE_PENDING -> APPROVED_PENDING_IMPORT -> ACTIVE_APPROVED -> USED_IN_PRODUCTION -> QUARANTINED -> RETIRED

## Managed roots

- `tracks/`: active production manifests and imported approved audio.
- `tracks/review/`: downloaded candidates, never production-ready by location alone.
- `tracks/seasonal/<season>/`: approved seasonal manifests.
- `output/`: reports, plans, evidence and hash-bound artifacts.
- `data/agent.db`: derived runtime index, rebuildable from manifests.
- `assets/visual-agents/`: visual source library and provenance.

## Non-negotiable rules

- Candidates are never counted as approved capacity.
- Ambiguous rights evidence is rejected automatically.
- Public YouTube changes require the corresponding approval manifest.
- Deletion is never automatic.
- Every workflow persists an idempotent private report.
- Every cycle records Plan, Do, Check and Act evidence.

## Capacity reports

Reports must separate active approved tracks, approved-but-not-imported tracks,
seasonal tracks by season, rights-pending candidates, quarantined items and
rejected items with reasons.
