"""Native soft-effect records and portable layers share the same compositing contract."""

from types import SimpleNamespace

import pytest

from swirui import FUTURE_DARK, SurfaceStyle, ThemeSurface, Window
from swirui.rendering import (
    Affine2D,
    Color,
    CornerRadius,
    DropShadow,
    Glow,
    Point,
    Rect,
    Scene,
    SceneNode,
    SceneNodeKind,
)
from swirui.rendering.ordered_wgpu_renderer import WgpuRenderer
from swirui.widgets import compile_component_scene


def _renderer():
    return WgpuRenderer(native_module=SimpleNamespace(supports_soft_effects=True))


def _center_alpha(group, opacity):
    alpha = 0.
    for layer in group.children:
        source = opacity * layer.fill.a
        alpha = source + alpha * (1 - source)
    return alpha


def test_partial_surface_clip_preserves_scaled_shadow_and_glow_before_the_face():
    surface = ThemeSurface(
        key="panel", bounds=Rect(48, 40, 80, 40), theme=FUTURE_DARK, opacity=.5,
        style=SurfaceStyle(elevation=6, glow_radius=9, glow_opacity=.8, border_width=0),
    )
    surface.visual_scale = 1.5
    surface.visual_offset = Point(2, 3)
    panel = compile_component_scene(surface, width=200, height=140).root
    clip = SceneNode("viewport", SceneNodeKind.GROUP, Rect(60, 40, 60, 50),
                     opacity=.4, clip_to_bounds=True)
    root = SceneNode("root", SceneNodeKind.GROUP, Rect(0, 0, 200, 140), opacity=.75)
    root.add(SceneNode("label", SceneNodeKind.TEXT, root.bounds, text="Behind"), clip.add(panel))
    scene = Scene(200, 140, root)
    window = Window()
    window._set_scale(1.25)
    renderer = _renderer()
    entry = renderer._ordered_payload(window, scene)
    assert renderer._ordered_payload(window, scene) is entry
    rectangles, texts, _, paths, boundaries = entry.payload
    assert [len(batch) for batch in texts] == [1, 0] and boundaries == [None]
    assert rectangles[0] == [] and not any(paths)
    shadow, glow, face = rectangles[1]
    assert len(face) == 16
    accent = FUTURE_DARK.surface_color("accent")
    for record, name, rgb, bounds, blur in (
        (shadow, "shadow", (0, 0, 0), (12, 24, 156, 96), 12),
        (glow, "glow", (accent.r, accent.g, accent.b), (16.5, 19.5, 147, 87), 9),
    ):
        group = next(n for n in panel.children if n.key == f"panel:{name}")
        alpha = _center_alpha(group, .75 * .4 * .5)
        corner = (FUTURE_DARK.control_radius + blur) * 1.5 * 1.25
        assert record == pytest.approx((
            *(x * 1.25 for x in bounds), *rgb, alpha, corner, corner, corner, corner,
            75, 50, 150, 112.5, blur * 1.5 * 1.25, 0, 0, 1.75,
        ))


@pytest.mark.parametrize("steps", [2, 12, 64])
def test_isolated_shadow_keeps_asymmetric_corners_spread_and_composed_alpha(steps):
    effect = DropShadow(color=Color(.1, .2, .3, .9), offset=Point(-3, 7),
                        blur_radius=8, spread=2, steps=steps)
    group = effect.to_scene_node("shade", Rect(40, 30, 100, 60), opacity=.65,
                                 corner_radius=CornerRadius(0, 3, 8, 14))
    scene = Scene(200, 140, group)
    rectangles, _, _, _, boundaries = _renderer()._ordered_payload(Window(), scene).payload
    assert not boundaries
    ((record,),) = rectangles
    assert record == pytest.approx((
        27, 27, 120, 80, .1, .2, .3, _center_alpha(group, .65),
        10, 13, 18, 24, 0, 0, 200, 140, 8, 0, 0, 1.75,
    ))


def test_legacy_and_affine_paths_keep_all_glow_layers():
    group = Glow(steps=8).to_scene_node("halo", Rect(40, 30, 100, 60))
    window = Window()
    scene = Scene(200, 140, group)
    window.set_scene(scene)
    legacy = WgpuRenderer(native_module=object())
    assert legacy._ordered_payload(window, scene).payload is None
    records = legacy._rectangle_instances(window)
    assert len(records) == 8 and all(len(r) == 16 for r in records)
    group.transform = Affine2D.translation(3, 4)
    scene.touch()
    affine = _renderer()._affine_scene_payload(window, scene)
    assert affine == legacy._affine_scene_payload(window, scene) and affine[-1]


@pytest.mark.parametrize("effect", [Glow(steps=1), DropShadow(blur_radius=0)])
def test_hard_edges_keep_the_standard_renderer(effect):
    scene = Scene(200, 140, effect.to_scene_node("hard", Rect(40, 30, 100, 60)))
    assert _renderer()._ordered_payload(Window(), scene).payload is None


def test_subnormal_blur_keeps_the_interior_without_a_zero_shader_divisor():
    group = Glow(blur_radius=1e-40).to_scene_node("halo", Rect(40, 30, 100, 60))
    scene = Scene(200, 140, group)
    rectangles, *_ = _renderer()._ordered_payload(Window(), scene).payload
    ((record,),) = rectangles
    assert len(record) == 16 and record[7] == pytest.approx(_center_alpha(group, 1))


@pytest.mark.parametrize("bounds", [Rect(40, 30, 1e-8, 10), Rect(40, 30, 10, 1e-8)])
def test_clip_with_no_native_f32_area_skips_the_entire_effect(bounds):
    clip = SceneNode("clip", SceneNodeKind.GROUP, bounds, clip_to_bounds=True)
    clip.add(Glow().to_scene_node("halo", Rect(40, 30, 100, 60)))
    rectangles, *_ = _renderer()._ordered_payload(Window(), Scene(200, 140, clip)).payload
    assert rectangles == [[]]
