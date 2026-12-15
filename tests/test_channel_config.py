import json
import unittest
from pathlib import Path

from scripts.music_briefs import BRIEFS


class ChannelConfigTests(unittest.TestCase):
    def test_config_has_one_canonical_five_category_taxonomy(self):
        config = json.loads((Path(__file__).parents[1] / "config" / "channel_agents.json").read_text())
        ids = [entry["id"] for entry in config["editorial_categories"]]
        self.assertEqual(ids, list(BRIEFS))
        self.assertEqual(len(ids), 5)
        self.assertEqual(config["legacy_agents"]["status"], "legacy_only")


if __name__ == "__main__":
    unittest.main()
