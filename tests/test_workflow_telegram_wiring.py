from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class TelegramWorkflowWiringTests(unittest.TestCase):
    WORKFLOWS = (
        ROOT / ".github/workflows/music-producer-diffrhythm2.yml",
        ROOT / ".github/workflows/music-producer-stable-audio3.yml",
        ROOT / ".github/workflows/music-review-package.yml",
    )

    def test_audio_audition_workflows_never_route_music_to_human_telegram_approval(self):
        for path in self.WORKFLOWS:
            text = path.read_text(encoding="utf-8")
            self.assertIn("id: create_request", text, path.name)
            self.assertIn("review_request.json", text, path.name)
            self.assertIn("PENDING_AUTOMATIC_QUALITY_EVALUATION", text, path.name)
            self.assertNotIn("telegram_approval.py notify", text, path.name)
            self.assertNotIn("TELEGRAM_CONFIGURED", text, path.name)
            self.assertIn('ledger["requests"][output["request_id"]]', text, path.name)


if __name__ == "__main__":
    unittest.main()
