"""Exercise the command demo through the native desktop event queues."""

import ctypes
import os
import sys
from pathlib import Path
from runpy import run_path

import pytest

from swirui import App


def _post_cocoa_key(backend, window, code, text):
    from swirui.platforms.macos import _NSEventTypeKeyDown, _NSPoint

    characters = backend._ns_string(text)
    number = backend._send(window, "windowNumber", ctypes.c_long)
    event = backend._send(
        backend._class("NSEvent"),
        "keyEventWithType:location:modifierFlags:timestamp:windowNumber:context:"
        "characters:charactersIgnoringModifiers:isARepeat:keyCode:",
        ctypes.c_void_p,
        (ctypes.c_ulong, _NSPoint, ctypes.c_ulong, ctypes.c_double, ctypes.c_long,
         ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool, ctypes.c_ushort),
        _NSEventTypeKeyDown, _NSPoint(), 0, 0, number, None, characters, characters, False, code,
    )
    assert event
    backend._send(backend._application, "postEvent:atStart:", None,
                  (ctypes.c_void_p, ctypes.c_bool), event, False)


def _post_x11_key(backend, window, keysym):
    from swirui.platforms.linux import _KeyPress, _KeyPressMask, _XEvent

    x11 = backend._x11
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XKeysymToKeycode.restype = ctypes.c_ubyte
    x11.XSendEvent.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.POINTER(_XEvent),
    ]
    x11.XSendEvent.restype = ctypes.c_int
    key = _XEvent()
    key.xkey.type = _KeyPress
    key.xkey.display = backend._display
    key.xkey.window = window
    key.xkey.root = backend._root
    key.xkey.same_screen = 1
    key.xkey.keycode = x11.XKeysymToKeycode(backend._display, keysym)
    assert key.xkey.keycode
    assert x11.XSendEvent(backend._display, window, 0, _KeyPressMask, ctypes.byref(key))
    x11.XSync(backend._display, 0)


@pytest.mark.skipif(
    sys.platform != "darwin"
    and not (sys.platform.startswith("linux") and os.environ.get("DISPLAY")),
    reason="Requires a Cocoa desktop or an X11 display",
)
def test_native_demo_types_a_workspace_query_before_invoking(monkeypatch):
    def exercise(app):
        with app:
            app.process_events()
            window = app.windows[0]
            handle = window.native_handle.value
            palette = window.root.find("demo-palette")
            window.focus_component(palette)
            invoked = []
            palette.on("command_invoked", lambda event: invoked.append(event.data["key"]))

            def press(cocoa_code, keysym, text):
                if sys.platform == "darwin":
                    _post_cocoa_key(app.platform_backend, handle, cocoa_code, text)
                else:
                    _post_x11_key(app.platform_backend, handle, keysym)
                app.process_events()

            for code, char in zip((0x0D, 0x1F, 0x0F, 0x28), "work", strict=True):
                press(code, ord(char), char)
            assert palette.query == "work" and not invoked
            assert [item.key for item in palette.filtered_items] == ["open"]
            press(0x24, 0xFF0D, "\r")
            assert invoked == ["open"]
            press(0x35, 0xFF1B, "\x1b")
            assert not palette.visible and window.focused_component.key == "show-palette"

    monkeypatch.setattr(App, "run", exercise)
    run_path(str(Path(__file__).resolve().parents[1] / "examples/context_commands_demo.py"),
             run_name="__main__")
