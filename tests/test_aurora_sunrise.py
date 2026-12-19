"""The sunrise disc stays visible inside the editor's cropped preview."""

import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import App
from swirui.platforms import NullPlatformBackend
from swirui.rendering import Point

EXAMPLE = Path(__file__).parents[1] / "examples" / "aurora_theme_editor.py"


@pytest.fixture
def editor(monkeypatch):
    def artwork(_data, *, width, height):
        return Mock(width=width, height=height)

    monkeypatch.setattr("swirui.media.decode_image", artwork)
    cls = runpy.run_path(str(EXAMPLE))["Aurora"]
    app = App(platform_backend=NullPlatformBackend())
    try:
        yield cls(app, app.renderer)
    finally:
        app.stop()


def _assert_visible_sun(editor):
    assert editor.backdrop == "Świt"
    image = next(n for n in editor.window.scene.walk() if n.key == f"{editor.sky.key}:image")
    bounds = image.bounds
    preview = editor.preview.bounds
    scale = bounds.width / 900
    assert bounds.height == pytest.approx(800 * scale)
    assert scale == pytest.approx(max(preview.width / 900, preview.height / 800))
    # The SVG draws the disc at (615, 155) with radius 35.
    x, y, radius = bounds.x + 615 * scale, bounds.y + 155 * scale, 35 * scale
    assert preview.x <= x - radius < x + radius <= preview.right
    assert editor.open_button.bounds.bottom < y - radius < y + radius <= preview.bottom


@pytest.mark.parametrize("size", [(1920, 700), (650, 1080), (1366, 650), (928, 444)])
def test_sunrise_avoids_the_edges_and_toolbar_when_selected_after_resize(editor, size):
    editor.window.resize(*size)
    editor.background_button.emit("click")
    _assert_visible_sun(editor)


def test_sunrise_reframes_on_resize_and_leaves_other_backgrounds_centered(editor):
    center = Point(0.5, 0.5)
    editor.background_button.emit("click")
    assert editor.sky.image_position == center
    for size in ((650, 1080), (1920, 700), (1110, 706)):
        editor.window.resize(*size)
        _assert_visible_sun(editor)
    assert editor.sky.image_position == center
    editor.window.resize(1920, 700)
    for name in ("Pryzmat", "Zorza"):
        editor.background_button.emit("click")
        assert editor.backdrop == name and editor.sky.image_position == center
    editor.background_button.emit("click")
    _assert_visible_sun(editor)
