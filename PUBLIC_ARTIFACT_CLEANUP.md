# Public workflow artifact cleanup — PAUSED

> **Current status: BLOCKED.** No blanket deletion of GitHub Actions artifacts is authorized.

The historical workflow attempted to enumerate and delete **every** Actions artifact in the public controller repository. That scope is too broad: artifacts may contain useful QA evidence, validation outputs, provenance records or unrelated project data. The previous cleanup runs failed before any verified inventory was produced; do not infer that the repository is clean.

## Required safe procedure

1. Run a read-only inventory only: artifact ID, name, workflow/run ID, creation/expiry, size, digest, and visibility/access.
2. Classify each artifact by owner, content type, privacy and retention need.
3. Identify only exact artifacts proven to contain private media or otherwise unauthorized data.
4. Preserve run logs and all unrelated artifacts.
5. Require an explicit, narrowly scoped deletion allowlist and review before any DELETE operation.
6. Verify the exact allowlist was processed and record each result.

Until those steps and approvals exist, `.github/workflows/remove-public-workflow-artifacts.yml` must remain fail-closed. This document does not authorize deletion or a Drive transfer.
