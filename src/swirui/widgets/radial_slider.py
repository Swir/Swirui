"""A bounded clockwise slider with a retained ring and a draggable handle."""

from __future__ import annotations

import math
from collections.abc import Sequence
from functools import lru_cache
from typing import TYPE_CHECKING

from swirui.animation import AnimationController
from swirui.core import AccessibilityRole, Event, state_transaction
from swirui.platforms import PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import (
    Color,
    CornerRadius,
    GradientStop,
    LinearGradient,
    Point,
    Rect,
    SceneNode,
    SceneNodeKind,
)
from swirui.rendering.effects import DropShadow, Glow
from swirui.rendering.geometry import mix_linear_colors
from swirui.rendering.gradients import _color_at_stops
from swirui.theme import DEFAULT_THEME, Theme

from .base import _gradient_track_fill
from .progress import ProgressRing
from .slider import _format_value, _SliderSteps

if TYPE_CHECKING:
    from swirui.window import Window

_RIM = LinearGradient.from_srgb_hex(
    "#FFFFFF", "#E7F0FF", "#9DADCA", "#EDF6FF", "#8395B6",
    offsets=(0, .32, .58, .81, 1), angle=68,
)
_DARK = Color.from_srgb_hex("#111727")
_WHITE = Color(1, 1, 1)


@lru_cache(maxsize=32)
def _lens(color: Color) -> LinearGradient:
    return LinearGradient(Point(.38, 0), Point(.62, 1), (
        GradientStop(0, mix_linear_colors(color, _WHITE, .75)),
        GradientStop(.38, mix_linear_colors(color, _WHITE, .2)),
        GradientStop(.45, color),
        GradientStop(.82, mix_linear_colors(color, _DARK, .62)),
        GradientStop(1, color),
    ))


