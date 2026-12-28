"""Verify that Studio smooths only the rendering of its bounded history."""

import pytest

from swirui import FUTURE_LIGHT, NEON_BLUE, ChartPoint, StreamingChartSeries
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Point, Rect, SceneNodeKind
from swirui.rendering.geometry import linear_contrast_ratio
from swirui.studio_chart import StudioActivityChart, _curve


def _chart(count=12):
    streams = tuple(
        StreamingChartSeries(key, key.upper(), tuple(
            ChartPoint(i, f"T{i + 1}", (i * 19 + 12 * k) % 101) for i in range(count)
        ), capacity=60)
        for k, key in enumerate(("cpu", "gpu"))
    )
    return StudioActivityChart(streams, bounds=Rect(90, 130, 760, 250), title="",
                               key="activity", y_min=0, y_max=100)


def test_curve_intersects_actual_readings_and_never_overshoots_or_bends_a_plateau():
    samples = tuple(Point(x, y) for x, y in (
        (0, 10), (44, 89), (160, 90), (201, 90), (311, 2), (467, 63), (740, 50),
    ))
    curve = _curve(samples)
    assert len(curve) > len(samples)
    assert all(a.x < b.x for a, b in zip(curve, curve[1:], strict=False))
    for first, last in zip(samples, samples[1:], strict=False):
        part = curve[curve.index(first):curve.index(last) + 1]
        ys = [p.y for p in part]
        assert ys == sorted(ys, reverse=first.y > last.y)


@pytest.mark.parametrize("count", [12, 60])
def test_history_uses_a_bounded_number_of_shared_clipped_paths(count):
    chart = _chart(count)
    chart.theme = NEON_BLUE
    scene = chart.build_scene_node()
    assert scene.fill == NEON_BLUE.surface_color("surface")
    plot = next(n for n in scene.walk() if n.key == "activity:plot")
    assert plot.bounds == chart.plot_bounds and plot.clip_to_bounds
    assert len(plot.children) == 8
    assert all(n.kind is SceneNodeKind.PATH and not n.hit_testable for n in plot.children)
    assert [n.fill for n in plot.children[-2:]] == [
        NEON_BLUE.surface_color("accent"), NEON_BLUE.surface_color("success"),
    ]
    assert len([n for n in scene.walk() if ":x:" in n.key]) <= 8
    chart.theme = FUTURE_LIGHT
    light = chart.build_scene_node()
    assert light.fill == FUTURE_LIGHT.surface_color("surface")
    paths = [n.path for n in light.walk() if n.path]
    assert all(a.path is b for a, b in zip(plot.children, paths, strict=True))
    assert paths[0].triangle_count <= 2 * (count - 1) * 12


def test_stream_refresh_and_zoom_update_geometry_and_retain_real_sample_interaction():
    chart = _chart()
    chart.append("cpu", ChartPoint(12, "T13", 55))
    chart.append("gpu", ChartPoint(12, "T13", 5))
    plot = chart.plot_bounds
    point = chart.point_position(0, 12, plot, 0, 100)
    selected = chart.select_nearest(point.x, point.y)
    assert selected and selected.label == "T13" and selected.value == 55
    viewport = chart.zoom(2, anchor_x=1)
    scene = chart.build_scene_node()
    assert chart.selection == selected
    assert "T13" in [n.text for n in scene.walk()]
    marker = next(n for n in scene.walk() if n.key.endswith(":selection:marker"))
    expected = chart.point_position(0, 12, plot, viewport.y_min, viewport.y_max)
    assert marker.bounds.x + 4 == pytest.approx(expected.x)
    assert marker.bounds.y + 4 == pytest.approx(expected.y)
    chart.emit("key_down", event=PlatformEvent(
        PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x25,
    ))
    assert chart.selection.label == "T12"
    group = chart.accessibility_snapshot()
    assert group.name == "Sample activity · CPU / GPU"
    assert len(group.children[0].children) == 13
    assert group.children[0].children[11].selected


def test_single_and_flat_readings_and_low_contrast_accents():
    chart = _chart(1)
    chart.theme = FUTURE_LIGHT.with_accent("#FFFFFF")
    assert linear_contrast_ratio(chart.series_color(0), chart.theme.surface_color("surface")) >= 3
    assert sum(n.key.endswith(":point") for n in chart.build_scene_node().walk()) == 2
    chart.append("cpu", ChartPoint(1, "T2", 0))
    chart.append("gpu", ChartPoint(1, "T2", 12))
    assert sum(n.key.endswith(":line") for n in chart.build_scene_node().walk()) == 2
    chart.bounds = Rect(0, 0, 44, 52)
    assert not any(n.path for n in chart.build_scene_node().walk())
