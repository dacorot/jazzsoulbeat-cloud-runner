from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1] / "scripts/build_two_videos.py"


def test_longform_builder_loops_visual_inputs_only():
    text = SOURCE.read_text(encoding="utf-8")
    # The two loop flags belong to scene/effect inputs; audio is a finite input
    # passed directly to FFmpeg and must never be padded to reach the target.
    assert text.count('"-stream_loop"') == 2
    assert '"-i", str(audio), "-t", str(length)' in text
    assert "not_enough_non_repeating_approved_audio" in text
    assert "cross_video_track_repetition" in text
    assert "has_separate_rights_evidence(row)" in text
    assert 'row.get("rights_verified") is True' in text
    assert "minimum_unique_tracks" in text
    assert "minimum_approved_seconds" in text
    assert "urgent_milestone_minimum_unique_audio_seconds" in text
    assert "urgent milestone audio capacity is not demonstrated" in text
    assert "library_wave_minimum_approved_seconds" in text
    assert "seen_track_hashes" in text
    assert "artifact_sha256" in text
    assert "hashlib.sha256(path.read_bytes()).hexdigest()" in text
    assert "minimum_scenes_per_video" in text
    assert "len(digest) != 64" in text
    assert "urgent milestone audio capacity is not demonstrated" in text
    assert "GITHUB_RUN_ID" in text
    assert "cloud GITHUB_RUN_ID is required for production" in text
    assert "validate_visual_selection" in text
    assert "visual-evaluation-dir" in text
