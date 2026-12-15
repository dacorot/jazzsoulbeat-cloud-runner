from pathlib import Path


def test_audio_and_video_builders_use_no_overwrite_mode():
    audio = (Path(__file__).resolve().parents[1] / "scripts/audio_mix.py").read_text(encoding="utf-8")
    video = (Path(__file__).resolve().parents[1] / "scripts/build_two_videos.py").read_text(encoding="utf-8")
    assert '"-n"' in audio
    assert "audio_output_exists_no_overwrite" in audio
    assert '"-y"' not in audio
    assert video.count('"-n"') == 2
    assert '"-y"' not in video
    assert "render_output_exists_no_overwrite" in video
    assert "two-video-delivery-{RUN_ID or 'unbound'}" in video
