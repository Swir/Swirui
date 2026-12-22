"""Retained progress widgets."""

from __future__ import annotations

import math
from collections.abc import Sequence
from functools import lru_cache
from itertools import pairwise
from typing import TYPE_CHECKING

from swirui.animation import (
    AnimationController,
    AnimationStatus,
    _SettlingTween,
    ease_in_out_cubic,
)
from swirui.core import AccessibilityRole, Component
from swirui.rendering.geometry import Color, CornerRadius, Path2D, Point, Rect, Size, _signed_area
from swirui.rendering.gradients import (
    GradientStop,
    LinearGradient,
    _color_at_stops,
    _supports_stop_palette,
    _validate_stops,
)
from swirui.rendering.scene import SceneNode, SceneNodeKind, _PaintGroup, _RingWedge
from swirui.theme import DEFAULT_THEME, Theme

from .base import Widget, _gradient_track_fill

if TYPE_CHECKING:
    from swirui.window import Window

_TRACK = Color.from_hex("#263946")
_FILL = Color.from_hex("#0A98F0")
_DISABLED_TRACK = Color.from_hex("#46545D")
_DISABLED_FILL = Color.from_hex("#080F15")


def _validate_range(minimum: float, maximum: float) -> tuple[float, float]:
    minimum = float(minimum)
    maximum = float(maximum)
    if not math.isfinite(minimum) or not math.isfinite(maximum):
        raise ValueError("minimum and maximum must be finite.")
    if maximum <= minimum:
        raise ValueError("maximum must be greater than minimum.")
    return minimum, maximum


def _clamp(value: float, minimum: float, maximum: float) -> float:
    normalized = float(value)
    if not math.isfinite(normalized):
        raise ValueError("value must be finite.")
    return max(minimum, min(maximum, normalized))


def _format_percent(progress: float) -> str:
    return f"{progress * 100.0:.0f}%"


class _ProgressWidget(Widget):
    """Shared bounded progress state and accessibility semantics."""

    _track: Color
    _fill: Color
    _disabled_track: Color
    _disabled_fill: Color

    def __init__(
        self,
        *,
        bounds: Rect,
        value: float,
        minimum: float,
        maximum: float,
        animations: AnimationController | None,
        key: str | None,
        theme: Theme | None,
        opacity: float,
        z_index: int,
        accessible_name: str | None,
        accessible_description: str | None,
    ) -> None:
        self._minimum, self._maximum = _validate_range(minimum, maximum)
        self._value = _clamp(value, self._minimum, self._maximum)
        self._animations = animations
        self._transition: _SettlingTween | None = None
        self._position = self.progress
        super().__init__(
            bounds=bounds,
            key=key,
            opacity=opacity,
            z_index=z_index,
            focusable=False,
            accessibility_role=AccessibilityRole.PROGRESS_BAR,
            accessible_name=accessible_name,
            accessible_description=accessible_description,
        )
        self._bind_theme(
            theme,
            {
                "_track": ("surface", "border", _TRACK),
                "_fill": ("surface", "accent", _FILL),
                "_disabled_track": ("surface", "disabled", _DISABLED_TRACK),
                "_disabled_fill": ("surface", "disabled_text", _DISABLED_FILL),
            },
            {},
        )
        self._sync_accessibility()

    @property
    def minimum(self) -> float:
        return self._minimum

    @property
    def maximum(self) -> float:
        return self._maximum

    @property
    def value(self) -> float:
        return self._value

    @value.setter
    def value(self, value: float) -> None:
        self.set_value(value)

    def set_value(self, value: float, *, animate: bool = True) -> None:
        """Commit now and optionally ease the fill. Use animate=False for direct scrubbing."""
        change = self._apply_value(value, animate=animate)
        if change is not None:
            self.emit("changed", old_value=change[0], value=change[1])

    def _apply_value(self, value: float, *, animate: bool) -> tuple[float, float] | None:
        """Retain both values even if an invalidation handler immediately edits again."""
        normalized = _clamp(value, self._minimum, self._maximum)
        if normalized == self._value:
            if not animate and self._transition is not None:
                self._stop_transition()
                self.invalidate(reason="progress_position")
            return None
        old_value = self._value
        start = self._position
        self._stop_transition()
        self._value = normalized
        self._sync_accessibility()
        self._position = self.progress
        clock = self._animations
        if (animate and clock is not None and not clock.disposed
                and self.mounted_window is clock.window and self._motion_allowed()
                and start != self._position):
            theme = self.effective_theme or DEFAULT_THEME
            if not theme.reduced_motion and theme.motion_duration:
                self._transition = _SettlingTween(
                    start, self._position, theme.motion_duration, self._sample,
                    easing=ease_in_out_cubic,
                )
                self._position = start
                clock.play(self._transition)
        self.invalidate(reason="value")
        return old_value, normalized

    def _motion_allowed(self) -> bool:
        node: Component | None = self
        while node is not None:
            if not node.enabled or not node.visible:
                return False
            node = node.parent
        return True

    def _sample(self, position: float) -> None:
        transition = self._transition
        if transition is None:
            return
        # Easing can round to the endpoint while the clock still owns another tick.
        if transition.progress == 1 or transition.status is AnimationStatus.CANCELLED:
            self._transition = None
        elif not self._motion_allowed():
            # Invalidation bubbles up, so a hidden ancestor is detected at the next tick.
            self._stop_transition()
            self.invalidate(reason="progress_position")
            return
        if self._position == position:
            return
        self._position = position
        self.invalidate(reason="progress_position")

    def _stop_transition(self) -> None:
        if self._transition is not None and self._animations is not None:
            # Detach before cancellation so a reversal never paints the previous target.
            previous, self._transition = self._transition, None
            self._animations.cancel(previous)
            self._position = self.progress

    def on_update(self, *, reason: str, source: Component) -> None:
        super().on_update(reason=reason, source=source)
        if reason in ("enabled", "visible") and not (self.enabled and self.visible):
            self._stop_transition()

    def on_unmount(self, window: Window) -> None:
        self._stop_transition()
        super().on_unmount(window)

    def on_theme_changed(self, previous: Theme | None, current: Theme | None) -> None:
        super().on_theme_changed(previous, current)
        if current and (current.reduced_motion or not current.motion_duration):
            self._stop_transition()

    @property
    def progress(self) -> float:
        return (self._value - self._minimum) / (self._maximum - self._minimum)

    def _sync_accessibility(self) -> None:
        self.accessible_value = self._value
        self.accessible_min_value = self._minimum
        self.accessible_max_value = self._maximum
        self.accessible_value_text = _format_percent(self.progress)


