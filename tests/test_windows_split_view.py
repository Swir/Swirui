import ctypes
import sys
import time
from typing import Any

import pytest

from swirui import App, Button, Component, Input, SplitView, Window, mount
from swirui.platforms import PlatformEvent
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Rect, SceneNodeKind, WgpuRenderer


class _SplitViewBackend(Win32PlatformBackend):
    """Keep synchronous HWND input separate from queued desktop pointer motion."""

    def __init__(self) -> None:
        super().__init__()
        self._class_name = f"SwirUI.SplitView.{id(self):x}"
        self.direct_input = False

    def poll_events(self) -> tuple[PlatformEvent, ...]:
        if not self.direct_input:
            return super().poll_events()
        # SendMessageW already ran the real window procedure. Defer the OS
        # message pump until capture ends, without moving the system cursor.
        events = tuple(self._events)
        self._events.clear()
        return events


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
    user32.PostMessageW.argtypes = user32.SendMessageW.argtypes
    user32.PostMessageW.restype = ctypes.c_int
    return user32


def _lparam(x: int, y: int) -> int:
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


@pytest.mark.skipif(sys.platform != "win32", reason="SplitView native smoke requires Windows")
def test_pane_editor_caret_and_selection_follow_native_pointer_after_resize() -> None:
    renderer = WgpuRenderer()
    backend = _SplitViewBackend()
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=600, height=280))
    field = Input("main.py", bounds=Rect(16, 20, 160, 42))
    split = SplitView(bounds=Rect(24, 24, 530, 180), first=Component(), second=field)
    mount(window, split)
    user32 = _user32()
    try:
        app.start()
        app.process_events()
        hwnd = window.native_handle.value
        context = renderer._contexts[hwnd]

        def mouse(msg, flags, x, y):
            px, py = round(x * window.scale), round(y * window.scale)
            user32.SendMessageW(hwnd, msg, flags, _lparam(px, py))
            app.process_events()

        def pixels(x, y):
            app.render_pending(app._frame_schedulers[window].stats.last_frame_time + 1)
            width, _, rgba = context.read_scene_rgba()
            x1, y1, x2, y2 = (round(v * window.scale) for v in (x, y, x + 84, y + 42))
            return b"".join(rgba[4 * (row * width + x1):4 * (row * width + x2)]
                            for row in range(y1, y2))

        for ratio in (.32, .58):
            split.split_ratio = ratio
            x = split.second_pane_bounds.x + field.bounds.x
            y = split.second_pane_bounds.y + field.bounds.y
            backend.direct_input = True
            mouse(0x0201, 1, x + 3, y + 19)
            assert window.focused_component is field and field.caret_index == 0
            start = pixels(x, y)
            mouse(0x0200, 1, x + 110, y + 19)
            mouse(0x0202, 0, x + 110, y + 19)
            backend.direct_input = False
            app.process_events()
            assert field.selected_text == "main.py" and window.pointer_capture_component is None
            assert pixels(x, y) != start
            user32.SendMessageW(hwnd, 0x0100, 0x25, 1)  # Left
            user32.SendMessageW(hwnd, 0x0101, 0x25, 1)
            app.process_events()
            assert field.caret_index == 0 and split.split_ratio == ratio
        assert renderer._contexts[hwnd] is context
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="SplitView native smoke requires Windows")
def test_split_view_resizes_panes_in_real_win32_wgpu_session() -> None:
    renderer = WgpuRenderer()
    backend = _SplitViewBackend()
    app = App("SwirUI SplitView smoke", platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(title="SwirUI SplitView", width=720, height=420))
    root = Component("root")
    split = SplitView(
        key="native-split",
        bounds=Rect(32.0, 32.0, 600.0, 280.0),
        first=Button(
            "Explorer pane",
            key="explorer-pane",
            bounds=Rect(20.0, 24.0, 180.0, 48.0),
        ),
        second=Button(
            "Editor pane",
            key="editor-pane",
            bounds=Rect(20.0, 24.0, 220.0, 48.0),
        ),
        split_ratio=0.45,
        divider_size=10.0,
        accessible_name="Workspace split",
    )
    root.add(split)
    runtime = mount(window, root)

    try:
        app.start()
        assert window.native_handle is not None
        assert renderer.frames_rendered == 1
        assert renderer.persistent_context_count == 1
        initial_contexts = renderer.persistent_context_count
        hwnd = window.native_handle.value
        user32 = _user32()

        app.process_events()
        divider = split.divider_bounds
        down_x = max(1, round((divider.x + divider.width * 0.5) * window.scale))
        down_y = max(1, round((divider.y + 70.0) * window.scale))
        backend.direct_input = True
        user32.SendMessageW(
            ctypes.c_void_p(hwnd),
            0x0201,
            0x0001,
            _lparam(down_x, down_y),
        )
        app.process_events()
        assert window.focused_component is split
        assert split.dragging is True
        user32.GetCapture.restype = ctypes.c_void_p
        assert user32.GetCapture() == hwnd

        move_x = max(1, round(430.0 * window.scale))
        move_y = max(1, round(90.0 * window.scale))
        # A queued desktop move can follow a synchronous drag during capture.
        # Reproduce that ordering with a message addressed only to our own HWND.
        assert user32.PostMessageW(
            hwnd, 0x0200, 0, _lparam(round(348 * window.scale), move_y)
        )
        user32.SendMessageW(
            ctypes.c_void_p(hwnd),
            0x0200,
            0x0001,
            _lparam(move_x, move_y),
        )
        app.process_events()
        assert split.split_ratio > 0.6
        assert split.divider_bounds.x == pytest.approx(425, abs=1)
        assert runtime.generation > 1

        user32.SendMessageW(
            ctypes.c_void_p(hwnd),
            0x0202,
            0,
            _lparam(round(800 * window.scale), round(450 * window.scale)),
        )
        app.process_events()
        assert split.dragging is False
        assert split.split_ratio == split.max_ratio
        assert window.pointer_capture_component is None and user32.GetCapture() is None
        backend.direct_input = False
        app.process_events()
        assert split.split_ratio == split.max_ratio

        app.invalidate(window)
        assert app.render_pending(time.monotonic() + 1.0) == 1
        assert renderer.persistent_context_count == initial_contexts
        assert window.scene is not None
        divider_node = next(
            node
            for node in window.scene.walk()
            if node.key == "native-split" and node.kind is SceneNodeKind.RECTANGLE
        )
        editor = next(
            node for node in window.scene.walk() if node.key == "editor-pane"
        )
        assert divider_node.bounds == split.divider_bounds
        assert editor.bounds.x == pytest.approx(split.second_pane_bounds.x + 20.0)
    finally:
        app.stop()
