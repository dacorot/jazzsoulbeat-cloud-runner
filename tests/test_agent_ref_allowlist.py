import json
from pathlib import Path


def test_allowlist_contains_only_the_observed_agent_head():
    path = Path(__file__).resolve().parents[1] / "config/agent_ref_allowlist.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    assert value["repository"] == "dacorot/jazzsoulbeat-agent"
    assert value["allowed_commits"] == ["50fad712b4801860a42c639b1555de710f298da4"]
    assert value["cloud_validated_commits"] == []
