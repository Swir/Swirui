from __future__ import annotations

import ctypes
import sys
import time
from pathlib import Path
from runpy import run_path

import pytest

from swirui.platforms import NativeWindowSpec, PlatformEventKind, PointerButton

pytestmark = pytest.mark.skipif(
    sys.platform != "darwin",
    reason="The Cocoa backend is macOS-only.",
)


def test_macos_factory_selects_cocoa_backend() -> None:
    from swirui.platforms.factory import create_platform_backend

    backend = create_platform_backend()

    assert backend.name == "cocoa"


def test_cocoa_normalizes_tab_key_code() -> None:
    from swirui.platforms.macos import MacOSCocoaPlatformBackend

    assert MacOSCocoaPlatformBackend._normalize_key_code(48) == 0x09
    assert MacOSCocoaPlatformBackend._normalize_key_code(0) == 0
    assert MacOSCocoaPlatformBackend._normalize_key_code(12) == 12


def _send_key(app, window, kind, code, char, *, shift=False, ctrl=False, unmodified=None):
    from swirui.platforms.macos import (
        _NSEventModifierFlagControl,
        _NSEventModifierFlagShift,
        _NSPoint,
    )

    backend = app.platform_backend
    number = backend._send(window.native_handle.value, "windowNumber", ctypes.c_long)
    chars = backend._ns_string(char)
    flags = _NSEventModifierFlagShift if shift else 0
    if ctrl:
        flags |= _NSEventModifierFlagControl
    event = backend._send(
        backend._class("NSEvent"),
        "keyEventWithType:location:modifierFlags:timestamp:windowNumber:context:"
        "characters:charactersIgnoringModifiers:isARepeat:keyCode:",
        ctypes.c_void_p,
        (ctypes.c_ulong, _NSPoint, ctypes.c_ulong, ctypes.c_double, ctypes.c_long,
         ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool,
         ctypes.c_ushort),
        kind, _NSPoint(0, 0), flags, 0, number, None, chars,
        chars if unmodified is None else backend._ns_string(unmodified), False, code,
    )
    backend._send(backend._application, "postEvent:atStart:", None,
                  (ctypes.c_void_p, ctypes.c_bool), event, True)
    app.process_events()


def test_cocoa_checkbox_activates_on_space_and_return_but_not_letters():
    from swirui import App, Checkbox, Window, mount
    from swirui.platforms.macos import MacOSCocoaPlatformBackend
    from swirui.rendering import NullRenderer, Rect

    backend = MacOSCocoaPlatformBackend()
    app = App(platform_backend=backend, renderer=NullRenderer())
    window = app.add_window(Window())
    option = Checkbox("Include copyright", bounds=Rect(16, 16, 240, 32))
    mount(window, option)
    try:
        app.start()
        app.process_events()
        window.focus_component(option)
        for code, char, activates in (
            (13, "w", False), (32, "u", False), (49, " ", True),
            (36, "\r", True), (76, "\x03", True),
        ):
            option.checked = False
            for kind in (10, 11):  # NSEventTypeKeyDown, NSEventTypeKeyUp
                _send_key(app, window, kind, code, char)
                assert option.pressed is (activates and kind == 10)
            assert option.checked is activates
    finally:
        app.stop()


@pytest.fixture
def handoff_form(monkeypatch):
    from swirui import App
    from swirui.rendering import NullRenderer

    monkeypatch.setattr(App, "run", lambda app: None)
    form = run_path(str(Path(__file__).parents[1] / "examples" / "text_inputs_demo.py"))
    app, window = form["app"], form["window"]
    app.renderer = NullRenderer()

    def press(code, char, **modifiers):
        for kind in (10, 11):
            _send_key(app, window, kind, code, char, **modifiers)

    try:
        app.start()
        app.process_events()
        window.focus_component(form["name"])
        yield form, press
    finally:
        app.stop()


