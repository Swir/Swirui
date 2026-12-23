"""Exercise keyboard input in the example applications through native event queues."""

import ctypes
import os
import sys
from functools import partial
from pathlib import Path
from runpy import run_path
from uuid import uuid4

import pytest

from swirui import App


def _post_cocoa_key(backend, window, code, text, *, flags=0, equivalent=None, key_up=False):
    from swirui.platforms.macos import _NSEventTypeKeyDown, _NSEventTypeKeyUp, _NSPoint

    characters = backend._ns_string(text)
    basic = characters if equivalent is None else backend._ns_string(equivalent)
    number = backend._send(window, "windowNumber", ctypes.c_long)
    event = backend._send(
        backend._class("NSEvent"),
        "keyEventWithType:location:modifierFlags:timestamp:windowNumber:context:"
        "characters:charactersIgnoringModifiers:isARepeat:keyCode:",
        ctypes.c_void_p,
        (ctypes.c_ulong, _NSPoint, ctypes.c_ulong, ctypes.c_double, ctypes.c_long,
         ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_bool, ctypes.c_ushort),
        _NSEventTypeKeyUp if key_up else _NSEventTypeKeyDown,
        _NSPoint(), flags, 0, number, None, characters, basic, False, code,
    )
    assert event
    backend._send(backend._application, "postEvent:atStart:", None,
                  (ctypes.c_void_p, ctypes.c_bool), event, False)


def _post_x11_key(backend, window, keysym, *, state=0):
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
    key.xkey.state = state
    key.xkey.keycode = x11.XKeysymToKeycode(backend._display, keysym)
    assert key.xkey.keycode
    assert x11.XSendEvent(backend._display, window, 0, _KeyPressMask, ctypes.byref(key))
    x11.XSync(backend._display, 0)


pytestmark = pytest.mark.skipif(
    sys.platform != "darwin"
    and not (sys.platform.startswith("linux") and os.environ.get("DISPLAY")),
    reason="Requires a Cocoa desktop or an X11 display",
)


def _press(app, window, cocoa_code, keysym, text, *, clipboard_shortcut=False):
    handle = window.native_handle.value
    if sys.platform == "darwin":
        from swirui.platforms.macos import _NSEventModifierFlagCommand

        flags = _NSEventModifierFlagCommand if clipboard_shortcut else 0
        _post_cocoa_key(app.platform_backend, handle, cocoa_code, text, flags=flags)
    else:
        from swirui.platforms.linux import _ControlMask

        state = _ControlMask if clipboard_shortcut else 0
        _post_x11_key(app.platform_backend, handle, keysym, state=state)
    app.process_events()


def test_ink_inspector_paste_adjust_opacity_and_copy(monkeypatch):
    import swirui
    from swirui import rendering

    clipboard = swirui.MemoryClipboard("#6C43C880")
    monkeypatch.setattr(swirui, "Window", partial(swirui.Window, clipboard=clipboard))
    # Exercise the demo's real input loop on Cocoa and X11. Its GPU renderer targets Win32.
    monkeypatch.setattr(rendering, "WgpuRenderer", rendering.NullRenderer)

    def exercise(app):
        with app:
            app.process_events()
            window = app.windows[0]
            picker = window.root.find("demo-color-picker")
            window.focus_component(picker)
            old_color = picker.hex_value
            _press(app, window, 0x26, ord("'"), "j")
            assert picker.hex_value == old_color and picker.active_channel == "hue"
            _press(app, window, 0x09, ord("v"), "v", clipboard_shortcut=True)
            assert picker.hex_value == "#6C43C880"
            _press(app, window, 0x7E, 0xFF52, "\uf700")
            _press(app, window, 0x7C, 0xFF53, "\uf703")
            assert picker.active_channel == "alpha" and picker.hex_value == "#6C43C883"
            _press(app, window, 0x08, ord("c"), "c", clipboard_shortcut=True)
            assert clipboard.read_text() == "#6C43C883" and window.focused_component is picker

    monkeypatch.setattr(App, "run", exercise)
    run_path(str(Path(__file__).resolve().parents[1] / "examples/color_picker_demo.py"),
             run_name="__main__")


