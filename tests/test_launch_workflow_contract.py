from pathlib import Path


def test_first_video_workflow_uses_launch_scope_not_final_batch_scope():
    root = Path(__file__).resolve().parents[1]
    text = (root / ".github/workflows/build-first-review-video.yml").read_text(encoding="utf-8")
    assert 'contract["launch_private_video"]' in text
    assert "minimum_scenes=1" in text
    assert 'JSB_REQUIRE_MULTI_SCENE: "0"' in text
    assert 'visual["scene_count"] >= 1' in text
    assert 'visual["scene_count"] >= 8' not in text
    assert "500 approved songs" not in text
    assert "minimum_unique_tracks = int(contract[\"audio\"]" not in text
