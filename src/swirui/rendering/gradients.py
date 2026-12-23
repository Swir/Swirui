"""Backend-neutral gradient primitives built on SwirUI's retained GPU path pipeline.

The portable path tessellates linear gradients into convex projection bands.
The ordered GPU renderer can shade supported control tracks per pixel from
the same gradient while retaining those bands for other renderers. Radial gradients
are tessellated into nested convex disks over an edge-color backing rectangle.
Mesh gradients use a rectangular color lattice sampled into retained convex
cells. These shapes share the clipped, HiDPI-aware GPU batch with ordinary
:class:`SceneNodeKind.PATH` content.

Coordinates are normalized relative to the supplied bounds. ``Point(0, 0)`` is
the top-left corner and ``Point(1, 1)`` is the bottom-right corner. Normalized
coordinates may extend outside that range so applications can place gradient
axes or focal centers beyond the painted rectangle.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from struct import pack, unpack

from .geometry import Color, CornerRadius, Path2D, Point, Rect, rounded_rectangle_outline
from .scene import SceneNode, SceneNodeKind

_EPSILON = 1.0e-9
_DEFAULT_STEPS = 96
_DEFAULT_RADIAL_STEPS = 64
_DEFAULT_RADIAL_SEGMENTS = 48
_DEFAULT_RADIAL_RADIUS = 0.7071067811865476
_DEFAULT_MESH_SUBDIVISIONS = 8
_MAX_STEPS = 512
_MAX_RADIAL_SEGMENTS = 256
_MAX_MESH_SUBDIVISIONS = 32
_UNIT_RECTANGLE = (
    Point(0.0, 0.0),
    Point(1.0, 0.0),
    Point(1.0, 1.0),
    Point(0.0, 1.0),
)


@dataclass(frozen=True, slots=True)
class GradientStop:
    """One normalized color stop shared by gradient paint types."""

    offset: float
    color: Color

    def __post_init__(self) -> None:
        if not math.isfinite(self.offset) or not 0.0 <= self.offset <= 1.0:
            raise ValueError("Gradient stop offsets must be finite values between 0.0 and 1.0.")


@dataclass(frozen=True, slots=True)
class LinearGradient:
    """Immutable multi-stop linear gradient in normalized local coordinates."""

    start: Point
    end: Point
    stops: tuple[GradientStop, ...]

    def __post_init__(self) -> None:
        values = (self.start.x, self.start.y, self.end.x, self.end.y)
        if any(not math.isfinite(value) for value in values):
            raise ValueError("Linear gradient endpoints must use finite coordinates.")
        if math.isclose(self.start.x, self.end.x, abs_tol=_EPSILON) and math.isclose(
            self.start.y, self.end.y, abs_tol=_EPSILON
        ):
            raise ValueError("Linear gradient start and end points must differ.")
        _validate_stops(self.stops)

    @classmethod
    def from_srgb_hex(
        cls, *colors: str, angle: float = 0.0, offsets: Sequence[float] | None = None,
    ) -> LinearGradient:
        """Build a linear-light ramp from RRGGBB or RRGGBBAA swatches.

        The axis crosses the center of the unit square. Degrees run clockwise
        from left-to-right. Stops are evenly spaced unless offsets are supplied.
        """
        if len(colors) < 2:
            raise ValueError("Gradients require at least two color stops.")
        if not math.isfinite(angle):
            raise ValueError("Gradient angle must be finite.")
        if offsets is None:
            offsets = tuple(i / (len(colors) - 1) for i in range(len(colors)))
        if len(offsets) != len(colors):
            raise ValueError("Provide one offset per gradient color.")
        stops = tuple(
            GradientStop(offset, Color.from_srgb_hex(code))
            for offset, code in zip(offsets, colors, strict=True)
        )
        radians = math.radians(angle % 360)
        dx, dy = math.cos(radians), math.sin(radians)
        span = 2 * max(abs(dx), abs(dy))
        # Snap cardinal and diagonal axes to exact normalized boundaries.
        x, y = round(dx / span, 15), round(dy / span, 15)
        return cls(Point(.5 - x, .5 - y), Point(.5 + x, .5 + y), stops)

    @classmethod
    def two_color(
        cls,
        start_color: Color,
        end_color: Color,
        *,
        start: Point | None = None,
        end: Point | None = None,
    ) -> LinearGradient:
        """Create the common two-color gradient spanning offsets 0 → 1."""

        return cls(
            start=Point(0.0, 0.5) if start is None else start,
            end=Point(1.0, 0.5) if end is None else end,
            stops=(GradientStop(0.0, start_color), GradientStop(1.0, end_color)),
        )

    def color_at(self, offset: float) -> Color:
        """Sample the gradient with edge colors clamped outside the stop range."""

        return _color_at_stops(self.stops, offset)

    def to_scene_node(
        self,
        key: str,
        bounds: Rect,
        *,
        steps: int = _DEFAULT_STEPS,
        opacity: float = 1.0,
        z_index: int = 0,
        corner_radius: CornerRadius | None = None,
    ) -> SceneNode:
        """Build a retained scene subtree rendered by the native GPU path batch.

        ``steps`` controls the tessellation quality. The generated convex bands
        retain ``key`` so SceneGraph hit-testing still resolves to the owning
        component's stable key instead of exposing implementation-only band ids.
        The parent clips all bands to the requested bounds and carries opacity and
        z-order as one logical visual. Optional corner radii shape the band edges.
        """

        _validate_visual_arguments(key, bounds, opacity)
        if not 2 <= steps <= _MAX_STEPS:
            raise ValueError(f"Linear gradient steps must be between 2 and {_MAX_STEPS}.")

        group = _gradient_group(key, bounds, opacity, z_index)
        offsets = tuple(stop.offset for stop in self.stops)
        for offset, path in _linear_bands(self.start, self.end, offsets, bounds.width,
                                          bounds.height, steps, corner_radius):
            group.children.append(SceneNode(key=key, kind=SceneNodeKind.PATH, bounds=bounds,
                                            fill=self.color_at(offset), path=path))
        return group


@dataclass(slots=True)
class _GradientFace(SceneNode):
    """A fallback band or solid rectangle with optional per-pixel lighting."""

    gradient: LinearGradient | None = None
    gloss: float = 0.0
    light: float = 0.0


def _has_native_stop_gap(a: float, b: float) -> bool:
    # Subtract the same rounded values the shader receives. Opposite signed
    # zeros compare equal and GPU arithmetic can flush subnormal gaps to zero.
    left, right = unpack("ff", pack("ff", a, b))
    return bool(right - left >= 2.0**-126)


def _supports_stop_palette(stops: tuple[GradientStop, ...]) -> bool:
    """Can the native palette represent the full sequence of stop positions?"""
    # Above the widest f32 spacing in [0, 1], stops always stay distinct.
    # At exactly that spacing, both ties can still round to the same value.
    return (
        isinstance(stops, tuple) and 2 <= len(stops) <= 32
        and stops[0].offset >= 0 and stops[-1].offset <= 1
        and all(b.offset - a.offset > 2.0**-24 or _has_native_stop_gap(a.offset, b.offset)
                for a, b in zip(stops, stops[1:], strict=False))
    )


def _supports_track_palette(gradient: LinearGradient) -> bool:
    start, end = gradient.start, gradient.end
    return (
        type(gradient) is LinearGradient
        and all(0 <= v <= 1 for v in (start.x, start.y, end.x, end.y))
        and max(abs(end.x - start.x), abs(end.y - start.y)) >= 1e-5
        and _supports_stop_palette(gradient.stops)
    )


@lru_cache(maxsize=24)
def _track_bands(gradient: LinearGradient, width: float, height: float,
                 radius: CornerRadius) -> tuple[tuple[Color, Path2D], ...]:
    """Reuse immutable fallback paint while the viewport moves over a fixed track."""
    offsets = tuple(stop.offset for stop in gradient.stops)
    bands = _linear_bands(gradient.start, gradient.end, offsets, width, height, 64, radius)
    return tuple((gradient.color_at(offset), path) for offset, path in bands)


@lru_cache(maxsize=16)
def _linear_projector(
    start: Point, end: Point, width: float, height: float, corner_radius: CornerRadius | None,
) -> tuple[float, float, tuple[Point, ...], Callable[[float, float], Path2D | None]]:
    """Keep the clipping plane and unchanged strips when a color stop moves."""
    dx, dy = end.x - start.x, end.y - start.y
    denominator = dx * dx + dy * dy

    def parameter(point: Point) -> float:
        return ((point.x - start.x) * dx + (point.y - start.y) * dy) / denominator

    coverage = tuple(map(parameter, _UNIT_RECTANGLE))
    low, high = min(coverage), max(coverage)
    outline: tuple[Point, ...] = _UNIT_RECTANGLE
    if corner_radius is not None:
        contour = rounded_rectangle_outline(Rect(0, 0, width, height), corner_radius)
        outline = tuple(Point(p.x / width, p.y / height) for p in contour)

    # A drag normally changes just two strips. Bound history per plane so an
    # angle sweep or a stream of sub-pixel edits cannot grow the cache forever.
    @lru_cache(maxsize=160)
    def strip(lower: float, upper: float) -> Path2D | None:
        polygon = _clip_projection_half_plane(outline, parameter, lower, keep_greater=True)
        polygon = _clip_projection_half_plane(polygon, parameter, upper, keep_greater=False)
        polygon = _deduplicate_polygon(polygon)
        if len(polygon) < 3 or abs(_polygon_area(polygon)) <= _EPSILON:
            return None
        points = tuple(Point(p.x * width, p.y * height) for p in polygon)
        if abs(_polygon_area(points)) <= _EPSILON:
            return None
        return Path2D(points) if corner_radius is None else Path2D._from_convex_outline(points)

    return low, high, outline, strip


@lru_cache(maxsize=24)
def _linear_bands(
    start: Point, end: Point, stops: tuple[float, ...], width: float, height: float,
    steps: int, corner_radius: CornerRadius | None,
) -> tuple[tuple[float, Path2D], ...]:
    """Reuse immutable paths as an interactive surface moves or changes color and opacity."""
    low, high, outline, strip = _linear_projector(start, end, width, height, corner_radius)
    boundaries = {low + (high - low) * index / steps for index in range(steps + 1)}
    boundaries.update(stop for stop in stops if low < stop < high)
    ordered = sorted(boundaries)
    bands = []
    for lower, upper in zip(ordered, ordered[1:], strict=False):
        if upper - lower <= _EPSILON:
            continue
        path = strip(lower, upper)
        if path is not None:
            bands.append(((lower + upper) * .5, path))
    if not bands:
        # A shrinking track can be drawable even when its individual bands are too small.
        points = tuple(Point(p.x * width, p.y * height) for p in outline)
        if abs(_polygon_area(points)) > _EPSILON:
            bands.append(((low + high) * .5, Path2D._from_convex_outline(points)))
    return tuple(bands)


@dataclass(frozen=True, slots=True)
class RadialGradient:
    """Immutable multi-stop radial gradient using normalized elliptical geometry.

    The gradient is circular in normalized coordinates. Mapping normalized x/y to
    arbitrary rectangular bounds naturally produces an ellipse, which matches
    object-bounding-box gradient semantics without adding backend-specific state.
    ``radius`` is measured in normalized units from ``center``.
    """

    center: Point
    radius: float
    stops: tuple[GradientStop, ...]

    def __post_init__(self) -> None:
        if any(not math.isfinite(value) for value in (self.center.x, self.center.y)):
            raise ValueError("Radial gradient centers must use finite coordinates.")
        if not math.isfinite(self.radius) or self.radius <= 0.0:
            raise ValueError("Radial gradient radius must be a finite value greater than zero.")
        _validate_stops(self.stops)

    @classmethod
    def two_color(
        cls,
        center_color: Color,
        edge_color: Color,
        *,
        center: Point | None = None,
        radius: float = _DEFAULT_RADIAL_RADIUS,
    ) -> RadialGradient:
        """Create a two-color radial gradient that reaches default box corners."""

        return cls(
            center=Point(0.5, 0.5) if center is None else center,
            radius=radius,
            stops=(GradientStop(0.0, center_color), GradientStop(1.0, edge_color)),
        )

    def color_at(self, offset: float) -> Color:
        """Sample normalized distance from the gradient center."""

        return _color_at_stops(self.stops, offset)

    def to_scene_node(
        self,
        key: str,
        bounds: Rect,
        *,
        steps: int = _DEFAULT_RADIAL_STEPS,
        segments: int = _DEFAULT_RADIAL_SEGMENTS,
        opacity: float = 1.0,
        z_index: int = 0,
    ) -> SceneNode:
        """Build a clipped retained subtree of nested GPU-filled convex disks.

        An edge-color rectangle establishes clamped color outside the nominal
        radius. Disks are then submitted largest-to-smallest so each inner disk
        covers the center of the previous one, approximating annular color bands
        without requiring polygon holes or a dedicated effect shader. Geometry is
        immutable after construction and is therefore tessellated only once.
        """

        _validate_visual_arguments(key, bounds, opacity)
        if not 2 <= steps <= _MAX_STEPS:
            raise ValueError(f"Radial gradient steps must be between 2 and {_MAX_STEPS}.")
        if not 12 <= segments <= _MAX_RADIAL_SEGMENTS:
            raise ValueError(
                "Radial gradient segments must be between "
                f"12 and {_MAX_RADIAL_SEGMENTS}."
            )

        group = _gradient_group(key, bounds, opacity, z_index)
        group.add(
            SceneNode(
                key=key,
                kind=SceneNodeKind.RECTANGLE,
                bounds=bounds,
                fill=self.color_at(1.0),
            )
        )
        half_step = 0.5 / steps
        for step in range(steps, 0, -1):
            normalized_radius = step / steps
            points = self._disk_points(bounds, normalized_radius, segments)
            group.add(
                SceneNode(
                    key=key,
                    kind=SceneNodeKind.PATH,
                    bounds=bounds,
                    fill=self.color_at(max(0.0, normalized_radius - half_step)),
                    path=Path2D(points),
                )
            )
        return group

    def _disk_points(
        self,
        bounds: Rect,
        normalized_radius: float,
        segments: int,
    ) -> tuple[Point, ...]:
        radius = self.radius * normalized_radius
        return tuple(
            Point(
                (self.center.x + math.cos(math.tau * index / segments) * radius)
                * bounds.width,
                (self.center.y + math.sin(math.tau * index / segments) * radius)
                * bounds.height,
            )
            for index in range(segments)
        )


@dataclass(frozen=True, slots=True)
class MeshGradient:
    """Immutable rectangular color-lattice mesh gradient.

    ``colors`` is a two-dimensional rectangular lattice ordered top-to-bottom and
    left-to-right. Colors are bilinearly interpolated inside each lattice cell.
    Rendering samples every control cell into a retained grid of convex quads so
    the result uses SwirUI's existing native GPU path batch without introducing a
    separate shader contract.
    """

    colors: tuple[tuple[Color, ...], ...]

    def __post_init__(self) -> None:
        if len(self.colors) < 2:
            raise ValueError("Mesh gradients require at least two color rows.")
        column_count = len(self.colors[0])
        if column_count < 2:
            raise ValueError("Mesh gradients require at least two color columns.")
        if any(len(row) != column_count for row in self.colors):
            raise ValueError("Mesh gradient color rows must all have the same length.")

    @classmethod
    def four_corner(
        cls,
        top_left: Color,
        top_right: Color,
        bottom_left: Color,
        bottom_right: Color,
    ) -> MeshGradient:
        """Create the common two-by-two corner-color mesh."""

        return cls(((top_left, top_right), (bottom_left, bottom_right)))

    @property
    def row_count(self) -> int:
        return len(self.colors)

    @property
    def column_count(self) -> int:
        return len(self.colors[0])

    def color_at(self, x: float, y: float) -> Color:
        """Sample the mesh in normalized object-bounds coordinates."""

        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError("Mesh gradient sample coordinates must be finite.")
        x = min(max(x, 0.0), 1.0)
        y = min(max(y, 0.0), 1.0)

        column_position = x * (self.column_count - 1)
        row_position = y * (self.row_count - 1)
        column = min(int(column_position), self.column_count - 2)
        row = min(int(row_position), self.row_count - 2)
        local_x = column_position - column
        local_y = row_position - row

        top = _mix_color(self.colors[row][column], self.colors[row][column + 1], local_x)
        bottom = _mix_color(
            self.colors[row + 1][column],
            self.colors[row + 1][column + 1],
            local_x,
        )
        return _mix_color(top, bottom, local_y)

    def to_scene_node(
        self,
        key: str,
        bounds: Rect,
        *,
        subdivisions: int = _DEFAULT_MESH_SUBDIVISIONS,
        opacity: float = 1.0,
        z_index: int = 0,
    ) -> SceneNode:
        """Build a retained mesh subtree rendered by the native GPU path batch.

        ``subdivisions`` is applied independently inside each lattice cell. Cell
        boundaries always align with the source control grid, avoiding color
        discontinuities while keeping the generated geometry deterministic.
        """

        _validate_visual_arguments(key, bounds, opacity)
        if not 1 <= subdivisions <= _MAX_MESH_SUBDIVISIONS:
            raise ValueError(
                "Mesh gradient subdivisions must be between "
                f"1 and {_MAX_MESH_SUBDIVISIONS}."
            )

        total_columns = (self.column_count - 1) * subdivisions
        total_rows = (self.row_count - 1) * subdivisions
        group = _gradient_group(key, bounds, opacity, z_index)

        for row in range(total_rows):
            top = row / total_rows
            bottom = (row + 1) / total_rows
            center_y = (top + bottom) * 0.5
            for column in range(total_columns):
                left = column / total_columns
                right = (column + 1) / total_columns
                center_x = (left + right) * 0.5
                points = (
                    Point(left * bounds.width, top * bounds.height),
                    Point(right * bounds.width, top * bounds.height),
                    Point(right * bounds.width, bottom * bounds.height),
                    Point(left * bounds.width, bottom * bounds.height),
                )
                group.add(
                    SceneNode(
                        key=key,
                        kind=SceneNodeKind.PATH,
                        bounds=bounds,
                        fill=self.color_at(center_x, center_y),
                        path=Path2D(points),
                    )
                )
        return group


def _validate_stops(stops: tuple[GradientStop, ...]) -> None:
    if len(stops) < 2:
        raise ValueError("Gradients require at least two color stops.")
    if any(
        current.offset <= previous.offset
        for previous, current in zip(stops, stops[1:], strict=False)
    ):
        raise ValueError("Gradient stop offsets must be strictly increasing.")


def _validate_visual_arguments(key: str, bounds: Rect, opacity: float) -> None:
    if not key:
        raise ValueError("Gradient scene keys cannot be empty.")
    if bounds.width <= 0.0 or bounds.height <= 0.0:
        raise ValueError("Gradient bounds must have positive dimensions.")
    if not 0.0 <= opacity <= 1.0:
        raise ValueError("Gradient opacity must be between 0.0 and 1.0.")


def _gradient_group(key: str, bounds: Rect, opacity: float, z_index: int) -> SceneNode:
    return SceneNode(
        key=key,
        kind=SceneNodeKind.GROUP,
        bounds=bounds,
        opacity=opacity,
        z_index=z_index,
        clip_to_bounds=True,
    )


def _color_at_stops(stops: tuple[GradientStop, ...], offset: float) -> Color:
    if not math.isfinite(offset):
        raise ValueError("Gradient sample offsets must be finite.")
    if offset <= stops[0].offset:
        return stops[0].color
    if offset >= stops[-1].offset:
        return stops[-1].color

    for left, right in zip(stops, stops[1:], strict=False):
        if offset > right.offset:
            continue
        span = right.offset - left.offset
        position = (offset - left.offset) / span
        return _mix_color(left.color, right.color, position)
    return stops[-1].color


def _mix_color(left: Color, right: Color, position: float) -> Color:
    position = min(max(position, 0.0), 1.0)
    inverse = 1.0 - position
    return Color(
        left.r * inverse + right.r * position,
        left.g * inverse + right.g * position,
        left.b * inverse + right.b * position,
        left.a * inverse + right.a * position,
    )


def _clip_projection_half_plane(
    polygon: tuple[Point, ...],
    parameter: Callable[[Point], float],
    threshold: float,
    *,
    keep_greater: bool,
) -> tuple[Point, ...]:
    if not polygon:
        return ()

    result: list[Point] = []
    previous = polygon[-1]
    previous_value = parameter(previous)
    previous_inside = _inside_projection(previous_value, threshold, keep_greater)

    for current in polygon:
        current_value = parameter(current)
        current_inside = _inside_projection(current_value, threshold, keep_greater)
        if current_inside != previous_inside:
            denominator = current_value - previous_value
            if abs(denominator) > _EPSILON:
                fraction = (threshold - previous_value) / denominator
                fraction = min(max(fraction, 0.0), 1.0)
                result.append(
                    Point(
                        previous.x + (current.x - previous.x) * fraction,
                        previous.y + (current.y - previous.y) * fraction,
                    )
                )
        if current_inside:
            result.append(current)
        previous = current
        previous_value = current_value
        previous_inside = current_inside

    return tuple(result)


def _inside_projection(value: float, threshold: float, keep_greater: bool) -> bool:
    if keep_greater:
        return value >= threshold - _EPSILON
    return value <= threshold + _EPSILON


def _deduplicate_polygon(points: tuple[Point, ...]) -> tuple[Point, ...]:
    if not points:
        return ()
    compact: list[Point] = []
    for point in points:
        if compact and _points_close(compact[-1], point):
            continue
        compact.append(point)
    if len(compact) >= 2 and _points_close(compact[0], compact[-1]):
        compact.pop()
    return tuple(compact)


def _points_close(left: Point, right: Point) -> bool:
    return math.isclose(left.x, right.x, abs_tol=_EPSILON) and math.isclose(
        left.y, right.y, abs_tol=_EPSILON
    )


def _polygon_area(points: tuple[Point, ...]) -> float:
    return 0.5 * sum(
        point.x * points[(index + 1) % len(points)].y
        - points[(index + 1) % len(points)].x * point.y
        for index, point in enumerate(points)
    )
