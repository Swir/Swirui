from __future__ import annotations

import ctypes
import sys

import pytest

from swirui import App, Button, Panel, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import WgpuRenderer
from swirui.rendering.geometry import Rect
from swirui.rendering.scene import SceneNodeKind
from swirui.widgets.autocomplete import Autocomplete

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-native autocomplete gate",
)

_WINDOW = NativeWindowHandle(1)


def _event(kind: PlatformEventKind, *, key_code: int | None = None) -> PlatformEvent:
    return PlatformEvent(kind=kind, window=_WINDOW, key_code=key_code)


def test_autocomplete_compiles_popup_and_accepts_with_native_core() -> None:
    import _swirui_native as native

    assert native.core_version()
    assert native.enabled_backends()

    control = Autocomplete(
        "Sw",
        bounds=Rect(20.0, 20.0, 420.0, 46.0),
        items=("SwirUI", "SwirEngine", "SwirPhotoClean"),
        accessible_name="Framework autocomplete",
    )
    control.emit("focus_gained")
    scene = control.build_scene_node()
    text_nodes = [
        node
        for node in scene.walk()
        if node.kind is SceneNodeKind.TEXT and ":suggestion:" in node.key
    ]

    assert not scene.clip_to_bounds
    assert [node.text for node in text_nodes] == [
        "SwirUI",
        "SwirEngine",
        "SwirPhotoClean",
    ]

    control.emit(
        "key_down",
        event=_event(PlatformEventKind.KEY_DOWN, key_code=0x28),
    )
    accepted = control.emit(
        "key_down",
        event=_event(PlatformEventKind.KEY_DOWN, key_code=0x0D),
    )
    assert accepted.default_prevented
    assert control.value == "SwirUI"
    assert not control.suggestions_open


def test_clicking_popup_over_a_button_selects_the_visible_row() -> None:
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.Autocomplete.{id(backend):x}"
    renderer = WgpuRenderer()
    app = App("Autocomplete", platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=400, height=240))
    field = Autocomplete("Sw", bounds=Rect(24, 20, 300, 44), items=("SwirUI", "SwirEngine"),
                         z_index=5, key="ideas")
    button = Button("Under popup", bounds=Rect(20, 64, 320, 140))
    clicks = []
    button.on("click", lambda _: clicks.append(True))
    panel = Panel(bounds=Rect(0, 0, 400, 240))
    panel.add(button, field)
    mount(window, panel)
    try:
        app.start()
        app.process_events()
        window.focus_component(field)
        assert window.native_handle is not None and window.scene is not None
        assert renderer.persistent_context_count == 1
        send = backend._user32.SendMessageW
        send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        send.restype = ctypes.c_ssize_t
        hwnd = window.native_handle.value
        row = next(n.bounds for n in window.scene.walk() if n.key == "ideas:suggestion:1")
        x = round((field.bounds.right - 3) * window.scale)
        y = round((row.y + row.height / 2) * window.scale)
        point = (y << 16) | x
        send(hwnd, 0x0201, 1, point)
        app.process_events()
        assert field.selected_suggestion == "SwirEngine" and field.value == "Sw"
        renderer.render(window, window.root)
        send(hwnd, 0x0202, 0, point)
        app.process_events()
        assert field.value == "SwirEngine" and not field.suggestions_open
        assert window.focused_component is field and not clicks
        assert window.pointer_capture_component is None and renderer.persistent_context_count == 1
    finally:
        app.stop()
