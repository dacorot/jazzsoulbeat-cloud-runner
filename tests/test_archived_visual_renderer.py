"""No image/video generation: verify archived entrypoint and command construction."""
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import render_video_b_visual as legacy


def test_archived_cli_stops_before_opening_timeline_or_rendering(tmp_path):
    with patch("sys.argv", ["renderer", "--root", str(tmp_path)]), \
            patch.object(legacy, "scene_png") as raster, \
            patch.object(legacy, "run") as run, \
            pytest.raises(SystemExit) as error:
        legacy.main()
    assert error.value.code == 2
    raster.assert_not_called()
    run.assert_not_called()
    assert not (tmp_path / "output").exists()


def test_helper_never_moves_camera_even_if_imported_directly(tmp_path):
    (tmp_path / "block-01-fixture.svg").write_text("not an image: glob fixture only")
    with patch.object(legacy, "scene_png"), patch.object(legacy, "run") as run:
        legacy.render_block([1, 1, 1, 0, 44100 * 20], [0], tmp_path, tmp_path)
    command = run.call_args.args[0]
    filters = command[command.index("-vf") + 1]
    assert "sin(" not in filters
    assert "zoompan" not in filters
    assert "crop=" not in filters
    assert "pad=1280:720" in filters