def test_native_demo_types_a_workspace_query_before_invoking(monkeypatch):
    def exercise(app):
        with app:
            app.process_events()
            window = app.windows[0]
            palette = window.root.find("demo-palette")
            window.focus_component(palette)
            invoked = []
            palette.on("command_invoked", lambda event: invoked.append(event.data["key"]))

            for code, char in zip((0x0D, 0x1F, 0x0F, 0x28), "work", strict=True):
                _press(app, window, code, ord(char), char)
            assert palette.query == "work" and not invoked
            assert [item.key for item in palette.filtered_items] == ["open"]
            _press(app, window, 0x24, 0xFF0D, "\r")
            assert invoked == ["open"]
            _press(app, window, 0x35, 0xFF1B, "\x1b")
            assert not palette.visible and window.focused_component.key == "show-palette"

    monkeypatch.setattr(App, "run", exercise)
    run_path(str(Path(__file__).resolve().parents[1] / "examples/context_commands_demo.py"),
             run_name="__main__")


def test_native_handoff_form_edits_text_and_handles_return(monkeypatch):
    def exercise(app):
        with app:
            app.process_events()
            window = app.windows[0]
            fields = {node.accessible_name: node for node in window.root.walk()}
            name, notes = fields["Display name"], fields["Notes"]
            submitted = []
            name.on("submitted", lambda event: submitted.append(event.data["value"]))
            window.focus_component(name)
            name.value = "az"
            name.select(1, 1)
            for code, char in zip((0x08, 0x1F, 0x08, 0x1F, 0x00, 0x2F, 0x0D),
                                  "cocoa.w", strict=True):
                _press(app, window, code, ord(char), char)
            assert name.value == "acocoa.wz" and not submitted
            _press(app, window, 0x7B, 0xFF51, "\uf702")
            _press(app, window, 0x33, 0xFF08, "\x7f")
            _press(app, window, 0x24, 0xFF0D, "\r")
            assert submitted == ["acocoawz"] and window.focused_component is name

            window.focus_component(notes)
            notes.value = "Cover artwork"
            notes.select(5, 6)
            _press(app, window, 0x24, 0xFF0D, "\r")
            assert notes.value == "Cover\nartwork" and notes.caret_index == 6

    monkeypatch.setattr(App, "run", exercise)
    run_path(str(Path(__file__).resolve().parents[1] / "examples/text_inputs_demo.py"),
             run_name="__main__")


@pytest.mark.skipif(sys.platform != "darwin", reason="Uses AppKit Command key equivalents")
def test_cocoa_shortcuts_keep_the_handoff_form_text_intact(monkeypatch):
    from swirui.platforms.macos import _NSEventModifierFlagCommand, _NSEventModifierFlagOption

    def exercise(app):
        with app:
            app.process_events()
            window = app.windows[0]
            fields = {node.accessible_name: node for node in window.root.walk()}
            name, notes = fields["Display name"], fields["Notes"]
            name.value, notes.value = "Project handoff", "Draft notes"
            window.focus_component(name)
            name.select(0, 7)
            shortcuts, releases, typed = [], [], []

            def shortcut(event):
                key = event.data["event"]
                if key.meta:
                    shortcuts.append(key.key_equivalent)
                    if key.key_equivalent == "s":
                        window.focus_component(notes)
                        notes.select(0, 5)

            window.on("key_down", shortcut)
            window.on("key_up", lambda e: releases.append(e.data["event"].key_equivalent))
            window.on("text_input", lambda e: typed.append(e.data["event"].text))

            def press(code, text, flags, equivalent):
                for key_up in (False, True):
                    _post_cocoa_key(app.platform_backend, window.native_handle.value, code, text,
                                    flags=flags, equivalent=equivalent, key_up=key_up)
                app.process_events()

            # AppKit supplies the layout's shortcut letter independently of the physical position.
            press(0x0C, "a", _NSEventModifierFlagCommand, "a")
            assert name.value == name.selected_text == "Project handoff"
            press(0x01, "s", _NSEventModifierFlagCommand, "s")
            assert shortcuts == releases == ["a", "s"] and typed == []
            assert window.focused_component is notes and notes.selected_text == "Draft"
            press(0x01, "ß", _NSEventModifierFlagOption, "s")
            assert typed == ["ß"] and notes.value == "ß notes"

    monkeypatch.setattr(App, "run", exercise)
    run_path(str(Path(__file__).resolve().parents[1] / "examples/text_inputs_demo.py"),
             run_name="__main__")


