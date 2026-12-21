from types import SimpleNamespace

import pytest

from swirui import ProgressRing, Window
from swirui.rendering import (
    BackdropBlur,
    Color,
    GradientStop,
    Path2D,
    Point,
    Rect,
    Scene,
    SceneNode,
    SceneNodeKind,
)
from swirui.rendering.ordered_wgpu_renderer import WgpuRenderer
from swirui.widgets import compile_component_scene


def _scene() -> Scene:
    bounds = Rect(0, 0, 200, 120)
    root = SceneNode("root", SceneNodeKind.GROUP, bounds)
    root.add(
        SceneNode(
            "path",
            SceneNodeKind.PATH,
            bounds,
            fill=Color(1, 0, 0),
            path=Path2D((Point(0, 0), Point(200, 0), Point(0, 120))),
        ),
        SceneNode("rect", SceneNodeKind.RECTANGLE, Rect(20, 20, 40, 40), fill=Color(0, 1, 0)),
        SceneNode("text", SceneNodeKind.TEXT, Rect(20, 20, 80, 30), text="Above"),
        SceneNode("cover", SceneNodeKind.RECTANGLE, Rect(20, 20, 20, 20), fill=Color(0, 0, 1)),
    )
    return Scene(200, 120, root)


def test_mixed_primitives_preserve_authored_painter_order() -> None:
    renderer = WgpuRenderer()
    window = Window(width=200, height=120)
    entry = renderer._ordered_payload(window, _scene())
    assert entry.payload is not None
    rectangles, texts, images, paths, boundaries = entry.payload
    # Native draws each segment rect -> path -> image -> text. Splitting here
    # makes the green rectangle cover the red path, and blue cover the text.
    assert [len(segment) for segment in rectangles] == [0, 1, 1]
    assert [len(segment) for segment in texts] == [0, 1, 0]
    assert [len(segment) for segment in paths] == [3, 0, 0]
    assert images == [[], [], []]
    assert boundaries == [None, None]


def test_ordering_boundaries_do_not_add_fake_glass_and_reuse_cache() -> None:
    renderer = WgpuRenderer()
    window = Window(width=200, height=120)
    scene = _scene()
    scene.root.add(BackdropBlur(radius=4).to_scene_node("glass", Rect(30, 30, 40, 40)))
    first = renderer._ordered_payload(window, scene)
    assert first.payload is not None
    assert len(first.payload[-1]) == 3
    assert first.payload[-1][:2] == [None, None]
    assert first.payload[-1][2] is not None
    assert renderer._ordered_payload(window, scene) is first
    scene.touch()
    assert renderer._ordered_payload(window, scene).token != first.token


def test_already_ordered_batches_keep_existing_fast_path() -> None:
    renderer = WgpuRenderer()
    window = Window(width=200, height=120)
    scene = _scene()
    scene.root.children = scene.root.children[1:3]
    assert renderer._ordered_payload(window, scene).payload is None


def test_solid_ring_keeps_opacity_scale_clip_and_painter_order() -> None:
    renderer = WgpuRenderer()
    renderer._native = SimpleNamespace(supports_progress_rings=True)
    window = Window(width=200, height=120)
    window._set_scale(1.5)
    scene = _scene()
    ring = ProgressRing(bounds=Rect(10, 0, 100, 80), thickness=8, segments=128,
                        value=32.5, opacity=.5).build_scene_node()
    clip = SceneNode("clip", SceneNodeKind.GROUP, Rect(15, 5, 80, 70),
                     opacity=.25, clip_to_bounds=True)
    clip.add(ring)
    scene.root.children[1] = clip
    entry = renderer._ordered_payload(window, scene)
    assert entry.payload is not None
    rectangles, texts, _, paths, boundaries = entry.payload
    assert [len(batch) for batch in rectangles] == [0, 1, 1]
    assert [len(batch) for batch in paths] == [3, 0, 0]
    assert [len(batch) for batch in texts] == [0, 1, 0]
    assert boundaries == [None, None]
    (record,) = rectangles[1]
    assert record[:4] == (15, 0, 150, 120)
    assert record[7] == record[11] == .125
    assert record[12:] == pytest.approx((22.5, 7.5, 142.5, 112.5, .2, .325, 128))
    assert renderer._ordered_payload(window, scene) is entry


