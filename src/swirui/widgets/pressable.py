"""Shared pressed-state bookkeeping for keyboard-activatable controls."""

from __future__ import annotations

from typing import TYPE_CHECKING

from swirui.core import Event
from swirui.platforms import PlatformEvent, PlatformEventKind, PointerButton

from .base import Widget

if TYPE_CHECKING:
    from swirui.window import Window

_WIN32_ACTIVATION_KEYS = (0x0D, 0x20)  # Enter, Space
_ACTIVATION_KEYS = {
    "cocoa": (0x24, 0x4C, 0x31),  # Return, keypad Enter, Space (hardware codes)
    "x11": (0xFF0D, 0xFF8D, 0x20, 0xFF80),  # Return, Space and keypad equivalents
}


class _PressableWidget(Widget):
    _hovered: bool
    _focused: bool
    _pressed: bool
    # Distinguish a matching key release from another key or a mouse gesture.
    _pressed_key: int | None = None

    def on_mount(self, window: Window) -> None:
        super().on_mount(window)
        self.on("_cancel_press", self._cancel_press)

    def on_unmount(self, window: Window) -> None:
        if window._pointer_press is self:
            window._cancel_pointer_press()
        elif self._pressed_key is not None:
            self.emit("_cancel_press", window=window)
        super().on_unmount(window)

    def _cancel_press(self, event: Event) -> None:
        if not self._pressed:
            return
        if event.data.get("pointer_only") and self._pressed_key is not None:
            return
        if "released_key" in event.data and event.data["released_key"] != self._pressed_key:
            return
        # A stopped release may leave the pointer resting over this control.
        preserve_hover = event.data.get("pointer_only") or "released_key" in event.data
        reason = "key_up" if self._pressed_key is not None else "press_cancelled"
        self._set_interaction_state(
            pressed=False, hovered=None if preserve_hover else False, reason=reason
        )

    def _on_invalidated(self, event: Event) -> None:
        if event.data.get("reason") == "enabled" and not self.enabled:
            self._release_pointer_press()
            self._hovered = False
            self._pressed = False
            self._pressed_key = None

    def _release_pointer_press(self) -> None:
        window = self.mounted_window
        if window is not None and window._pointer_press is self:
            window._pointer_press = None

    def _set_interaction_state(
        self,
        *,
        hovered: bool | None = None,
        pressed: bool | None = None,
        focused: bool | None = None,
        key: int | None = None,
        reason: str,
    ) -> None:
        previous = (self._hovered, self._pressed, self._focused)
        if hovered is not None:
            self._hovered = hovered
        if pressed is not None:
            if not pressed:
                self._release_pointer_press()
            self._pressed = pressed
            self._pressed_key = key if pressed else None
        if focused is not None:
            self._focused = focused
        if previous != (self._hovered, self._pressed, self._focused):
            self.invalidate(reason=reason)

    @staticmethod
    def _platform_event(event: Event, kind: PlatformEventKind) -> PlatformEvent | None:
        native = event.data.get("event")
        return native if isinstance(native, PlatformEvent) and native.kind is kind else None

    def _on_pointer_leave(self, _event: Event) -> None:
        # Leaving cancels a mouse gesture. A held key still belongs to the focused control.
        self._set_interaction_state(
            hovered=False,
            pressed=False if self._pressed_key is None else None,
            reason="pointer_leave",
        )

    def _on_pointer_down(self, event: Event) -> None:
        native = self._platform_event(event, PlatformEventKind.POINTER_DOWN)
        if (native is not None and native.button is PointerButton.LEFT
                and self.enabled and not self._pressed and not event.default_prevented):
            window = self.mounted_window
            if window is not None:
                window._cancel_pointer_press()
                window._pointer_press = self
            self._set_interaction_state(pressed=True, reason="pointer_down")

    def _finish_pointer_press(self, event: Event) -> bool:
        native = self._platform_event(event, PlatformEventKind.POINTER_UP)
        if (native is None or native.button is not PointerButton.LEFT
                or self._pressed_key is not None or not self._pressed):
            return False
        activate = self.enabled and not event.default_prevented
        self._set_interaction_state(pressed=False, reason="pointer_up")
        return activate

    def _activation_keys(self) -> tuple[int, ...]:
        window = self.mounted_window
        backend = window._platform_backend if window is not None else None
        name = backend.name if backend is not None else "win32"
        return _ACTIVATION_KEYS.get(name, _WIN32_ACTIVATION_KEYS)

    def _on_key_down(self, event: Event) -> None:
        native = self._platform_event(event, PlatformEventKind.KEY_DOWN)
        if native is None or native.key_code not in self._activation_keys() or not self.enabled:
            return
        if event.default_prevented or native.ctrl or native.alt or native.meta:
            return
        if not self._pressed:
            self._set_interaction_state(pressed=True, key=native.key_code, reason="key_down")
        event.prevent_default()

    def _finish_key_press(self, event: Event) -> bool:
        native = self._platform_event(event, PlatformEventKind.KEY_UP)
        if native is None or native.key_code not in self._activation_keys():
            return False
        modified = native.ctrl or native.alt or native.meta
        cancelled = event.default_prevented
        if not modified:
            event.prevent_default()
        if not self._pressed or self._pressed_key != native.key_code:
            return False
        activate = self.enabled and not modified and not cancelled
        self._set_interaction_state(pressed=False, reason="key_up")
        return activate
