"""Static safety checks for production and YouTube release workflows."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def read(name):
    return (WORKFLOWS / name).read_text(encoding="utf-8")


def require(condition, message):
    if not condition:
        raise SystemExit("RELEASE_WORKFLOW_SAFETY_FAIL: " + message)


def before(source, first, later, message):
    a, b = source.find(first), source.find(later)
    require(a >= 0 and b >= 0 and a < b, message)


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
    require("SELECT duration FROM tracks WHERE approved=1 AND rights_verified=1" in first_review,
            "first_review_video_missing_approved_rights_library_gate")
    require("usable >= 7200" in first_review and "No automatic build until the approved" in first_review,
            "first_review_video_missing_two_hour_fail_closed_gate")
    require("DRIVE_TOKEN_JSON" in first_review and "drive-push" in first_review,
            "first_review_video_missing_private_drive_custody")
    require("No YouTube upload is performed automatically" in first_review,
            "first_review_video_must_keep_youtube_private")

    approved_review = read("build-approved-video-review.yml")
    require("audio_request_id" in approved_review and "approved audio request" in approved_review.lower(),
            "approved_review_video_missing_audio_approval_contract")
    require("build_video_review.py" in approved_review and "DRIVE_TOKEN_JSON" in approved_review,
            "approved_review_video_missing_private_custody_path")
    require("no youtube upload or public publication was attempted" in approved_review.lower(),
            "approved_review_video_must_keep_publication_closed")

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

    producer = read("music-producer.yml")
    require("\n  schedule:\n" not in producer,
            "original_music_producer_must_not_run_on_unattended_schedule")

    dev_supervisor = read("development-agents-supervisor.yml")
    require("test_multi_scene_video" not in dev_supervisor and
            'tests: "tests"' not in dev_supervisor,
            "development_supervisor_must_not_run_synthetic_video_or_full_suite")
    readiness = read("agent-readiness.yml")
    require("--ignore=tests/test_music_audio_qc.py" in readiness and
            "--ignore=tests/test_visual_motion_agent.py" in readiness,
            "agent_readiness_must_exclude_synthetic_audio_and_video_tests")

    print("RELEASE_WORKFLOW_SAFETY_PASS")
    print("Private render, stale upload recovery and public scheduling remain fail-closed.")
    print("Unattended original-music generation schedule is disabled.")


if __name__ == "__main__":
    main()
