"""Studio's interactive CPU/GPU history, rendered as bounded horizontal strips."""

from __future__ import annotations

import math
from collections.abc import Sequence
from functools import lru_cache

from .rendering import Color, Path2D, Point, Rect, SceneNode, SceneNodeKind
from .rendering.geometry import linear_contrast_ratio, mix_linear_colors
from .theme import Theme
from .widgets.cartesian_chart import EPSILON, format_value, rectangle_node
from .widgets.streaming_charts import StreamingAreaChart, StreamingChartSeries


def activity_colors(theme: Theme) -> tuple[Color, Color]:
    """Preserve readable values even if an accent matches the card or the GPU trace."""
    background = theme.surface_color("surface")
    ink = theme.surface_color("text")

    def readable(color: Color) -> Color:
        for weight in (0., .2, .45, .75, .9, 1.):
            candidate = mix_linear_colors(color, ink, weight)
            if linear_contrast_ratio(candidate, background) >= 4.5:
                return candidate
        return ink

    cpu = readable(theme.surface_color("accent"))
    gpu = readable(theme.surface_color("success"))
    if math.dist((cpu.r, cpu.g, cpu.b), (gpu.r, gpu.g, gpu.b)) < .15:
        gpu = readable(theme.surface_color("warning"))
    return cpu, gpu


def _curve(samples: tuple[Point, ...]) -> tuple[Point, ...]:
    """Interpolate the measured points with a monotone cubic on each interval."""
    slopes = [(b.y - a.y) / (b.x - a.x) for a, b in zip(samples, samples[1:], strict=False)]
    tangents = [slopes[0]]
    for a, b in zip(slopes, slopes[1:], strict=False):
        # A horizontal tangent preserves peaks, valleys and flat stretches.
        tangents.append(2 * a * b / (a + b) if a * b > 0 else 0.)
    tangents.append(slopes[-1])
    points = [samples[0]]
    for i, left in enumerate(samples[:-1]):
        right = samples[i + 1]
        dx = right.x - left.x
        dy = right.y - left.y
        steps = min(12, math.ceil(dx / 11)) if dy else 1
        for step in range(1, steps):
            t = step / steps
            delta = dx * t * (1 - t) * ((1 - t) * tangents[i] - t * tangents[i + 1])
            y = left.y + dy * t * t * (3 - 2 * t) + delta
            points.append(Point(left.x + dx * t, y))
        points.append(right)
    return tuple(points)


@lru_cache(maxsize=8)
def _strips(samples: tuple[Point, ...], height: float) -> tuple[Path2D, ...]:
    """Build a faint fill and two progressively finer edges around the stroke."""
    points = _curve(samples)
    # Scale the vertical thickness by the local slope to keep diagonals legible.
    widths: list[float] = []
    for index in range(len(points)):
        a, b = points[max(index - 1, 0)], points[min(index + 1, len(points) - 1)]
        widths.append(min(5., math.hypot(1, (b.y - a.y) / (b.x - a.x))))

    def stroke(half_width: float) -> Path2D:
        upper = tuple(Point(p.x, p.y - w * half_width) for p, w in zip(points, widths, strict=True))
        lower = tuple(Point(p.x, p.y + w * half_width) for p, w in zip(points, widths, strict=True))
        return Path2D.horizontal_band(upper, lower)

    # A zoomed-out-of-view reading can project below the axis. Keep the lower
    # edge strictly below it and let the inherited plot clip hide both edges.
    bottom = tuple(Point(p.x, max(p.y, height) + 1) for p in points)
    return Path2D.horizontal_band(points, bottom), stroke(2.6), stroke(1.32), stroke(.78)


class StudioActivityChart(StreamingAreaChart):
    """Keep chart interactions on the original samples, independent of tessellation."""

    def __init__(
        self, streams: Sequence[StreamingChartSeries], *, bounds: Rect, key: str | None = None,
        title: str | None = None, y_min: float | None = None, y_max: float | None = None,
    ) -> None:
        super().__init__(streams, bounds=bounds, key=key, title=title or None,
                         y_min=y_min, y_max=y_max)
        if not title:
            self.accessible_name = "Sample activity · CPU / GPU"

    def series_color(self, index: int) -> Color:
        theme = self.effective_theme
        if theme is not None and index in (0, 1) and self.series[index].color is None:
            return activity_colors(theme)[index]
        return super().series_color(index)

    def _add_axes(self, root: SceneNode, plot: Rect, low: float, high: float) -> None:
        intervals = 4 if plot.height >= 96 else 2
        for n in range(intervals + 1):
            fraction = n / intervals
            y = plot.bottom - fraction * plot.height
            root.add(
                rectangle_node(f"{self.key}:grid:{n}", Rect(plot.x, y, plot.width, 1),
                               self._grid_color.with_alpha(.46)),
                self._text_node(f"{self.key}:y:{n}", Rect(self.bounds.x + 8, y - 8, 40, 16),
                                format_value(low + fraction * (high - low)), 11),
            )

    def add_category_labels(self, root: SceneNode, plot: Rect) -> None:
        points = self.series[0].points
        limit = min(8, max(2, int(plot.width / 66) + 1))
        for index in self.visible_label_indices(0, max_labels=limit):
            if self.index_visible(index):
                x = self.x_position(index, len(points), plot)
                label = points[index].label
                left = min(x - 3 * len(label), self.bounds.right - 34)
                root.add(self._text_node(f"{self.key}:x:{index}",
                                         Rect(left, plot.bottom + 8, 40, 16), label, 11))

    def add_data_nodes(self, root: SceneNode, plot: Rect, low: float, high: float) -> None:
        if plot.width <= EPSILON or plot.height <= EPSILON:
            return
        lines: list[SceneNode] = []
        for index, series in enumerate(self.series):
            color = self.series_color(index)
            positions = tuple(
                Point(self.x_position(i, len(series.points), plot) - plot.x,
                      self.value_y(series.points[i].value, plot, low, high) - plot.y)
                for i in self.render_indices(index)
            )
            prefix = f"{self.key}:series:{index}"
            if not positions:
                continue
            if len(positions) == 1:
                point = positions[0]
                root.add(rectangle_node(f"{prefix}:point",
                                        Rect(plot.x + point.x - 3, plot.y + point.y - 3, 6, 6),
                                        color, radius=3))
                continue
            strips = _strips(positions, plot.height)
            for band, alpha in enumerate((.035, .055, .32)):
                root.add(SceneNode(f"{prefix}:band:{band}", SceneNodeKind.PATH, plot,
                                   fill=color.with_alpha(color.a * alpha), path=strips[band],
                                   hit_testable=False))
            lines.append(SceneNode(f"{prefix}:line", SceneNodeKind.PATH, plot,
                                   fill=color, path=strips[-1], hit_testable=False))
        # Keep both strokes above the translucent fills at crossovers.
        root.add(*lines)
