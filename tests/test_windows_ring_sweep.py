"""Verify the angle, colors and seam of a continuous ring without showing a window."""

import math
import sys

import pytest

from swirui import App, Palette, ProgressRing, Theme, Window, mount
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, GradientStop, Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
@pytest.mark.parametrize("sides", [8, 128])
def test_sweep_samples_true_angles_and_keeps_a_clean_start(monkeypatch, sides):
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer(background=Color(0, 0, 0))
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=320, height=280))
    ring = ProgressRing(
        bounds=Rect(20, 20, 221, 221), thickness=31, segments=sides, value=100,
        theme=Theme(palette=Palette(border="#00FF00")),
        sweep_stops=(GradientStop(0, Color(1, 0, 0)), GradientStop(.25, Color(0, 0, 1)),
                     GradientStop(1, Color(0, 0, 1))),
    )
    mount(window, ring)
    with app:
        context = renderer._contexts[window.native_handle.value]

        def render():
            renderer.render(window, ring)
            width, _, rgba = context.read_scene_rgba()

            def sample(x, y):
                idx = 4 * (y * width + x)
                return Color.from_srgb_hex("#" + bytes(rgba[idx:idx + 3]).hex())

            return sample

        # Keep the seam exactly at the center of a physical pixel, even at high DPI.
        scale = window.scale
        center = math.floor(130 * scale) + .5
        ring.bounds = Rect(center / scale - 110, center / scale - 110, 220, 220)
        radius = 90 * scale
        points = []
        for i in range(1, 90):
            angle = math.radians(i)
            x = math.floor(center + radius * math.sin(angle))
            y = math.floor(center - radius * math.cos(angle))
            t = math.atan2(x + .5 - center, center - y - .5) / (.5 * math.pi)
            points.append((x, y, t))

        stepped = render()
        ring.smooth_sweep = True
        full = render()
        assert len({stepped(x, y).b for x, y, _ in points}) <= sides // 4
        for x, y, t in points:
            assert full(x, y).b == pytest.approx(t, abs=.009)

        # At a full turn the two ends share this pixel exactly. On a partial
        # turn only the first color may contribute above the green track.
        x, y = int(center), int(center - radius)
        seam = full(x, y)
        assert (seam.r, seam.g, seam.b) == pytest.approx((.5, 0, .5), abs=.01)
        ring.value = 42
        partial = render()
        assert all(full(px, py) == partial(px, py) for px, py, _ in points)
        seam = partial(x, y)
        assert (seam.r, seam.g, seam.b) == pytest.approx((.5, .5, 0), abs=.01)
        ring.track_opacity = .25
        dim = render()
        assert dim(int(center - radius), int(center)).g == pytest.approx(.25, abs=.01)
        assert dim(int(center + radius), int(center)).b == pytest.approx(1., abs=.01)
