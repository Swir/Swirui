"""Sample the actual primary button and notification stripe during an interrupted fade."""

import sys
from pathlib import Path

import pytest

import swirui as ui
from swirui.animation import linear
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Rect, WgpuRenderer
from swirui.rendering.geometry import mix_linear_colors


@pytest.mark.skipif(sys.platform != "win32", reason="Windows GPU readback required")
def test_spectra_button_reaches_its_target_without_a_last_frame_flash(monkeypatch):
    source = Path(__file__).parents[1] / "examples/themes/spectra.swirui-theme.json"
    themes = ui.ThemePackage.load(source).themes
    frost, solar = themes["frost"], themes["solar"]
    panel = ui.Panel(bounds=Rect(0, 0, 420, 240), theme=frost)
    button = ui.Button("Next", bounds=Rect(30, 25, 360, 65), text_align="center")
    toast = ui.Toast("Message", kind="warning", bounds=Rect(30, 120, 360, 90))
    panel.add(button, toast)
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer()
    app = ui.App(platform_backend=backend, renderer=renderer)
    window = app.add_window(ui.Window(width=420, height=240))
    ui.mount(window, panel)

    def draw(theme):
        panel.theme = theme
        renderer.render(window, panel)
        width, _, rgba = context.read_scene_rgba()

        def pixel(x, y):
            index = 4 * (round(y * window.scale) * width + round(x * window.scale))
            return tuple(rgba[index:index + 3])

        samples.append((pixel(95, 57), pixel(33, 165)))

    try:
        app.start()
        context = renderer._contexts[window.native_handle.value]
        samples = []
        motion = ui.ThemeTransition(frost, solar, 1, draw, easing=linear).start()
        motion.advance(.5)
        middle = panel.theme
        motion.advance(.499)
        motion.advance(.001)
        first, half, almost, last = samples
        assert max(abs(a - b) for a, b in zip(first[0], last[0], strict=True)) > 50
        assert half[0] != first[0] and half[0] != last[0]
        assert almost[0] == pytest.approx(last[0], abs=3)
        expected = mix_linear_colors(frost.surface_color("warning"),
                                     solar.surface_color("warning"), .5).to_srgb_hex()
        assert half[1] == pytest.approx(tuple(bytes.fromhex(expected[1:])), abs=1)
        ui.ThemeTransition(middle, frost, 1, draw, easing=linear).start().advance(.001)
        assert samples[-1][1] == pytest.approx(half[1], abs=1)
    finally:
        app.stop()
