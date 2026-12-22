"""Normalize a drag with mid-gesture Shift changes without opening native windows."""

from types import SimpleNamespace

from swirui.platforms import NativeWindowHandle, PlatformEventKind
from swirui.platforms import _windows_legacy as win
from swirui.platforms import linux as x11
from swirui.platforms import macos as cocoa
from swirui.platforms.linux_scroll import LinuxX11PlatformBackend
from swirui.platforms.macos_scroll import MacOSCocoaPlatformBackend
from swirui.platforms.windows_scroll import Win32PlatformBackend

HANDLE = NativeWindowHandle(99)
DRAG = (
    (PlatformEventKind.POINTER_DOWN, True),
    (PlatformEventKind.POINTER_MOVE, False),
    (PlatformEventKind.POINTER_MOVE, True),
    (PlatformEventKind.POINTER_UP, True),
)


def test_x11_drag_uses_shift_from_each_button_or_motion_event():
    backend = object.__new__(LinuxX11PlatformBackend)
    backend._windows = {HANDLE: object()}
    kinds = (x11._ButtonPress, x11._MotionNotify, x11._MotionNotify, x11._ButtonRelease)
    for kind, (expected, shift) in zip(kinds, DRAG, strict=True):
        raw = x11._XEvent()
        raw.type = kind
        event = raw.xmotion if kind == x11._MotionNotify else raw.xbutton
        event.window = HANDLE.value
        event.state = x11._ControlMask | (x11._ShiftMask if shift else 0)
        if kind != x11._MotionNotify:
            event.button = 1
        normalized, = backend._normalize_event(raw)
        assert (normalized.kind, normalized.shift) == (expected, shift)


def test_cocoa_drag_uses_current_event_flags(monkeypatch):
    backend = object.__new__(MacOSCocoaPlatformBackend)
    backend._windows = {HANDLE: object()}
    values = {"window": HANDLE.value}
    monkeypatch.setattr(backend, "_send", lambda _, selector, *args: values[selector])
    monkeypatch.setattr(backend, "_event_pointer_pixels", lambda *_: (10., 20.))
    kinds = (cocoa._NSEventTypeLeftMouseDown, cocoa._NSEventTypeLeftMouseDragged,
             cocoa._NSEventTypeLeftMouseDragged, cocoa._NSEventTypeLeftMouseUp)
    for kind, (expected, shift) in zip(kinds, DRAG, strict=True):
        values["type"] = kind
        values["modifierFlags"] = cocoa._NSEventModifierFlagCommand
        if shift:
            values["modifierFlags"] |= cocoa._NSEventModifierFlagShift
        normalized, = backend._normalize_event(1)
        assert (normalized.kind, normalized.shift) == (expected, shift)


def test_win32_drag_uses_message_key_state():
    backend = object.__new__(Win32PlatformBackend)
    backend._windows = {HANDLE}
    backend._tracking_leave = {HANDLE}
    backend._events = []
    backend._user32 = SimpleNamespace(DefWindowProcW=lambda *_: 0)
    kinds = (win._WM_LBUTTONDOWN, win._WM_MOUSEMOVE, win._WM_MOUSEMOVE, win._WM_LBUTTONUP)
    for kind, (expected, shift) in zip(kinds, DRAG, strict=True):
        state = win._MK_CONTROL | (win._MK_SHIFT if shift else 0)
        backend._wndproc(HANDLE.value, kind, state, 0)
        normalized = backend._events.pop()
        assert (normalized.kind, normalized.shift) == (expected, shift)
