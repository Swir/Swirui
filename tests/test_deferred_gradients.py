"""Track gradients stay analytic until a portable consumer asks for their paths."""

import pickle
from copy import deepcopy
from types import SimpleNamespace

import pytest

from swirui import App, Button, Component, RangeSlider, Slider, Window, mount
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import (
    Affine2D,
    Color,
    CornerRadius,
    GradientStop,
    LinearGradient,
    NullRenderer,
    Point,
    Rect,
    Scene,
    SceneNode,
    SceneNodeKind,
    gradients,
)
from swirui.rendering.ordered_wgpu_renderer import WgpuRenderer
from swirui.widgets import base, compile_component_scene

_RAMP = LinearGradient(Point(0, .5), Point(1, .5), (
    GradientStop(0, Color(1, 0, 0, .6)),
    GradientStop(.4, Color(0, 1, 0)),
    GradientStop(1, Color(0, 0, 1, .8)),
))


def _renderer():
    return WgpuRenderer(native_module=SimpleNamespace(
        supports_gradient_tracks=True, supports_button_gloss=True,
    ))


def _slider():
    return Slider(bounds=Rect(10, 20, 218, 40), key="gain", value=25, fill_gradient=_RAMP)


@pytest.fixture
def bands(monkeypatch):
    original = gradients._track_bands
    calls = []

    def record(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(gradients, "_track_bands", record)
    if hasattr(base, "_track_bands"):
        monkeypatch.setattr(base, "_track_bands", record)
    return calls


def test_glass_handles_defer_both_faces_and_retain_them_after_portable_reads(bands):
    slider = RangeSlider(bounds=Rect(10, 20, 320, 44), fill_gradient=_RAMP, glass_thumb=True)
    window = Window()
    mount(window, slider)
    scene = window.scene
    renderer = _renderer()
    assert scene.hit_test_xy(96, 42).key == slider.key
    before = renderer._ordered_payload(window, scene).payload
    assert not bands and not any(before[3])
    faces = [r for batch in before[0] for r in batch if len(r) == 60]
    assert len(faces) == 4  # A rim and tinted lens on each end.
    assert all(face[16] == .78 for face in faces)
    assert len([n for n in scene.walk() if n.path]) > 250
    assert len(bands) == 5
    scene.touch()
    assert renderer._ordered_payload(window, scene).payload == before


def test_mount_hits_ordered_frames_and_slider_drag_never_build_fallback_bands(bands):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=260, height=160))
    slider = _slider()
    button = Button("Apply", bounds=Rect(10, 85, 140, 42), key="apply",
                    fill_gradient=_RAMP, gloss=.6)
    renderer = _renderer()
    mount(window, Component().add(slider, button))
    with app:
        assert not bands
        assert not window.scene.has_affine_transforms and not bands
        assert window.scene.hit_test_xy(34, 40).key == "gain"
        assert window.scene.hit_test_xy(42, 100).key == "apply"
        assert not bands
        for kind, x in ((PlatformEventKind.POINTER_DOWN, 69),
                        (PlatformEventKind.POINTER_MOVE, 169),
                        (PlatformEventKind.POINTER_UP, 169)):
            window._apply_platform_event(PlatformEvent(
                kind, window.native_handle, x=x, y=40, button=PointerButton.LEFT,
            ))
            assert not bands
            rectangles, _, _, paths, _ = renderer._ordered_payload(window, window.scene).payload
            assert sum(len(r) == 44 for batch in rectangles for r in batch) == 2
            assert not any(paths) and not bands
        assert slider.value == 75