class ProgressBar(_ProgressWidget):
    """Determinate bar with an optional gradient anchored to the entire track."""

    def __init__(
        self,
        *,
        bounds: Rect,
        value: float = 0.0,
        minimum: float = 0.0,
        maximum: float = 100.0,
        fill_gradient: LinearGradient | None = None,
        animations: AnimationController | None = None,
        key: str | None = None,
        theme: Theme | None = None,
        opacity: float = 1.0,
        z_index: int = 0,
        accessible_name: str | None = None,
        accessible_description: str | None = None,
    ) -> None:
        super().__init__(
            bounds=bounds,
            theme=theme,
            value=value,
            minimum=minimum,
            maximum=maximum,
            animations=animations,
            key=key,
            opacity=opacity,
            z_index=z_index,
            accessible_name=accessible_name,
            accessible_description=accessible_description,
        )
        self._fill_gradient: LinearGradient | None = None
        self.fill_gradient = fill_gradient

    @property
    def fill_gradient(self) -> LinearGradient | None:
        """The track-wide color scale. None uses the current theme accent."""
        return self._fill_gradient

    @fill_gradient.setter
    def fill_gradient(self, value: LinearGradient | None) -> None:
        if value is not None and not isinstance(value, LinearGradient):
            raise TypeError("fill_gradient must be a LinearGradient or None.")
        if value != self._fill_gradient:
            self._fill_gradient = value
            self.invalidate(reason="fill_gradient")

    def build_scene_node(self) -> SceneNode:
        radius = min(self.bounds.height / 2.0, self.bounds.width / 2.0)
        root = SceneNode(
            key=self.key,
            kind=SceneNodeKind.RECTANGLE,
            bounds=self.bounds,
            opacity=self.opacity,
            z_index=self.z_index,
            fill=self._track if self.enabled else self._disabled_track,
            corner_radius=CornerRadius.uniform(radius),
            hit_testable=False,
        )
        fill_width = self.bounds.width * self._position
        if fill_width <= 0.0 or self.bounds.height <= 0.0:
            return root
        key = f"{self.key}:fill"
        filled = Rect(self.bounds.x, self.bounds.y, fill_width, self.bounds.height)
        if self.enabled and self.fill_gradient is not None:
            paint = _gradient_track_fill(
                self.fill_gradient, key, self.bounds, filled, root.corner_radius
            )
        else:
            paint = SceneNode(
                key, SceneNodeKind.RECTANGLE, filled, z_index=1,
                fill=self._fill if self.enabled else self._disabled_fill,
                corner_radius=CornerRadius.uniform(min(radius, fill_width / 2.0)),
                hit_testable=False,
            )
        root.add(paint)
        return root


