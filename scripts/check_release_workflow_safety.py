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
    require("Evaluate bounded first-party admission gate" in private,
            "private_cloud_agent_missing_bounded_first_party_gate")
    require("first_party_music_gate.py" in private and
            "config/first_party_production_manifest.json" in private,
            "private_cloud_agent_first_party_gate_contract_missing")
    before(private, "Evaluate bounded first-party admission gate",
           "Restore bounded first-party manifest and validate state",
           "private_cloud_agent_first_party_gate_must_precede_restore")
    require("agent_ref:" not in private and "AGENT_REF:" not in private,
            "private_cloud_agent_must_not_accept_arbitrary_agent_ref")
    require("fe77613c46071d64afcdab45463876ea8c09e0a6" in private,
            "private_cloud_agent_must_pin_cloud_validated_agent_revision")
    require("drive-pull-library" not in private and "python main.py scan" not in private,
            "private_cloud_agent_must_not_restore_or_scan_unbounded_library")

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
