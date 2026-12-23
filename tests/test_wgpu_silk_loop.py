"""Check the silk loop's ordered GPU payload without opening a window."""

from types import SimpleNamespace

import pytest

from swirui import SilkLoop, Window
from swirui.rendering import Color, Point, Rect, Scene, SceneNode, SceneNodeKind, WgpuRenderer
from swirui.widgets import compile_component_scene


def _native():
    return WgpuRenderer(native_module=SimpleNamespace(supports_silk_loop=True))


def _loop():
    return SilkLoop(
        bounds=Rect(24, 16, 160, 120), color=Color(.1, .4, .7, .8),
        secondary=Color(.9, .5, .3, .6), phase=.25, twist=.625, opacity=.5,
    )


def test_partial_clip_preserves_entire_loop_and_only_packs_one_face_after_text():
    loop = _loop()
    loop.visual_scale = .75
    loop.visual_offset = Point(4, -3)
    node = compile_component_scene(loop, width=200, height=160).root
    clip = SceneNode("clip", SceneNodeKind.GROUP, Rect(68, 36, 72, 64),
                     opacity=.4, clip_to_bounds=True)
    clip.add(SceneNode("label", SceneNodeKind.TEXT, clip.bounds, text="Before"), node)
    scene = Scene(200, 160, clip)
    window = Window()
    window._set_scale(1.5)
    renderer = _native()
    entry = renderer._ordered_payload(window, scene)
    assert renderer._ordered_payload(window, scene) is entry
    rectangles, texts, _, paths, boundaries = entry.payload
    assert boundaries == [None] and [len(batch) for batch in texts] == [1, 0]
    assert not any(paths) and node._factory is not None
    assert rectangles[0] == []
    (record,) = rectangles[1]
    assert record == pytest.approx((
        94.5, 42, 135, 135, .1, .4, .7, .8, .9, .5, .3, .6,
        102, 54, 210, 150, .2, .25, .625, 1.625,
    ))


def test_ribbon_only_backend_and_rotation_keep_portable_bands():
    loop = _loop()
    window = Window()
    scene = compile_component_scene(loop, width=200, height=160)
    window.set_scene(scene)
    legacy = WgpuRenderer(native_module=SimpleNamespace(supports_silk_ribbons=True))
    assert legacy._ordered_payload(window, scene).payload is None
    vertices = legacy._path_vertices(window)
    bands = [n for n in scene.walk() if n.path]
    assert len(bands) > 1
    assert len(vertices) == 3 * sum(len(n.path.triangulate()) for n in bands)
    # Reuse the expanded scene with a new backend. Only its first path carries the face.
    rectangles, _, _, paths, _ = _native()._ordered_payload(window, scene).payload
    ((record,),) = rectangles
    assert record[:4] == (44, 16, 120, 120) and record[-1] == 1.625
    assert not any(paths)

    loop.visual_rotation = .1
    rotated = compile_component_scene(loop, width=200, height=160)
    assert rotated.has_affine_transforms and rotated.root._factory is not None
    rectangles, _, _, transformed = _native()._affine_scene_payload(window, rotated)
    assert rectangles == [] and len(transformed) == len(vertices)


@pytest.mark.parametrize("clip", [Rect(52, 30, 1e-8, 10), Rect(52, 30, 10, 1e-8)])
def test_clip_collapsed_in_native_f32_emits_no_loop(clip):
    root = SceneNode("clip", SceneNodeKind.GROUP, clip, clip_to_bounds=True)
    scene = Scene(200, 160, root.add(_loop().build_scene_node()))
    rectangles, _, _, paths, _ = _native()._ordered_payload(Window(), scene).payload
    assert rectangles == paths == [[]]


def test_subnormal_loop_width_does_not_reach_native_uv_division():
    root = _loop().build_scene_node()
    root._retained_children()[0].bounds = Rect(0, 0, 1e-40, 20)
    scene = Scene(200, 160, root)
    rectangles, _, _, paths, _ = _native()._ordered_payload(Window(), scene).payload
    assert rectangles == paths == [[]]