def test_scaled_translated_slider_keeps_full_axis_under_partial_clip(bands):
    slider = _slider()
    slider.opacity = .5
    slider.visual_scale = 1.5
    slider.visual_offset = Point(41, 6)
    compiled = compile_component_scene(slider, width=350, height=120)
    clip = SceneNode("viewport", SceneNodeKind.GROUP, Rect(33, 44, 100, 50),
                     clip_to_bounds=True, opacity=.25)
    scene = Scene(350, 120, clip.add(compiled.root))
    window = Window(width=350, height=120)
    window._set_scale(2)
    renderer = _renderer()
    rectangles, _, _, paths, _ = renderer._ordered_payload(window, scene).payload
    assert not any(paths) and not bands
    record, = (r for batch in rectangles for r in batch if len(r) == 44)
    # The full 600px gradient is visible only between the viewport and the 25% thumb.
    assert record == pytest.approx((
        20, 83, 600, 18, 0, .5, 1, .5, 9, 9, 9, 9,
        66, 88, 170, 101, 0, 0, 3, 2,
        0, 0, 0, 0, 1, 0, 0, .075,
        .4, 0, 0, 0, 0, 1, 0, .125,
        1, 0, 0, 0, 0, 0, 1, .1,
    ))
    # Explicit portable reads must replay the scale and translation exactly once.
    expanded = [(n, opacity, box) for n, opacity, box in scene.walk_composited() if n.path]
    source = _RAMP.to_scene_node("source", Rect(19, 37, 200, 6), steps=64,
                                 corner_radius=CornerRadius.uniform(3))
    assert bands and len(expanded) == 65
    for (node, opacity, box), original in zip(expanded, source.children, strict=True):
        assert node.bounds == Rect(10, 41.5, 300, 9) and box == Rect(33, 44, 52, 6.5)
        assert opacity == .125 and node.fill == original.fill
        assert node.path.points == tuple(Point(p.x * 1.5, p.y * 1.5) for p in original.path.points)
    scene.touch()
    assert renderer._ordered_payload(window, scene).payload[0] == rectangles


def _button_scene():
    button = Button("", bounds=Rect(12, 18, 156, 42), corner_radius=11, opacity=.6,
                    fill_gradient=_RAMP, gloss=.7)
    return compile_component_scene(button, width=200, height=100)


def test_unclipped_glossy_button_preserves_material_and_palette(bands):
    scene = _button_scene()
    rectangles, _, _, paths, _ = _renderer()._ordered_payload(Window(), scene).payload
    ((face,),) = rectangles
    assert face == pytest.approx((
        12, 18, 156, 42, 0, .5, 1, .5, 11, 11, 11, 11,
        12, 18, 168, 60, .7, 0, 3, 3,
        0, 0, 0, 0, 1, 0, 0, .36,
        .4, 0, 0, 0, 0, 1, 0, .6,
        1, 0, 0, 0, 0, 0, 1, .48,
    ))
    assert not any(paths) and not bands


def _reference():
    paint = _RAMP.to_scene_node("paint", Rect(12, 18, 156, 42), opacity=.6, steps=64,
                                corner_radius=CornerRadius.uniform(11))
    return Scene(200, 100, paint)


@pytest.mark.parametrize("access", ["children", "walk", "composited"])
def test_portable_read_materializes_complete_independent_scenes(bands, access):
    first, second = _button_scene(), _button_scene()
    assert not bands
    if access == "children":
        paths = first.root.children[0].children
    elif access == "walk":
        paths = [n for n in first.walk() if n.path]
    else:
        paths = [n for n, _, _ in first.walk_composited() if n.path]
    expected = [(n.path, n.fill) for n in _reference().root.children]
    assert len(expected) == 65 and [(n.path, n.fill) for n in paths] == expected
    assert bands
    paths[0].fill = Color(0, 0, 0, 0)
    first.touch()
    assert next(n for n in first.walk() if n.path) is paths[0]
    assert [(n.path, n.fill) for n in second.walk() if n.path] == expected


@pytest.mark.parametrize("clone", [deepcopy, lambda scene: pickle.loads(pickle.dumps(scene))])
def test_scene_copy_preserves_portable_layers_and_isolates_edits(clone):
    original = _button_scene()
    copied = clone(original)
    assert list(original.walk()) == list(copied.walk())
    layers = copied.root.children[0].children
    assert len(layers) == 65
    layers[0].transform = Affine2D.rotation(.1)
    assert copied.has_affine_transforms and not original.has_affine_transforms
    assert not original.root.contains(layers[0])


