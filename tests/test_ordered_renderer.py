from types import SimpleNamespace

import pytest

from swirui import (
    Button,
    IconButton,
    Palette,
    ProgressBar,
    ProgressRing,
    RangeSlider,
    SilkRibbon,
    Slider,
    Theme,
    Window,
)
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import (
    BackdropBlur,
    Color,
    CornerRadius,
    GradientStop,
    LinearGradient,
    Path2D,
    Point,
    Rect,
    Scene,
    SceneNode,
    SceneNodeKind,
)
from swirui.rendering.ordered_wgpu_renderer import WgpuRenderer
from swirui.widgets import Widget, compile_component_scene
from swirui.widgets.base import _gradient_track_fill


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


def test_silk_ribbon_preserves_linear_colors_opacity_scale_clip_and_painter_order():
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_silk_ribbons=True))
    window = Window(width=200, height=120)
    window._set_scale(1.25)
    ribbon = SilkRibbon(bounds=Rect(24, 21, 80, 40), opacity=.5)
    ribbon.theme = Theme(palette=Palette(accent="#276BB4A0", raised="#E5BDC848"))
    ribbon.glint_position = .72
    ribbon.visual_scale = 1.5
    clip = SceneNode("clip", SceneNodeKind.GROUP, Rect(10, 15, 105, 45),
                     opacity=.25, clip_to_bounds=True)
    clip.add(compile_component_scene(ribbon, width=200, height=120).root)
    scene = _scene()
    scene.root.children[1] = clip
    rectangles, texts, _, paths, boundaries = renderer._ordered_payload(window, scene).payload
    assert [len(batch) for batch in rectangles] == [0, 1, 1]
    assert [len(batch) for batch in paths] == [3, 0, 0]
    assert [len(batch) for batch in texts] == [0, 1, 0]
    assert boundaries == [None, None]
    accent = ribbon.theme.surface_color("accent")
    raised = ribbon.theme.surface_color("raised")
    assert rectangles[1][0] == pytest.approx((
        5, 13.75, 150, 75,
        accent.r, accent.g, accent.b, accent.a, raised.r, raised.g, raised.b, raised.a,
        12.5, 18.75, 143.75, 75, .125, .72,
    ))


def test_isolated_silk_ribbon_stays_on_the_ordered_native_path():
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_silk_ribbons=True))
    ribbon = SilkRibbon(bounds=Rect(5, 6, 160, 90))
    scene = Scene(200, 120, ribbon.build_scene_node())
    rectangles, _, _, paths, boundaries = renderer._ordered_payload(Window(), scene).payload
    ((record,),) = rectangles
    assert len(record) == 18 and record[-2:] == (1, .27)
    assert paths == [[]] and not boundaries


def test_legacy_silk_ribbon_submits_every_band_in_order():
    renderer = WgpuRenderer(native_module=object())
    ribbon = SilkRibbon(bounds=Rect(5, 6, 160, 90), opacity=.4)
    ribbon.glint_position = .8
    paint = ribbon.build_scene_node()
    scene = _scene()
    scene.root.children[0] = paint
    rectangles, _, _, paths, _ = renderer._ordered_payload(Window(), scene).payload
    assert not rectangles[0]
    offset = 0
    for band in paint.children:
        color = band.fill
        assert paths[0][offset][2:6] == (color.r, color.g, color.b, color.a * .4)
        offset += 3 * band.path.triangle_count
    assert len(paths[0]) == offset > 0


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


def _continuous_renderer():
    return WgpuRenderer(native_module=SimpleNamespace(
        supports_progress_rings=True, supports_gradient_progress_rings=True,
        supports_continuous_ring_sweeps=True,
    ))


