from pathlib import Path
import re


WORKFLOWS = Path(".github/workflows")
MAIN_ONLY_PUSH = {
    "autonomous-project-watchdog.yml",
    "production-watchdog.yml",
    "development-agents-supervisor.yml",
    "continuous-development-supervisor.yml",
    "discover-music-candidates.yml",
}
BLOCKED_MEDIA_OR_DESTRUCTIVE = {
    "continuous-visual-library.yml",
    "visual-production-batch.yml",
    "music-producer.yml",
    "music-producer-stable-audio3.yml",
    "qa-original-integration.yml",
    "qa-real-original-audition.yml",
    "remove-public-workflow-artifacts.yml",
    "persist-qa-r1-original.yml",
    "build-first-video-review-clip.yml",
    "original-music-library-batch.yml",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> int:
    workflows = sorted(WORKFLOWS.glob("*.yml"))
    for path in workflows:
        content = path.read_text(encoding="utf-8")
        require(
            "python main.py drive-status" not in content,
            f"public_drive_status_command_found:{path.as_posix()}",
        )

    for name in sorted(MAIN_ONLY_PUSH):
        path = WORKFLOWS / name
        content = path.read_text(encoding="utf-8")
        match = re.search(r"(?ms)^  push:\n(.*?)(?=^  [a-zA-Z_]+:|^permissions:)", content)
        require(match is not None, f"main_only_push_trigger_missing:{name}")
        require("branches: [main]" in match.group(1), f"unscoped_side_effecting_push:{name}")

    for name in sorted(BLOCKED_MEDIA_OR_DESTRUCTIVE):
        path = WORKFLOWS / name
        content = path.read_text(encoding="utf-8")
        require("  workflow_dispatch:" in content, f"blocked_workflow_manual_marker_missing:{name}")
        require("jobs:\n  blocked:" in content, f"workflow_not_fail_closed:{name}")
        require("  schedule:" not in content, f"blocked_workflow_still_scheduled:{name}")
        require("  push:" not in content, f"blocked_workflow_still_push_triggered:{name}")
        require("  workflow_run:" not in content, f"blocked_workflow_still_workflow_run_triggered:{name}")

    print(f"PASS: {len(workflows)} public workflow files contain no broad drive-status command.")
    print(f"PASS: {len(MAIN_ONLY_PUSH)} side-effecting push triggers are restricted to main.")
    print(f"PASS: {len(BLOCKED_MEDIA_OR_DESTRUCTIVE)} prohibited media/destructive workflows fail closed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
