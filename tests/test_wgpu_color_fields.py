"""Exercise the ordered color-field ABI without loading a native surface."""

from types import SimpleNamespace

import pytest

from swirui import ColorPicker, ColorPlane, Window
from swirui.rendering import Affine2D, Color, Path2D, Point, Rect, Scene, SceneNode, SceneNodeKind
from swirui.rendering.ordered_wgpu_renderer import WgpuRenderer
from swirui.rendering.scene import _ColorTile
from swirui.widgets import compile_component_scene


def _renderer():
    return WgpuRenderer(native_module=SimpleNamespace(supports_color_fields=True))


def _grid(kind=0):
    grid = SceneNode("grid", SceneNodeKind.GROUP, Rect(10, 12, 30, 16), opacity=.5)
    primary = Color(.2, .6, .7, .9 if kind == 5 else 1)
    secondary = Color(.1, .2, .3, .4) if kind == 5 else Color(0, 0, 0, 0)
    path = Path2D.polygon(Point(0, 0), Point(10, 0), Point(10, 8), Point(0, 8))
    for i in range(6):
        y, x = divmod(i, 3)
        grid.add(_ColorTile(
            f"cell-{i}", SceneNodeKind.PATH, Rect(10 + 10 * x, 12 + 8 * y, 10, 8),
            path=path, fill=primary if i % 2 == 0 else secondary,
            color_field=(primary, secondary, kind, 3, 2) if i == 0 else None,
        ))
    return grid


@pytest.mark.parametrize("kind", range(6))
def test_partial_view_uses_full_field_even_when_first_tile_is_clipped(kind):
    clip = SceneNode("clip", SceneNodeKind.GROUP, Rect(34, 22, 5, 4),
                     opacity=.25, clip_to_bounds=True)
    scene = Scene(120, 80, clip.add(_grid(kind)))
    window = Window()
    window._set_scale(1.5)
    renderer = _renderer()
    entry = renderer._ordered_payload(window, scene)
    assert renderer._ordered_payload(window, scene) is entry
    rectangles, _, _, paths, boundaries = entry.payload
    ((record,),) = rectangles
    assert paths == [[]] and boundaries == []
    second = (.1, .2, .3, .4) if kind == 5 else (0, 0, 0, 0)
    dimensions = (3, 2) if kind == 5 else (0, 0)
    assert record == pytest.approx((
        15, 18, 45, 24, .2, .6, .7, .9 if kind == 5 else 1, *second,
        51, 33, 58.5, 39, .125, kind, *dimensions, 1.25,
    ))


def test_picker_packs_one_scaled_field_per_channel_and_both_checkerboards():
    picker = ColorPicker(bounds=Rect(100, 100, 240, 280), value=Color(.8, .4, .4, .2))
    picker.visual_scale = 1.5
    scene = compile_component_scene(picker, width=550, height=500)
    rectangles, _, _, paths, _ = _renderer()._ordered_payload(Window(), scene).payload
    fields = [r for batch in rectangles for r in batch if len(r) == 21]
    assert sorted(r[17] for r in fields) == [1, 2, 3, 4, 5, 5]
    assert not any(paths)
    hue, = (r for r in fields if r[17] == 1)
    scale = Affine2D.uniform_scale(picker.visual_scale, origin=Point(220, 240))
    b = scale.transform_rect_bounds(picker.track_bounds("hue"))
    assert hue[:8] == pytest.approx((b.x, b.y, b.width, b.height, 0, .5, .8, 1))


def test_plane_clips_out_side_controls_without_cropping_the_color_axis():
    plane = ColorPlane(bounds=Rect(10, 10, 360, 150))
    b = plane.plane_bounds()
    clip = Rect(b.right - 32, b.bottom - 24, 32, 24)
    root = SceneNode("viewport", SceneNodeKind.GROUP, clip, clip_to_bounds=True)
    scene = Scene(400, 200, root.add(plane.build_scene_node()))
    rectangles, _, _, paths, _ = _renderer()._ordered_payload(Window(), scene).payload
    field, = (r for batch in rectangles for r in batch if len(r) == 21)
    assert field[:4] == pytest.approx((b.x, b.y, b.width, b.height))
    assert field[12:16] == pytest.approx((clip.x, clip.y, clip.right, clip.bottom))
    assert field[17:] == (0, 0, 0, 1.25) and not any(paths)


def test_fields_split_after_text_and_preserve_checker_then_alpha_overlay():
    root = SceneNode("root", SceneNodeKind.GROUP, Rect(0, 0, 120, 80))
    root.add(SceneNode("label", SceneNodeKind.TEXT, root.bounds, text="Before"),
             _grid(5), _grid(4))
    rectangles, texts, _, paths, boundaries = _renderer()._ordered_payload(
        Window(), Scene(120, 80, root)
    ).payload
    assert [len(batch) for batch in texts] == [1, 0] and boundaries == [None]
    assert rectangles[0] == [] and [r[17] for r in rectangles[1]] == [5, 4]
    assert not any(paths)


@pytest.mark.parametrize("clip", [Rect(20, 15, 1e-8, 2), Rect(20, 15, 2, 1e-8)])
def test_clips_that_collapse_in_native_f32_emit_neither_field_nor_tiles(clip):
    root = SceneNode("sliver", SceneNodeKind.GROUP, clip, clip_to_bounds=True)
    scene = Scene(120, 80, root.add(_grid()))
    rectangles, _, _, paths, _ = _renderer()._ordered_payload(Window(), scene).payload
    assert rectangles == paths == [[]]


def test_subnormal_field_width_is_skipped_before_native_uv_division():
    grid = _grid()
    grid.children[0].bounds = Rect(0, 0, 1e-40, 8)
    scene = Scene(120, 80, grid)
    rectangles, _, _, paths, _ = _renderer()._ordered_payload(Window(), scene).payload
    assert rectangles == paths == [[]]


def test_legacy_and_affine_renderers_keep_every_fallback_triangle():
    grid = _grid(5)
    scene = Scene(120, 80, grid)
    window = Window()
    window.set_scene(scene)
    legacy = WgpuRenderer(native_module=object())
    assert legacy._ordered_payload(window, scene).payload is None
    assert len(legacy._path_vertices(window)) == 6 * 6
    grid.transform = Affine2D.translation(5, 2)
    scene.touch()
    rectangles, _, _, vertices = _renderer()._affine_scene_payload(window, scene)
    assert rectangles == [] and len(vertices) == 6 * 6
