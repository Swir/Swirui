from __future__ import annotations

import ctypes
import sys
import time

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
