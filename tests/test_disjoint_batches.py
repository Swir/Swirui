"""Painter order when the native rectangle pass can share a batch with earlier text."""

from types import SimpleNamespace

import pytest

from swirui import Window
from swirui.rendering import (
    BackdropBlur,
    Color,
    Path2D,
    Point,
    Rect,
    Scene,
    SceneNode,
    SceneNodeKind,
)
from swirui.rendering.ordered_wgpu_renderer import WgpuRenderer


def _pack(*nodes, scale=1.0):
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_text_color_spans=True))
    renderer._image_aliases["icon"] = "icon"
    window = Window(width=240, height=120)
    window._set_scale(scale)
    root = SceneNode("root", SceneNodeKind.GROUP, Rect(0, 0, 240, 120))
    root.add(*nodes)
    payload = renderer._ordered_payload(window, Scene(240, 120, root)).payload
    assert payload is not None
    return payload


def _text(x):
    return SceneNode(f"label-{x}", SceneNodeKind.TEXT, Rect(x, 10, 40, 20), text="Hi")


def _rect(x, y=10):
    return SceneNode(
        f"box-{x}-{y}", SceneNodeKind.RECTANGLE, Rect(x, y, 24, 20), fill=Color(1, 0, 0)
    )


def test_disjoint_boxes_share_a_batch_but_cover_still_paints_over_the_first_label():
    first = _text(10)
    first.text_spans = ((0, 1, Color(0, 1, 0)),)
    rects, texts, _, _, boundaries = _pack(
        first, _text(90), _rect(160), _rect(10, 60), _rect(20)
    )
    assert [len(batch) for batch in rects] == [2, 1]
    assert [len(batch) for batch in texts] == [2, 0]
    assert rects[1][0][:4] == (20, 10, 24, 20)
    assert boundaries == [None]


@pytest.mark.parametrize(("scale", "splits"), [(1.25, 1), (2.0, 0)])
def test_fractional_gap_is_guarded_in_physical_pixels(scale, splits):
    # The same 1.5 logical pixel gap is 1.875 or 3 physical pixels wide.
    *_, boundaries = _pack(_text(10.25), _rect(51.75), scale=scale)
    assert boundaries == [None] * splits


def test_long_runs_of_labels_fall_back_to_a_separate_pass():
    *_, boundaries = _pack(*(_text(x) for x in range(33)), _rect(160))
    assert boundaries == [None]


def test_extreme_geometry_does_not_use_the_physical_pixel_guard():
    box = _rect(120)
    box.bounds = Rect(120, 10, 2**21, 20)
    *_, boundaries = _pack(_text(10), box)
    assert boundaries == [None]


def test_clip_is_shared_by_siblings_and_reset_on_leaving_the_subtree():
    group = SceneNode("group", SceneNodeKind.GROUP, Rect(108, -5, 30, 45), clip_to_bounds=True)
    group.add(_rect(108), _rect(138), _rect(136), _rect(109, 40))
    outside = SceneNode("offscreen", SceneNodeKind.GROUP, Rect(-40, 0, 40, 40),
                        clip_to_bounds=True)
    outside.add(_rect(112))
    rects, _, _, _, boundaries = _pack(_text(10), group, outside, _rect(160), scale=1.25)
    assert not boundaries
    assert [box[0] for box in rects[0]] == [135, 170, 200]
    assert [box[12:16] for box in rects[0]] == [
        (135, 0, 172.5, 50), (135, 0, 172.5, 50), (0, 0, 300, 150),
    ]


def test_glass_samples_the_first_batch_and_resets_text_bounds():
    blur = BackdropBlur(radius=4).to_scene_node("glass", Rect(0, 0, 200, 80))
    rects, texts, _, _, boundaries = _pack(_text(10), _rect(120), blur, _text(120), _rect(10))
    assert [len(batch) for batch in rects] == [1, 1]
    assert [len(batch) for batch in texts] == [1, 1]
    assert len(boundaries) == 1 and boundaries[0] is not None


@pytest.mark.parametrize("kind", [SceneNodeKind.PATH, SceneNodeKind.IMAGE])
def test_disjoint_text_does_not_let_a_box_cross_a_path_or_image(kind):
    bounds = Rect(120, 10, 24, 20)
    if kind is SceneNodeKind.PATH:
        shape = SceneNode(
            "path",
            kind,
            bounds,
            fill=Color(0, 1, 0),
            path=Path2D((Point(0, 0), Point(24, 0), Point(0, 20))),
        )
    else:
        shape = SceneNode("image", kind, bounds, resource_id="icon")
    rects, texts, images, paths, boundaries = _pack(shape, _text(10), _rect(120))
    assert images[0] or paths[0]
    assert texts[0] and not rects[0] and rects[1]
    assert boundaries == [None]