class ProgressRing(_ProgressWidget):
    """Clockwise progress ring with an optional fixed color scale starting at twelve o'clock."""

    def __init__(
        self,
        *,
        bounds: Rect,
        value: float = 0.0,
        minimum: float = 0.0,
        maximum: float = 100.0,
        thickness: float = 6.0,
        segments: int = 48,
        sweep_stops: Sequence[GradientStop] | None = None,
        smooth_sweep: bool = False,
        track_opacity: float = 1.0,
        animations: AnimationController | None = None,
        key: str | None = None,
        theme: Theme | None = None,
        opacity: float = 1.0,
        z_index: int = 0,
        accessible_name: str | None = None,
        accessible_description: str | None = None,
    ) -> None:
        thickness = float(thickness)
        if not math.isfinite(thickness) or thickness <= 0.0:
            raise ValueError("thickness must be finite and greater than zero.")
        if not 8 <= int(segments) <= 128:
            raise ValueError("segments must be between 8 and 128.")
        self._thickness = thickness
        self._segments = int(segments)
        self._sweep_stops: tuple[GradientStop, ...] | None = None
        self._sweep_colors: tuple[Color, ...] = ()
        self._smooth_stops: tuple[GradientStop, ...] = ()
        self._smooth_sweep = False
        self._track_opacity = 1.0
        super().__init__(
            bounds=bounds,
            theme=theme,
            value=value,
            minimum=minimum,
            maximum=maximum,
            animations=animations,
            key=key,
            opacity=opacity,
            z_index=z_index,
            accessible_name=accessible_name,
            accessible_description=accessible_description,
        )
        self.smooth_sweep = smooth_sweep
        self.track_opacity = track_opacity
        self.sweep_stops = sweep_stops

    @property
    def thickness(self) -> float:
        return self._thickness

    @property
    def segments(self) -> int:
        return self._segments

    @property
    def sweep_stops(self) -> tuple[GradientStop, ...] | None:
        """Colors along one full turn. None follows the current theme accent."""
        return self._sweep_stops

    @sweep_stops.setter
    def sweep_stops(self, value: Sequence[GradientStop] | None) -> None:
        stops = None if value is None else tuple(value)
        if stops == self._sweep_stops:
            return
        if stops is not None:
            if not all(isinstance(stop, GradientStop) for stop in stops):
                raise TypeError("sweep_stops must contain GradientStop values.")
            _validate_stops(stops)
        self._sweep_stops = stops
        self._prepare_sweep()
        self.invalidate(reason="sweep_stops")

    @property
    def smooth_sweep(self) -> bool:
        """Interpolate colors by angle on supported GPUs, keeping the chosen polygon."""
        return self._smooth_sweep

    @smooth_sweep.setter
    def smooth_sweep(self, value: bool) -> None:
        if not isinstance(value, bool):
            raise TypeError("smooth_sweep must be a bool.")
        if value != self._smooth_sweep:
            self._smooth_sweep = value
            self._prepare_sweep()
            self.invalidate(reason="smooth_sweep")

    def _prepare_sweep(self) -> None:
        stops = self._sweep_stops or ()
        self._smooth_stops = stops if self.smooth_sweep and _supports_stop_palette(stops) else ()
        self._sweep_colors = () if self._smooth_stops else _ring_samples(stops, self.segments)

    @property
    def track_opacity(self) -> float:
        """Opacity multiplier for the unfilled arc only."""
        return self._track_opacity

    @track_opacity.setter
    def track_opacity(self, value: float) -> None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("track_opacity must be a number.")
        if not 0.0 <= value <= 1.0:
            raise ValueError("track_opacity must be between 0 and 1.")
        if value != self._track_opacity:
            self._track_opacity = float(value)
            self.invalidate(reason="track_opacity")

    def build_scene_node(self) -> SceneNode:
        return self._build_ring(self.key, self.bounds)

    def _build_ring(self, key: str, bounds: Rect) -> SceneNode:
        track_color = self._track if self.enabled else self._disabled_track
        if self.track_opacity != 1:
            track_color = track_color.with_alpha(track_color.a * self.track_opacity)
        fill = self._fill if self.enabled else self._disabled_fill
        stops = self._smooth_stops if self.enabled else ()
        colors = self._sweep_colors if self.enabled else ()
        root = _PaintGroup(key, SceneNodeKind.GROUP, bounds, opacity=self.opacity,
                           z_index=self.z_index, hit_testable=False)
        track = _ring_track(bounds.size, self.thickness, self.segments)
        if not track or not any(track):
            return root
        radius = min(bounds.width, bounds.height) * .5
        ring = (track_color, fill, min(1., self.thickness / radius), self._position, self.segments)

        def wedges() -> list[SceneNode]:
            # Capture the paint snapshot, not the mutable widget. A portable
            # renderer may first inspect this scene after the next frame.
            return _ring_paths(key, bounds, track, ring, colors, stops)

        if radius >= .5:
            root.children.append(_RingWedge(
                f"{key}:segment:0", SceneNodeKind.RECTANGLE, bounds, fill=fill, z_index=1,
                hit_testable=False, ring=ring, sweep=colors, sweep_stops=stops,
            ))
            root.defer_paint(_RingWedge, wedges)
        else:
            root.children = wedges()
        return root


