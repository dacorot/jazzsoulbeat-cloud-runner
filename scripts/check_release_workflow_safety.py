"""Static safety checks for the metadata-only first-party preflight."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def require(condition, message):
    if not condition:
        raise SystemExit("RELEASE_WORKFLOW_SAFETY_FAIL: " + message)


def main():
    private = (WORKFLOWS / "private-cloud-agent.yml").read_text(encoding="utf-8")
    require("bounded-first-party-preflight" in private,
            "private_cloud_agent_missing_bounded_preflight")
    require("Run Agent gate tests in cloud" in private and
            "test_first_party_music_gate.py" in private and
            "test_first_party_production_gate_runtime.py" in private,
            "private_cloud_agent_missing_behavioral_gate_tests")
    require("Evaluate actual bounded manifest and baseline" in private and
            "first_party_music_gate.py" in private,
            "private_cloud_agent_missing_runtime_gate")
    require("0fe8dc742d50754e25d2f9121bdf0bcc13889918" in private,
            "private_cloud_agent_must_pin_latest_validated_agent")
    forbidden = (
        "DRIVE_TOKEN_JSON", "drive-pull-library", "drive-pull-growth-batch",
        "drive-push-library", "drive-push-visual-assets", "drive-push-production",
        "library-status", "content-catalog", "data/agent.db", "promote-library",
        "main.py make", "YOUTUBE_TOKEN_JSON", "CLOUDFLARE_API_TOKEN",
        "youtube_upload.py", "workflow_run:",
    )
    for token in forbidden:
        require(token not in private, "private_cloud_agent_forbidden_side_effect:" + token)
    require("BLOCKED_NO_FIRST_PARTY_MANIFEST" in private and "exit 2" in private,
            "private_cloud_agent_must_fail_closed_without_manifest")

    for name, marker in (
        ("build-first-review-video.yml", "Fail closed — production evidence verifier is not integrated"),
        ("build-approved-video-review.yml", "Fail closed — production evidence verifier is not integrated"),
        ("schedule-approved-youtube-publication.yml", "Fail closed — Telegram approval verifier is not integrated"),
    ):
        content = (WORKFLOWS / name).read_text(encoding="utf-8")
        require(marker in content, name + "_must_remain_fail_closed")

    producer = (WORKFLOWS / "music-producer.yml").read_text(encoding="utf-8")
    require("\n  schedule:\n" not in producer,
            "original_music_producer_must_not_run_on_unattended_schedule")
    print("RELEASE_WORKFLOW_SAFETY_PASS")
    print("Only metadata-only first-party preflight is present; production/publication remain disabled.")


if __name__ == "__main__":
    main()