def test_cocoa_palette_notebook_edits_hue_and_switches_pages_only_on_navigation_keys():
    from swirui import App
    from swirui.rendering import NullRenderer

    demo = run_path(str(Path(__file__).parents[1] / "examples" / "responsive_tabs.py"))
    window, tabs = demo["build_demo"]()
    picker = tabs.selected_tab.content
    app = App(renderer=NullRenderer())
    app.add_window(window)

    def press(code, char, **modifiers):
        for kind in (10, 11):
            _send_key(app, window, kind, code, char, **modifiers)

    with app:
        app.process_events()
        window.focus_component(picker)
        original = picker.hex_value
        press(0x22, "i")  # Physical I shares the Windows Page Down value.
        press(0x22, "\x09", ctrl=True, unmodified="i")
        assert picker.hex_value == original and window.focused_component is picker
        assert tabs.selected_key == "accent"
        hue = picker.channel_value("hue")
        press(0x7C, "\uf703")  # Right
        assert picker.channel_value("hue") == pytest.approx(hue + 1 / 360)
        edited = picker.hex_value
        press(0x79, "\uf72d", ctrl=True)  # Ctrl+Page Down
        assert tabs.selected_key == "notes" and window.focused_component is tabs
        press(0x7B, "\uf702")  # Left on the header
        assert tabs.selected_key == "accent" and picker.hex_value == edited


def test_cocoa_split_divider_responds_to_navigation_keys_and_ignores_letters(native_split_demo):
    app, window, split = native_split_demo
    for code, char, expected in (
        (0x23, "p", 0.34),  # P shares the Windows End value.
        (0x7C, "\uf703", 0.39),  # Right
        (0x7B, "\uf702", 0.34),  # Left
        (0x73, "\uf729", 0.20),  # Home
        (0x77, "\uf72b", 0.75),  # End
    ):
        for kind in (10, 11):
            _send_key(app, window, kind, code, char)
        assert split.split_ratio == pytest.approx(expected)


def test_cocoa_range_demo_adjusts_only_the_focused_slider_thumb(native_range_demo):
    demo = native_range_demo
    window, volume, interval = demo["window"], demo["volume"], demo["allowed"]

    def press(code, char):
        for kind in (10, 11):
            _send_key(demo["app"], window, kind, code, char)

    press(0x22, "i")  # I shares the Windows Page Down value.
    assert volume.value == 42
    press(0x7C, "\uf703")  # Right
    assert volume.value == demo["ring"].value == demo["progress"].value == 43
    press(0x30, "\t")
    assert window.focused_component is interval and interval.active_thumb == "lower"
    press(0x22, "i")
    assert interval.lower_value == 20
    press(0x7C, "\uf703")
    press(0x30, "\t")
    assert interval.active_thumb == "upper"
    press(0x7B, "\uf702")  # Left
    assert (interval.lower_value, interval.upper_value) == (25, 75)
    assert demo["range_value"].text == "25–75%"


def test_cocoa_scroll_view_uses_navigation_keys_and_ignores_letters():
    from swirui import App
    from swirui.rendering import NullRenderer

    demo = run_path(str(Path(__file__).parents[1] / "examples" / "core_scroll_view_demo.py"))
    window, scroll = demo["build_demo"]()
    app = App(renderer=NullRenderer())
    app.add_window(window)
    with app:
        app.process_events()
        window.focus_component(scroll)
        for code, char, offset in (
            (0x22, "i", 0),              # I shares the Windows Page Down value
            (0x7D, "\uf701", 40),       # Down
            (0x79, "\uf72d", 376),      # Page Down
            (0x22, "i", 376),
            (0x77, "\uf72b", 400),      # End
            (0x74, "\uf72c", 64),       # Page Up
            (0x73, "\uf729", 0),        # Home
        ):
            for kind in (10, 11):
                _send_key(app, window, kind, code, char)
            assert scroll.scroll_y == offset


def test_cocoa_typing_v_stays_in_the_focused_handoff_field(handoff_form):
    form, press = handoff_form
    window, name, password, notes = (form[key] for key in ("window", "name", "password", "notes"))
    press(9, "v")
    press(9, "V", shift=True)
    assert window.focused_component is name and name.value == "vV"
    assert password.value == ""
    press(48, "\t")
    assert window.focused_component is password
    original_notes = notes.value
    press(9, "v")
    assert window.focused_component is password and password.value == "v"
    assert notes.value == original_notes
    press(48, "\x19", shift=True)
    assert window.focused_component is name


