"""Retained slider and range-slider widgets."""

from __future__ import annotations

import math
from abc import abstractmethod
from collections.abc import Callable
from fractions import Fraction
from typing import TYPE_CHECKING, Literal

from swirui.core import (
    AccessibilityNode,
    AccessibilityRole,
    Component,
    Event,
    build_accessibility_tree,
    state_transaction,
)
from swirui.platforms import PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering.effects import Glow
from swirui.rendering.geometry import Color, CornerRadius, Path2D, Point, Rect
from swirui.rendering.gradients import LinearGradient
from swirui.rendering.scene import SceneNode, SceneNodeKind
from swirui.theme import Theme

from ._slider_thumb import _DARK, _WHITE, _add_glass_thumb
from .base import ThemeStyle, Widget, _gradient_track_fill
from .measurement import measure_line_width

if TYPE_CHECKING:
    from swirui.window import Window

ThumbName = Literal["lower", "upper"]

_VK_HOME = 0x24
_VK_END = 0x23
_VK_LEFT = 0x25
_VK_UP = 0x26
_VK_RIGHT = 0x27
_VK_DOWN = 0x28
_VK_PAGE_UP = 0x21
_VK_PAGE_DOWN = 0x22
_KEY_STEPS = {
    _VK_LEFT: -1, _VK_DOWN: -1, _VK_RIGHT: 1, _VK_UP: 1,
    _VK_PAGE_DOWN: -10, _VK_PAGE_UP: 10,
}

_TRACK = Color.from_hex("#263946")
_TRACK_DISABLED = Color.from_hex("#303A40")
_ACCENT = Color.from_hex("#0A98F0")
_ACCENT_HOVER = Color.from_hex("#28B2FF")
_THUMB = Color.from_hex("#F4FAFF")
_THUMB_DISABLED = Color.from_hex("#7A8992")
_FOCUS = Color.from_hex("#62E5FF")
_TIP_ROW = 26.0
_TIP_HEIGHT = 24.0
_TIP_FONT = 14.0
_THUMB_MARKS = {
    "lower": Path2D.polygon(Point(0, 3), Point(5, 0), Point(5, 6)),
    "upper": Path2D.polygon(Point(0, 0), Point(5, 3), Point(0, 6)),
}


def _slider_theme_styles() -> dict[str, ThemeStyle]:
    return {
        "_track": ("surface", "border", _TRACK),
        "_track_disabled": ("surface", "disabled", _TRACK_DISABLED),
        "_accent": ("surface", "accent", _ACCENT),
        "_accent_hover": ("surface", "accent_hover", _ACCENT_HOVER),
        "_thumb": ("surface", "text", _THUMB),
        "_thumb_disabled": ("surface", "disabled_text", _THUMB_DISABLED),
        "_focus": ("surface", "focus", _FOCUS),
    }


def _validate_range(minimum: float, maximum: float, step: float) -> tuple[float, float, float]:
    minimum = float(minimum)
    maximum = float(maximum)
    step = float(step)
    if not all(math.isfinite(value) for value in (minimum, maximum, step)):
        raise ValueError("minimum, maximum and step must be finite.")
    if maximum <= minimum:
        raise ValueError("maximum must be greater than minimum.")
    if step <= 0.0:
        raise ValueError("step must be greater than zero.")
    return minimum, maximum, step


def _format_value(value: float) -> str:
    return f"{value:g}"


class _SliderSteps:
    """Share decimal ticks and the final partial step across slider geometries."""

    _minimum: float
    _maximum: float
    _step: float

    def _configure_steps(self, minimum: float, maximum: float, step: float) -> None:
        self._minimum, self._maximum, self._step = _validate_range(minimum, maximum, step)
        # Decimal scales such as 0..0.07 by 0.01 have exactly seven intervals.
        self._origin = Fraction(str(self._minimum))
        self._increment = Fraction(str(self._step))
        end = self._tick_position(self._maximum)
        self._last_tick = math.ceil(end)
        self._last_midpoint = (self._last_tick - 1 + end) / 2

    def _tick_position(self, value: float) -> Fraction:
        return (Fraction(str(value)) - self._origin) / self._increment

    def _value_at_tick(self, tick: int) -> float:
        if tick <= 0:
            return self._minimum
        if tick >= self._last_tick:
            return self._maximum
        return float(self._origin + tick * self._increment)

    def _snap(self, value: float) -> float:
        value = float(value)
        if not math.isfinite(value):
            raise ValueError("value must be finite.")
        if value <= self._minimum:
            return self._minimum
        if value >= self._maximum:
            return self._maximum
        position = self._tick_position(value)
        if position > self._last_midpoint:
            return self._maximum
        return self._value_at_tick(round(position))

    def _keyboard_value(self, current: float, key: int | None) -> float | None:
        if key == _VK_HOME:
            return self._minimum
        if key == _VK_END:
            return self._maximum
        if key is None or key not in _KEY_STEPS:
            return None
        tick = self._last_tick if current == self._maximum else round(self._tick_position(current))
        return self._value_at_tick(tick + _KEY_STEPS[key])


