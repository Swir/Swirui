"""Typed platform events shared by native backends and the SwirUI runtime."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

# Native backends express one traditional wheel notch in logical DIPs.
WHEEL_STEP_DIP = 48.0


class ColorScheme(StrEnum):
    """The operating system's preferred application color scheme."""

    LIGHT = "light"
    DARK = "dark"


class PlatformEventKind(StrEnum):
    """Operating-system events normalized for the framework runtime."""

    CLOSE = "close"
    RESIZE = "resize"
    DPI_CHANGED = "dpi_changed"
    DISPLAY_CHANGED = "display_changed"
    SYSTEM_APPEARANCE_CHANGED = "system_appearance_changed"
    FOCUS = "focus"
    POINTER_MOVE = "pointer_move"
    POINTER_EXIT = "pointer_exit"
    POINTER_DOWN = "pointer_down"
    POINTER_UP = "pointer_up"
    POINTER_SCROLL = "pointer_scroll"
    KEY_DOWN = "key_down"
    KEY_UP = "key_up"
    TEXT_INPUT = "text_input"


class PointerButton(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    MIDDLE = "middle"


@dataclass(frozen=True, slots=True)
class NativeWindowHandle:
    """Opaque native window identifier owned by a platform backend."""

    value: int

    def __post_init__(self) -> None:
        if self.value <= 0:
            raise ValueError("Native window handles must be positive integers.")


@dataclass(frozen=True, slots=True)
class PlatformEvent:
    """Normalized native event consumed by :class:`swirui.App`.

    Pointer coordinates are physical pixels at the platform boundary. Scroll
    deltas are logical-DIP viewport offsets: positive x scrolls content right
    and positive y scrolls content down. Keeping deltas in DIPs preserves
    high-resolution wheel/trackpad motion without coupling it to monitor scale.

    Keyboard modifier flags are captured at native dispatch time so framework
    default actions such as Shift+Tab traversal remain backend-neutral and do
    not need to query operating-system state later in the event pipeline.
    Cocoa Command key events carry the layout's shortcut character in
    ``key_equivalent``. Committed text arrives on a separate TEXT_INPUT event.
    """

    kind: PlatformEventKind
    window: NativeWindowHandle
    width: int | None = None
    height: int | None = None
    scale: float | None = None
    x: float | None = None
    y: float | None = None
    delta_x: float = 0.0
    delta_y: float = 0.0
    button: PointerButton | None = None
    key_code: int | None = None
    key_equivalent: str | None = field(default=None, kw_only=True)
    text: str | None = None
    focused: bool | None = None
    shift: bool = False
    ctrl: bool = False
    alt: bool = False
    meta: bool = False
    # A backend may distinguish Tab before mapping its native key to key_code.
    native_tab: bool | None = None
    # Optional virtual-key equivalent for editors. Zero denotes an unmapped key.
    editing_code: int | None = None
    minimized: bool = False

    @property
    def editing_key_code(self) -> int | None:
        """Return the key used for editing commands, independently of text insertion."""
        return self.key_code if self.editing_code is None else self.editing_code

    @property
    def is_tab(self) -> bool:
        """Identify Tab even when a backend's native key codes overlap its normalized code."""
        return self.editing_key_code == 0x09 if self.native_tab is None else self.native_tab
