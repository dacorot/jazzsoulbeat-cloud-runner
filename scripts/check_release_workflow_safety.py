"""Static safety checks for production, media-generation and Drive workflows."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

# These workflows are intentionally fail-closed until policy and rights gates
# are explicitly changed. Keep this list in sync with the policy review.
BLOCKED_MEDIA_WORKFLOWS = (
    "music-producer.yml",
    "original-music-library-batch.yml",
    "visual-production-batch.yml",
    "continuous-visual-library.yml",
    "build-first-video-review-clip.yml",
    "inspect-ketsa-reference-frames.yml",
    "qa-original-integration.yml",
    "persist-qa-r1-original.yml",
    "validate-agent-pr10.yml",
    "refresh-incompetech-first-video-rights.yml",
    "audit-openlofi-rights.yml",
    "copyright-weekly-audit.yml",
    "audit-approved-visual-references.yml",
    "create-reference-folders.yml",
    "remove-public-workflow-artifacts.yml",
    "development-agents-supervisor.yml",
    "continuous-development-supervisor.yml",
)


def read(name):
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        raise SystemExit("RELEASE_WORKFLOW_SAFETY_FAIL: " + message)


def before(source, first, later, message):
    a, b = source.find(first), source.find(later)
    require(a >= 0 and b >= 0 and a < b, message)


def check_blocked_media_workflow(name):
    source = read(name)
    require("workflow_dispatch:" in source, f"{name}_must_be_manual_only")
    require("\n  schedule:" not in source, f"{name}_must_not_be_scheduled")
    require("jobs:\n  blocked:" in source, f"{name}_must_have_blocked_job")
    require("::error::" in source and "exit 1" in source,
            f"{name}_must_fail_closed")
    forbidden = (
        "actions/checkout",
        "actions/upload-artifact",
        "actions: write",
        "DRIVE_TOKEN_JSON",
        "YOUTUBE_TOKEN_JSON",
        "googleapiclient",
        "drive-pull",
        "drive-push",
        "ffmpeg",
        "ffprobe",
        "gradio_client",
        "ACE_STEP_SPACE",
        "HF_TOKEN",
        "CLOUDFLARE_API_TOKEN",
        "curl ",
        "wget ",
        "python main.py",
        "pip install",
    )
    for token in forbidden:
        require(token not in source, f"{name}_contains_forbidden_operation:{token}")


def main():
    private = read("private-cloud-agent.yml")
    require("Block unbounded production until a rights-approved subset exists" in private,
            "private_cloud_agent_missing_rights_hard_stop")
    before(private, "Block unbounded production until a rights-approved subset exists",
           "Restore production library and validate state",
           "private_cloud_agent_rights_gate_must_precede_drive_restore")
    require("agent_ref:" not in private and "AGENT_REF:" not in private,
            "private_cloud_agent_must_not_accept_arbitrary_agent_ref")
    require("fe879eadcd787015220673ecde4cc1a6909b1c83" in private,
            "private_cloud_agent_must_pin_protected_agent_revision")

    first_review = read("build-first-review-video.yml")
    before(first_review, "Fail closed — production evidence verifier is not integrated",
           "Check out private agent branch", "first_review_video_must_stop_before_private_checkout")

    approved_review = read("build-approved-video-review.yml")
    before(approved_review, "Fail closed — production evidence verifier is not integrated",
           "Checkout private agent", "approved_review_video_must_stop_before_private_checkout")

    autofix = read("private-agent-autofix.yml")
    require("workflow_run:" not in autofix and "AUTOFIX_TOKEN" not in autofix and
            "jobs:\n  blocked:" in autofix,
            "legacy_private_agent_autofix_must_be_disabled_until_governed")

    retry = read("retry-private-youtube-upload.yml")
    require("  push:" not in retry and "jobs:\n  blocked:" in retry,
            "stale_private_upload_retry_must_be_manual_and_blocked")
    require("private-auto-" not in retry and "YOUTUBE_TOKEN_JSON" not in retry,
            "stale_private_upload_retry_must_not_contact_youtube")

    public_schedule = read("schedule-approved-youtube-publication.yml")
    before(public_schedule, "Fail closed — Telegram approval verifier is not integrated",
           "Restore hash-bound approval state",
           "public_schedule_must_stop_before_drive_or_youtube")
    require("agent_ref:" not in public_schedule and "AGENT_REF" not in public_schedule,
            "public_schedule_must_not_accept_arbitrary_agent_revision")

    dev_supervisor = read("development-agents-supervisor.yml")
    require("test_multi_scene_video" not in dev_supervisor and
            'tests: "tests"' not in dev_supervisor,
            "development_supervisor_must_not_run_synthetic_video_or_full_suite")
    readiness = read("agent-readiness.yml")
    require("--ignore=tests/test_music_audio_qc.py" in readiness and
            "--ignore=tests/test_visual_motion_agent.py" in readiness,
            "agent_readiness_must_exclude_synthetic_audio_and_video_tests")


    preflight = read("private-agent-preflight.yml")
    expected_agent_sha = "eaef4d3b4a496cfaa0d91ef07a395eb8f28cd772"
    require(f"agent_ref: {expected_agent_sha}" in preflight and
            "fix/real-music-and-cinematic-motion" not in preflight,
            "private_preflight_must_pin_reviewed_agent_master_sha")

    reusable = read("reusable-private-agent.yml")
    before(reusable, "Validate private agent repository and immutable preflight SHA",
           "Check out private agent",
           "reusable_preflight_must_validate_repository_and_sha_before_checkout")
    require("expected_repository=\"dacorot/jazzsoulbeat-agent\"" in reusable and
            f'expected_sha="{expected_agent_sha}"' in reusable,
            "reusable_preflight_must_allow_only_pinned_private_agent_sha")
    require('excluded = {"test_backgrounds", "test_original_music", "test_scene_factory"}' in reusable,
            "reusable_preflight_must_exclude_all_media_generating_test_modules")
    require("TextTestRunner(stream=stream, verbosity=0)" in reusable and
            "actions/upload-artifact" not in reusable,
            "reusable_preflight_must_not_expose_private_test_logs_as_public_artifacts")
    reusable_lines = reusable.splitlines()
    for command, target in (
        ("drive-pull-state", "drive-restore.log"),
        ("drive-push-state", "drive-persist.log"),
        ("drive-status", "drive-status.log"),
        ("performance-report", "kpi-1d.log"),
        ("pdca-do", "pdca-do.log"),
        ("pdca-check", "pdca-check.log"),
    ):
        require(any(command in line and f"> output/preflight/{target}" in line
                    for line in reusable_lines),
                f"reusable_preflight_must_redact_private_command_output:{command}")

    for workflow in BLOCKED_MEDIA_WORKFLOWS:
        check_blocked_media_workflow(workflow)

    print("RELEASE_WORKFLOW_SAFETY_PASS")
    print("Private render, stale upload recovery and public scheduling remain fail-closed.")
    print(f"Verified {len(BLOCKED_MEDIA_WORKFLOWS)} blocked media/Drive workflows: no checkout, Drive, provider, media or artifact operation.")
    print("Unattended original-music generation schedule is disabled.")


if __name__ == "__main__":
    main()