class RadialSlider(ProgressRing, _SliderSteps):
    """Adjust a bounded value clockwise from twelve o'clock.

    Click the track or drag the handle. Hold Shift to move at one tenth speed.
    The endpoints share a location but never wrap during a drag. Arrow keys
    move one step, Page Up/Down ten, Home/End select the limits. Programmatic
    changes can animate. Pointer and keyboard edits always follow input directly.
    """

    def __init__(
        self, *, bounds: Rect, value: float = 0, minimum: float = 0, maximum: float = 100,
        step: float = 1, thickness: float = 12, segments: int = 128,
        sweep_stops: Sequence[GradientStop] | None = None, smooth_sweep: bool = True,
        track_opacity: float = 1, animations: AnimationController | None = None,
        key: str | None = None, theme: Theme | None = None, opacity: float = 1,
        z_index: int = 0, accessible_name: str | None = None,
        accessible_description: str | None = None,
    ) -> None:
        self._configure_steps(minimum, maximum, step)
        self._grab: tuple[float | None, float] | None = None
        self._focused = False
        super().__init__(
            bounds=bounds, value=self._snap(value), minimum=minimum, maximum=maximum,
            thickness=thickness, segments=segments, sweep_stops=sweep_stops,
            smooth_sweep=smooth_sweep, track_opacity=track_opacity, animations=animations,
            theme=theme, key=key, opacity=opacity, z_index=z_index, accessible_name=accessible_name,
            accessible_description=accessible_description,
        )
        self.focusable = True
        self.accessibility_role = AccessibilityRole.SLIDER
        self.on("key_down", self._key)
        self.on("focus_gained", self._focus_changed)
        self.on("focus_lost", self._focus_changed)
        self.on("pointer_capture_lost", self._stop_drag)
        self.on("invalidated", self._on_invalidated)
        for kind in ("pointer_down", "pointer_move", "pointer_up"):
            self.on(kind, self._pointer)

    @property
    def step(self) -> float:
        return self._step

    def _sync_accessibility(self) -> None:
        super()._sync_accessibility()
        self.accessible_value_text = _format_value(self.value)

    def set_value(self, value: float, *, animate: bool = True) -> None:
        self._commit(value, animate=animate)

    def _commit(self, value: float, event: Event | None = None, *, animate: bool = False) -> None:
        with state_transaction():
            change = self._apply_value(self._snap(value), animate=animate)
            if change is not None:
                self.emit("changed", old_value=change[0], value=change[1], input_event=event)

    def _geometry(self) -> tuple[Point, float, float]:
        b = self.bounds
        center = Point(b.x + b.width / 2, b.y + b.height / 2)
        radius = min(b.width, b.height) / 2
        handle = min(radius * .24, 22, max(10, self.thickness * .65))
        # Reserve just enough room for the handle's focus outline.
        return center, radius - max(0, handle * 1.25 - self.thickness / 2), handle

    def _track_radius(self, outer: float, turn: float) -> float:
        # Follow the actual chord at the current angle, including octagons.
        half = math.pi / self.segments
        delta = (turn * self.segments % 1 - .5) * 2 * half
        return (outer - min(outer, self.thickness) / 2) * math.cos(half) / math.cos(delta)

    def thumb_center(self) -> Point:
        """Return the displayed handle center in logical window coordinates."""
        center, outer, _ = self._geometry()
        radius = self._track_radius(outer, self._position)
        angle = math.tau * self._position
        return Point(center.x + radius * math.sin(angle), center.y - radius * math.cos(angle))

    def _input(self, event: Event) -> PlatformEvent | None:
        native = event.data.get("event")
        if (event.default_prevented or event.source is not self or not self.enabled
                or not self.visible or not isinstance(native, PlatformEvent)):
            return None
        if "window" in event.data or "window_event" in event.data:
            window = self.mounted_window
            if (window is None or event.data.get("window", window) is not window
                    or window.focused_component is not self):
                return None
            # A capture listener can move focus or detach the target between
            # hit testing and target dispatch. Never start on a stale path.
            if native.kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.KEY_DOWN) and (
                not window.can_focus(self)
                or event.data.get("component_path") != window._component_path_for_component(self)
            ):
                return None
        return native

    def _key(self, event: Event) -> None:
        native = self._input(event)
        if (native is None or native.kind != PlatformEventKind.KEY_DOWN
                or native.ctrl or native.alt or native.meta):
            return
        target = self._keyboard_value(self.value, native.editing_key_code)
        if target is not None:
            self._stop_drag()
            self._commit(target, event)
            event.prevent_default()
            if self.mounted_window is not None:
                self.mounted_window._request_keyboard_focus_reveal(self)

    def _keyboard_focus_indicator_key(self) -> str:
        return f"{self.key}:focus"

    def _pointer(self, event: Event) -> None:
        native = self._input(event)
        if native is None:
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
        with state_transaction():
            if native.x is not None and native.y is not None:
                self._at(event, native.x, native.y, down, native.shift)
            if up:
                self._stop_drag()

    def _at(self, event: Event, x: float, y: float, down: bool, fine: bool) -> None:
        center, outer, handle = self._geometry()
        # The window has already mapped the containing scroll view or pane.
        # Invert the scale, translation and rotation of the dial itself.
        if not self.visual_scale:
            self._stop_drag()
            return
        dx = (x - center.x - self.visual_offset.x) / self.visual_scale
        dy = (y - center.y - self.visual_offset.y) / self.visual_scale
        if self.visual_rotation:
            c, s = math.cos(self.visual_rotation), math.sin(self.visual_rotation)
            dx, dy = c * dx + s * dy, c * dy - s * dx
        distance = math.hypot(dx, dy)
        if outer <= 0 or distance <= min(6, outer * .25):
            # A trip across the center has no meaningful angular direction.
            if self._grab is not None:
                self._grab = (None, self._grab[1])
            return
        angle = math.atan2(dx, -dy) / math.tau % 1
        if down:
            x, y = center.x + dx, center.y + dy
            thumb = self.thumb_center()
            grabbed = math.hypot(x - thumb.x, y - thumb.y) <= max(handle, 10)
            band = max(12, min(self.thickness, outer) / 2)
            if not self.bounds.contains(Point(x, y)) or (
                not grabbed and abs(distance - self._track_radius(outer, angle)) > band
            ):
                return
            turn = self._position if grabbed else angle
            if not grabbed and angle == 0 and self._position >= .5:
                turn = 1
            self._grab = (angle, turn)
            if self.mounted_window is not None:
                self.mounted_window.capture_pointer(self)
            if self._grab is None:
                return
            self.invalidate(reason="pointer_down")
            if self._grab is None:
                return
        elif self._grab is not None:
            previous, turn = self._grab
            if previous is not None:
                delta = math.remainder(angle - previous, 1.)
                turn += delta * (.1 if fine else 1.)
            # Keep the overshoot separate from the clamped, snapped value.
            # Coming back to twelve must still select the original endpoint.
            self._grab = (angle, turn)
        else:
            return
        bounded = max(0., min(1., turn))
        self._commit(self.minimum + bounded * (self.maximum - self.minimum), event)
        event.prevent_default()

    def _stop_drag(self, event: Event | None = None) -> None:
        if self._grab is None:
            return
        self._grab = None
        if self.mounted_window is not None and event is None:
            self.mounted_window.release_pointer_capture(self)
        self.invalidate(reason="drag_end")

    def _focus_changed(self, event: Event) -> None:
        self._focused = event.type == "focus_gained"
        if not self._focused:
            self._stop_drag()
        self.invalidate(reason=event.type)

    def _on_invalidated(self, _event: Event) -> None:
        if self._grab is not None and not (self.enabled and self.visible):
            self._stop_drag()

    def on_unmount(self, window: Window) -> None:
        self._focused = False
        self._stop_drag()
        super().on_unmount(window)

    def build_scene_node(self) -> SceneNode:
        root = SceneNode(
            self.key, SceneNodeKind.RECTANGLE, self.bounds, fill=Color(0, 0, 0, 0),
            opacity=self.opacity, z_index=self.z_index, hit_testable=self.enabled,
        )
        center, outer, radius = self._geometry()
        if outer <= 0:
            return root
        bounds = Rect(center.x - outer, center.y - outer, 2 * outer, 2 * outer)
        # Keep the handle outside the deferred ring so drawing it never
        # materializes the portable wedges on the native path.
        arc = self._build_ring(f"{self.key}:arc", bounds)
        arc.opacity, arc.z_index = 1., 0
        root.add(arc)
        thumb = self.thumb_center()
        theme = self.effective_theme or DEFAULT_THEME
        ink = self._fill
        if self.sweep_stops:
            ink = _color_at_stops(self.sweep_stops, self._position)

        def dot(name: str, size: float, color: Color | LinearGradient) -> None:
            r = radius * size
            box = Rect(thumb.x - r, thumb.y - r, 2 * r, 2 * r)
            key = f"{self.key}:{name}"
            corners = CornerRadius.uniform(r)
            if isinstance(color, LinearGradient):
                root.add(_gradient_track_fill(color, key, box, box, corners, gloss=.78,
                                              light=-1 if self._grab is not None else .45))
                return
            root.add(SceneNode(
                key, SceneNodeKind.RECTANGLE, box, fill=color, corner_radius=corners,
                z_index=1, hit_testable=False,
            ))

        face = Rect(thumb.x - radius, thumb.y - radius, 2 * radius, 2 * radius)
        edge = CornerRadius.uniform(radius)
        if self.enabled:
            glow = Glow(ink.with_alpha(ink.a * (.34 if self._focused else .14)),
                        blur_radius=1.25 * radius)
            root.add(glow.to_scene_node(f"{self.key}:glow", face, corner_radius=edge))
        shadow = DropShadow(_DARK.with_alpha(.72), Point(0, radius * .16), radius * .5)
        root.add(shadow.to_scene_node(f"{self.key}:shadow", face, corner_radius=edge))
        if self.enabled and self._focused:
            dot("focus", 1.25, theme.surface_color("focus"))
            dot("gap", 1.13, _DARK)
        dot("thumb", 1, _RIM if self.enabled else self._disabled_fill)
        dot("rim", .84, _DARK)
        if self.enabled:
            dot("lens", .68 if self._grab is not None else .73, _lens(ink))
        return root