@pytest.mark.parametrize("sides", [8, 128])
def test_continuous_sweep_tracks_authored_stops_across_scale_clip_and_expansion(sides):
    renderer = _continuous_renderer()
    window = Window(width=200, height=120)
    window._set_scale(2)
    stops = tuple(GradientStop(.4 + i * 1e-6, Color(i / 31, .2, .3, .6)) for i in range(32))
    ring = ProgressRing(bounds=Rect(20, 20, 60, 60), value=32.5, thickness=6, segments=sides,
                        sweep_stops=stops, smooth_sweep=True, opacity=.5)
    ring.visual_scale = 1.5
    clip = SceneNode("clip", SceneNodeKind.GROUP, Rect(20, 10, 50, 70),
                     opacity=.25, clip_to_bounds=True)
    scene = Scene(200, 120, clip.add(compile_component_scene(ring, width=200, height=120).root))
    rectangles, _, _, paths, boundaries = renderer._ordered_payload(window, scene).payload
    assert paths == [[]] and not boundaries
    ((record,),) = rectangles
    assert record[:4] == (10, 10, 180, 180)
    assert record[7] == record[11] == .125
    assert record[12:20] == pytest.approx((40, 20, 140, 160, .2, .325, sides, -2))
    assert len(record) == 20 + 8 * len(stops)
    for i, stop in enumerate(stops):
        assert record[20 + 8 * i:28 + 8 * i] == (stop.offset, 0, 0, 0, i / 31, .2, .3, .075)

    # A portable traversal may materialize all the paths between GPU frames.
    assert sum(n.path is not None for n in scene.walk()) == sides + 1
    scene.touch()
    assert renderer._ordered_payload(window, scene).payload[0] == rectangles


def test_continuous_sweep_is_opt_in_and_keeps_legacy_module_fallbacks():
    renderer, window = _continuous_renderer(), Window()
    ring = ProgressRing(bounds=Rect(20, 20, 60, 60), value=15, segments=8,
                        sweep_stops=LinearGradient.two_color(Color(1, 0, 0), Color(0, 1, 0)).stops)

    def record(target):
        scene = Scene(200, 120, ring.build_scene_node())
        rectangles, _, _, paths, _ = target._ordered_payload(window, scene).payload
        assert paths == [[]]
        ((face,),) = rectangles
        return face

    original = record(renderer)
    assert len(original) == 19 + 4 * 8
    ring.smooth_sweep = True
    assert record(renderer) == original[:19] + (-2, 0, 0, 0, 0, 1, 0, 0, 1,
                                                 1, 0, 0, 0, 0, 1, 0, 1)
    legacy = WgpuRenderer(native_module=SimpleNamespace(
        supports_progress_rings=True, supports_gradient_progress_rings=True,
    ))
    assert record(legacy) == original
    for rings, sweeps in ((True, False), (False, True)):
        module = SimpleNamespace(
            supports_progress_rings=rings, supports_gradient_progress_rings=sweeps,
            supports_continuous_ring_sweeps=True,
        )
        scene = _scene()
        scene.root.children[0] = ring.build_scene_node()
        payload = WgpuRenderer(native_module=module)._ordered_payload(window, scene).payload
        assert not payload[0][0] and len(payload[3][0]) == 9 * 6
    ring.enabled = False
    assert len(record(renderer)) == 19
    ring.enabled = True
    ring.smooth_sweep = False
    assert record(renderer) == original


@pytest.mark.parametrize("offsets", [
    (0, .5, .5 + 1e-9), (0, 2.0**-130, 1), tuple(i / 32 for i in range(33)),
])
def test_unsupported_sweep_offsets_retain_facet_samples(offsets):
    renderer, window = _continuous_renderer(), Window()
    ring = ProgressRing(bounds=Rect(20, 20, 60, 60), value=100, segments=8, smooth_sweep=True,
                        sweep_stops=tuple(GradientStop(t, Color(t, 0, 1)) for t in offsets))
    scene = Scene(200, 120, ring.build_scene_node())
    smooth = renderer._ordered_payload(window, scene).payload
    assert len(smooth[0][0][0]) == 19 + 4 * 8
    ring.smooth_sweep = False
    scene = Scene(200, 120, ring.build_scene_node())
    assert renderer._ordered_payload(window, scene).payload == smooth


def test_continuous_sweep_omits_clip_that_collapses_at_native_precision():
    ring = ProgressRing(bounds=Rect(20, 20, 60, 60), smooth_sweep=True,
                        sweep_stops=LinearGradient.two_color(Color(1, 0, 0), Color(0, 1, 0)).stops)
    clip = SceneNode("clip", SceneNodeKind.GROUP, Rect(50, 20, 1e-7, 50), clip_to_bounds=True)
    scene = Scene(200, 120, clip.add(ring.build_scene_node()))
    rectangles, _, _, paths, _ = _continuous_renderer()._ordered_payload(Window(), scene).payload
    assert rectangles == paths == [[]]


