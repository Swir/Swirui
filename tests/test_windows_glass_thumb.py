"""Read both range handles directly from a hidden Windows/wgpu surface."""

import sys

import pytest

from swirui import App, RangeSlider, Window, mount
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, LinearGradient, Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
@pytest.mark.parametrize("orientation,angle", [("horizontal", 0), ("vertical", 270)])
def test_glass_range_handles_sample_the_full_track_when_the_axis_reverses(
    monkeypatch, orientation, angle,
):
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer(background=Color(0, 0, 0))
    app = App(platform_backend=backend, renderer=renderer)
    vertical = orientation == "vertical"
    size = (200, 400) if vertical else (400, 200)
    window = app.add_window(Window(width=size[0], height=size[1]))
    # Both endpoints are green. Stretching the ramp over the selection would
    # turn both handles green instead of sampling red and blue at 25% and 75%.
    colors = ("#00FF00", "#FF0000", "#000000", "#0000FF", "#00FF00")
    slider = RangeSlider(
        bounds=Rect(78, 20, 44, 360) if vertical else Rect(20, 78, 360, 44),
        orientation=orientation, lower_value=25, upper_value=75, glass_thumb=True,
        fill_gradient=LinearGradient.from_srgb_hex(*colors, angle=angle),
    )
    mount(window, slider)
    with app:
        window.focus_component(None)
        context = renderer._contexts[window.native_handle.value]

        def check(lower_channel, upper_channel):
            renderer.render(window, slider)
            width, height, rgba = context.read_scene_rgba()
            assert (width, height) == window.pixel_size

            def rgb(ratio, dy):
                # A 26 px glass handle leaves 334 px of travel along the long side.
                pos = 33 + 334 * (1 - ratio if vertical else ratio)
                x, y = (100, pos) if vertical else (pos, 100)
                i = 4 * (int((y + dy) * window.scale) * width + int(x * window.scale))
                return tuple(rgba[i:i + 3])

            for ratio, channel in ((.25, lower_channel), (.75, upper_channel)):
                face = rgb(ratio, 0)
                assert face[channel] > max(face[1], face[2 - channel]) + 60
                # The lens stays lit from above in either orientation.
                assert rgb(ratio, -5)[channel] > rgb(ratio, 5)[channel] + 15
                # The exposed rail towards the midpoint retains the same tint.
                rail = rgb(.325 if ratio == .25 else .675, 0)
                assert rail[channel] > max(rail[1], rail[2 - channel]) + 60
                assert rail[1] < 30

        check(0, 2)
        slider.fill_gradient = LinearGradient.from_srgb_hex(*colors, angle=(angle + 180) % 360)
        check(2, 0)