class _SliderBase(Widget, _SliderSteps):
    thumb_size = 18.0
    track_height = 6.0
    _hovered: bool
    _hover_event: PlatformEvent | None = None
    _tip_from_keys = False
    _focused: bool
    _dragging: bool
    _drag_anchor: tuple[float, float] | None = None
    _supports_fine_drag = False
    _focus: Color
    _track: Color
    _accent: Color
    _accent_hover: Color
    _thumb: Color
    _track_disabled: Color
    _thumb_disabled: Color
    _fill_gradient: LinearGradient | None = None
    _glass_thumb = False
    _value_tip: Callable[[float], str] | None = None

    @property
    def value_tip(self) -> Callable[[float], str] | None:
        """Format the hovered, dragged or focused handle's value in an optional top row."""
        return self._value_tip

    @value_tip.setter
    def value_tip(self, formatter: Callable[[float], str] | None) -> None:
        if formatter is not None and not callable(formatter):
            raise TypeError("value_tip must be a callable or None.")
        if formatter is not self._value_tip:
            self._value_tip = formatter
            self.invalidate(reason="effect")

    def _bind_drag(self) -> None:
        self.on("pointer_enter", self._on_pointer_enter)
        self.on("pointer_leave", self._on_pointer_leave)
        self.on("pointer_down", self._on_pointer_down)
        self.on("pointer_move", self._on_pointer_move)
        self.on("pointer_up", self._on_pointer_up)
        self.on("pointer_capture_lost", self._on_capture_lost)
        self.on("focus_gained", self._on_focus_gained)
        self.on("focus_lost", self._on_focus_lost)
        self.on("invalidated", self._on_invalidated)

    def _finish_keyboard_adjustment(self, event: Event) -> None:
        event.prevent_default()
        if self.mounted_window is not None:
            self.mounted_window._request_keyboard_focus_reveal(self)

    def _keyboard_event(self, event: Event) -> PlatformEvent | None:
        native = self._platform_event(event, PlatformEventKind.KEY_DOWN)
        if (event.default_prevented or not self.enabled or native is None
                or native.ctrl or native.alt or native.meta):
            return None
        # A capture handler can redirect focus or detach the original target.
        if "window" in event.data:
            window = self.mounted_window
            if (window is None or event.data["window"] is not window or event.source is not self
                    or window.focused_component is not self or not window.can_focus(self)):
                return None
        return native

    def _keyboard_target(self, current: float, event: Event) -> float | None:
        native = self._keyboard_event(event)
        return self._keyboard_value(current, native.editing_key_code) if native else None

    def on_unmount(self, window: Window) -> None:
        window.release_pointer_capture(self)
        super().on_unmount(window)

    def _on_pointer_enter(self, event: Event) -> None:
        if self.enabled and not self._hovered:
            point = event.data.get("window_event", event.data.get("event"))
            self._hover_event = point if isinstance(point, PlatformEvent) else None
            self._tip_from_keys = False
            self._hovered = True
            self.invalidate(reason="pointer_enter")

    def _on_pointer_leave(self, _event: Event) -> None:
        if self._hovered:
            self._hovered = False
            self._hover_event = None
            self.invalidate(reason="pointer_leave")

    def _local_hover_event(self) -> PlatformEvent | None:
        # Remap the window point when an ancestor scrolls under a stationary pointer.
        pointer = self._hover_event
        window = self.mounted_window
        if pointer is not None and window is not None and self.parent is not None:
            path = window._component_path_for_component(self)
            if path:
                return window._pointer_events_for_path(pointer, path)[-1]
        return pointer

    def _on_pointer_down(self, event: Event) -> None:
        native = self._platform_event(event, PlatformEventKind.POINTER_DOWN)
        if (event.source is not self or event.default_prevented or not self.enabled
                or native is None or native.button is not PointerButton.LEFT or native.x is None):
            return
        window = self.mounted_window
        path = event.data.get("component_path", ())
        if any(not item.enabled or not item.visible for item in path):
            return
        if "window_event" in event.data and (
            window is None or path != window._component_path_for_component(self)
            or (self.focusable and window.focused_component is not self)
        ):
            return
        self._tip_from_keys = False
        self._press_at(event, native.x, native.y)

    def _press_at(self, event: Event, x: float, y: float | None) -> None:
        window = self.mounted_window
        self._last_drag_x = x
        self._fine_travel = 0.0
        self._dragging = True
        if window is not None:
            window.capture_pointer(self)
        if self._dragging:
            raw = self._value_from_x(x)
            start = self._select_drag_thumb(raw)
            thumb = self._thumb_bounds(start)
            grabbed = y is not None and thumb.contains(Point(x, y))
            self._drag_anchor = (x, start) if grabbed else None
            with state_transaction():
                self._update_drag(start if grabbed else raw, event)
                self.invalidate(reason="pointer_down")

    def _on_pointer_move(self, event: Event) -> None:
        native = self._platform_event(event, PlatformEventKind.POINTER_MOVE)
        if (self._dragging and self.enabled and not event.default_prevented
                and native is not None and native.x is not None):
            self._update_drag(self._drag_value(native.x, fine=native.shift), event)

    def _on_pointer_up(self, event: Event) -> None:
        native = self._platform_event(event, PlatformEventKind.POINTER_UP)
        if not self._dragging or native is None or native.button is not PointerButton.LEFT:
            return
        self._dragging = False
        with state_transaction():
            if self._hovered and native.x is not None:
                self._hover_event = event.data.get("window_event", native)
            if self.enabled and not event.default_prevented and native.x is not None:
                self._update_drag(self._drag_value(native.x, fine=native.shift), event)
            self.invalidate(reason="pointer_up")

    @abstractmethod
    def _select_drag_thumb(self, value: float) -> float:
        """Choose the handle for this gesture and return its starting value."""

    @abstractmethod
    def _update_drag(self, value: float, event: Event) -> None:
        """Apply the raw value to the handle being dragged."""

    def _drag_value(self, x: float, *, fine: bool) -> float:
        if self._supports_fine_drag:
            # Slow only the distance travelled while Shift is held. Keep the
            # offset on release and accumulate sub-step motion before snapping.
            if fine:
                self._fine_travel += x - self._last_drag_x
            self._last_drag_x = x
            x -= .9 * self._fine_travel
        if self._drag_anchor is None:
            return self._value_from_x(x)
        grab_x, start = self._drag_anchor
        left, right, _ = self._track_geometry()
        if x == grab_x or right <= left:
            return start
        delta = (x - grab_x) / (right - left) * (self._maximum - self._minimum)
        return min(self._maximum, max(self._minimum, start + delta))

    def _on_capture_lost(self, _event: Event) -> None:
        if self._dragging:
            self._dragging = False
            self.invalidate(reason="pointer_capture_lost")

    def _on_focus_gained(self, _event: Event) -> None:
        if not self._focused:
            self._focused = True
            self.invalidate(reason="focus_gained")

    def _on_focus_lost(self, _event: Event) -> None:
        changed = self._focused or self._dragging
        self._focused = self._dragging = False
        if self.mounted_window is not None:
            self.mounted_window.release_pointer_capture(self)
        if changed:
            self.invalidate(reason="focus_lost")

    def _on_invalidated(self, event: Event) -> None:
        if (event.data.get("reason") in ("enabled", "visible")
                and not (self.enabled and self.visible)):
            self._hovered = self._dragging = False
            self._hover_event = None
            if self.mounted_window is not None:
                self.mounted_window.release_pointer_capture(self)

    @staticmethod
    def _platform_event(event: Event, kind: PlatformEventKind) -> PlatformEvent | None:
        native = event.data.get("event")
        if isinstance(native, PlatformEvent) and native.kind is kind:
            return native
        return None

    def _tip_row(self) -> float:
        # Reserve the space even while idle so entering a slider cannot move its handles.
        if self._value_tip is not None and self.bounds.height >= 56 and self.bounds.width >= 32:
            return _TIP_ROW
        return 0.0

    def _thumb_span(self) -> float:
        # Avoid consuming the entire travel of an unusually short rail.
        if self._glass_thumb and self.bounds.width > 26:
            return min(26., self.bounds.height)
        return self.thumb_size

    def _track_geometry(self) -> tuple[float, float, float]:
        inset = min(self._thumb_span() / 2.0, self.bounds.width / 2.0)
        return (
            self.bounds.x + inset,
            self.bounds.right - inset,
            self.bounds.y + (self.bounds.height + self._tip_row()) / 2.0,
        )

    def _add_track(self, root: SceneNode, lower: float, upper: float) -> None:
        left, right, center_y = self._track_geometry()
        track = Rect(left, center_y - self.track_height / 2, max(0.0, right - left),
                     self.track_height)
        radius = CornerRadius.uniform(self.track_height / 2)
        root.add(SceneNode(
            f"{self.key}:track", SceneNodeKind.RECTANGLE, track,
            fill=self._track if self.enabled else self._track_disabled,
            corner_radius=radius, hit_testable=False,
        ))
        start = track.x + track.width * self._ratio(lower)
        end = track.x + track.width * self._ratio(upper)
        if end <= start or track.height <= 0:
            return
        filled = Rect(start, track.y, end - start, track.height)
        key = f"{self.key}:fill"
        if self.enabled and self._fill_gradient is not None:
            fill = _gradient_track_fill(self._fill_gradient, key, track, filled, radius)
        else:
            fill = SceneNode(
                key, SceneNodeKind.RECTANGLE, filled, z_index=1,
                fill=self._accent if self.enabled else self._thumb_disabled,
                opacity=1.0 if self.enabled else 0.65,
                corner_radius=radius, hit_testable=False,
            )
        root.add(fill)

    def _thumb_bounds(self, value: float) -> Rect:
        left, right, center_y = self._track_geometry()
        center_x = left + (right - left) * self._ratio(value)
        size = min(self._thumb_span(), self.bounds.height, self.bounds.width)
        return Rect(center_x - size / 2.0, center_y - size / 2.0, size, size)

    def _ratio(self, value: float) -> float:
        return (value - self._minimum) / (self._maximum - self._minimum)

    def _add_value_tip(self, root: SceneNode, key: str, value: float, center: float) -> None:
        if self._value_tip is None or not self._tip_row():
            return
        text = self._value_tip(value)
        if not text or text.splitlines() != [text]:
            return
        theme, window = self._theme, self.mounted_window
        family = theme.font_family if theme else "Segoe UI"
        width = measure_line_width(text, _TIP_FONT, family, window.scale if window else 1.0,
                                   window._text_shaper if window else None)
        # Never show a truncated number or unit.
        if not 0 < width <= self.bounds.width - 16:
            return
        size = min(self.bounds.width, max(48.0, width + 16))
        x = min(max(self.bounds.x, center - size / 2), self.bounds.right - size)
        y = self.bounds.y
        bubble = SceneNode(
            f"{key}:tip", SceneNodeKind.RECTANGLE, Rect(x, y, size, _TIP_HEIGHT),
            fill=self._accent, corner_radius=CornerRadius.uniform(_TIP_HEIGHT / 2),
            z_index=5, clip_to_bounds=True, hit_testable=False,
        )
        height = _TIP_FONT * 1.25
        bubble.add(SceneNode(
            f"{key}:tip:text", SceneNodeKind.TEXT,
            Rect(x + (size - width) / 2, y + (_TIP_HEIGHT - height) / 2, width, height),
            text=text, font_size=_TIP_FONT, font_family=family, hit_testable=False,
            fill=theme.text_color("on_accent") if theme else Color(0, 0, 0),
        ))
        root.add(bubble)

    def _thumb_ink(self, value: float) -> Color:
        """Sample the full track at the handle center, including angled gradients."""
        ramp = self._fill_gradient
        if ramp is None:
            return self._accent
        start, end = ramp.start, ramp.end
        dx, dy = end.x - start.x, end.y - start.y
        length_sq = dx * dx + dy * dy
        if not math.isfinite(length_sq) or not length_sq:
            return self._accent
        t = ((self._ratio(value) - start.x) * dx + (.5 - start.y) * dy) / length_sq
        return ramp.color_at(t) if math.isfinite(t) else self._accent

    def _add_halo(self, root: SceneNode, key: str, bounds: Rect, ink: Color | None = None) -> None:
        # Stay inside this control, including at the two ends and in compact rows.
        room = min(bounds.x - self.bounds.x, self.bounds.right - bounds.right,
                   self.bounds.bottom - bounds.bottom)
        if room < 1 or bounds.width <= 0:
            return
        spread = min(room, 8.0 if self._dragging else 6.0)
        if ink is not None:
            glow = Glow(ink.with_alpha(ink.a * .48), blur_radius=spread)
            root.add(glow.to_scene_node(f"{key}:halo", bounds, z_index=1,
                                        corner_radius=CornerRadius.uniform(bounds.width / 2)))
            return
        for suffix, pad, opacity in (("halo", spread, .11), ("glow", spread * .5, .18)):
            size = bounds.width + 2 * pad
            root.add(SceneNode(
                f"{key}:{suffix}", SceneNodeKind.RECTANGLE,
                Rect(bounds.x - pad, bounds.y - pad, size, size),
                fill=self._accent_hover, opacity=opacity,
                corner_radius=CornerRadius.uniform(size / 2), z_index=1, hit_testable=False,
            ))

    def _add_thumb(self, root: SceneNode, key: str, value: float,
                   *, active: bool, preview: bool, direction: ThumbName | None = None) -> None:
        bounds = self._thumb_bounds(value)
        z = 3 if active else 2
        glass = self._glass_thumb and self.enabled and bounds.width >= 18
        ink = self._thumb_ink(value) if glass else None
        fill = self._thumb if self.enabled else self._thumb_disabled
        if self.enabled and preview:
            fill = self._accent_hover
            self._add_halo(root, key, bounds, ink)
        focus_tip = self._focused and (self._tip_from_keys or not self._hovered)
        if self.enabled and (active if focus_tip else preview):
            self._add_value_tip(root, key, value, bounds.x + bounds.width / 2)
        if active and self._focused and self.enabled and bounds.width > 0:
            gap = self._theme.surface_color("canvas") if self._theme else _TRACK
            unit = min(1.0, bounds.width / 8)
            rings = (("focus", self._focus, 2 * unit), ("focus-gap", gap, unit))
            for suffix, color, inset in rings:
                root.add(SceneNode(f"{key}:{suffix}", SceneNodeKind.RECTANGLE, bounds,
                                   fill=color, corner_radius=CornerRadius.uniform(bounds.width / 2),
                                   z_index=z, hit_testable=False))
                bounds = Rect(bounds.x + inset, bounds.y + inset,
                              bounds.width - 2 * inset, bounds.height - 2 * inset)
            if direction is not None and bounds.width >= 8:
                mark = Rect(bounds.x + (bounds.width - 5) / 2, bounds.y + (bounds.height - 6) / 2,
                            5, 6)
                if ink is not None:
                    # The arrow must stay legible even over a transparent or white stop.
                    plate = Rect(mark.x - 2.5, mark.y - 2, 10, 10)
                    root.add(SceneNode(f"{key}:badge", SceneNodeKind.RECTANGLE, plate,
                                       fill=_DARK, corner_radius=CornerRadius.uniform(5),
                                       z_index=z + 1, hit_testable=False))
                root.add(SceneNode(f"{key}:direction", SceneNodeKind.PATH, mark,
                                   path=_THUMB_MARKS[direction], z_index=z + 1,
                                   fill=_WHITE if ink is not None else gap,
                                   hit_testable=False))
        if ink is not None:
            radius = bounds.width / 2
            center = Point(bounds.x + radius, bounds.y + radius)
            _add_glass_thumb(root, key, center, radius, ink, pressed=preview and self._dragging,
                             hovered=preview, z_index=z)
            return
        root.add(SceneNode(f"{key}:thumb", SceneNodeKind.RECTANGLE, bounds, fill=fill,
                           corner_radius=CornerRadius.uniform(bounds.width / 2),
                           z_index=z, hit_testable=False))

    def _value_from_x(self, x: float) -> float:
        left, right, _ = self._track_geometry()
        if right <= left or x <= left:
            return self._minimum
        if x >= right:
            return self._maximum
        ratio = (x - left) / (right - left)
        return self._minimum + ratio * (self._maximum - self._minimum)


