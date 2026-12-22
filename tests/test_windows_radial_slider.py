"""Read the radial handle directly from a hidden Windows/wgpu surface."""

import sys

import pytest

from swirui import App, RadialSlider, Window, mount
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, GradientStop, Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_radial_handle_moves_with_the_arc_and_reflects_its_color(monkeypatch):
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer(background=Color(0, 0, 0))
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=320, height=280))
    red, blue = Color(1, 0, 0), Color(0, 0, 1)
    dial = RadialSlider(
        bounds=Rect(30, 15, 260, 250), thickness=30, value=25, track_opacity=0,
        sweep_stops=(GradientStop(0, red), GradientStop(.35, red),
                     GradientStop(.65, blue), GradientStop(1, blue)),
    )
    mount(window, dial)
    with app:
        context = renderer._contexts[window.native_handle.value]

        def render():
            renderer.render(window, dial)
            width, height, rgba = context.read_scene_rgba()
            assert (width, height) == window.pixel_size

            def rgb(p, dy=0):
                x, y = int(p.x * window.scale), int((p.y + dy) * window.scale)
                i = 4 * (y * width + x)
                return tuple(rgba[i:i + 3])

            return rgb

        right = dial.thumb_center()
        start = render()
        dial.value = 75
        left = dial.thumb_center()
        end = render()
        assert right.x > 240 and left.x < 80 and right.y == pytest.approx(left.y)
        # The lens is colored, with a bright upper surface and shaded underside.
        for sample, point, channel in ((start, right, 0), (end, left, 2)):
            color = sample(point)
            assert color[channel] > max(color[1], color[2 - channel]) + 60
            assert sample(point, -7)[channel] > sample(point, 7)[channel] + 15
        assert max(start(left)) <= 3
        # At the former location only the flat red track remains.
        assert end(right)[0] >= 245 and end(right)[1] < 8
        assert end(right, -7)[0] == pytest.approx(end(right, 7)[0], abs=2)
