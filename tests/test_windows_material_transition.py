"""Check that the last acrylic overlay does not flash on a dark backdrop."""

import sys
from dataclasses import replace

import pytest

import swirui as ui
from swirui.animation import linear
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows GPU readback required")
def test_acrylic_light_fades_before_the_last_frame(monkeypatch):
    style = ui.SurfaceStyle(kind="acrylic", grain_samples=0)
    start = replace(ui.FUTURE_DARK, surface_style=style)
    end = replace(start, surface_style=replace(style, kind="glass"))
    panel = ui.Panel(bounds=Rect(0, 0, 420, 200), theme=start)
    panel.add(ui.ThemeSurface(bounds=Rect(60, 30, 300, 140)))
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer()
    app = ui.App(platform_backend=backend, renderer=renderer)
    window = app.add_window(ui.Window(width=420, height=200, min_height=100))
    ui.mount(window, panel)
    samples = []

    def capture(theme):
        panel.theme = theme
        renderer.render(window, panel)
        width, height, rgba = context.read_scene_rgba()
        index = 4 * (width * (height // 2) + width // 2)
        samples.append(tuple(rgba[index:index + 3]))

    try:
        app.start()
        context = renderer._contexts[window.native_handle.value]
        transition = ui.ThemeTransition(start, end, 1, capture, easing=linear).start()
        transition.advance(.999)
        transition.advance(.001)
        acrylic, almost, glass = samples
        assert max(acrylic[i] - glass[i] for i in range(3)) > 5
        assert almost == pytest.approx(glass, abs=2)
    finally:
        app.stop()