class _FilledSliderBase(_SliderBase):
    _supports_fine_drag = True

    @property
    def glass_thumb(self) -> bool:
        """Use a larger glass handle tinted by the track color or the theme accent."""
        return self._glass_thumb

    @glass_thumb.setter
    def glass_thumb(self, value: bool) -> None:
        if not isinstance(value, bool):
            raise TypeError("glass_thumb must be a bool.")
        if value != self._glass_thumb:
            self._glass_thumb = value
            self.invalidate(reason="effect")

    @property
    def fill_gradient(self) -> LinearGradient | None:
        """Full-track color scale revealed between the selected limits."""
        return self._fill_gradient

    @fill_gradient.setter
    def fill_gradient(self, value: LinearGradient | None) -> None:
        if value is not None and not isinstance(value, LinearGradient):
            raise TypeError("fill_gradient must be a LinearGradient or None.")
        if value != self._fill_gradient:
            self._fill_gradient = value
            self.invalidate(reason="fill_gradient")


class Slider(_FilledSliderBase):
    """Focusable horizontal slider with retained GPU geometry."""

    def __init__(
        self,
        *,
        bounds: Rect,
        value: float = 0.0,
        minimum: float = 0.0,
        maximum: float = 100.0,
        step: float = 1.0,
        fill_gradient: LinearGradient | None = None,
        glass_thumb: bool = False,
        value_tip: Callable[[float], str] | None = None,
        key: str | None = None,
        theme: Theme | None = None,
        opacity: float = 1.0,
        z_index: int = 0,
        accessible_name: str | None = None,
        accessible_description: str | None = None,
    ) -> None:
        self._track = theme.surface_color("border") if theme else _TRACK
        self._track_disabled = theme.surface_color("disabled") if theme else _TRACK_DISABLED
        self._accent = theme.surface_color("accent") if theme else _ACCENT
        self._accent_hover = theme.surface_color("accent_hover") if theme else _ACCENT_HOVER
        self._thumb = theme.surface_color("text") if theme else _THUMB
        self._thumb_disabled = theme.surface_color("disabled_text") if theme else _THUMB_DISABLED
        self._focus = theme.surface_color("focus") if theme else _FOCUS
        self._configure_steps(minimum, maximum, step)
        self._value = self._snap(value)
        self._hovered = False
        self._dragging = False
        self._focused = False
        super().__init__(
            bounds=bounds,
            key=key,
            opacity=opacity,
            z_index=z_index,
            focusable=True,
            accessibility_role=AccessibilityRole.SLIDER,
            accessible_name=accessible_name,
            accessible_description=accessible_description,
        )
        self._bind_theme(theme, _slider_theme_styles())
        self.fill_gradient = fill_gradient
        self.glass_thumb = glass_thumb
        self.value_tip = value_tip
        self._sync_accessibility()
        self._bind_drag()
        self.on("key_down", self._on_key_down)

    @property
    def minimum(self) -> float:
        return self._minimum

    @property
    def maximum(self) -> float:
        return self._maximum

    @property
    def step(self) -> float:
        return self._step

    @property
    def value(self) -> float:
        return self._value

    @value.setter
    def value(self, value: float) -> None:
        self._set_value(value, input_event=None)

    def build_scene_node(self) -> SceneNode:
        root = SceneNode(
            key=self.key,
            kind=SceneNodeKind.RECTANGLE,
            bounds=self.bounds,
            opacity=self.opacity,
            z_index=self.z_index,
            fill=Color(0.0, 0.0, 0.0, 0.0),
            hit_testable=self.enabled,
        )
        self._add_track(root, self.minimum, self.value)
        self._add_thumb(root, self.key, self._value, active=True,
                        preview=self._hovered or self._dragging)
        return root

    def _set_value(self, value: float, *, input_event: Event | None) -> None:
        normalized = self._snap(value)
        if normalized == self._value:
            return
        old_value = self._value
        self._value = normalized
        self._sync_accessibility()
        # Publish the new thumb and any controls updated by listeners in the same scene.
        with state_transaction():
            self.invalidate(reason="value")
            self.emit("changed", old_value=old_value, value=normalized, input_event=input_event)

    def _sync_accessibility(self) -> None:
        self.accessible_value = self._value
        self.accessible_min_value = self._minimum
        self.accessible_max_value = self._maximum
        self.accessible_value_text = _format_value(self._value)

    def _select_drag_thumb(self, value: float) -> float:
        return self._value

    def _update_drag(self, value: float, event: Event) -> None:
        self._set_value(value, input_event=event)

    def _on_key_down(self, event: Event) -> None:
        target = self._keyboard_target(self._value, event)
        if target is None:
            return
        self._set_value(target, input_event=event)
        self._finish_keyboard_adjustment(event)

    def _keyboard_focus_indicator_key(self) -> str:
        return f"{self.key}:focus"


