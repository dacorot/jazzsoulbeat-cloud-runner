from pathlib import Path
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class LiveReadinessWorkflowTests(unittest.TestCase):
    def test_live_cron_is_a_planner_not_a_broadcast_executor(self):
        workflow = yaml.safe_load(
            (ROOT / ".github/workflows/live-readiness.yml").read_text()
        )
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        job = workflow["jobs"]["plan"]
        scripts = "\n".join(step.get("run", "") for step in job["steps"])
        self.assertIn("python main.py live-readiness", scripts)
        self.assertIn("python main.py drive-push-live-plan", scripts)
        self.assertIn("Planner success does not verify", scripts)
        for forbidden in (
            "liveBroadcasts().insert", "liveBroadcasts().bind",
            "liveBroadcasts().transition", "liveStreams().insert",
            "ffmpeg", "rtmp://", "rtmps://", "stream_key",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, scripts)
        checkouts = [
            step["with"] for step in job["steps"]
            if step.get("with", {}).get("repository") == "dacorot/jazzsoulbeat-agent"
        ]
        self.assertEqual(len(checkouts), 1)
        self.assertEqual(checkouts[0]["ref"], "fix/real-music-and-cinematic-motion")
        self.assertIs(checkouts[0]["persist-credentials"], False)


if __name__ == "__main__":
    unittest.main()
