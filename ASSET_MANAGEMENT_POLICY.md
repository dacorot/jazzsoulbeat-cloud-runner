# Jazz Soul Beat — Asset Management Policy

All agents must follow this policy. Search the hash-bound inventory before
creating assets, keep review and approved roots separate, and persist a report
after every mutation.

## Canonical roots

- `tracks/`: approved production audio and manifests.
- `tracks/review/`: unapproved audio only.
- `tracks/seasonal/<season>/`: approved seasonal audio.
- `assets/visual-agents/`: reusable images, scenes and motion sources.
- `output/<run-id>/`: one production run and its video, audio, thumbnail and manifests.
- `output/asset-inventory/`: global searchable inventory.
- `output/<domain>/`: reports and evidence for that domain.
- `data/agent.db`: derived index; manifests remain authoritative.
- Private Drive: runtime state, review media and evidence.
- GitHub: code, workflows, policies and lightweight manifests only.

## Required PDCA cycle

- Plan: identify the asset, owner, destination and acceptance criteria.
- Do: create or import it atomically inside a managed root.
- Check: verify hash, media properties, provenance, rights and duplicate status.
- Act: update the inventory, record the correction and quarantine failures.

No agent may use an unindexed asset for production. No agent may delete or move
an asset without a hash-bound migration report.