class RangeSlider(_FilledSliderBase):
    """Two-thumb horizontal slider for selecting a bounded interval."""

    _thumb_names = ("Lower limit", "Upper limit")

    def __init__(
        self,
        *,
        bounds: Rect,
        lower_value: float = 25.0,
        upper_value: float = 75.0,
        thumb_names: tuple[str, str] = _thumb_names,
        minimum: float = 0.0,
        maximum: float = 100.0,
        step: float = 1.0,
        fill_gradient: LinearGradient | None = None,
        glass_thumb: bool = False,
        value_tip: Callable[[float], str] | None = None,
        key: str | None = None,
        theme: Theme | None = None,
        opacity: float = 1.0,
        z_index: int = 0,
        accessible_name: str | None = None,
        accessible_description: str | None = None,
    ) -> None:
        self._track = theme.surface_color("border") if theme else _TRACK
        self._track_disabled = theme.surface_color("disabled") if theme else _TRACK_DISABLED
        self._accent = theme.surface_color("accent") if theme else _ACCENT
        self._accent_hover = theme.surface_color("accent_hover") if theme else _ACCENT_HOVER
        self._thumb = theme.surface_color("text") if theme else _THUMB
        self._thumb_disabled = theme.surface_color("disabled_text") if theme else _THUMB_DISABLED
        self._focus = theme.surface_color("focus") if theme else _FOCUS
        self._configure_steps(minimum, maximum, step)
        lower = self._snap(lower_value)
        upper = self._snap(upper_value)
        if lower > upper:
            raise ValueError("lower_value cannot be greater than upper_value.")
        self._lower_value = lower
        self._upper_value = upper
        self._active_thumb: ThumbName = "lower"
        self._drag_thumb: ThumbName | None = None
        self._hovered = False
        self._dragging = False
        self._focused = False
        super().__init__(
            bounds=bounds,
            key=key,
            opacity=opacity,
            z_index=z_index,
            focusable=True,
            accessibility_role=AccessibilityRole.SLIDER,
            accessible_name=accessible_name,
            accessible_description=accessible_description,
        )
        self._bind_theme(theme, _slider_theme_styles())
        self.thumb_names = thumb_names
        self.fill_gradient = fill_gradient
        self.glass_thumb = glass_thumb
        self.value_tip = value_tip
        self._sync_accessibility()
        self._bind_drag()
        self.on("key_down", self._on_key_down)

    @property
    def minimum(self) -> float:
        return self._minimum

    @property
    def maximum(self) -> float:
        return self._maximum

    @property
    def step(self) -> float:
        return self._step

    @property
    def lower_value(self) -> float:
        return self._lower_value

    @lower_value.setter
    def lower_value(self, value: float) -> None:
        self._set_thumb_value("lower", value, input_event=None)

    @property
    def upper_value(self) -> float:
        return self._upper_value

    @upper_value.setter
    def upper_value(self, value: float) -> None:
        self._set_thumb_value("upper", value, input_event=None)

    @property
    def active_thumb(self) -> ThumbName:
        return self._active_thumb

    @property
    def thumb_names(self) -> tuple[str, str]:
        """Accessible labels in lower, upper order. Changing them preserves focus."""
        return self._thumb_names

    @thumb_names.setter
    def thumb_names(self, names: tuple[str, str]) -> None:
        if not isinstance(names, tuple) or len(names) != 2 or not all(
            isinstance(name, str) and name.strip() for name in names
        ):
            raise ValueError("thumb_names must be a pair of non-empty strings.")
        if names != self._thumb_names:
            self._thumb_names = names
            self.invalidate(reason="accessible_name")

    def accessibility_snapshot(self, *, focused: Component | None = None) -> AccessibilityNode:
        limits = (("lower", self.lower_value, self.minimum, self.upper_value),
                  ("upper", self.upper_value, self.lower_value, self.maximum))
        thumbs = tuple(AccessibilityNode(
            key=f"{self.key}:a11y:{name}", role=AccessibilityRole.SLIDER,
            name=label, description=None, enabled=self.enabled,
            focusable=self.focusable, focused=focused is self and name == self.active_thumb,
            active=name == self.active_thumb, value=value, min_value=low, max_value=high,
            value_text=_format_value(value),
        ) for label, (name, value, low, high) in zip(self.thumb_names, limits, strict=True))
        children = tuple(node for child in self.children
                         if (node := build_accessibility_tree(child, focused=focused)) is not None)
        return AccessibilityNode(
            key=self.key, role=self.accessibility_role, name=self.accessible_name or self.name,
            description=self.accessible_description, enabled=self.enabled, focusable=self.focusable,
            focused=focused is self, checked=self.accessible_checked, value=self.accessible_value,
            min_value=self.accessible_min_value, max_value=self.accessible_max_value,
            value_text=self.accessible_value_text, children=thumbs + children,
        )

    def _step_keyboard_focus(self, *, reverse: bool, entering: bool) -> bool:
        if self._dragging:
            return False
        self._tip_from_keys = True
        order: tuple[ThumbName, ThumbName] = ("upper", "lower") if reverse else ("lower", "upper")
        thumb = order[0] if entering else order[1]
        if thumb == self._active_thumb:
            return False
        self._active_thumb = thumb
        self.invalidate(reason="active_thumb")
        return True

    def _keyboard_focus_indicator_key(self) -> str:
        return f"{self.key}:{self._active_thumb}:focus"

    def build_scene_node(self) -> SceneNode:
        root = SceneNode(
            key=self.key,
            kind=SceneNodeKind.RECTANGLE,
            bounds=self.bounds,
            opacity=self.opacity,
            z_index=self.z_index,
            fill=Color(0.0, 0.0, 0.0, 0.0),
            hit_testable=self.enabled,
        )
        self._add_track(root, self.lower_value, self.upper_value)
        preview = self._preview_thumb()
        for name, value in (("lower", self._lower_value), ("upper", self._upper_value)):
            self._add_thumb(root, f"{self.key}:{name}", value, preview=name == preview,
                            active=name == self._active_thumb, direction=self._active_thumb)
        return root

    def _nearest_thumb(self, value: float) -> ThumbName:
        lower_distance = abs(value - self._lower_value)
        upper_distance = abs(value - self._upper_value)
        if lower_distance == upper_distance:
            return self._active_thumb
        return "lower" if lower_distance < upper_distance else "upper"

    def _set_thumb_value(
        self,
        thumb: ThumbName,
        value: float,
        *,
        input_event: Event | None,
    ) -> None:
        normalized = self._snap(value)
        self._apply_thumb_value(thumb, normalized, input_event)

    def _apply_thumb_value(self, thumb: ThumbName, value: float, input_event: Event | None) -> None:
        old_lower = self._lower_value
        old_upper = self._upper_value
        old_thumb = self._active_thumb
        # A changed listener can adjust the opposite limit during a captured drag.
        self._active_thumb = self._drag_thumb if self._dragging and self._drag_thumb else thumb
        if thumb == "lower":
            self._lower_value = min(value, self._upper_value)
        else:
            self._upper_value = max(value, self._lower_value)
        if (old_lower, old_upper) == (self._lower_value, self._upper_value):
            if old_thumb != self._active_thumb:
                self.invalidate(reason="active_thumb")
            return
        self._sync_accessibility()
        with state_transaction():
            self.invalidate(reason="value")
            self.emit(
                "changed",
                old_lower=old_lower,
                old_upper=old_upper,
                lower_value=self._lower_value,
                upper_value=self._upper_value,
                active_thumb=thumb,
                input_event=input_event,
            )

    def _sync_accessibility(self) -> None:
        self.accessible_value = None
        self.accessible_min_value = self._minimum
        self.accessible_max_value = self._maximum
        self.accessible_value_text = (
            f"{_format_value(self._lower_value)}–{_format_value(self._upper_value)}"
        )

    def _preview_thumb(self) -> ThumbName | None:
        if self._dragging:
            return self._active_thumb
        if not self._hovered:
            return None
        pointer = self._local_hover_event()
        if pointer is None:
            return self._active_thumb
        if pointer.x is None:
            return None
        return self._nearest_thumb(self._value_from_x(pointer.x))

    def _on_pointer_move(self, event: Event) -> None:
        native = self._platform_event(event, PlatformEventKind.POINTER_MOVE)
        point = event.data.get("window_event", native)
        last = self._hover_event
        if (self._hovered and event.source is self and native is not None and native.x is not None
                and isinstance(point, PlatformEvent)
                and (last is None or (point.x, point.y) != (last.x, last.y))):
            previous = self._preview_thumb()
            self._hover_event = point
            # The routed event is already local. Only the previous point needs remapping.
            preview = self._active_thumb if self._dragging else self._nearest_thumb(
                self._value_from_x(native.x)
            )
            switch_tip = (self._tip_from_keys and self._focused and self._tip_row()
                          and preview != self._active_thumb)
            self._tip_from_keys = False
            if preview != previous or switch_tip:
                self.invalidate(reason="effect")
        super()._on_pointer_move(event)

    def _select_drag_thumb(self, value: float) -> float:
        if self._lower_value == self._upper_value:
            self._drag_thumb = None  # Drag direction determines which end can move.
            return self._lower_value
        self._drag_thumb = self._nearest_thumb(value)
        return self._lower_value if self._drag_thumb == "lower" else self._upper_value

    def _update_drag(self, value: float, event: Event) -> None:
        snapped = self._snap(value)
        if self._drag_thumb is None:
            if self._lower_value != self._upper_value:
                # The application can expand the interval during a captured gesture.
                self._drag_thumb = self._nearest_thumb(value)
            elif snapped == self._lower_value:
                return
            else:
                self._drag_thumb = "lower" if snapped < self._lower_value else "upper"
        self._apply_thumb_value(self._drag_thumb, snapped, event)

    def _on_key_down(self, event: Event) -> None:
        current = self._lower_value if self._active_thumb == "lower" else self._upper_value
        target = self._keyboard_target(current, event)
        if target is None:
            return
        # A stationary pointer can hover the other handle. Route only the tip
        # to the keyboard target until the pointer moves again.
        with state_transaction():
            if self._hovered and not self._tip_from_keys and not self._dragging:
                self._tip_from_keys = True
                if self._tip_row() and self._preview_thumb() != self._active_thumb:
                    self.invalidate(reason="effect")
            self._apply_thumb_value(self._active_thumb, target, event)
        self._finish_keyboard_adjustment(event)