def test_ordered_renderer_respects_custom_scene_and_node_traversal():
    visits = []

    class CustomNode(SceneNode):
        def walk_composited(self, inherited_opacity=1.0, inherited_clip=None):
            visits.append(self.key)
            yield from super().walk_composited(inherited_opacity, inherited_clip)

    class CustomScene(Scene):
        def walk_composited(self):
            visits.append("scene")
            yield from super().walk_composited()

    scene = _button_scene()
    node = CustomNode("overlay", SceneNodeKind.GROUP, scene.root.bounds)
    scene.root.add(node)
    _renderer()._ordered_payload(Window(), scene)
    assert visits == ["overlay"]
    visits.clear()
    _renderer()._ordered_payload(Window(), CustomScene(200, 100, scene.root))
    assert visits == ["scene", "overlay"]


def test_magnified_tiny_gradient_is_stable_after_public_inspection():
    button = Button("", bounds=Rect(0, 0, 1e-6, 1e-6), fill_gradient=_RAMP)
    button.visual_scale = 1e7
    button.visual_offset = Point(6, 6)
    scene = compile_component_scene(button, width=32, height=32)
    renderer, window = _renderer(), Window(width=32, height=32)
    before = renderer._ordered_payload(window, scene).payload
    assert not any(n.path for n in scene.walk())
    scene.touch()
    assert before == renderer._ordered_payload(window, scene).payload


def test_legacy_and_affine_renderers_still_submit_every_portable_vertex():
    window = Window(width=200, height=100)
    legacy = WgpuRenderer(native_module=object())
    reference = _reference()
    window.set_scene(reference)
    expected = legacy._path_vertices(window)
    window.set_scene(_button_scene())
    assert expected and legacy._path_vertices(window) == expected

    # A covering rectangle forces the ordered interface even on a pre-gradient wheel.
    mixed = _button_scene()
    mixed.root.add(SceneNode("cover", SceneNodeKind.RECTANGLE, Rect(30, 20, 40, 10),
                             fill=Color(1, 1, 1), z_index=1))
    rectangles, _, _, paths, boundaries = legacy._ordered_payload(window, mixed).payload
    assert [len(batch) for batch in rectangles] == [0, 1]
    assert paths == [expected, []] and boundaries == [None]

    rotated = _button_scene()
    transform = Affine2D.rotation(.1, origin=Point(90, 39))
    reference.root.transform = rotated.root.transform = transform
    assert rotated.has_affine_transforms
    assert _renderer()._affine_scene_payload(window, rotated) == legacy._affine_scene_payload(
        window, reference,
    )


def test_switching_to_an_unsupported_axis_keeps_earlier_frames_independent(bands):
    slider = _slider()
    window = Window(width=260, height=80)
    mount(window, slider)
    first = window.scene
    renderer = _renderer()
    initial = renderer._ordered_payload(window, first).payload
    assert not bands
    outside = LinearGradient(Point(-.2, .5), Point(1.2, .5), _RAMP.stops)
    slider.fill_gradient = outside
    rectangles, _, _, paths, _ = renderer._ordered_payload(window, window.scene).payload
    assert any(paths) and all(len(r) == 16 for batch in rectangles for r in batch)
    expected = outside.to_scene_node("reference", Rect(19, 37, 200, 6), steps=64,
                                     corner_radius=CornerRadius.uniform(3))
    assert [(n.path, n.fill) for n in window.scene.walk() if n.path] == [
        (n.path, n.fill) for n in expected.children
    ]
    slider.fill_gradient = _RAMP
    assert renderer._ordered_payload(window, window.scene).payload == initial
    assert not bands
    first_colors = [node.fill for node in first.walk() if node.path]
    assert first_colors == [node.fill for node in window.scene.walk() if node.path]