def test_gradient_bar_keeps_full_axis_and_combines_scale_clip_opacity_and_order():
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_gradient_tracks=True))
    window = Window(width=200, height=120)
    window._set_scale(2)
    gradient = LinearGradient(Point(0, 1), Point(1, 0), (
        GradientStop(.1, Color(1, 0, 0, .5)),
        GradientStop(.4, Color(0, 1, 0)),
        GradientStop(.9, Color(0, 0, 1, .25)),
    ))
    bar = ProgressBar(bounds=Rect(40, 20, 80, 12), value=62.5, fill_gradient=gradient, opacity=.5)
    bar.visual_scale = 1.5
    clip = SceneNode("clip", SceneNodeKind.GROUP, Rect(30, 19, 95, 14),
                     opacity=.25, clip_to_bounds=True)
    clip.add(compile_component_scene(bar, width=200, height=120).root)
    scene = _scene()
    scene.root.children[1] = clip
    entry = renderer._ordered_payload(window, scene)
    assert renderer._ordered_payload(window, scene) is entry
    rectangles, _, _, paths, boundaries = entry.payload
    assert [len(batch) for batch in rectangles] == [0, 2, 1]
    assert [len(batch) for batch in paths] == [3, 0, 0] and boundaries == [None, None]
    assert rectangles[1][1] == pytest.approx((
        40, 34, 240, 36, 0, 1, 1, 0, 18, 18, 18, 18,
        60, 38, 190, 66, 0, 0, 3, 2,
        .1, 0, 0, 0, 1, 0, 0, .0625,
        .4, 0, 0, 0, 0, 1, 0, .125,
        .9, 0, 0, 0, 0, 0, 1, .03125,
    ))


@pytest.mark.parametrize(("radius", "physical"), [
    (CornerRadius(), (0, 0, 0, 0)),
    (CornerRadius(2, 4, 8, 0), (3.75, 7.5, 15, 0)),
])
def test_gradient_face_preserves_authored_corners_clip_opacity_and_order(radius, physical):
    gradient = LinearGradient.two_color(Color(1, 0, 0, .5), Color(0, 0, 1))

    class GradientFace(Widget):
        def build_scene_node(self) -> SceneNode:
            return _gradient_track_fill(gradient, self.key, self.bounds, self.bounds, radius)

    face = GradientFace(bounds=Rect(24, 21, 80, 40))
    face.visual_scale = 1.5
    clip = SceneNode("clip", SceneNodeKind.GROUP, Rect(10, 15, 105, 45),
                     opacity=.25, clip_to_bounds=True)
    clip.add(compile_component_scene(face, width=200, height=120).root)
    scene = _scene()
    scene.root.children[1] = clip
    window = Window(width=200, height=120)
    window._set_scale(1.25)
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_gradient_tracks=True))
    rectangles, texts, _, paths, boundaries = renderer._ordered_payload(window, scene).payload
    assert [len(batch) for batch in paths] == [3, 0, 0]
    assert [len(batch) for batch in rectangles] == [0, 1, 1]
    assert [len(batch) for batch in texts] == [0, 1, 0]
    assert boundaries == [None, None]
    assert rectangles[1][0] == pytest.approx((
        5, 13.75, 150, 75, 0, .5, 1, .5, *physical,
        12.5, 18.75, 143.75, 75, 0, 0, 2, 2,
        0, 0, 0, 0, 1, 0, 0, .125,
        1, 0, 0, 0, 0, 0, 1, .25,
    ))


