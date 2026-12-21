import sys

import pytest

from swirui import App, Palette, Panel, ProgressBar, Theme, Window, mount
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, GradientStop, LinearGradient, Point, Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_gradient_tracks_interpolate_per_pixel_and_clip_without_recoloring() -> None:
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.GradientTracks.{id(backend):x}"
    black = Color(0, 0, 0)
    renderer = WgpuRenderer(background=black)
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=640, height=240))
    root = Panel(bounds=Rect(0, 0, 640, 240), background=black)
    ramp = ProgressBar(
        bounds=Rect(20, 30, 600, 40), value=100,
        fill_gradient=LinearGradient.two_color(black, Color(1, 1, 1)),
    )
    # Reversed axis, unequal intervals and constant colors beyond the outer stops.
    reverse = ProgressBar(
        bounds=Rect(20, 110, 600, 40), value=100,
        theme=Theme(palette=Palette(border="#000000")),
        fill_gradient=LinearGradient(Point(1, .5), Point(0, .5), (
            GradientStop(.2, Color(1, 0, 0)),
            GradientStop(.4, Color(0, 1, 0)),
            GradientStop(.85, Color(0, 0, 1)),
        )),
    )
    root.add(ramp, reverse)
    mount(window, root)
    try:
        app.start()
        app.process_events()
        renderer.render(window, root)
        context = renderer._contexts[window.native_handle.value]
        width, height, rgba = context.read_scene_rgba()
        assert (width, height) == window.pixel_size == backend.client_size(window.native_handle)
        scale = window.scale

        def line(y: int) -> list[tuple[int, ...]]:
            row = width * round(y * scale)
            return [tuple(rgba[4 * (row + x):4 * (row + x) + 3])
                    for x in range(round(40 * scale), round(600 * scale))]

        # Leave headroom for sRGB conversion and rounding, even at 100% DPI.
        gray = [pixel[0] for pixel in line(50)]
        assert gray == sorted(gray)
        assert len(set(gray)) > 140
        full = line(130)
        assert full[0] == (0, 0, 255)
        assert full[round(340 * scale)][1] >= 250
        assert full[-1] == (255, 0, 0)
        reverse.value = 50
        renderer.render(window, root)
        _, _, rgba = context.read_scene_rgba()
        partial = line(130)
        assert partial[:round(278 * scale)] == full[:round(278 * scale)]
        assert all(pixel == (0, 0, 0) for pixel in partial[round(282 * scale):])
        # A final animation step may be too narrow for two distinct f32 edges.
        reverse.value = 1e-8
        renderer.render(window, root)
        _, _, rgba = context.read_scene_rgba()
        assert all(pixel == (0, 0, 0) for pixel in line(130))
    finally:
        app.stop()
