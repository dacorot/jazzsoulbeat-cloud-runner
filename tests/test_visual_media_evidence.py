import json
import subprocess
from unittest.mock import patch

import pytest

from scripts.visual_media_evidence import file_digest, media_evidence, probe_video


def test_probe_reads_actual_stream_without_shell():
    payload = {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}],
               "format": {"duration": "20"}}
    completed = subprocess.CompletedProcess([], 0, stdout=json.dumps(payload))
    with patch("scripts.visual_media_evidence.subprocess.run", return_value=completed) as run:
        assert probe_video("fixture.mp4")["duration_seconds"] == 20
    assert run.call_args.kwargs.get("shell", False) is False
    assert run.call_args.kwargs["timeout"] == 30


@pytest.mark.parametrize("duration", ["NaN", "Infinity", "-1", "0"])
def test_invalid_duration_is_not_media_evidence(duration):
    payload = {"streams": [{"codec_type": "video", "width": 1920, "height": 1080}],
               "format": {"duration": duration}}
    completed = subprocess.CompletedProcess([], 0, stdout=json.dumps(payload))
    with patch("scripts.visual_media_evidence.subprocess.run", return_value=completed), \
            pytest.raises(ValueError):
        probe_video("fixture.mp4")


def test_symlink_cannot_substitute_evidence(tmp_path):
    target = tmp_path / "fixture"
    target.write_bytes(b"fixture")
    linked = tmp_path / "link"
    linked.symlink_to(target)
    with pytest.raises(ValueError):
        file_digest(linked)
    assert "video_missing_or_empty" in media_evidence(linked, "a" * 64)[1]


def test_probe_unavailable_fails_closed(tmp_path):
    video = tmp_path / "fixture.mp4"
    video.write_bytes(b"fixture")
    with patch("scripts.visual_media_evidence.probe_video", side_effect=FileNotFoundError):
        _, failures = media_evidence(video, file_digest(video))
    assert "video_probe_failed" in failures
