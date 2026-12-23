"""A circular input for a clockwise angle in degrees."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from swirui.core import AccessibilityRole, Event, state_transaction
from swirui.platforms import PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering.geometry import Color, CornerRadius, Point, Rect
from swirui.rendering.scene import SceneNode, SceneNodeKind
from swirui.theme import DEFAULT_THEME, Theme

from .base import Widget

if TYPE_CHECKING:
    from swirui.window import Window


def _degrees(value: float) -> int:
    if not math.isfinite(value):
        raise ValueError("Angle must be finite.")
    return round(value) % 360


class AngleDial(Widget):
    """Set a direction by dragging, clicking or using the keyboard.

    Values wrap in whole degrees with 0 pointing right and 90 down.
    Arrows step by one degree, Page Up/Down by ten. Home and End select
    0 and 359. The changed event includes old_value and value.
    """

    def __init__(
        self, *, bounds: Rect, value: float = 0, theme: Theme | None = None,
        key: str | None = None, opacity: float = 1.0, z_index: int = 0,
        accessible_name: str = "Angle", accessible_description: str | None = None,
    ) -> None:
        self._value = _degrees(value)
        self._grab: float | None = None
        self._tick_style: tuple[str, Rect, bool, Color, Color] | None = None
        self._ticks: list[tuple[str, Rect, CornerRadius, Color]] = []
        super().__init__(
            bounds=bounds, key=key, focusable=True, opacity=opacity, z_index=z_index,
            clip_to_bounds=True, accessibility_role=AccessibilityRole.SLIDER,
            accessible_name=accessible_name, accessible_description=accessible_description,
        )
        self.accessible_min_value, self.accessible_max_value = 0, 359
        self.accessible_value = self.value
        self.accessible_value_text = f"{self.value}°"
        self._bind_theme(theme, {}, fallback=DEFAULT_THEME)
        self._enable_theme_focus_frame()
        self.on("key_down", self._key_down)
        self.on("pointer_down", self._pointer)
        self.on("pointer_move", self._pointer)
        self.on("pointer_up", self._pointer)
        self.on("pointer_capture_lost", self._stop)
        self.on("focus_lost", self._stop)
        self.on("invalidated", self._on_invalidated)

    @property
    def value(self) -> int:
        return self._value

    @value.setter
    def value(self, angle: float) -> None:
        self._set_angle(angle)

    def _set_angle(self, angle: float, event: Event | None = None) -> None:
        old, new = self._value, _degrees(angle)
        if old != new:
            with state_transaction():
                self._value = new
                self.accessible_value = new
                self.accessible_value_text = f"{new}°"
                self.invalidate(reason="value")
                self.emit("changed", old_value=old, value=new, input_event=event)

    def _center(self) -> Point:
        b = self.bounds
        return Point(b.x + b.width / 2, b.y + b.height / 2)

    def _unit(self) -> float:
        return min(1.0, min(self.bounds.width, self.bounds.height) / 48)

    def _point(self, degrees: int) -> Point:
        center = self._center()
        radius = min(self.bounds.width, self.bounds.height) / 2 - 13 * self._unit()
        angle = math.radians(degrees)
        return Point(center.x + radius * math.cos(angle), center.y + radius * math.sin(angle))

    def thumb_center(self) -> Point:
        """Return the center of the handle in logical window coordinates."""
        return self._point(self.value)

    def _input(self, event: Event) -> PlatformEvent | None:
        native = event.data.get("event")
        if (event.default_prevented or event.source is not self or not self.enabled
                or not self.visible or not isinstance(native, PlatformEvent)):
            return None
        if "window" in event.data:
            window = self.mounted_window
            if (window is None or window is not event.data["window"] or not window.can_focus(self)
                    or window.focused_component is not self):
                return None
        return native

    def _key_down(self, event: Event) -> None:
        native = self._input(event)
        if (native is None or native.kind != PlatformEventKind.KEY_DOWN
                or native.ctrl or native.alt or native.meta):
            return
        key = native.editing_key_code
        if key in (0x24, 0x23):  # Home, End
            target = 0 if key == 0x24 else 359
        elif key in (0x25, 0x28, 0x26, 0x27):
            target = self.value + (-1 if key in (0x25, 0x28) else 1)
        elif key in (0x21, 0x22):
            target = self.value + (10 if key == 0x21 else -10)
        else:
            return
        self._set_angle(target, event)
        event.prevent_default()

    def _pointer(self, event: Event) -> None:
        native = self._input(event)
        if native is None or native.x is None or native.y is None:
            return
        down = native.kind == PlatformEventKind.POINTER_DOWN
        up = native.kind == PlatformEventKind.POINTER_UP
        if down or up:
            if native.button is not PointerButton.LEFT:
                return
        elif native.kind != PlatformEventKind.POINTER_MOVE:
            return
        if not down and self._grab is None:
            return
        center = self._center()
        dx, dy = native.x - center.x, native.y - center.y
        if math.hypot(dx, dy) > 3 * self._unit():
            angle = math.degrees(math.atan2(dy, dx))
            if down:
                if not self.bounds.contains(Point(native.x, native.y)):
                    return
                thumb = self.thumb_center()
                distance = math.hypot(native.x - thumb.x, native.y - thumb.y)
                self._grab = self.value - angle if distance <= 10 * self._unit() else 0.0
                if self.mounted_window:
                    self.mounted_window.capture_pointer(self)
            if self._grab is not None:
                self._set_angle(angle + self._grab, event)
                event.prevent_default()
        if up:
            self._stop(event)

    def _stop(self, event: Event) -> None:
        self._grab = None
        if self.mounted_window and event.type != "pointer_capture_lost":
            self.mounted_window.release_pointer_capture(self)

    def _on_invalidated(self, event: Event) -> None:
        if self._grab is not None and not (self.enabled and self.visible):
            self._stop(event)

    def on_unmount(self, window: Window) -> None:
        self._grab = None
        window.release_pointer_capture(self)
        super().on_unmount(window)

    def build_scene_node(self) -> SceneNode:
        root = SceneNode(self.key, SceneNodeKind.RECTANGLE, self.bounds, fill=Color(0, 0, 0, 0),
                         opacity=self.opacity * (1.0 if self.enabled else .45),
                         z_index=self.z_index, clip_to_bounds=True, hit_testable=self.enabled)
        unit = self._unit()
        if not unit:
            return root
        theme = self.effective_theme or DEFAULT_THEME
        focused = self.enabled and self._theme_focus_frame_focused
        accent = theme.surface_color("accent")
        ink = theme.surface_color("text")

        def dot(key: str, p: Point, size: float, fill: Color) -> None:
            r = size * unit
            bounds = Rect(p.x - r, p.y - r, r * 2, r * 2)
            root.children.append(SceneNode(
                f"{self.key}:{key}", SceneNodeKind.RECTANGLE, bounds, fill=fill,
                corner_radius=CornerRadius.uniform(r), hit_testable=False,
            ))

        # A drag changes the handle, not the tick geometry. Keep only immutable
        # paint data so a parent can still transform each compiled scene in place.
        style = (self.key, self.bounds, focused, accent, ink)
        if style != self._tick_style:
            self._ticks.clear()
            interval = 10 if min(self.bounds.width, self.bounds.height) >= 128 else 30
            major_ink = accent if focused else ink.with_alpha(.85)
            minor_ink = ink.with_alpha(.48)
            for degree in range(0, 360, interval):
                major = degree % 30 == 0
                radius = 2.8 if focused else 2.0
                r = (radius if major else 1.0) * unit
                p = self._point(degree)
                box = Rect(p.x - r, p.y - r, r * 2, r * 2)
                self._ticks.append((f"{self.key}:{degree}", box, CornerRadius.uniform(r),
                                    major_ink if major else minor_ink))
            self._tick_style = style
        for key, bounds, corners, paint in self._ticks:
            root.children.append(SceneNode(
                key, SceneNodeKind.RECTANGLE, bounds, fill=paint,
                corner_radius=corners, hit_testable=False,
            ))
        thumb = self.thumb_center()
        dot("rim", thumb, 12 if focused else 10, Color(0, 0, 0))
        dot("thumb", thumb, 10 if focused else 8, Color(1, 1, 1))
        dot("core", thumb, 6 if focused else 5, accent)
        return root
