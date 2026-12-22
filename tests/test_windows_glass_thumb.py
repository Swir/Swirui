"""Read both range handles directly from a hidden Windows/wgpu surface."""

import sys

import pytest

from swirui import App, RangeSlider, Window, mount
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, LinearGradient, Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_glass_range_handles_sample_the_full_track_when_the_axis_reverses(monkeypatch):
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer(background=Color(0, 0, 0))
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=400, height=200))
    # Both endpoints are green. Stretching the ramp over the selection would
    # turn both handles green instead of sampling red and blue at 25% and 75%.
    colors = ("#00FF00", "#FF0000", "#000000", "#0000FF", "#00FF00")
    slider = RangeSlider(
        bounds=Rect(20, 78, 360, 44), lower_value=25, upper_value=75, glass_thumb=True,
        fill_gradient=LinearGradient.from_srgb_hex(*colors),
    )
    mount(window, slider)
    with app:
        window.focus_component(None)
        context = renderer._contexts[window.native_handle.value]
        left, right, center = slider._track_geometry()

        def check(lower_channel, upper_channel):
            renderer.render(window, slider)
            width, height, rgba = context.read_scene_rgba()
            assert (width, height) == window.pixel_size

            def rgb(ratio, dy):
                x = int((left + (right - left) * ratio) * window.scale)
                y = int((center + dy) * window.scale)
                i = 4 * (y * width + x)
                return tuple(rgba[i:i + 3])

            for ratio, channel in ((.25, lower_channel), (.75, upper_channel)):
                face = rgb(ratio, 0)
                assert face[channel] > max(face[1], face[2 - channel]) + 60
                # Sample outside the rail, within the lit and shaded halves of the lens.
                assert rgb(ratio, -5)[channel] > rgb(ratio, 5)[channel] + 15

        check(0, 2)
        slider.fill_gradient = LinearGradient.from_srgb_hex(*colors, angle=180)
        check(2, 0)
