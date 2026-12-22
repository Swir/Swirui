"""Geometry and color primitives shared by rendering backends."""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Size:
    width: float
    height: float

    def __post_init__(self) -> None:
        if self.width < 0 or self.height < 0:
            raise ValueError("Size dimensions cannot be negative.")


@dataclass(frozen=True, slots=True)
class Point:
    x: float = 0.0
    y: float = 0.0


Triangle = tuple[Point, Point, Point]


@dataclass(frozen=True, slots=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    def __post_init__(self) -> None:
        if self.width < 0 or self.height < 0:
            raise ValueError("Rectangle dimensions cannot be negative.")

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height

    @property
    def size(self) -> Size:
        return Size(self.width, self.height)

    def contains(self, point: Point) -> bool:
        return self.x <= point.x <= self.right and self.y <= point.y <= self.bottom

    def intersects(self, other: Rect) -> bool:
        return not (
            other.right < self.x
            or other.x > self.right
            or other.bottom < self.y
            or other.y > self.bottom
        )

    def intersection(self, other: Rect) -> Rect | None:
        """Return the positive-area overlap between two rectangles, if any."""

        left = max(self.x, other.x)
        top = max(self.y, other.y)
        right = min(self.right, other.right)
        bottom = min(self.bottom, other.bottom)
        if right <= left or bottom <= top:
            return None
        return Rect(left, top, right - left, bottom - top)


@dataclass(frozen=True, slots=True)
class CornerRadius:
    top_left: float = 0.0
    top_right: float = 0.0
    bottom_right: float = 0.0
    bottom_left: float = 0.0

    def __post_init__(self) -> None:
        if min(self.top_left, self.top_right, self.bottom_right, self.bottom_left) < 0:
            raise ValueError("Corner radii cannot be negative.")

    @classmethod
    def uniform(cls, radius: float) -> CornerRadius:
        return cls(radius, radius, radius, radius)


# Eight segments per quarter turn. Emit the two tangent endpoints exactly.
_QUARTER_ARC = tuple(
    (math.cos(i * math.pi / 16), math.sin(i * math.pi / 16)) for i in range(1, 8)
)
_QUARTER_ARCS = (
    tuple((-u, -v) for u, v in _QUARTER_ARC),
    tuple((v, -u) for u, v in _QUARTER_ARC),
    _QUARTER_ARC,
    tuple((-v, u) for u, v in _QUARTER_ARC),
)


def rounded_rectangle_outline(bounds: Rect, radius: CornerRadius) -> tuple[Point, ...]:
    """Clockwise contour shared by the affine and perspective renderers."""
    limit = min(bounds.width, bounds.height) * 0.5
    tl, tr, br, bl = (min(r, limit) for r in (
        radius.top_left, radius.top_right, radius.bottom_right, radius.bottom_left
    ))
    x, y, right, bottom = bounds.x, bounds.y, bounds.right, bounds.bottom
    points: list[Point] = []

    def arc(start: Point, end: Point, cx: float, cy: float, r: float, quadrant: int) -> None:
        points.append(start)
        if r:
            for u, v in _QUARTER_ARCS[quadrant]:
                points.append(Point(cx + r * u, cy + r * v))
            points.append(end)

    # The tangent endpoints lie exactly on the edges, including on capsules.
    arc(Point(x, y + tl), Point(x + tl, y), x + tl, y + tl, tl, 0)
    arc(Point(right - tr, y), Point(right, y + tr), right - tr, y + tr, tr, 1)
    arc(Point(right, bottom - br), Point(right - br, bottom), right - br, bottom - br, br, 2)
    arc(Point(x + bl, bottom), Point(x, bottom - bl), x + bl, bottom - bl, bl, 3)
    return tuple(dict.fromkeys(points))


@dataclass(frozen=True, slots=True)
class Path2D:
    """A simple closed polygon path expressed in local logical coordinates.

    The first renderer implementation supports filled straight-line paths. Both
    convex and concave simple polygons are accepted. Validation and deterministic
    ear-clipping tessellation happen once when immutable path geometry is created,
    so retained scenes can reuse the prepared triangle tuple on every frame.
    """

    points: tuple[Point, ...]
    _triangles: tuple[Triangle, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        points = self.points
        if len(points) >= 2 and points[0] == points[-1]:
            points = points[:-1]
        if len(points) < 3:
            raise ValueError("Path2D requires at least three vertices.")
        if any(not math.isfinite(value) for point in points for value in (point.x, point.y)):
            raise ValueError("Path2D vertices must use finite coordinates.")
        if len({(point.x, point.y) for point in points}) != len(points):
            raise ValueError("Path2D vertices must be unique except for an optional closing point.")
        if _has_self_intersection(points):
            raise ValueError("Path2D requires a simple polygon without self-intersections.")
        if abs(_signed_area(points)) <= 1.0e-9:
            raise ValueError("Path2D requires a non-zero enclosed area.")

        object.__setattr__(self, "points", points)
        object.__setattr__(self, "_triangles", _triangulate_polygon(points))

    @classmethod
    def polygon(cls, *points: Point) -> Path2D:
        return cls(tuple(points))

    @classmethod
    def _from_convex_outline(cls, points: tuple[Point, ...]) -> Path2D:
        """Prepare a triangle fan for geometry already known to be convex and ordered."""
        # Very small corners can project onto the same representable coordinate.
        points = tuple(dict.fromkeys(points))
        if any(not math.isfinite(v) for p in points for v in (p.x, p.y)):
            raise ValueError("Path2D vertices must use finite coordinates.")
        if len(points) < 3 or abs(_signed_area(points)) <= 1.0e-9:
            raise ValueError("Path2D polygon area must be non-zero.")
        path = object.__new__(cls)
        object.__setattr__(path, "points", points)
        object.__setattr__(path, "_triangles", tuple(
            (points[0], points[i], points[i + 1]) for i in range(1, len(points) - 1)
        ))
        return path

    @classmethod
    def horizontal_band(cls, top: tuple[Point, ...], bottom: tuple[Point, ...]) -> Path2D:
        """Build a filled strip from matching, strictly increasing x coordinates."""
        if len(top) < 2 or len(top) != len(bottom):
            raise ValueError("Band edges must have the same length and at least two columns.")
        previous_x = -math.inf
        for upper, lower in zip(top, bottom, strict=True):
            if not all(map(math.isfinite, (upper.x, upper.y, lower.y))):
                raise ValueError("Band coordinates must be finite.")
            if upper.x != lower.x or upper.x <= previous_x or upper.y >= lower.y:
                raise ValueError("Band edges must be ordered at matching, increasing x positions.")
            previous_x = upper.x
        # Disjoint x intervals and a positive height guarantee simple convex
        # cells. Their shared diagonal gives the triangulation directly.
        triangles: list[Triangle] = []
        for i in range(len(top) - 1):
            triangles.extend(((top[i], top[i + 1], bottom[i + 1]),
                              (top[i], bottom[i + 1], bottom[i])))
        band = object.__new__(cls)
        object.__setattr__(band, "points", (*top, *reversed(bottom)))
        object.__setattr__(band, "_triangles", tuple(triangles))
        return band

    @property
    def bounds(self) -> Rect:
        xs = [point.x for point in self.points]
        ys = [point.y for point in self.points]
        left = min(xs)
        top = min(ys)
        return Rect(left, top, max(xs) - left, max(ys) - top)

    @property
    def triangle_count(self) -> int:
        return len(self._triangles)

    def contains(self, point: Point) -> bool:
        """Return whether ``point`` lies inside or on the polygon boundary."""

        inside = False
        points = self.points
        for index, current in enumerate(points):
            previous = points[index - 1]
            if _point_on_segment(point, previous, current):
                return True
            intersects = (current.y > point.y) != (previous.y > point.y)
            if not intersects:
                continue
            denominator = previous.y - current.y
            crossing_x = (
                (previous.x - current.x) * (point.y - current.y) / denominator + current.x
            )
            if point.x < crossing_x:
                inside = not inside
        return inside

    def triangulate(self) -> tuple[Triangle, ...]:
        """Return the immutable triangle cache prepared during path construction."""

        return self._triangles


@dataclass(frozen=True, slots=True)
class Color:
    """Linear framework color represented as normalized RGBA channels."""

    r: float
    g: float
    b: float
    a: float = 1.0

    def __post_init__(self) -> None:
        if any(channel < 0.0 or channel > 1.0 for channel in (self.r, self.g, self.b, self.a)):
            raise ValueError("Color channels must be between 0.0 and 1.0.")

    @classmethod
    def from_hex(cls, value: str) -> Color:
        text = value.strip().removeprefix("#")
        if len(text) not in (6, 8):
            raise ValueError("Hex colors must use RRGGBB or RRGGBBAA format.")
        try:
            r = int(text[0:2], 16) / 255.0
            g = int(text[2:4], 16) / 255.0
            b = int(text[4:6], 16) / 255.0
            a = int(text[6:8], 16) / 255.0 if len(text) == 8 else 1.0
        except ValueError as exc:
            raise ValueError("Invalid hexadecimal color.") from exc
        return cls(r, g, b, a)

    @classmethod
    def from_srgb_hex(cls, value: str) -> Color:
        """Decode an sRGB surface swatch to linear light, leaving alpha unmodified."""
        color = cls.from_hex(value)

        def channel(v: float) -> float:
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

        return cls(channel(color.r), channel(color.g), channel(color.b), color.a)

    def to_srgb_hex(self) -> str:
        """Encode a linear color as #RRGGBB, including AA for non-opaque bytes."""
        def channel(value: float) -> int:
            encoded = 12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055
            return round(min(1.0, max(0.0, encoded)) * 255)

        values = (channel(self.r), channel(self.g), channel(self.b), round(self.a * 255))
        return "#" + "".join(f"{v:02X}" for v in values[:3 if values[3] == 255 else 4])

    def with_alpha(self, alpha: float) -> Color:
        return Color(self.r, self.g, self.b, alpha)


def mix_linear_colors(first: Color, second: Color, progress: float) -> Color:
    """Interpolate linear-light surface colors using premultiplied alpha."""
    alpha = (1 - progress) * first.a + progress * second.a
    if alpha == 0:
        return Color(0, 0, 0, 0)
    channels = [
        ((1 - progress) * a * first.a + progress * b * second.a) / alpha
        for a, b in zip((first.r, first.g, first.b), (second.r, second.g, second.b), strict=True)
    ]
    return Color(channels[0], channels[1], channels[2], alpha)


def linear_contrast_ratio(first: Color, second: Color) -> float:
    """Return the luminance contrast ratio of two opaque linear-light colors."""
    def luminance(color: Color) -> float:
        return 0.2126 * color.r + 0.7152 * color.g + 0.0722 * color.b
    a, b = luminance(first), luminance(second)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def _signed_area(points: tuple[Point, ...]) -> float:
    return 0.5 * sum(
        point.x * points[(index + 1) % len(points)].y
        - points[(index + 1) % len(points)].x * point.y
        for index, point in enumerate(points)
    )


def _cross(a: Point, b: Point, c: Point) -> float:
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def _point_in_triangle(point: Point, a: Point, b: Point, c: Point, epsilon: float) -> bool:
    first = _cross(a, b, point)
    second = _cross(b, c, point)
    third = _cross(c, a, point)
    has_negative = first < -epsilon or second < -epsilon or third < -epsilon
    has_positive = first > epsilon or second > epsilon or third > epsilon
    return not (has_negative and has_positive)


def _point_on_segment(point: Point, a: Point, b: Point) -> bool:
    epsilon = 1.0e-9
    if abs(_cross(a, b, point)) > epsilon:
        return False
    return (
        min(a.x, b.x) - epsilon <= point.x <= max(a.x, b.x) + epsilon
        and min(a.y, b.y) - epsilon <= point.y <= max(a.y, b.y) + epsilon
    )


def _segments_intersect(a: Point, b: Point, c: Point, d: Point) -> bool:
    epsilon = 1.0e-9
    ab_c = _cross(a, b, c)
    ab_d = _cross(a, b, d)
    cd_a = _cross(c, d, a)
    cd_b = _cross(c, d, b)

    if ab_c * ab_d < -epsilon and cd_a * cd_b < -epsilon:
        return True
    return (
        (abs(ab_c) <= epsilon and _point_on_segment(c, a, b))
        or (abs(ab_d) <= epsilon and _point_on_segment(d, a, b))
        or (abs(cd_a) <= epsilon and _point_on_segment(a, c, d))
        or (abs(cd_b) <= epsilon and _point_on_segment(b, c, d))
    )


def _has_self_intersection(points: tuple[Point, ...]) -> bool:
    count = len(points)
    for first_index in range(count):
        first_next = (first_index + 1) % count
        for second_index in range(first_index + 1, count):
            second_next = (second_index + 1) % count
            second_edge = (second_index, second_next)
            if first_index in second_edge or first_next in second_edge:
                continue
            if _segments_intersect(
                points[first_index],
                points[first_next],
                points[second_index],
                points[second_next],
            ):
                return True
    return False


def _triangulate_polygon(points: tuple[Point, ...]) -> tuple[Triangle, ...]:
    counter_clockwise = _signed_area(points) > 0.0
    indices = list(range(len(points)))
    triangles: list[Triangle] = []
    epsilon = 1.0e-9

    while len(indices) > 3:
        ear_found = False
        for position, current_index in enumerate(indices):
            previous_index = indices[position - 1]
            next_index = indices[(position + 1) % len(indices)]
            a = points[previous_index]
            b = points[current_index]
            c = points[next_index]
            cross = _cross(a, b, c)
            if counter_clockwise:
                if cross <= epsilon:
                    continue
            elif cross >= -epsilon:
                continue

            if any(
                _point_in_triangle(points[candidate], a, b, c, epsilon)
                for candidate in indices
                if candidate not in (previous_index, current_index, next_index)
            ):
                continue

            triangles.append((a, b, c))
            del indices[position]
            ear_found = True
            break

        if not ear_found:
            raise ValueError("Path2D could not be tessellated deterministically.")

    a, b, c = (points[index] for index in indices)
    triangles.append((a, b, c))
    return tuple(triangles)
