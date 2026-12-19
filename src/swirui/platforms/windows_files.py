"""Owned Unicode Open and Save As dialogs using the Windows common-dialog library."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
from typing import Any


class _OpenFileName(ctypes.Structure):
    # OPENFILENAMEW, commdlg.h. Pointer-sized fields retain native alignment.
    _fields_ = [
        ("lStructSize", ctypes.c_uint32), ("hwndOwner", ctypes.c_void_p),
        ("hInstance", ctypes.c_void_p), ("lpstrFilter", ctypes.c_wchar_p),
        ("lpstrCustomFilter", ctypes.c_void_p), ("nMaxCustFilter", ctypes.c_uint32),
        ("nFilterIndex", ctypes.c_uint32), ("lpstrFile", ctypes.POINTER(ctypes.c_wchar)),
        ("nMaxFile", ctypes.c_uint32), ("lpstrFileTitle", ctypes.c_void_p),
        ("nMaxFileTitle", ctypes.c_uint32), ("lpstrInitialDir", ctypes.c_wchar_p),
        ("lpstrTitle", ctypes.c_wchar_p), ("Flags", ctypes.c_uint32),
        ("nFileOffset", ctypes.c_uint16), ("nFileExtension", ctypes.c_uint16),
        ("lpstrDefExt", ctypes.c_wchar_p), ("lCustData", ctypes.c_ssize_t),
        ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", ctypes.c_wchar_p),
        ("pvReserved", ctypes.c_void_p), ("dwReserved", ctypes.c_uint32),
        ("FlagsEx", ctypes.c_uint32),
    ]


def choose_open_file(hwnd: int, extension: str, title: str) -> Path | None:
    # OPENFILENAMEW documents that GetOpenFileName may ignore OFN_NOCHANGEDIR.
    previous = os.getcwd()
    try:
        return _choose_file(hwnd, title, extension, suggested=None)
    finally:
        if os.getcwd() != previous:
            os.chdir(previous)


def choose_save_file(hwnd: int, suggested_name: str, title: str) -> Path | None:
    suggested = Path(suggested_name)
    if not suggested.name:
        raise ValueError("Supply a filename for the Save As dialog.")
    return _choose_file(hwnd, title, suggested.suffix.removeprefix("."), suggested)


def _choose_file(hwnd: int, title: str, suffix: str, suggested: Path | None) -> Path | None:
    win_dll: Any = ctypes.__dict__["WinDLL"]
    library = win_dll("comdlg32")
    opening = suggested is None
    choose = library.GetOpenFileNameW if opening else library.GetSaveFileNameW
    choose.argtypes, choose.restype = [ctypes.POINTER(_OpenFileName)], ctypes.c_int
    error = library.CommDlgExtendedError
    error.argtypes, error.restype = [], ctypes.c_uint32
    filename = ctypes.create_unicode_buffer(suggested.name if suggested else "", 32768)
    filters = "All files (*.*)\0*.*\0"
    if suffix and not any(c in suffix for c in ";*?"):
        filters = f"{suffix.upper()} files (*.{suffix})\0*.{suffix}\0" + filters
    filter_buffer = ctypes.create_unicode_buffer(filters)
    dialog = _OpenFileName()
    dialog.lStructSize = ctypes.sizeof(dialog)
    dialog.hwndOwner = hwnd
    dialog.lpstrFilter = ctypes.cast(filter_buffer, ctypes.c_wchar_p)
    dialog.nFilterIndex = 1
    dialog.lpstrFile, dialog.nMaxFile = filename, len(filename)
    if suggested is not None and suggested.parent != Path("."):
        dialog.lpstrInitialDir = str(suggested.parent.absolute())
    dialog.lpstrTitle, dialog.lpstrDefExt = title, suffix or None
    # OFN_EXPLORER | PATHMUSTEXIST | NOCHANGEDIR | HIDEREADONLY
    dialog.Flags = 0x80000 | 0x800 | 0x8 | 0x4
    dialog.Flags |= 0x1000 if opening else 0x2  # FILEMUSTEXIST or OVERWRITEPROMPT
    if choose(ctypes.byref(dialog)):
        if not filename.value:
            raise OSError("Windows file dialog returned an empty path.")
        return Path(filename.value)
    code = error()
    if code:
        kind = "Open" if opening else "Save As"
        raise OSError(f"Windows {kind} dialog failed (0x{code:04X}).")
    return None
