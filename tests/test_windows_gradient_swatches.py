"""Check the displayed stop colors on the real renderer, without exposing a window."""

import sys

import pytest

import swirui as ui
from swirui.platforms import PlatformEvent, PlatformEventKind, PointerButton
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_dense_gradient_swatch_matches_the_color_selected_on_screen(monkeypatch):
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.GradientSwatches.{id(backend):x}"
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    monkeypatch.setattr(ui.Window, "_set_native_pointer_capture", lambda *_: False)
    renderer = WgpuRenderer()
    app = ui.App(platform_backend=backend, renderer=renderer)
    window = app.add_window(ui.Window(width=480, height=240))
    style = ui.ButtonStyle(
        tuple(f"#{i * 8:02X}66{255 - i * 8:02X}" for i in range(32)),
        offsets=tuple(.4 + i * 1e-6 for i in range(32)),
    )
    editor = ui.GradientEditor(style, bounds=Rect(16, 30, 448, 90), show_swatches=True)
    root = ui.Component().add(editor)
    ui.mount(window, root)
    with app:
        context = renderer._contexts[window.native_handle.value]
        for index in (0, 1, 15, 16, 30, 31):
            box = editor.swatch_bounds(index)
            x = round((box.x + box.width / 2) * window.scale)
            y = round((box.y + box.height / 2) * window.scale)
            for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
                window._apply_platform_event(PlatformEvent(
                    kind, window.native_handle, x=x, y=y, button=PointerButton.LEFT,
                ))
            assert editor.value is style and editor.selected_index == index
            assert window.pointer_capture_component is None
            renderer.render(window, root)
            width, height, rgba = context.read_scene_rgba()
            assert (width, height) == window.pixel_size
            pos = 4 * (y * width + x)
            expected = bytes.fromhex(style.colors[index][1:])
            assert tuple(rgba[pos:pos + 3]) == pytest.approx(tuple(expected), abs=1)
