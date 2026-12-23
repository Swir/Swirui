import math
import sys

import pytest

from swirui import App, Palette, ProgressRing, Theme, Window, mount
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, GradientStop, Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
@pytest.mark.parametrize("sweep", [False, True], ids=["solid", "gradient"])
def test_progress_ring_smooths_both_edges_without_seams(sweep: bool) -> None:
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.ProgressRing.{id(backend):x}"
    renderer = WgpuRenderer(background=Color(0, 0, 0))
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=320, height=240))
    # Green measures coverage, red measures sweep, and only blue varies along the fill.
    stops = (
        GradientStop(0, Color(1, 1, 0)),
        GradientStop(.25, Color(1, 1, 1)),
        GradientStop(1, Color(1, 1, 0)),
    )
    ring = ProgressRing(
        bounds=Rect(60, 20, 200, 180), thickness=16, segments=128, value=25,
        theme=Theme(palette=Palette(accent="#FFFFFF", border="#00FF00")),
        sweep_stops=stops if sweep else None,
    )
    mount(window, ring)
    try:
        app.start()
        app.process_events()
        renderer.render(window, ring)
        context = renderer._contexts[window.native_handle.value]
        width, height, rgba = context.read_scene_rgba()
        assert (width, height) == window.pixel_size == backend.client_size(window.native_handle)
        scale = window.scale
        cx, cy = 160 * scale, 110 * scale
        inner, outer = 74 * scale, 90 * scale
        inner_blends = outer_blends = 0
        for y in range(height):
            for x in range(width):
                radius = math.hypot(x + .5 - cx, y + .5 - cy)
                green = rgba[4 * (y * width + x) + 1]
                if inner + 2 <= radius <= outer - 2:
                    assert green >= 250, (x, y, green)
                elif radius < inner - 2 or radius > outer + 2:
                    assert green <= 5, (x, y, green)
                elif 24 < green < 235:
                    if radius < inner + 2:
                        inner_blends += 1
                    else:
                        outer_blends += 1
        # Allow for different pixel alignments and sRGB encoding at each DPI.
        assert inner_blends >= inner
        assert outer_blends >= outer

        def red(x: int, y: int) -> int:
            return rgba[4 * (round(y * scale) * width + round(x * scale))]

        def blue(x: int, y: int) -> int:
            return rgba[4 * (round(y * scale) * width + round(x * scale)) + 2]

        # At 25% only the upper-right quadrant has the fill.
        assert red(218, 52) >= 250
        assert max(red(218, 168), red(102, 168), red(102, 52)) <= 5
        if sweep:
            # At 15 and 75 degrees, the gradient goes from yellow toward white.
            assert blue(181, 31) < 145 and blue(239, 89) > 205
            assert red(238, 135) <= 5

        # The moving end at a fractional angle must be antialiased as well.
        ring.value = 37
        renderer.render(window, ring)
        width, height, rgba = context.read_scene_rgba()
        if sweep:
            assert red(238, 135) >= 250
            assert blue(181, 31) < 145 and blue(239, 89) > 205
        end = math.tau * ring.progress
        blended = 0
        for y in range(height):
            for x in range(width):
                dx, dy = x + .5 - cx, y + .5 - cy
                if dx <= 0 or dy <= 0 or not inner + 2 <= math.hypot(dx, dy) <= outer - 2:
                    continue
                distance = -math.cos(end) * dx - math.sin(end) * dy
                if abs(distance) < .5 and 5 < rgba[4 * (y * width + x)] < 250:
                    blended += 1
        assert blended >= 4
    finally:
        app.stop()
