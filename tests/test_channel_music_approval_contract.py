import json
from pathlib import Path


def test_routine_music_approval_is_automatic_and_strictly_better_than_baseline():
    path = Path(__file__).resolve().parents[1] / "config/channel_agents.json"
    policy = json.loads(path.read_text(encoding="utf-8"))["music_policy"]
    assert policy["human_listening_required"] is False
    assert policy["automatic_quality_evaluation_required"] is True
    assert policy["quality_comparison"] == "strictly_better_than_moonlit_coffeehouse"
