"""Compare the hidden native wheel with sRGB HSV at real fragment centers."""

import colorsys
import math
import sys

import pytest

from swirui import App, ColorWheel, Palette, Theme, Window, mount
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 and wgpu required")
def test_wheel_hues_wrap_smoothly_and_the_disc_tracks_brightness(monkeypatch):
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer()
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=380, height=460))
    wheel = ColorWheel(
        bounds=Rect(16, 16, 348, 428),
        value=Color(0.4, 0.8, 0.4, 0.25),
        theme=Theme(palette=Palette(surface="#112233")),
    )
    mount(window, wheel)
    with app:
        window.focus_component(None)
        context = renderer._contexts[window.native_handle.value]
        box = wheel.wheel_bounds()
        radius = box.width * window.scale / 2
        cx, cy = box.x * window.scale + radius, box.y * window.scale + radius

        def check(brightness):
            renderer.render(window, wheel)
            width, height, pixels = context.read_scene_rgba()
            assert (width, height) == window.pixel_size

            def sample(dx, dy):
                x, y = int(cx + radius * dx), int(cy + radius * dy)
                start = 4 * (y * width + x)
                rgb = tuple(pixels[start : start + 3])
                # Account for fractional DPI and the red seam on the upward axis.
                u, v = (x + 0.5 - cx) / radius, (y + 0.5 - cy) / radius
                saturation = math.hypot(u, v)
                if saturation > 1:
                    expected = (17, 34, 51)  # The panel behind the disc.
                else:
                    hue = math.atan2(u, -v) / math.tau % 1
                    color = colorsys.hsv_to_rgb(hue, saturation, brightness)
                    expected = tuple(c * 255 for c in color)
                assert rgb == pytest.approx(expected, abs=3)
                return rgb

            for point in ((0, 0), (0.82, 0), (0, 0.82), (-0.82, 0), (0.84, -0.84)):
                sample(*point)
            # Closely spaced samples across 12 o'clock must not collapse to a few wedges.
            assert len({sample(i * 0.015, -0.78) for i in range(-6, 7)}) >= 9

        check(0.8)
        wheel.set_channel_value("value", 0.55)
        check(0.55)