def test_cocoa_name_and_notes_edit_only_on_the_matching_keys(handoff_form):
    form, press = handoff_form
    window, name, notes = form["window"], form["name"], form["notes"]
    submits = []
    name.on("submitted", lambda event: submits.append(event.data["value"]))
    for code, char in zip((0, 8, 37, 31, 8, 40, 13, 31, 15, 40), "Aclockwork", strict=True):
        press(code, char, shift=char.isupper())
    assert name.value == "Aclockwork" and not submits
    press(0x7B, "\uf702")  # left
    press(0x33, "\x7f")  # backward delete
    assert name.value == "Aclockwok"
    press(0x75, "\uf728")  # forward delete
    assert name.value == "Aclockwo"
    # Use the layout's shortcut letter even when its physical key is elsewhere.
    press(0x0C, "\x01", ctrl=True, unmodified="a")
    assert name.selected_text == "Aclockwo"
    press(8, "c")
    assert name.value == "c"
    name.on("submitted", lambda _: window.focus_component(notes))
    notes.value = "Draft"
    notes.select(5, 5)
    press(0x24, "\r")
    assert submits == ["c"] and notes.value == "Draft" and window.focused_component is notes
    press(0x4C, "\x03")  # keypad Enter
    press(13, "w")
    assert notes.value == "Draft\nw"


def test_cocoa_typing_v_keeps_the_active_form_field(monkeypatch):
    from swirui import App
    from swirui.platforms.macos import (
        _NSEventModifierFlagShift,
        _NSEventTypeKeyDown,
        _NSEventTypeKeyUp,
        _NSPoint,
    )

    def exercise(app):
        with app:
            app.process_events()
            backend = app.platform_backend
            window = app.windows[0]
            fields = {node.accessible_name: node for node in window.root.walk()}
            name, password = fields["Display name"], fields["Password"]
            number = backend._send(window.native_handle.value, "windowNumber", ctypes.c_long)
            seen = []
            for event_name in ("key_down", "key_up"):
                window.on(event_name, lambda event: seen.append(event.data["event"]))

            def press(code, text, *, shift=False):
                chars = backend._ns_string(text)
                flags = _NSEventModifierFlagShift if shift else 0
                for kind in (_NSEventTypeKeyDown, _NSEventTypeKeyUp):
                    key = backend._send(
                        backend._class("NSEvent"),
                        "keyEventWithType:location:modifierFlags:timestamp:windowNumber:context:"
                        "characters:charactersIgnoringModifiers:isARepeat:keyCode:",
                        ctypes.c_void_p,
                        (ctypes.c_ulong, _NSPoint, ctypes.c_ulong, ctypes.c_double, ctypes.c_long,
                         ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool,
                         ctypes.c_ushort),
                        kind, _NSPoint(), flags, 0, number, None, chars, chars, False, code,
                    )
                    assert key
                    backend._send(backend._application, "postEvent:atStart:", None,
                                  (ctypes.c_void_p, ctypes.c_bool), key, False)
                app.process_events()

            window.focus_component(name)
            press(0x09, "v")
            assert window.focused_component is name and name.value == "v" and password.value == ""
            press(0x30, "\t")
            assert window.focused_component is password
            press(0x09, "V", shift=True)
            assert window.focused_component is password and password.value == "V"
            press(0x30, "\x19", shift=True)
            assert window.focused_component is name
            assert [event.is_tab for event in seen] == [False, False, True, True] * 2
            assert all(event.key_code == 0x09 for event in seen)

    monkeypatch.setattr(App, "run", exercise)
    run_path(str(Path(__file__).resolve().parents[1] / "examples/text_inputs_demo.py"),
             run_name="__main__")


def test_cocoa_creates_shows_resizes_and_destroys_real_window() -> None:
    from swirui.platforms.macos import MacOSCocoaPlatformBackend

    backend = MacOSCocoaPlatformBackend()
    backend.initialize()
    try:
        displays = backend.displays()
        assert displays
        assert any(display.primary for display in displays)
        assert all(display.width > 0 and display.height > 0 for display in displays)
        assert all(display.scale > 0.0 for display in displays)
        assert all(display.refresh_rate_hz > 0.0 for display in displays)

        handle = backend.create_window(NativeWindowSpec("SwirUI Cocoa smoke", 640, 480))
        assert handle.value > 0
        assert backend.window_scale(handle) > 0.0
        assert backend.window_display(handle) is not None

        backend.show_window(handle)
        backend.set_window_title(handle, "SwirUI Cocoa updated")
        backend.resize_window(handle, 700, 500)

        deadline = time.monotonic() + 3.0
        events = []
        while time.monotonic() < deadline:
            events.extend(backend.poll_events())
            if any(
                event.kind is PlatformEventKind.RESIZE
                and event.width == 700
                and event.height == 500
                for event in events
            ):
                break
            time.sleep(0.01)

        assert any(
            event.kind is PlatformEventKind.RESIZE
            and event.width == 700
            and event.height == 500
            for event in events
        )

        backend.hide_window(handle)
        backend.destroy_window(handle)
        with pytest.raises(ValueError, match="Unknown native window handle"):
            backend.window_scale(handle)
    finally:
        backend.shutdown()


