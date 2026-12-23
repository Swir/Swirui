import sys

import pytest

from swirui import App, Palette, RangeSlider, Theme, Window, mount
from swirui.platforms import PlatformEvent, PlatformEventKind
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_range_hover_lights_the_right_handle_and_draws_readable_endpoint_tips():
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.SliderTips.{id(backend):x}"
    renderer = WgpuRenderer(background=Color(0, 0, 0))
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=400, height=240))
    theme = Theme(palette=Palette(
        accent="#FFFFFF", on_accent="#000000", accent_hover="#00FF00", text="#FF0000",
    ))
    slider = RangeSlider(
        key="interval", bounds=Rect(20, 60, 360, 66), lower_value=0, upper_value=100,
        value_tip=lambda value: f"{value:g}%", theme=theme,
    )
    mount(window, slider)
    try:
        app.start()
        app.process_events()
        scale = window.scale

        def rgb(cx, cy):
            i = 4 * (round(cy * scale) * width + round(cx * scale))
            return tuple(data[i:i + 3])

        for x, name in ((371, "upper"), (29, "lower")):
            window._apply_platform_event(PlatformEvent(
                PlatformEventKind.POINTER_MOVE, window.native_handle, x=x * scale, y=106 * scale,
            ))
            renderer.render(window, slider)
            context = renderer._contexts[window.native_handle.value]
            width, height, data = context.read_scene_rgba()
            assert (width, height) == window.pixel_size == backend.client_size(window.native_handle)

            assert rgb(x, 106) == (0, 255, 0)
            assert rgb(400 - x, 106) == (255, 0, 0)
            assert slider.active_thumb == "lower"
            box = next(n.bounds for n in window.scene.walk() if n.key == f"interval:{name}:tip")
            # Include light antialiased strokes of narrow digits such as 1.
            # Stay inside the white pill, away from the rounded corners.
            ink = [px for py in range(round((box.y + 5) * scale), round((box.bottom - 5) * scale))
                   for px in range(round((box.x + 6) * scale), round((box.right - 6) * scale))
                   if data[4 * (py * width + px)] < 215]
            assert len(ink) >= 12
            center = (min(ink) + max(ink) + 1) / (2 * scale)
            assert abs(center - (box.x + box.right) / 2) <= 2.5
    finally:
        app.stop()
