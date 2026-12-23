import math

import pytest

from swirui import Window
from swirui.rendering import (
    Color,
    CornerRadius,
    GradientStop,
    LinearGradient,
    Point,
    Rect,
    Scene,
    SceneNode,
    SceneNodeKind,
    WgpuRenderer,
)


def test_gradient_stop_validation_and_sampling() -> None:
    gradient = LinearGradient(
        start=Point(0.0, 0.5),
        end=Point(1.0, 0.5),
        stops=(
            GradientStop(0.0, Color(1.0, 0.0, 0.0)),
            GradientStop(0.5, Color(0.0, 1.0, 0.0)),
            GradientStop(1.0, Color(0.0, 0.0, 1.0)),
        ),
    )

    quarter = gradient.color_at(0.25)
    assert quarter.r == pytest.approx(0.5)
    assert quarter.g == pytest.approx(0.5)
    assert quarter.b == pytest.approx(0.0)
    assert gradient.color_at(-2.0) == gradient.stops[0].color
    assert gradient.color_at(2.0) == gradient.stops[-1].color

    with pytest.raises(ValueError, match="strictly increasing"):
        LinearGradient(
            Point(),
            Point(1.0, 0.0),
            (
                GradientStop(0.5, Color(1.0, 0.0, 0.0)),
                GradientStop(0.5, Color(0.0, 0.0, 1.0)),
            ),
        )
    with pytest.raises(ValueError, match="must differ"):
        LinearGradient.two_color(
            Color(1.0, 0.0, 0.0),
            Color(0.0, 0.0, 1.0),
            start=Point(0.5, 0.5),
            end=Point(0.5, 0.5),
        )


def test_hex_surface_paint_decodes_srgb_once_and_keeps_straight_alpha() -> None:
    ramp = LinearGradient.from_srgb_hex("#000000", "80808080", "#FFFFFF")
    assert ramp == LinearGradient(Point(0, .5), Point(1, .5), (
        GradientStop(0, Color(0, 0, 0)),
        GradientStop(.5, Color.from_srgb_hex("#80808080")),
        GradientStop(1, Color(1, 1, 1)),
    ))
    assert ramp.stops[1].color.r == pytest.approx(.2158605)
    assert ramp.stops[1].color.a == 128 / 255
    assert Color.from_srgb_hex("#0A0000").r == pytest.approx(10 / 255 / 12.92)
    assert Color.from_hex("#808080").r == 128 / 255


@pytest.mark.parametrize(("angle", "start", "end"), [
    (45, Point(0, 0), Point(1, 1)), (450, Point(.5, 0), Point(.5, 1)),
    (180, Point(1, .5), Point(0, .5)), (-90, Point(.5, 1), Point(.5, 0)),
])
def test_hex_gradient_rotates_in_normalized_coordinates(angle, start, end):
    ramp = LinearGradient.from_srgb_hex("123456", "abcdef", angle=angle, offsets=[.2, .7])
    assert (ramp.start, ramp.end) == (start, end)
    assert [stop.offset for stop in ramp.stops] == [.2, .7]


def test_hex_gradient_rejects_incomplete_or_ambiguous_scales():
    with pytest.raises(ValueError, match="at least two"):
        LinearGradient.from_srgb_hex("112233")
    with pytest.raises(ValueError, match="one offset"):
        LinearGradient.from_srgb_hex("112233", "335577", offsets=[0, .5, 1])
    with pytest.raises(ValueError, match="strictly increasing"):
        LinearGradient.from_srgb_hex("112233", "335577", offsets=[.5, .5])
    with pytest.raises(ValueError, match="finite"):
        LinearGradient.from_srgb_hex("112233", "335577", angle=math.inf)
    with pytest.raises(ValueError, match="hexadecimal"):
        LinearGradient.from_srgb_hex("112233", "#3344GG")