@pytest.mark.parametrize("solid", [False, True])
def test_button_gloss_packs_only_the_face_and_tracks_keyboard_pressure(solid):
    renderer = WgpuRenderer(native_module=SimpleNamespace(
        supports_gradient_tracks=True, supports_button_gloss=True,
    ))
    window = Window(width=200, height=120)
    window._set_scale(1.5)
    bounds = Rect(20, 20, 120, 40)
    first, last = Color(.2, .4, .6, .5), Color(1, .5, 0, .25)
    if solid:
        button = IconButton("+", accessible_name="Add", background=first, bounds=bounds,
                            corner_radius=8, opacity=.5, gloss=.75, theme=Theme())
    else:
        button = Button("Add", fill_gradient=LinearGradient.two_color(first, last),
                        bounds=bounds, corner_radius=8, opacity=.5, gloss=.75, theme=Theme())

    def records():
        scene = Scene(200, 120, button.build_scene_node())
        assert scene.hit_test(Point(80, 40)).key == button.key
        rectangles, _, _, paths, _ = renderer._ordered_payload(window, scene).payload
        assert not any(paths)
        return [record for batch in rectangles for record in batch]

    (idle,) = records()
    assert idle[8:12] == (12,) * 4
    assert idle[16:20] == (.75, 0, 2, 3)
    assert idle[24:28] == (.2, .4, .6, .25)
    assert idle[32:36] == (idle[24:28] if solid else (1, .5, 0, .125))
    button.emit("pointer_enter")
    assert records()[0][16:20] == (.75, 1, 2, 3)
    button.emit("focus_gained")
    button.emit("key_down", event=PlatformEvent(
        PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x20,
    ))
    ring, gap, face = records()
    assert len(ring) <= 20 and len(gap) <= 20
    assert face[8:12] == (7.5,) * 4
    assert face[16:20] == (.75, -1, 2, 3)
    button.gloss = 1e-50
    assert records()[-1][16:20] == (0, 0, 2, 2)


@pytest.mark.parametrize("gradient", [None, LinearGradient.from_srgb_hex("#12ACDD", "#CD44B0")])
@pytest.mark.parametrize("capabilities, enabled", [
    ({}, True),
    ({"supports_gradient_tracks": True}, True),
    ({"supports_gradient_tracks": True, "supports_button_gloss": True}, False),
])
def test_unsupported_or_disabled_gloss_keeps_flat_payload(gradient, capabilities, enabled):
    renderer = WgpuRenderer(native_module=SimpleNamespace(**capabilities))
    button = Button("Add", bounds=Rect(12, 8, 130, 42), fill_gradient=gradient)
    button.enabled = enabled

    def payload(gloss):
        button.gloss = gloss
        scene = _scene()  # Force ordered submission even for a single flat rectangle.
        scene.root.children[1] = button.build_scene_node()
        result = renderer._ordered_payload(Window(), scene).payload
        assert result is not None
        return result

    assert payload(1) == payload(0)


def test_gradient_bar_omits_clip_that_collapses_at_native_precision():
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_gradient_tracks=True))
    gradient = LinearGradient.two_color(Color(1, 0, 0), Color(0, 0, 1))
    bar = ProgressBar(bounds=Rect(100, 20, 200, 10), value=1e-6, fill_gradient=gradient)
    scene = Scene(320, 240, bar.build_scene_node())
    rectangles, _, _, paths, _ = renderer._ordered_payload(Window(), scene).payload
    assert len(rectangles[0]) == 1  # The base track remains visible.
    assert paths == [[]]


def test_dense_angled_button_keeps_all_32_stops_and_gloss_in_one_track():
    renderer = WgpuRenderer(native_module=SimpleNamespace(
        supports_gradient_tracks=True, supports_button_gloss=True,
    ))
    offsets = tuple(.4 + i * 1e-6 for i in range(32))
    gradient = LinearGradient.from_srgb_hex(
        *(f"#{255 - i * 7:02X}{32 + i * 7:02X}BD" for i in range(32)),
        angle=24, offsets=offsets,
    )
    button = Button("Prism", bounds=Rect(20, 20, 160, 64), fill_gradient=gradient, gloss=.75)
    scene = Scene(200, 120, button.build_scene_node())
    payload = renderer._ordered_payload(Window(), scene).payload
    assert payload is not None
    rectangles, _, _, paths, _ = payload
    assert not any(paths)
    face, = (record for batch in rectangles for record in batch)
    assert face[16:20] == (.75, 0, 32, 3)
    assert face[20::8] == offsets


@pytest.mark.parametrize(("a", "b", "native"), [
    (.5 - 2.0**-25, .5, True),  # Adjacent f32 values below the power of two.
    (.75 - 2.0**-25, .75 + 2.0**-25, False),  # Two ties round to the same even f32.
    (-0., 2.0**-151, False),  # Signed zero and a positive value rounding to zero.
    (2.0**-126, 2.0**-126 + 2.0**-149, False),  # Normal stops, subnormal gap.
    (-0., 2.0**-126, True),
])
def test_gradient_dispatch_uses_the_gap_after_native_rounding(a, b, native):
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_gradient_tracks=True))
    gradient = LinearGradient.from_srgb_hex("#000000", "#00FFFF", "#FFFFFF", offsets=(a, b, 1.))
    scene = _scene()
    scene.root.children[0] = ProgressBar(
        bounds=Rect(0, 0, 180, 24), value=100, fill_gradient=gradient,
    ).build_scene_node()
    rectangles, _, _, paths, _ = renderer._ordered_payload(Window(), scene).payload
    assert any(len(r) > 20 for batch in rectangles for r in batch) is native
    assert any(paths) is not native