@pytest.mark.skipif(sys.platform != "darwin", reason="Uses a private macOS pasteboard")
def test_copy_studio_theme_to_another_window_and_exchange_text_with_appkit(monkeypatch):
    from swirui import ClipboardError, TextArea, ThemePackage, Window, mount
    from swirui.platforms import macos
    from swirui.rendering import Rect
    from swirui.studio_suite import StudioSuite

    name = f"org.swirui.test.{uuid4().hex}"
    monkeypatch.setattr(macos, "MacOSTextClipboard", partial(macos.MacOSTextClipboard, name=name))
    app = App("Studio clipboard test")
    studio_window = app.add_window(Window())
    editor_window = app.add_window(Window())
    studio = StudioSuite()
    editor = TextArea("Replace this", bounds=Rect(0, 0, 350, 200))
    mount(studio_window, studio)
    mount(editor_window, editor)
    with app:
        backend = app.platform_backend
        board = backend._send(backend._class("NSPasteboard"), "pasteboardWithName:",
                              ctypes.c_void_p, (ctypes.c_void_p,), backend._ns_string(name))
        assert board
        text_type = backend._ns_string("public.utf8-plain-text")

        def shortcut(code, letter):
            _post_cocoa_key(backend, editor_window.native_handle.value, code, letter,
                            flags=macos._NSEventModifierFlagCommand)
            app.process_events()

        try:
            app.process_events()
            backend._send(board, "clearContents", ctypes.c_long)
            assert editor_window.get_clipboard_text() is None
            preview = studio.preview
            preview.project.value = "Żuraw 🌗"
            studio.settings.set_accent("#7FE0BF")
            preview.copy_theme.emit("click")
            assert preview.result.text == "Copied dark and light theme JSON."
            editor_window.focus_component(editor)
            editor.select_all()
            shortcut(0x09, "v")
            package = ThemePackage.loads(editor.value)
            assert package.name == "Żuraw 🌗" and set(package.themes) == {"dark", "light"}
            assert package.dumps() == preview.theme_package().dumps()

            external = "Szkło 🌗\r\n\tKość"
            backend._send(board, "clearContents", ctypes.c_long)
            assert backend._send(board, "setString:forType:", ctypes.c_bool,
                                 (ctypes.c_void_p, ctypes.c_void_p),
                                 backend._ns_string(external), text_type)
            assert editor_window.get_clipboard_text() == "Szkło 🌗\n\tKość"
            editor.select_all()
            shortcut(0x09, "v")
            assert editor.value == "Szkło 🌗\n\tKość"
            editor.select(0, 7)
            shortcut(0x07, "x")
            assert editor.value == "\n\tKość"
            string = backend._send(board, "stringForType:", ctypes.c_void_p,
                                   (ctypes.c_void_p,), text_type)
            assert backend._send(string, "UTF8String", ctypes.c_char_p) == "Szkło 🌗".encode()
            editor.select_all()
            shortcut(0x08, "c")
            assert studio_window.get_clipboard_text() == editor.value
            with pytest.raises(ClipboardError):
                editor_window.set_clipboard_text("bad\0text")
            assert studio_window.get_clipboard_text() == editor.value
            editor_window.set_clipboard_text("")
            assert studio_window.get_clipboard_text() == ""
        finally:
            backend._send(board, "releaseGlobally", None)
