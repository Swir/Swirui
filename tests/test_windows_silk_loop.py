"""Read both faces of a single silk loop from a hidden Windows/wgpu surface."""

import sys

import pytest

from swirui import App, SilkLoop, Window, mount
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_silk_loop_swaps_faces_wraps_and_preserves_its_open_center(monkeypatch):
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    # The green clear color makes opaque black and actual transparency distinguishable.
    renderer = WgpuRenderer(background=Color(0, 1, 0))
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=416, height=352))
    box = Rect(16, 16, 384, 320)
    loop = SilkLoop(bounds=box, color=Color(1, 0, 0), secondary=Color(0, 0, 1), twist=.6)
    mount(window, loop)
    with app:
        context = renderer._contexts[window.native_handle.value]
        radius = min(box.width, box.height) / 2

        def render(phase):
            loop.phase = phase
            renderer.render(window, loop)
            assert renderer.last_rectangle_count == 1 and renderer.last_path_count == 0
            width, height, pixels = context.read_scene_rgba()
            assert (width, height) == window.pixel_size

            def rgb(dx, dy):
                x = int((box.x + box.width / 2 + radius * dx) * window.scale)
                y = int((box.y + box.height / 2 + radius * dy) * window.scale)
                offset = 4 * (y * width + x)
                return tuple(pixels[offset : offset + 3])

            for point in ((0, 0), (-.86, -.86), (.86, -.86), (-.86, .86), (.86, .86)):
                assert rgb(*point) == pytest.approx((0, 255, 0), abs=2)
            # Both probes stay well inside a face, clear of the rims and the moving seam.
            return rgb(-.52, 0), rgb(.52, 0)

        left, right = render(0)
        assert left[2] > left[0] + 50 and right[0] > right[2] + 50
        turned_left, turned_right = render(.5)
        assert turned_left[0] > turned_left[2] + 50 and turned_right[2] > turned_right[0] + 50
        wrapped_left, wrapped_right = render(1)
        assert wrapped_left == pytest.approx(left, abs=2)
        assert wrapped_right == pytest.approx(right, abs=2)

        loop.opacity = .4
        faint_left, faint_right = render(1)
        for faint, opaque, channel in ((faint_left, left, 2), (faint_right, right, 0)):
            assert faint[1] > opaque[1] + 50
            assert 0 < faint[channel] < opaque[channel] - 20
