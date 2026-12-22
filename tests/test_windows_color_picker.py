import colorsys
import ctypes
import os
import sys
import time
from typing import Any

import pytest

from swirui import (
    App,
    ColorPicker,
    ColorPlane,
    Input,
    MemoryClipboard,
    Palette,
    Panel,
    Theme,
    Window,
    mount,
)
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, Rect, WgpuRenderer


def _isolated_backend() -> Win32PlatformBackend:
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.ColorPicker.{id(backend):x}"
    return backend


def _user32() -> Any:
    win_dll: Any = ctypes.__dict__["WinDLL"]
    user32: Any = win_dll("user32", use_last_error=True)
    user32.SendMessageW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
    ]
    user32.SendMessageW.restype = ctypes.c_ssize_t
    return user32


def _lparam(x: int, y: int) -> int:
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


def _send_click(user32: Any, hwnd: int, x: int, y: int) -> None:
    point = _lparam(x, y)
    user32.SendMessageW(ctypes.c_void_p(hwnd), 0x0201, 0, point)
    user32.SendMessageW(ctypes.c_void_p(hwnd), 0x0202, 0, point)


def _send_key(user32: Any, hwnd: int, key_code: int) -> None:
    user32.SendMessageW(ctypes.c_void_p(hwnd), 0x0100, key_code, 0)
    user32.SendMessageW(ctypes.c_void_p(hwnd), 0x0101, key_code, 0)


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 and wgpu required")
def test_native_color_fields_match_srgb_hsv_and_linear_alpha(monkeypatch):
    renderer = WgpuRenderer()
    backend = _isolated_backend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=760, height=340))
    root = Panel(bounds=Rect(0, 0, 760, 340))
    color = Color.from_hex("#368FDA80")
    hue, saturation, value = colorsys.rgb_to_hsv(color.r, color.g, color.b)
    plane = ColorPlane(bounds=Rect(12, 12, 384, 300), value=color)
    theme = Theme(palette=Palette(border="#000000", raised="#FFFFFF"))
    picker = ColorPicker(bounds=Rect(408, 12, 324, 300), value=color, theme=theme)
    root.add(plane, picker)
    mount(window, root)
    try:
        app.start()
        assert renderer.last_path_count == 0
        width, _, pixels = renderer._contexts[window.native_handle.value].read_scene_rgba()
        scale = window.scale

        def sample(box, u, v=.5):
            x = int((box.x + u * box.width) * scale)
            y = int((box.y + v * box.height) * scale)
            offset = 4 * (y * width + x)
            # Recover the actual fragment center, including fractional DPI scaling.
            u = ((x + .5) / scale - box.x) / box.width
            v = ((y + .5) / scale - box.y) / box.height
            return tuple(pixels[offset:offset + 3]), u, v

        def expected(h, s, v):
            return pytest.approx(tuple(c * 255 for c in colorsys.hsv_to_rgb(h, s, v)), abs=2)

        for u, v in ((.18, .34), (.68, .76)):
            rgb, x, y = sample(plane.plane_bounds(), u, v)
            assert rgb == expected(hue, x, 1 - y)
            rgb, x, _ = sample(picker.track_bounds("hue"), u)
            assert rgb == expected(x, 1, 1)
            rgb, x, _ = sample(picker.track_bounds("saturation"), u)
            assert rgb == expected(hue, x, value)
            rgb, x, _ = sample(picker.track_bounds("value"), u)
            assert rgb == expected(hue, saturation, x)

        # Same alpha over black and white cells in two rows of the 32 x 3 checker.
        ink = Color.from_srgb_hex("#368FDA")
        for row, base in enumerate((0., 1.)):
            rgb, alpha, _ = sample(picker.track_bounds("alpha"), 6.5 / 32, (row + .5) / 3)
            mixed = Color(*(c * alpha + base * (1 - alpha) for c in (ink.r, ink.g, ink.b)))
            assert rgb == pytest.approx(tuple(bytes.fromhex(mixed.to_srgb_hex()[1:])), abs=2)
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 keyboard and wgpu required")
@pytest.mark.parametrize("system_clipboard", [False, True], ids=["isolated", "system"])
def test_transfer_hex_between_an_input_and_a_picker(system_clipboard):
    if system_clipboard and os.environ.get("SWIRUI_TEST_CLIPBOARD") != "1":
        pytest.skip("The system clipboard test requires an opted-in desktop.")
    renderer = WgpuRenderer()
    app = App("HEX exchange", platform_backend=_isolated_backend(), renderer=renderer)
    window = app.add_window(Window(width=440, height=380,
                                   clipboard=None if system_clipboard else MemoryClipboard()))
    root = Panel(bounds=Rect(0, 0, 440, 380))
    field = Input("  #6c43c880  ", bounds=Rect(12, 12, 280, 38))
    picker = ColorPicker(bounds=Rect(12, 64, 416, 290), key="ink")
    root.add(field, picker)
    mount(window, root)
    try:
        app.start()
        window.set_clipboard_text("SwirUI HEX test")
        user32 = _user32()

        def shortcut(letter):
            original = (ctypes.c_ubyte * 256)()
            assert user32.GetKeyboardState(original)
            held = type(original).from_buffer_copy(original)
            held[0x11] = 0x80
            try:
                assert user32.SetKeyboardState(held)
                _send_key(user32, window.native_handle.value, ord(letter))
            finally:
                assert user32.SetKeyboardState(original)
            app.process_events()

        window.focus_component(field)
        field.select_all()
        shortcut("C")
        window.focus_component(picker)
        shortcut("V")
        assert picker.hex_value == "#6C43C880" and window.focused_component is picker
        renderer.render(window, root)
        label = next(node for node in window.scene.walk() if node.key == "ink:hex")
        assert label.text == "#6C43C880"
        shortcut("C")
        window.focus_component(field)
        field.select_all()
        shortcut("V")
        assert field.value == "#6C43C880"
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Color picker smoke requires Windows")
def test_color_picker_native_input_keeps_persistent_wgpu_context() -> None:
    renderer = WgpuRenderer()
    backend = _isolated_backend()
    app = App("SwirUI color picker smoke", platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(title="SwirUI Color Picker", width=760, height=500))

    picker = ColorPicker(
        bounds=Rect(80.0, 70.0, 600.0, 330.0),
        value=Color.from_hex("#0088FFFF"),
        key="native-color-picker",
    )
    root = Panel(bounds=Rect(0.0, 0.0, 760.0, 500.0), key="color-picker-root")
    root.add(picker)
    runtime = mount(window, root)

    try:
        app.start()
        assert window.native_handle is not None
        assert renderer.frames_rendered == 1
        assert renderer.persistent_context_count == 1
        initial_contexts = renderer.persistent_context_count
        hwnd = window.native_handle.value
        user32 = _user32()

        hue_track = picker.track_bounds("hue")
        _send_click(
            user32,
            hwnd,
            round((hue_track.x + hue_track.width * 0.72) * window.scale),
            round((hue_track.y + hue_track.height * 0.5) * window.scale),
        )
        app.process_events()
        assert window.focused_component is picker
        assert picker.active_channel == "hue"
        hue_after_click = picker.channel_value("hue")

        _send_key(user32, hwnd, 0x27)
        app.process_events()
        assert picker.channel_value("hue") > hue_after_click

        saturation_track = picker.track_bounds("saturation")
        _send_click(
            user32,
            hwnd,
            round((saturation_track.x + saturation_track.width * 0.35) * window.scale),
            round((saturation_track.y + saturation_track.height * 0.5) * window.scale),
        )
        app.process_events()
        assert picker.active_channel == "saturation"
        assert picker.channel_value("saturation") == pytest.approx(0.35, abs=0.02)

        app.invalidate(window)
        assert app.render_pending(time.monotonic() + 1.0) == 1
        assert renderer.persistent_context_count == initial_contexts
        assert window.scene is not None
        scene_keys = {node.key for node in window.scene.walk()}
        assert "native-color-picker:preview" in scene_keys
        assert "native-color-picker:thumb:hue" in scene_keys
        assert "native-color-picker:thumb:alpha" in scene_keys
        assert runtime.generation > 1

        picker.set_hex("#808080")
        picker.activate_channel("hue")
        changes = []
        picker.on("color_changed", lambda event: changes.append(event.data["hex_value"]))
        _send_key(user32, hwnd, 0x24)
        for _ in range(24):
            _send_key(user32, hwnd, 0x21)
        app.process_events()
        renderer.render(window, root)
        assert picker.hex_value == "#808080FF" and not changes
        assert picker.channel_value("hue") * 360 == pytest.approx(240)
        label = next(n for n in window.scene.walk() if n.key == "native-color-picker:value:hue")
        assert label.text == "240°"
        width, _, rgba = renderer._contexts[hwnd].read_scene_rgba()

        def pixel_at(x, y):
            offset = 4 * (round(y * window.scale) * width + round(x * window.scale))
            return tuple(rgba[offset:offset + 3])

        thumb = pixel_at(hue_track.x + hue_track.width * 2 / 3, hue_track.y + hue_track.height / 2)
        assert min(thumb) > 240
        end = pixel_at(saturation_track.right - 4, saturation_track.y + saturation_track.height / 2)
        assert end[2] > 115 and max(end[:2]) < 15
        _send_key(user32, hwnd, 0x28)
        _send_key(user32, hwnd, 0x23)
        app.process_events()
        assert changes == ["#000080FF"]

        picker.bounds = Rect(80, 70, 360, 150)
        alpha = picker.track_bounds("alpha")
        assert alpha.x > picker.track_bounds("value").right
        assert alpha.bottom + 4 <= picker.bounds.bottom
        _send_click(user32, hwnd, round((alpha.x + alpha.width / 2) * window.scale),
                    round((alpha.y + alpha.height / 2) * window.scale))
        app.process_events()
        assert picker.active_channel == "alpha" and picker.value.a == pytest.approx(.5, abs=.005)
        assert picker.hex_value[:7] == "#000080" and window.focused_component is picker
        renderer.render(window, root)
        width, _, rgba = renderer._contexts[hwnd].read_scene_rgba()
        assert min(pixel_at(alpha.x + alpha.width / 2, alpha.y + alpha.height / 2)) > 240
        assert pixel_at(alpha.right - 6, alpha.y + alpha.height / 2)[2] > 110
        picker.bounds = Rect(80, 70, 360, 300)
        _send_key(user32, hwnd, 0x23)
        app.process_events()
        assert picker.hex_value == "#000080FF" and picker.active_channel == "alpha"
    finally:
        app.stop()
