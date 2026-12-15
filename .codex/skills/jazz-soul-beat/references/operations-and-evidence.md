# Operations, evidence and budget
- One orchestrator. Use the approved source hash, newest applicable directive and exact workflow action. The reviewed private-agent commit is pinned in one config; do not run legacy production entry points.
- Feedback Loop: persist checkpoints in the private state folder at phase transitions. Store structured failures and the adjustment in a separate JSONL record. Read the last three entries before a retry. Maximum two retries per failed phase per immutable manifest; don't retry ambiguous external writes.
- Agent Evals: a report binds the scope, input manifest and exact output bytes. Unknown or incomplete means blocked. Objective checks do not substitute for signed-off perceptual evidence.
- Guardrails: fail closed for missing individual scope, custody, rights, quota or private YouTube visibility. No writes to originals, credentials in logs, media tests or public persistence.
- Skill Enforcement: unit and static CI reject visibility changes, unapproved inputs, unpinned checkouts, unchecked render evidence and runaway retries. No claim of end-to-end production from code-only tests.
- Read-only observation and editorial category profiles do not become subagents, dispatchers or durable writers. Preserve this separation when restoring future full-length phases.
