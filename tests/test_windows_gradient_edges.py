"""Check subpixel gradient transitions in the ordered renderer without showing a window."""

import sys

import pytest

from swirui import App, Component, Palette, ProgressBar, Theme, Window, mount
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, GradientStop, LinearGradient, Point, Rect, WgpuRenderer


def _coverage(x: float, y: float, width: float, height: float) -> float:
    # Integrate the height of the light region x/width + y/height >= 1
    # across a unit pixel. The height is linear, clipped to [0, 1].
    slope = height / width
    left = y + 1 - height + slope * x

    def integral(h):
        return (max(h, 0) ** 2 - max(h - 1, 0) ** 2) / 2

    return (integral(left + slope) - integral(left)) / slope


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
@pytest.mark.parametrize("count", [2, 32])
def test_diagonal_gradient_filters_one_pixel_and_stays_anchored(monkeypatch, count):
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.GradientEdges.{id(backend):x}"
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer()
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=384, height=200))
    if count == 2:
        dark, light = Color(0, 0, 0), Color(1, 1, 1)
    else:
        dark, light = Color(1, 0, 0, 0), Color(0, 1, 0)
    stops = tuple(
        GradientStop(.5 + (2 * i - count + 1) * 1e-6, dark if i < count // 2 else light)
        for i in range(count)
    )
    bar = ProgressBar(
        bounds=Rect(32, 32, 256, 96), value=100,
        theme=Theme(palette=Palette(border="#000000")),
        fill_gradient=LinearGradient(Point(0, 0), Point(1, 1), stops),
    )
    root = Component().add(bar)
    mount(window, root)
    with app:
        context = renderer._contexts[window.native_handle.value]
        renderer.render(window, root)
        stride, _, full = context.read_scene_rgba()
        bar.value = 80
        renderer.render(window, root)
        _, _, clipped = context.read_scene_rgba()
        origin, width, height = (v * window.scale for v in (32, 256, 96))
        for y in range(round(origin + height / 3), round(origin + 2 * height / 3)):
            center = int(origin + width * (1 - (y + .5 - origin) / height))
            samples = []
            for x in range(center - 5, center + 6):
                pos = 4 * (y * stride + x)
                pixel = full[pos:pos + 4]
                assert pixel == clipped[pos:pos + 4]
                color = Color.from_srgb_hex("#" + bytes(pixel[:3]).hex())
                expected = _coverage(x - origin, y - origin, width, height)
                assert color.g == pytest.approx(expected, abs=.015)
                # Fully transparent red contributes no visible fringe over black.
                other = expected if count == 2 else 0
                assert (color.r, color.b) == pytest.approx((other, other), abs=.015)
                samples.append(pixel[1])
            assert samples == sorted(samples)
            assert 2 <= sum(8 < v < 247 for v in samples) <= 4
            pos = 4 * (y * stride + round(origin + .85 * width))
            assert full[pos + 1] == 255 and clipped[pos + 1] == 0


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_subpixel_highlight_and_alpha_energy_inside_one_pixel(monkeypatch):
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.GradientHighlight.{id(backend):x}"
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer()
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=384, height=200))
    bar = ProgressBar(
        bounds=Rect(32, 32, 256, 96), value=100,
        theme=Theme(palette=Palette(border="#000000")),
    )
    root = Component().add(bar)
    mount(window, root)
    with app:
        context = renderer._contexts[window.native_handle.value]
        origin, width = 32 * window.scale, 256 * window.scale
        x, y = round(origin + width / 2), round(80 * window.scale)

        def sample(colors, positions, angle=0):
            # Place the stops relative to the left edge of one physical pixel.
            bar.fill_gradient = LinearGradient.from_srgb_hex(
                *colors, offsets=tuple((x - origin + p) / width for p in positions), angle=angle,
            )
            renderer.render(window, root)
            stride, _, data = context.read_scene_rgba()
            pos = 4 * (y * stride + x)
            return Color.from_srgb_hex("#" + bytes(data[pos:pos + 3]).hex())

        # A glint entirely to the left of the pixel center still contributes
        # two triangular flanks and a flat top. A center sample misses it.
        for angle in (0, .000022):
            c = sample(("#000000", "#FFFFFF", "#FFFFFF", "#000000"),
                       (.1, .2, .32, .42), angle)
            assert c.g == pytest.approx(.22, abs=.01)
        # A straight RGBA ramp over black contributes t², including when
        # neither endpoint lies in the sampled pixel.
        for positions, expected in (((.25, .75), .25 + .5 / 3),
                                    ((-.125, 1.125), .25 + .8**2 / 12)):
            c = sample(("#00000000", "#FFFFFF"), positions)
            assert c.g == pytest.approx(expected, abs=.01)