def _ring_samples(stops: tuple[GradientStop, ...], segments: int) -> tuple[Color, ...]:
    if not stops:
        return ()
    return tuple(_color_at_stops(stops, (i + .5) / segments) for i in range(segments))


def _ring_paths(
    key: str, bounds: Rect, track: tuple[Path2D | None, ...],
    ring: tuple[Color, Color, float, float, int],
    colors: tuple[Color, ...], stops: tuple[GradientStop, ...],
) -> list[SceneNode]:
    track_color, fill_color, _, position, segments = ring
    sweep = position * segments
    step_angle = math.tau / segments
    sweep_colors = _ring_samples(stops, segments) if stops else colors
    nodes: list[SceneNode] = []

    def paint(name: str, path: Path2D | None, color: Color) -> None:
        if path is None:
            return
        node = _RingWedge(
            name, SceneNodeKind.PATH, bounds, fill=color, path=path,
            z_index=1, hit_testable=False, sweep=sweep_colors,
        )
        if not nodes:
            node.ring = ring
            node.sweep_stops = stops
        nodes.append(node)

    for index, segment in enumerate(track):
        name = f"{key}:segment:{index}"
        fraction = sweep - index
        fill = sweep_colors[index] if sweep_colors else fill_color
        if segment is not None and 0 < fraction < 1:
            # Intersect the progress ray with both polygon edges. Splitting the
            # chords keeps the outline fixed even on deliberately faceted rings.
            leading = math.sin(fraction * step_angle)
            weight = leading / (leading + math.sin((1 - fraction) * step_angle))
            outer_a, outer_b, inner_b = segment.points[:3]
            inner_a = segment.points[-1]
            outer_tip = Point(outer_a.x + weight * (outer_b.x - outer_a.x),
                              outer_a.y + weight * (outer_b.y - outer_a.y))
            inner_tip = Point(inner_a.x + weight * (inner_b.x - inner_a.x),
                              inner_a.y + weight * (inner_b.y - inner_a.y))
            paint(name, _ring_wedge(outer_a, outer_tip, inner_tip, inner_a), fill)
            remaining = _ring_wedge(outer_tip, outer_b, inner_b, inner_tip)
            paint(name + ":remaining", remaining, track_color)
        else:
            paint(name, segment, fill if fraction >= 1 else track_color)
    return nodes


def _ring_wedge(a: Point, b: Point, inner_b: Point, inner_a: Point) -> Path2D | None:
    points = (a, b, inner_b, inner_a)
    if abs(_signed_area(points)) <= 1e-9:
        return None
    return Path2D._from_convex_outline(points)


@lru_cache(maxsize=32)
def _ring_track(size: Size, thickness: float, segments: int) -> tuple[Path2D | None, ...]:
    outer = min(size.width, size.height) / 2
    if outer == 0:
        return ()
    inner = max(0.0, outer - thickness)
    cx, cy = size.width / 2, size.height / 2
    edges = []
    for index in range(segments):
        angle = math.tau * index / segments
        x, y = math.sin(angle), -math.cos(angle)
        edges.append((Point(cx + outer * x, cy + outer * y), Point(cx + inner * x, cy + inner * y)))
    edges.append(edges[0])
    return tuple(_ring_wedge(a, b, inner_b, inner_a)
                 for (a, inner_a), (b, inner_b) in pairwise(edges))