@pytest.mark.parametrize("thickness, fraction", [(3, .1), (35, 1.0)])
def test_ring_uses_one_record_after_visual_scaling(thickness, fraction) -> None:
    renderer = WgpuRenderer()
    renderer._native = SimpleNamespace(supports_progress_rings=True)
    window = Window(width=200, height=120)
    ring = ProgressRing(bounds=Rect(20, 20, 60, 60), thickness=thickness, segments=8)
    ring.visual_scale = 1.5
    scene = compile_component_scene(ring, width=200, height=120)
    entry = renderer._ordered_payload(window, scene)
    assert entry.payload is not None
    rectangles, _, _, paths, boundaries = entry.payload
    assert paths == [[]] and not boundaries
    ((record,),) = rectangles
    assert record[:4] == (5, 5, 90, 90)
    assert record[16:] == (fraction, 0, 8)


@pytest.mark.parametrize("gradient", [False, True])
def test_ring_fallback_preserves_every_wedge_and_the_partial_segment(gradient: bool) -> None:
    renderer = WgpuRenderer()
    renderer._native = SimpleNamespace(supports_progress_rings=True) if gradient else object()
    window = Window(width=200, height=120)
    stops = [GradientStop(0, Color(1, 0, 0)), GradientStop(1, Color(0, 0, 1))]
    ring = ProgressRing(bounds=Rect(20, 20, 60, 60), value=15, segments=8,
                        sweep_stops=stops if gradient else None)
    scene = _scene()
    scene.root.children[0] = ring.build_scene_node()
    entry = renderer._ordered_payload(window, scene)
    assert entry.payload is not None
    rectangles, _, _, paths, _ = entry.payload
    assert rectangles[0] == []
    assert len(paths[0]) == 9 * 6


@pytest.mark.parametrize("sides", [8, 63, 128])
def test_gradient_ring_keeps_fixed_palette_across_partial_and_disabled_sweeps(sides):
    renderer = WgpuRenderer()
    renderer._native = SimpleNamespace(
        supports_progress_rings=True, supports_gradient_progress_rings=True,
    )
    window = Window(width=200, height=120)
    stops = [GradientStop(0, Color(1, 0, 0, .2)), GradientStop(1, Color(0, 0, 1, .6))]
    ring = ProgressRing(bounds=Rect(20, 20, 60, 60), segments=sides,
                        sweep_stops=stops, opacity=.5)

    def batch():
        root = SceneNode("base", SceneNodeKind.GROUP, Rect(0, 0, 200, 120), opacity=.5)
        root.add(ring.build_scene_node())
        payload = renderer._ordered_payload(window, Scene(200, 120, root)).payload
        assert payload is not None
        rectangles, _, _, paths, boundaries = payload
        assert paths == [[]] and not boundaries
        ((record,),) = rectangles
        return record

    empty = batch()
    assert len(empty) == 19 + 4 * sides
    ring.value = 37
    middle = batch()
    ring.value = 100
    full = batch()
    assert (empty[17], middle[17], full[17]) == (0, .37, 1)
    assert empty[18:] == middle[18:] == full[18:]
    for i, wedge in enumerate(ring.build_scene_node().children):
        c = wedge.fill
        assert full[19 + 4 * i:23 + 4 * i] == (c.r, c.g, c.b, c.a * .25)
    ring.enabled = False
    assert len(batch()) == 19
    ring.enabled = True
    assert batch() == full
    ring.sweep_stops = None
    assert len(batch()) == 19