def test_cocoa_app_preserves_logical_geometry_on_scaled_display() -> None:
    from swirui import App, Window
    from swirui.platforms.macos import MacOSCocoaPlatformBackend

    backend = MacOSCocoaPlatformBackend()
    app = App(name="Cocoa geometry smoke", platform_backend=backend)
    window = Window(title="Retina logical geometry", width=640, height=480)
    app.add_window(window)
    app.start()
    try:
        assert window.native_handle is not None
        assert window.scale == pytest.approx(backend.window_scale(window.native_handle))
        assert window.width == 640
        assert window.height == 480
        assert window.pixel_width == round(640 * window.scale)
        assert window.pixel_height == round(480 * window.scale)

        backend.resize_window(
            window.native_handle,
            round(720 * window.scale),
            round(510 * window.scale),
        )
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and (window.width, window.height) != (720, 510):
            app.process_events()
            time.sleep(0.01)

        assert (window.width, window.height) == (720, 510)
        assert window.pixel_width == round(720 * window.scale)
        assert window.pixel_height == round(510 * window.scale)
    finally:
        app.stop()


def test_cocoa_pointer_button_mapping() -> None:
    from swirui.platforms.macos import (
        MacOSCocoaPlatformBackend,
        _NSEventTypeLeftMouseDown,
        _NSEventTypeLeftMouseUp,
        _NSEventTypeRightMouseDown,
        _NSEventTypeRightMouseUp,
    )

    backend = object.__new__(MacOSCocoaPlatformBackend)

    assert (
        backend._pointer_button(_NSEventTypeLeftMouseDown, 0)
        is PointerButton.LEFT
    )
    assert backend._pointer_button(_NSEventTypeLeftMouseUp, 0) is PointerButton.LEFT
    assert (
        backend._pointer_button(_NSEventTypeRightMouseDown, 0)
        is PointerButton.RIGHT
    )
    assert backend._pointer_button(_NSEventTypeRightMouseUp, 0) is PointerButton.RIGHT


def test_cocoa_space_and_return_activate_a_focused_switch() -> None:
    from swirui import App, Switch, Window, mount
    from swirui.platforms.macos import (
        MacOSCocoaPlatformBackend,
        _NSEventTypeKeyDown,
        _NSEventTypeKeyUp,
        _NSPoint,
    )
    from swirui.rendering import Rect

    backend = MacOSCocoaPlatformBackend()
    app = App(platform_backend=backend)
    window = app.add_window(Window(width=400, height=180))
    setting = Switch("Light appearance", bounds=Rect(20, 20, 280, 48))
    mount(window, setting)
    with app:
        app.process_events()
        window.focus_component(setting)
        assert window.native_handle is not None
        number = backend._send(window.native_handle.value, "windowNumber", ctypes.c_long)
        for code, text, activates in (
            (0x20, "u", False), (0x0D, "w", False), (0x31, " ", True),
            (0x24, "\r", True), (0x4C, "\x03", True),
        ):
            before = setting.checked
            characters = backend._ns_string(text)
            for kind in (_NSEventTypeKeyDown, _NSEventTypeKeyUp):
                native = backend._send(
                    backend._class("NSEvent"),
                    "keyEventWithType:location:modifierFlags:timestamp:windowNumber:context:"
                    "characters:charactersIgnoringModifiers:isARepeat:keyCode:",
                    ctypes.c_void_p,
                    (ctypes.c_ulong, _NSPoint, ctypes.c_ulong, ctypes.c_double, ctypes.c_long,
                     ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool,
                     ctypes.c_ushort),
                    kind, _NSPoint(), 0, time.monotonic(), number, None,
                    characters, characters, False, code,
                )
                assert native
                backend._send(backend._application, "postEvent:atStart:", None,
                              (ctypes.c_void_p, ctypes.c_bool), native, True)
                app.process_events()
                assert setting.pressed == (kind == _NSEventTypeKeyDown and activates)
            assert setting.checked == (not before if activates else before)
            assert window.focused_component is setting
