"""Native pointer input helpers for tests that require an unobstructed Win32 window."""

import ctypes
from ctypes.wintypes import RECT
from typing import Any

import pytest

from swirui import Window


class _Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def pointer_api() -> Any:
    win_dll: Any = ctypes.__dict__["WinDLL"]
    user32: Any = win_dll("user32", use_last_error=True)
    user32.SendMessageW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_size_t,
        ctypes.c_ssize_t,
    ]
    user32.SendMessageW.restype = ctypes.c_ssize_t
    user32.GetCursorPos.argtypes = [ctypes.POINTER(_Point)]
    user32.GetCursorPos.restype = ctypes.c_bool
    user32.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Point)]
    user32.ClientToScreen.restype = ctypes.c_bool
    user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user32.SetCursorPos.restype = ctypes.c_bool
    user32.SetWindowPos.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, ctypes.c_uint,
    ]
    user32.SetWindowPos.restype = ctypes.c_int
    user32.WindowFromPoint.argtypes = [_Point]
    user32.WindowFromPoint.restype = ctypes.c_void_p
    user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(RECT)]
    return user32


def pack_point(x: int, y: int) -> int:
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


def cursor_position(user32: Any) -> tuple[int, int]:
    point = _Point()
    if not user32.GetCursorPos(ctypes.byref(point)):
        pytest.fail("GetCursorPos failed before Win32 pointer input injection.")
    return (int(point.x), int(point.y))


def _screen_point(user32: Any, hwnd: int, x: int, y: int) -> _Point:
    point = _Point(x, y)
    if not user32.ClientToScreen(ctypes.c_void_p(hwnd), ctypes.byref(point)):
        pytest.fail("ClientToScreen failed for Win32 pointer input injection.")
    return point


def expose_test_window(
    user32: Any, window: Window, points: tuple[tuple[int, int], ...],
) -> None:
    """Keep the points used by the real mouse gesture visible under desktop overlays."""
    assert window.native_handle is not None
    hwnd = window.native_handle.value
    display = window.display
    assert display is not None
    assert display.work_width is not None and display.work_height is not None
    rect = RECT()
    assert user32.GetWindowRect(hwnd, ctypes.byref(rect))
    left, top = display.work_x, display.work_y
    right = left + max(0, display.work_width - (rect.right - rect.left))
    bottom = top + max(0, display.work_height - (rect.bottom - rect.top))
    positions = ((rect.left, rect.top), (left, top), (right, top), (left, bottom), (right, bottom))
    for x, y in positions:
        # HWND_TOPMOST, SWP_NOSIZE | SWP_NOACTIVATE. Only move our temporary window.
        assert user32.SetWindowPos(hwnd, -1, x, y, 0, 0, 0x0011)
        if all(user32.WindowFromPoint(_screen_point(user32, hwnd, *p)) == hwnd for p in points):
            return
    pytest.fail("No visible position for the requested pointer test points.")


def place_cursor_in_client(user32: Any, hwnd: int, x: int, y: int) -> None:
    """Move the system pointer onto a visible point in the test window."""
    point = _screen_point(user32, hwnd, x, y)
    assert user32.WindowFromPoint(point) == hwnd, "The pointer test window is covered."
    if not user32.SetCursorPos(int(point.x), int(point.y)):
        pytest.fail("SetCursorPos failed for Win32 pointer input injection.")
