"""Confirm the swatch and the live panel change together on the Windows GPU."""

import sys
from dataclasses import replace
from pathlib import Path

import pytest

from swirui import App, ButtonStyle, Panel, ThemePackage, ThemePicker, Window, mount
from swirui.platforms import PlatformEvent, PlatformEventKind
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows GPU readback required")
def test_chroma_picker_tracks_keyboard_selection_and_in_place_swatch_edits(monkeypatch):
    source = Path(__file__).parents[1] / "examples/themes/chroma.swirui-theme.json"
    package = ThemePackage.load(source)
    picker = ThemePicker(package, key="look", bounds=Rect(24, 30, 208, 40))
    panel = Panel(bounds=Rect(0, 0, 420, 200), theme=package.default)
    panel.add(picker)
    picker.on("changed", lambda _: setattr(panel, "theme", picker.selected_theme))
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer()
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=420, height=200, min_height=100))
    mount(window, panel)

    def check(key, expected):
        renderer.render(window, panel)
        width, _, rgba = context.read_scene_rgba()
        assert window.focused_component is picker and picker.selected_key == key

        def pixel(x, y):
            offset = 4 * (round(y * window.scale) * width + round(x * window.scale))
            return tuple(rgba[offset:offset + 3])

        last = next(n for n in window.scene.root.walk() if n.key == "look:swatch:2")
        box = last.bounds
        sample = pixel(box.x + 7, box.y + 7)
        assert sample == pytest.approx(tuple(bytes.fromhex(expected[1:])), abs=1)
        surface = package.themes[key].palette.surface
        assert pixel(360, 145) == pytest.approx(tuple(bytes.fromhex(surface[1:])), abs=1)

    try:
        app.start()
        context = renderer._contexts[window.native_handle.value]
        window.focus_component(picker)
        check("tide", package.default.button_style.colors[-1])
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, window.native_handle, key_code=0x27,
        ))
        check("ember", package.themes["ember"].button_style.colors[-1])
        new = replace(picker.selected_theme, button_style=ButtonStyle(("#222333", "#12FE88")))
        picker.set_package(package.with_variant("ember", new), selected_key="ember")
        check("ember", "#12FE88")
    finally:
        app.stop()
