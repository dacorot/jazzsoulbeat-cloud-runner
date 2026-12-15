# Jazz Soul Beat — audit 2026-11-15

## Current assessment

- The two Stable Audio 3 masters have creative approval and recorded rights review under the activated Community License. They are eligible as audio sources, but no video or YouTube approval exists.
- No complete 2–3 hour video has been approved.
- The current visual bottleneck is not encoding. It is depth-correct animation and creative quality.
- The procedural rain overlay on `cafe-library-rain-v1.png` is rejected as a production method because it cannot reliably preserve occlusion around the piano and interior furniture.
- `cafe-rain-integrated-v1.png` is the current alternative source-image experiment: rain is integrated behind a large window and the piano is separated from the weather by composition. It is not approved yet.

## Structural findings

- The cloud runner has 17 production scripts and 16 test modules, with approval, rights, rendering, persistence, and planning responsibilities separated reasonably well.
- The local working copy has no Git metadata. It is therefore not currently a version-controlled checkout; changes must be synchronized deliberately with the canonical GitHub repository before relying on history or pull requests.
- The local `.venv` and generated masters/review videos account for most of the approximately 490 MB footprint. A `.gitignore` now prevents local environments, runtime state, and generated media from entering source control.
- Review artifacts are numerous because rejected iterations are preserved for auditability. They are retained, but workflows now have a preferred clean source candidate and review manifests remain hash-bound.
- `AUDITION_INDEX.json` and `STABLE_AUDIO3_RIGHTS_REVIEW.json` were stale relative to the approval ledger; both were synchronized to the recorded rights-review state.

## Next production architecture

1. Generate or select an image where rain is naturally behind a clearly separated window.
2. Validate composition before adding any motion.
3. Prefer a separate glass/rain layer or a true alpha/mask compositor. Never use a full-frame particle overlay.
4. Add localized steam, coffee-surface motion, and light/reflection changes as independent layers.
5. Render a short review, inspect occlusion boundaries and loop transitions, then request human approval.
6. Only after visual approval build the 2–3 hour QHD master and request the separate private YouTube upload approval.

## Verification

The cloud runner suite passes 65 tests after the audit changes. Technical success does not constitute creative approval.