def test_horizontal_gradient_builds_retained_path_bands() -> None:
    gradient = LinearGradient.two_color(
        Color.from_hex("#0066FF"),
        Color.from_hex("#9B4DFF"),
    )
    bounds = Rect(40.0, 30.0, 320.0, 180.0)
    node = gradient.to_scene_node("hero", bounds, steps=16, opacity=0.8)

    assert node.kind is SceneNodeKind.GROUP
    assert node.bounds == bounds
    assert node.clip_to_bounds
    assert node.opacity == pytest.approx(0.8)
    assert len(node.children) == 16
    assert all(child.kind is SceneNodeKind.PATH for child in node.children)
    assert all(child.key == "hero" for child in node.children)
    assert all(child.path is not None for child in node.children)
    assert sum(child.path.triangle_count for child in node.children if child.path) == 32

    first = node.children[0].fill
    last = node.children[-1].fill
    assert first is not None and last is not None
    assert first.b < last.b or first.r < last.r


def test_rounded_gradient_paints_to_its_edges_and_reuses_paths_after_recoloring() -> None:
    radius = CornerRadius(28, 0, 28, 0)
    first = LinearGradient.two_color(Color.from_hex("#AD5BEA"), Color.from_hex("#303456"))
    second = LinearGradient.two_color(Color.from_hex("#6EDFC5"), Color.from_hex("#18556A"))
    node = first.to_scene_node("sheen", Rect(40, 30, 240, 100), corner_radius=radius)
    moved = second.to_scene_node("other", Rect(60, 80, 240, 100), corner_radius=radius)
    assert all(a.path is b.path for a, b in zip(node.children, moved.children, strict=True))
    assert node.children[0].fill != moved.children[0].fill
    assert node.hit_test(Point(41, 31)) is None
    assert node.hit_test(Point(279, 129)) is None
    for x, y in ((72, 31), (279, 31), (41, 129), (260, 80)):
        assert node.hit_test(Point(x, y)).key == "sheen"


def test_diagonal_gradient_clips_every_band_to_bounds() -> None:
    gradient = LinearGradient(
        start=Point(-0.2, 0.1),
        end=Point(1.2, 0.9),
        stops=(
            GradientStop(0.0, Color.from_hex("#00D9FF")),
            GradientStop(0.4, Color.from_hex("#5F6CFF")),
            GradientStop(1.0, Color.from_hex("#E83EFF")),
        ),
    )
    bounds = Rect(10.0, 20.0, 500.0, 260.0)
    node = gradient.to_scene_node("diagonal", bounds, steps=48)

    assert len(node.children) >= 48
    for child in node.children:
        assert child.path is not None
        for point in child.path.points:
            assert -1.0e-7 <= point.x <= bounds.width + 1.0e-7
            assert -1.0e-7 <= point.y <= bounds.height + 1.0e-7
            assert math.isfinite(point.x)
            assert math.isfinite(point.y)


def test_gradient_scene_preserves_stable_hit_key() -> None:
    root = SceneNode(
        key="root",
        kind=SceneNodeKind.GROUP,
        bounds=Rect(0.0, 0.0, 400.0, 240.0),
    )
    root.add(
        LinearGradient.two_color(
            Color.from_hex("#008CFF"),
            Color.from_hex("#8A2BE2"),
            start=Point(0.0, 0.0),
            end=Point(1.0, 1.0),
        ).to_scene_node("gradient-card", Rect(40.0, 30.0, 300.0, 160.0), steps=32)
    )
    scene = Scene(400.0, 240.0, root)

    target = scene.hit_test_xy(160.0, 100.0)
    assert target is not None
    assert target.key == "gradient-card"
    assert target.kind is SceneNodeKind.PATH


def test_gradient_flows_into_existing_wgpu_path_preparation() -> None:
    root = SceneNode(
        key="root",
        kind=SceneNodeKind.GROUP,
        bounds=Rect(0.0, 0.0, 480.0, 320.0),
    )
    gradient = LinearGradient.two_color(
        Color.from_hex("#00C2FF"),
        Color.from_hex("#A855F7"),
        start=Point(0.0, 1.0),
        end=Point(1.0, 0.0),
    )
    root.add(gradient.to_scene_node("gpu-gradient", Rect(30.0, 40.0, 420.0, 220.0), steps=24))

    window = Window(width=480, height=320)
    window.set_scene(Scene(480.0, 320.0, root))
    vertices = WgpuRenderer()._path_vertices(window)

    assert len(vertices) >= 24 * 3
    assert len(vertices) % 3 == 0
    assert all(len(vertex) == 10 for vertex in vertices)
    assert all(math.isfinite(value) for vertex in vertices for value in vertex)
