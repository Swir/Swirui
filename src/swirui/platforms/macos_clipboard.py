"""Plain-text exchange with the macOS pasteboard through ApplicationServices."""

from __future__ import annotations

import ctypes
from collections.abc import Callable

from swirui.clipboard import MAX_CLIPBOARD_BYTES, ClipboardError, normalize_clipboard_text

_MISSING_FLAVOR = -25133  # badPasteboardFlavorErr
# A UTF-16 code unit can require up to three UTF-8 bytes. The shared validator
# applies the exact limit after newline normalization and includes the terminator.
_MAX_UTF8_BYTES = (MAX_CLIPBOARD_BYTES // 2 - 1) * 3


def _check(status: int, operation: str) -> None:
    if status:
        raise ClipboardError(f"macOS clipboard {operation} failed (OSStatus {status}).")


class MacOSTextClipboard:
    def __init__(
        self, core_foundation: ctypes.CDLL, ns_string: Callable[[str], int],
        *, name: str = "com.apple.pasteboard.clipboard",
    ) -> None:
        self._cf = core_foundation
        try:
            self._api = ctypes.CDLL(
                "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
            )
        except OSError as exc:
            raise ClipboardError("Could not load macOS pasteboard services.") from exc
        ref = ctypes.c_void_p
        out_ref = ctypes.POINTER(ref)
        index = ctypes.c_long
        for symbol, args in (
            ("PasteboardCreate", [ref, out_ref]),
            ("PasteboardClear", [ref]),
            ("PasteboardGetItemCount", [ref, ctypes.POINTER(ctypes.c_ulong)]),
            ("PasteboardGetItemIdentifier", [ref, index, out_ref]),
            ("PasteboardCopyItemFlavorData", [ref, ref, ref, out_ref]),
            ("PasteboardPutItemFlavor", [ref, ref, ref, ref, ctypes.c_uint32]),
        ):
            function = getattr(self._api, symbol)
            function.argtypes, function.restype = args, ctypes.c_int32
        self._api.PasteboardSynchronize.argtypes = [ref]
        self._api.PasteboardSynchronize.restype = ctypes.c_uint32
        self._cf.CFDataCreate.argtypes = [ref, ctypes.c_char_p, index]
        self._cf.CFDataCreate.restype = ref
        self._cf.CFDataGetLength.argtypes = [ref]
        self._cf.CFDataGetLength.restype = index
        self._cf.CFDataGetBytePtr.argtypes = [ref]
        self._cf.CFDataGetBytePtr.restype = ref
        self._cf.CFRetain.argtypes = [ref]
        self._cf.CFRetain.restype = ref
        text_type, board_name = ns_string("public.utf8-plain-text"), ns_string(name)
        if not text_type or not board_name:
            raise ClipboardError("Could not create macOS pasteboard identifiers.")
        self._board = ref()
        _check(self._api.PasteboardCreate(board_name, ctypes.byref(self._board)), "open")
        self._text_type = self._cf.CFRetain(text_type)

    def close(self) -> None:
        if self._board:
            self._cf.CFRelease(self._board)
            self._cf.CFRelease(self._text_type)
            self._board = ctypes.c_void_p()

    def write_text(self, text: str) -> None:
        raw = normalize_clipboard_text(text).encode("utf-8")
        data = self._cf.CFDataCreate(None, raw, len(raw))
        if not data:
            raise ClipboardError("Could not allocate macOS clipboard text.")
        try:
            _check(self._api.PasteboardClear(self._board), "clear")
            _check(self._api.PasteboardPutItemFlavor(self._board, 1, self._text_type, data, 0),
                   "write")
        finally:
            self._cf.CFRelease(data)

    def read_text(self) -> str | None:
        self._api.PasteboardSynchronize(self._board)
        count = ctypes.c_ulong()
        _check(self._api.PasteboardGetItemCount(self._board, ctypes.byref(count)), "item count")
        combined: bytearray | None = None
        for offset in range(1, count.value + 1):
            item = ctypes.c_void_p()
            _check(self._api.PasteboardGetItemIdentifier(self._board, offset, ctypes.byref(item)),
                   "item lookup")
            data = ctypes.c_void_p()
            status = self._api.PasteboardCopyItemFlavorData(
                self._board, item, self._text_type, ctypes.byref(data),
            )
            if status == _MISSING_FLAVOR:
                continue
            _check(status, "read")
            if not data:
                raise ClipboardError("macOS returned no data for a text item.")
            try:
                size = self._cf.CFDataGetLength(data)
                if combined is None:
                    combined = bytearray()
                else:
                    combined.extend(b"\n")
                if size < 0 or len(combined) + size > _MAX_UTF8_BYTES:
                    raise ClipboardError("Clipboard text exceeds the 16 MiB budget.")
                if size:
                    pointer = self._cf.CFDataGetBytePtr(data)
                    if not pointer:
                        raise ClipboardError("macOS returned an unreadable text item.")
                    combined.extend(ctypes.string_at(pointer, size))
            finally:
                self._cf.CFRelease(data)
        if combined is None:
            return None
        try:
            return normalize_clipboard_text(combined.decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise ClipboardError("Clipboard text contains invalid UTF-8.") from exc
