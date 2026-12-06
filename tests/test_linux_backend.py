from __future__ import annotations

import ctypes
import os
import sys
import time
from pathlib import Path
from runpy import run_path

import pytest

from swirui.platforms import NativeWindowSpec, PlatformEventKind, PointerButton

pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="The X11 backend is Linux-only.",
)


def test_linux_factory_selects_x11_when_display_is_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from swirui.platforms.factory import create_platform_backend

    monkeypatch.setenv("DISPLAY", os.environ.get("DISPLAY", ":99"))
    backend = create_platform_backend()

    assert backend.name == "x11"


def test_linux_factory_keeps_headless_backend_without_display(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from swirui.platforms.factory import create_platform_backend

    monkeypatch.delenv("DISPLAY", raising=False)
    backend = create_platform_backend()

    assert backend.name == "headless"


def test_x11_normalizes_tab_and_pointer_buttons() -> None:
    from swirui.platforms.linux import LinuxX11PlatformBackend

    assert LinuxX11PlatformBackend._normalize_key_code(0xFF09) == 0x09
    assert LinuxX11PlatformBackend._normalize_key_code(0xFE20) == 0x09
    assert LinuxX11PlatformBackend._normalize_key_code(ord("A")) == ord("A")
    assert LinuxX11PlatformBackend._pointer_button(1) is PointerButton.LEFT
    assert LinuxX11PlatformBackend._pointer_button(2) is PointerButton.MIDDLE
    assert LinuxX11PlatformBackend._pointer_button(3) is PointerButton.RIGHT
    assert LinuxX11PlatformBackend._pointer_button(4) is None


def _send_key(app, window, keysym, kind, *, state=0):
    from swirui.platforms.linux import _XEvent

    backend = app.platform_backend
    x11, display = backend._x11, backend._display
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XKeysymToKeycode.restype = ctypes.c_uint8
    x11.XPutBackEvent.argtypes = [ctypes.c_void_p, ctypes.POINTER(_XEvent)]
    event = _XEvent()
    event.type = kind
    event.xkey.display = display
    event.xkey.window = window.native_handle.value
    event.xkey.keycode = x11.XKeysymToKeycode(display, keysym)
    event.xkey.state = state
    assert event.xkey.keycode
    x11.XPutBackEvent(display, ctypes.byref(event))
    app.process_events()


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="A real X11 display is required.")
def test_x11_checkbox_activates_on_return_and_keypad_enter():
    from swirui import App, Checkbox, Window, mount
    from swirui.platforms.linux import LinuxX11PlatformBackend
    from swirui.rendering import NullRenderer, Rect

    backend = LinuxX11PlatformBackend()
    app = App(platform_backend=backend, renderer=NullRenderer())
    window = app.add_window(Window())
    option = Checkbox("Include copyright", bounds=Rect(16, 16, 240, 32))
    mount(window, option)
    try:
        app.start()
        app.process_events()
        window.focus_component(option)
        for keysym in (0xFF0D, 0xFF8D, 0x20):
            option.checked = False
            for kind in (2, 3):  # KeyPress, KeyRelease
                _send_key(app, window, keysym, kind)
                assert option.pressed is (kind == 2)
            assert option.checked
    finally:
        app.stop()


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="A real X11 display is required.")
def test_x11_edits_name_and_notes_in_project_handoff(monkeypatch):
    from swirui import App
    from swirui.rendering import NullRenderer

    monkeypatch.setattr(App, "run", lambda self: None)
    demo = run_path(str(Path(__file__).resolve().parents[1] / "examples/text_inputs_demo.py"))
    app, window = demo["app"], demo["window"]
    name, notes = demo["name"], demo["notes"]
    app.renderer = NullRenderer()

    def stroke(keysym, state=0):
        for kind in (2, 3):
            _send_key(app, window, keysym, kind, state=state)

    try:
        app.start()
        app.process_events()
        window.focus_component(name)
        name.value = "coverpng"
        name.select(5, 5)
        stroke(ord("."))
        assert name.value == "cover.png"
        stroke(ord("'"))
        assert name.value == "cover.'png"
        stroke(0xFF08)  # BackSpace
        stroke(0xFF51)  # Left
        stroke(0xFFFF)  # Delete
        assert name.value == "coverpng" and name.selection_end == 5
        stroke(ord("a"), state=4)  # Ctrl+A
        assert name.selected_text == "coverpng"
        stroke(0xFF09)
        assert window.focused_component is demo["password"]
        stroke(0xFF09, state=1)
        assert window.focused_component is name

        notes.value = "Draft"
        notes.select(2, 2)
        name.on("submitted", lambda _event: window.focus_component(notes))
        stroke(0xFF0D)  # Return submits, moving focus without editing Notes
        assert demo["status"].text == "Name submitted: coverpng"
        assert window.focused_component is notes and notes.value == "Draft"
        stroke(0xFF8D)  # KP_Enter
        assert notes.value == "Dr\naft"
    finally:
        app.stop()


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="A real X11 display is required.")
def test_x11_palette_notebook_keeps_punctuation_separate_from_color_and_tab_commands():
    from swirui import App
    from swirui.rendering import NullRenderer

    demo = run_path(str(Path(__file__).parents[1] / "examples" / "responsive_tabs.py"))
    window, tabs = demo["build_demo"]()
    picker = tabs.selected_tab.content
    app = App(renderer=NullRenderer())
    app.add_window(window)

    def press(keysym, *, state=0):
        for kind in (2, 3):
            _send_key(app, window, keysym, kind, state=state)

    with app:
        app.process_events()
        window.focus_component(tabs)
        press(ord("'"))  # Apostrophe shares the Windows Right Arrow value.
        assert tabs.selected_key == "accent"
        press(0xFF09)  # Tab into the picker
        assert window.focused_component is picker
        original = picker.hex_value
        press(ord("'"))
        assert picker.hex_value == original
        hue = picker.channel_value("hue")
        press(0xFF55)  # Page Up adjusts the hue by ten degrees.
        assert picker.channel_value("hue") == pytest.approx(hue + 10 / 360)
        edited = picker.hex_value
        press(0xFF56, state=4)  # Ctrl+Page Down
        assert tabs.selected_key == "notes" and window.focused_component is tabs
        press(0xFF55, state=4)  # Ctrl+Page Up
        assert tabs.selected_key == "accent" and picker.hex_value == edited


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="A real X11 display is required.")
def test_x11_keypad_navigates_render_quality_only_when_it_sends_an_arrow(monkeypatch):
    from swirui import App
    from swirui.rendering import NullRenderer

    example = Path(__file__).parents[1] / "examples" / "core_toggles_demo.py"
    monkeypatch.setattr(sys, "argv", [str(example)])
    monkeypatch.setattr(App, "run", lambda self: 0)
    demo = run_path(str(example))
    app, window = demo["app"], demo["window"]
    balanced, ultra = demo["quality_balanced"], demo["quality_ultra"]
    app.renderer = NullRenderer()
    with app:
        app.process_events()
        window.focus_component(balanced)
        backend = app.platform_backend
        modifiers = backend._x11.XkbKeysymToModifiers
        modifiers.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        modifiers.restype = ctypes.c_uint
        num_lock = modifiers(backend._display, 0xFF7F)  # XK_Num_Lock
        if not num_lock:
            pytest.skip("The X11 keymap has no Num Lock modifier.")

        def press(symbol, state=0):
            for kind in (2, 3):
                _send_key(app, window, symbol, kind, state=state)

        press(0xFF99, num_lock)  # Same physical key, digit 2.
        assert balanced.checked and window.focused_component is balanced
        press(0xFF99)  # KP_Down
        assert ultra.checked and window.focused_component is ultra
        assert demo["status"].text.startswith("Ultra quality")
        press(0xFF09)
        assert window.focused_component is demo["telemetry"]
        press(0xFF09, state=1)
        assert window.focused_component is ultra
        press(0xFF97, num_lock)  # Same physical key, digit 8.
        assert ultra.checked and window.focused_component is ultra
        press(0xFF97)  # KP_Up
        assert balanced.checked and window.focused_component is balanced


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="A real X11 display is required.")
def test_x11_split_divider_responds_to_navigation_keys_and_ignores_apostrophe(native_split_demo):
    app, window, split = native_split_demo
    for keysym, expected in (
        (ord("'"), 0.34),  # Apostrophe shares the Windows Right value.
        (0xFF53, 0.39),  # Right
        (0xFF96, 0.34),  # Keypad Left
        (0xFF50, 0.20),  # Home
        (0xFF57, 0.75),  # End
    ):
        for kind in (2, 3):
            _send_key(app, window, keysym, kind)
        assert split.split_ratio == pytest.approx(expected)


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="A real X11 display is required.")
def test_x11_range_demo_adjusts_progress_and_range_with_navigation_keys(native_range_demo):
    demo = native_range_demo
    window, volume, interval = demo["window"], demo["volume"], demo["allowed"]

    def press(keysym, *, state=0):
        for kind in (2, 3):
            _send_key(demo["app"], window, keysym, kind, state=state)

    press(ord("'"))  # Apostrophe shares the Windows Right Arrow value.
    assert volume.value == 42
    press(0xFF55)  # Page Up
    assert volume.value == demo["progress"].value == demo["ring"].value == 52
    press(0xFF09)  # Tab to lower thumb
    press(ord("'"))
    assert interval.lower_value == 20
    press(0xFF53)  # Right
    press(0xFF09)  # Tab to upper thumb
    press(0xFF51)  # Left
    assert (interval.lower_value, interval.upper_value) == (25, 75)
    press(0xFF09, state=1)  # Shift+Tab returns to the lower thumb.
    press(0xFF50)  # Home
    assert interval.lower_value == 0 and demo["range_value"].text == "0–75%"


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="A real X11 display is required.")
def test_x11_scroll_view_responds_to_navigation_keys():
    from swirui import App
    from swirui.rendering import NullRenderer

    demo = run_path(str(Path(__file__).parents[1] / "examples" / "core_scroll_view_demo.py"))
    window, scroll = demo["build_demo"]()
    app = App(renderer=NullRenderer())
    app.add_window(window)
    with app:
        app.process_events()
        window.focus_component(scroll)
        for keysym, offset in (
            (0xFF56, 336),  # Page Down
            (0xFF52, 296),  # Up
            (0xFF57, 400),  # End
            (0xFF55, 64),   # Page Up
            (0xFF50, 0),    # Home
        ):
            for kind in (2, 3):
                _send_key(app, window, keysym, kind)
            assert scroll.scroll_y == offset


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="A real X11 display is required.")
def test_x11_creates_maps_resizes_and_destroys_real_window() -> None:
    from swirui.platforms.linux import LinuxX11PlatformBackend

    backend = LinuxX11PlatformBackend()
    backend.initialize()
    try:
        displays = backend.displays()
        assert len(displays) == 1
        assert displays[0].width > 0
        assert displays[0].height > 0
        assert displays[0].primary is True

        handle = backend.create_window(NativeWindowSpec("SwirUI X11 smoke", 640, 480))
        assert handle.value > 0
        assert backend.window_scale(handle) == 1.0
        assert backend.window_display(handle) == displays[0]

        backend.show_window(handle)
        backend.set_window_title(handle, "SwirUI X11 updated")
        backend.resize_window(handle, 700, 500)

        deadline = time.monotonic() + 2.0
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