@pytest.mark.parametrize("count", [2, 32])
def test_slider_tracks_share_the_full_scale_but_clip_at_their_handles(count):
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_gradient_tracks=True))
    stops = tuple(GradientStop(i / (count - 1), Color(1, 0, 0)) for i in range(count))
    gradient = LinearGradient(Point(0, .5), Point(1, .5), stops)
    bounds = Rect(10, 20, 218, 40)
    single = Slider(bounds=bounds, value=80, fill_gradient=gradient)
    interval = RangeSlider(bounds=bounds, lower_value=20, upper_value=80, fill_gradient=gradient)
    for control, left in ((single, 19), (interval, 59)):
        scene = Scene(260, 90, control.build_scene_node())
        rectangles, _, _, paths, boundaries = renderer._ordered_payload(Window(), scene).payload
        assert paths == [[]] and not boundaries
        track, = (r for r in rectangles[0] if len(r) == 20 + 8 * count)
        assert track[:4] == (19, 37, 200, 6)
        assert track[12:16] == (left, 37, 179, 43)


@pytest.mark.parametrize("case", ["legacy", "outside", "excess", "near_stops", "ordinary"])
def test_gradient_fallback_preserves_all_paths(case):
    native = object() if case == "legacy" else SimpleNamespace(supports_gradient_tracks=True)
    renderer = WgpuRenderer(native_module=native)
    count = 33 if case == "excess" else 2
    stops = tuple(GradientStop(i / (count - 1), Color(0, 0, 1)) for i in range(count))
    if case == "near_stops":
        stops = (stops[0], GradientStop(1 - 1e-9, Color(1, 0, 0)), stops[1])
    start = Point(-.25 if case == "outside" else 0, .5)
    gradient = LinearGradient(start, Point(1, .5), stops)
    bounds = Rect(0, 0, 140, 12)
    if case == "ordinary":
        paint = gradient.to_scene_node("paint", bounds)
    else:
        paint = ProgressBar(bounds=bounds, value=50, fill_gradient=gradient).build_scene_node()
    scene = _scene()
    scene.root.children[0] = paint
    rectangles, _, _, paths, _ = renderer._ordered_payload(Window(), scene).payload
    expected = sum(len(n.path.triangulate()) for n in paint.walk() if n.path)
    assert len(paths[0]) == expected * 3 > 0
    assert all(len(r) <= 20 for batch in rectangles for r in batch)


@pytest.mark.parametrize("mode", ["solid", "facets", "continuous", "disabled"])
def test_native_ring_needs_no_wedge_paths_until_a_portable_read(monkeypatch, mode):
    import swirui.widgets.progress as progress

    gradient = LinearGradient.two_color(Color(1, 0, 0), Color(0, 0, 1))
    ring = ProgressRing(
        bounds=Rect(20, 20, 60, 60), value=37, segments=128, opacity=.5,
        sweep_stops=None if mode == "solid" else gradient.stops,
        smooth_sweep=mode == "continuous",
    )
    ring.enabled = mode != "disabled"
    expansions = []
    build = progress._ring_paths

    def expand(*args):
        expansions.append(True)
        return build(*args)

    monkeypatch.setattr(progress, "_ring_paths", expand)
    renderer, window = _continuous_renderer(), Window()
    scene = Scene(200, 120, ring.build_scene_node())
    top = renderer._ordered_payload(window, scene).payload[0]
    assert expansions == []
    assert len(top[0][0]) == {"solid": 19, "facets": 531, "continuous": 36, "disabled": 19}[mode]
    ring.value = 100
    ring.sweep_stops = None
    assert sum(n.path is not None for n in scene.walk()) == 129
    assert expansions == [True]
    scene.touch()
    assert renderer._ordered_payload(window, scene).payload[0] == top
    assert expansions == [True]
