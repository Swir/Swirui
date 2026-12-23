import math
from dataclasses import replace

import pytest

from swirui import (
    FUTURE_LIGHT,
    AnimationController,
    App,
    Component,
    ProgressBar,
    ProgressRing,
    Window,
    build_accessibility_tree,
    mount,
    state_transaction,
)
from swirui.core import AccessibilityRole, Event
from swirui.rendering import Color, GradientStop, LinearGradient, Point, Rect, SceneNodeKind
from swirui.widgets import compile_component_scene


def test_progress_bar_compiles_fill_and_numeric_semantics() -> None:
    root = Component("root")
    progress = ProgressBar(
        key="build",
        bounds=Rect(20.0, 30.0, 300.0, 14.0),
        value=40.0,
        accessible_name="Build progress",
    )
    root.add(progress)
    changes: list[Event] = []
    progress.on("changed", changes.append)

    scene = compile_component_scene(root, width=400.0, height=120.0)
    tree = build_accessibility_tree(root)

    assert scene is not None
    fill = next(node for node in scene.walk() if node.key == "build:fill")
    assert fill.bounds.width == 120.0
    assert fill.hit_testable is False
    assert tree is not None
    semantics = tree.find("build")
    assert semantics is not None
    assert semantics.role is AccessibilityRole.PROGRESS_BAR
    assert semantics.value == 40.0
    assert semantics.min_value == 0.0
    assert semantics.max_value == 100.0
    assert semantics.value_text == "40%"

    progress.value = 130.0
    assert progress.value == 100.0
    assert progress.progress == 1.0
    assert len(changes) == 1
    assert changes[0].data["old_value"] == 40.0
    assert changes[0].data["value"] == 100.0


def test_gradient_bar_clips_a_fixed_scale_and_remains_pointer_transparent() -> None:
    bounds = Rect(10, 20, 240, 16)
    gradient = LinearGradient.two_color(Color.from_hex("#A38BFF"), Color.from_hex("#82E7B8"),
                                        start=Point(0, 0), end=Point(1, 1))
    bar = ProgressBar(bounds=bounds, minimum=20, maximum=60, value=30, fill_gradient=gradient)
    root = Component(theme=FUTURE_LIGHT)
    root.add(bar)
    changes = []
    bar.on("changed", changes.append)
    paint = bar.build_scene_node().children[0]
    assert paint.clip_to_bounds and paint.bounds == Rect(10, 20, 60, 16)
    assert all(node.bounds == bounds for node in paint.children)
    assert len({node.fill for node in paint.children}) > 2
    assert not any(node.hit_testable for node in paint.walk())
    scene = compile_component_scene(root, width=320, height=100)
    assert scene is not None and scene.hit_test(Point(50, 28)) is None
    assert bar.accessible_value == 30 and bar.accessible_value_text == "25%"

    bar.enabled = False
    assert bar.build_scene_node().children[0].fill == FUTURE_LIGHT.surface_color("disabled_text")
    bar.enabled = True
    assert bar.build_scene_node().children[0].children[0].path is paint.children[0].path
    bar.fill_gradient = None
    assert bar.build_scene_node().children[0].fill == FUTURE_LIGHT.surface_color("accent")
    with pytest.raises(TypeError, match="fill_gradient"):
        bar.fill_gradient = "mint"
    assert bar.fill_gradient is None and not changes
    bar.fill_gradient = gradient
    bar.value = 20
    assert not bar.build_scene_node().children
    bar.value = 60
    assert bar.build_scene_node().children[0].bounds == bounds
    bar.bounds = Rect(10, 20, 240, 0)
    assert not bar.build_scene_node().children
    for size in (.0001, .00001):
        bar.bounds = Rect(10, 20, size, size)
        assert bar.build_scene_node().children[0].bounds == bar.bounds
    bar.bounds = bounds
    assert bar.build_scene_node().children[0].children[0].path is paint.children[0].path


def test_progress_ring_uses_deterministic_retained_path_segments() -> None:
    root = Component("root")
    ring = ProgressRing(
        key="ring",
        bounds=Rect(20.0, 20.0, 96.0, 96.0),
        value=50.0,
        segments=16,
        thickness=8.0,
    )
    root.add(ring)

    scene = compile_component_scene(root, width=160.0, height=140.0)

    assert scene is not None
    ring_node = next(node for node in scene.walk() if node.key == "ring")
    segments = [node for node in ring_node.children if node.kind is SceneNodeKind.PATH]
    assert len(segments) == 16
    assert all(segment.path is not None for segment in segments)
    assert all(segment.hit_testable is False for segment in segments)


def test_full_thickness_progress_ring_uses_valid_center_triangles() -> None:
    ring = ProgressRing(
        key="solid-ring",
        bounds=Rect(0.0, 0.0, 40.0, 40.0),
        value=75.0,
        thickness=40.0,
        segments=8,
    )

    node = ring.build_scene_node()

    assert len(node.children) == 8
    assert all(child.path is not None for child in node.children)
    assert all(child.path.triangle_count == 1 for child in node.children if child.path is not None)


@pytest.mark.parametrize("thickness", [9, 100])
def test_progress_ring_preserves_its_outline_at_fractional_values(thickness):
    ring = ProgressRing(bounds=Rect(12, 10, 110, 80), minimum=50, maximum=150,
                        value=50, segments=8, thickness=thickness, theme=FUTURE_LIGHT)
    accent = FUTURE_LIGHT.surface_color("accent")
    center = Point(55, 40)

    def area(nodes):
        return sum(abs((b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y)) / 2
                   for node in nodes for a, b, c in node.path.triangulate())

    track_area = area(ring.build_scene_node().children)
    last_segment = ring.build_scene_node().children[-1].path
    for percent in (1, 4, 53, 99):
        ring.value = 50 + percent
        nodes = ring.build_scene_node().children
        active = [node for node in nodes if node.fill == accent]
        assert len(nodes) == 9 and active
        tip = active[-1].path.points[1]
        angle = math.atan2(tip.x - center.x, center.y - tip.y) % math.tau
        assert angle == pytest.approx(math.tau * percent / 100)
        assert area(nodes) == pytest.approx(track_area)
        if percent < 87.5:
            assert nodes[-1].path is last_segment
        assert all(not node.hit_testable for node in nodes)
        assert ring.accessible_value_text == f"{percent}%"
    for value in (50, math.nextafter(50.0, 150), math.nextafter(62.5, 50),
                  62.5, math.nextafter(62.5, 150), math.nextafter(150.0, 50), 150):
        ring.value = value
        assert area(ring.build_scene_node().children) == pytest.approx(track_area)
    ring.enabled = False
    nodes = ring.build_scene_node().children
    assert len(nodes) == 8 and all(node.fill == FUTURE_LIGHT.surface_color("disabled_text")
                                   for node in nodes)


def test_ring_sweep_colors_stay_at_fixed_angles_as_progress_and_theme_change():
    plum, gold = Color.from_hex("#8913DA"), Color.from_hex("#FFBC37")
    stops = [GradientStop(.25, plum), GradientStop(.75, gold)]
    ring = ProgressRing(bounds=Rect(10, 20, 120, 90), minimum=10, maximum=110,
                        value=110, segments=8, sweep_stops=stops)
    root = Component(theme=FUTURE_LIGHT)
    root.add(ring)
    changes = []
    ring.on("changed", changes.append)
    stops.reverse()
    full = ring.build_scene_node().children
    assert [node.fill for node in full[:2]] == [plum] * 2
    assert [node.fill for node in full[-2:]] == [gold] * 2
    assert len({node.fill for node in full}) == 6
    ring.value = 52
    part = ring.build_scene_node().children
    assert [node.fill for node in part[:4]] == [node.fill for node in full[:4]]
    track = FUTURE_LIGHT.surface_color("border")
    assert all(node.fill == track for node in part[4:])
    assert part[0].path is full[0].path and ring.accessible_value_text == "42%"
    ring.value = 10
    assert all(node.fill == track for node in ring.build_scene_node().children)
    ring.value = 110
    ring.enabled = False
    disabled = FUTURE_LIGHT.surface_color("disabled_text")
    assert all(node.fill == disabled for node in ring.build_scene_node().children)
    ring.enabled = True
    ring.sweep_stops = stops[::-1]
    assert [n.fill for n in ring.build_scene_node().children] == [n.fill for n in full]
    ring.sweep_stops = (GradientStop(.25, gold), GradientStop(.75, plum))
    recolored = ring.build_scene_node().children
    assert recolored[0].fill == gold and recolored[-1].fill == plum
    assert all(n.path is original.path for n, original in zip(recolored, full, strict=True))
    ring.sweep_stops = None
    plain = ring.build_scene_node().children
    assert all(n.fill == FUTURE_LIGHT.surface_color("accent") for n in plain)
    assert all(n.path is original.path for n, original in zip(plain, full, strict=True))
    assert len(changes) == 3


def test_ring_rejects_invalid_sweep_without_losing_the_current_colors():
    stops = (GradientStop(0, Color.from_hex("#112233")), GradientStop(1, Color.from_hex("#FFEECC")))
    ring = ProgressRing(bounds=Rect(0, 0, 88, 88), value=100, sweep_stops=stops)
    colors = [n.fill for n in ring.build_scene_node().children]
    for invalid in ((), stops[:1], stops[::-1], (stops[0], stops[0])):
        with pytest.raises(ValueError):
            ring.sweep_stops = invalid
    with pytest.raises(TypeError, match="GradientStop"):
        ring.sweep_stops = ["coral", "mint"]
    assert ring.sweep_stops == stops
    assert [n.fill for n in ring.build_scene_node().children] == colors


@pytest.mark.parametrize("enabled", [True, False])
def test_ring_track_opacity_multiplies_only_the_unfilled_alpha(enabled):
    palette = replace(FUTURE_LIGHT.palette, border="#ABCDEF80", disabled="#12345640")
    theme = replace(FUTURE_LIGHT, palette=palette)
    ring = ProgressRing(bounds=Rect(0, 0, 96, 96), value=42, segments=8, opacity=.7,
                        track_opacity=.25, theme=theme)
    ring.enabled = enabled
    track = theme.surface_color("border" if enabled else "disabled")
    fill = theme.surface_color("accent" if enabled else "disabled_text")
    changes = []
    ring.on("changed", changes.append)
    for opacity in (.25, 0, 1):
        ring.track_opacity = opacity
        node = ring.build_scene_node()
        expected = replace(track, a=track.a * opacity)
        assert node.opacity == .7
        assert node.children[0].ring[:2] == (expected, fill)
        # The fourth facet contains both the tip and the remaining track.
        assert [n.fill for n in node.children] == [fill] * 4 + [expected] * 5
        assert ring.value == 42 and ring.accessible_value_text == "42%"
        assert ring.effective_theme is theme and not changes


def test_mounted_smooth_sweep_retains_the_original_fallback_and_snapshots():
    stops = [GradientStop(0, Color(1, 0, 0)), GradientStop(1, Color(0, 0, 1))]
    ring = ProgressRing(key="dial", bounds=Rect(0, 0, 96, 96), value=50, segments=8,
                        sweep_stops=stops, theme=FUTURE_LIGHT)
    window = Window()
    runtime = mount(window, ring)

    def wedges():
        return next(n for n in window.scene.walk() if n.key == "dial").children

    initial = wedges()
    assert not ring.smooth_sweep and ring.track_opacity == 1
    assert initial[0].sweep_stops == ()
    before = runtime.generation
    ring.smooth_sweep = True
    smooth = wedges()
    assert runtime.generation == before + 1
    assert smooth[0].sweep_stops == tuple(stops)
    assert all(not n.sweep_stops for n in smooth[1:])
    assert len(smooth) == len(initial) == 8
    assert all(a.path is b.path and a.fill == b.fill for a, b in zip(initial, smooth, strict=True))
    ring.smooth_sweep = True
    ring.track_opacity = 1
    assert runtime.generation == before + 1
    ring.track_opacity = .2
    track = FUTURE_LIGHT.surface_color("border")
    assert wedges()[0].ring[0] == wedges()[-1].fill == replace(track, a=.2)
    assert wedges()[0].fill == smooth[0].fill
    snapshot = tuple(stops)
    stops.clear()
    ring.enabled = False
    assert not wedges()[0].sweep_stops
    ring.enabled = True
    assert wedges()[0].sweep_stops == snapshot
    ring.sweep_stops = None
    assert not wedges()[0].sweep_stops
    ring.smooth_sweep = False
    ring.sweep_stops = snapshot
    assert not wedges()[0].sweep_stops
    assert smooth[0].sweep_stops == snapshot and smooth[-1].fill == track
    assert initial[0].sweep_stops == () and initial[-1].fill == track


def test_smooth_ring_can_materialize_its_facets_after_the_widget_changes():
    stops = (GradientStop(0, Color(0, 1, 0)), GradientStop(1, Color(0, 0, 1)))
    bounds = Rect(10, 20, 88, 88)
    ring = ProgressRing(bounds=bounds, value=42, segments=8, sweep_stops=stops,
                        theme=FUTURE_LIGHT, track_opacity=.25, smooth_sweep=True)
    snapshot = ring.build_scene_node()
    # A portable renderer first requests paths after a new frame is underway.
    ring.bounds = Rect(0, 0, 160, 160)
    ring.value = 100
    ring.track_opacity = 1
    ring.sweep_stops = None
    ring.enabled = False
    paths = snapshot.children
    assert len(paths) == 9 and all(p.kind is SceneNodeKind.PATH for p in paths)
    assert all(p.bounds == bounds and not p.hit_testable for p in paths)
    assert paths[0].sweep_stops == stops and paths[0].ring[3] == .42
    assert paths[0].fill == Color(0, 15 / 16, 1 / 16)
    track = replace(FUTURE_LIGHT.surface_color("border"), a=.25)
    assert all(p.fill == track for p in paths[4:])


@pytest.mark.parametrize(("field", "invalid", "error"), [
    ("track_opacity", (False, True, "0.5", None), TypeError),
    ("track_opacity", (-.1, 1.01, math.inf, -math.inf, math.nan, 10**400), ValueError),
    ("smooth_sweep", (0, 1, None, "yes"), TypeError),
])
def test_invalid_ring_paint_options_do_not_change_mounted_state(field, invalid, error):
    bounds = Rect(0, 0, 96, 96)
    ring = ProgressRing(bounds=bounds, track_opacity=.3, smooth_sweep=True)
    runtime = mount(Window(), ring)
    before = runtime.generation
    for bad in invalid:
        with pytest.raises(error):
            ProgressRing(bounds=bounds, **{field: bad})
        with pytest.raises(error):
            setattr(ring, field, bad)
        assert ring.smooth_sweep is True and ring.track_opacity == .3
        assert runtime.generation == before


@pytest.mark.parametrize("widget", [ProgressBar, ProgressRing])
def test_progress_retargets_from_visible_fill_without_delaying_value_or_accessibility(widget):
    window = Window()
    clock = AnimationController(App(), window)
    theme = replace(FUTURE_LIGHT, motion_duration=1)
    progress = widget(key="job", bounds=Rect(0, 0, 100, 100), minimum=20, maximum=100,
                      value=40, animations=clock, theme=theme)
    if isinstance(progress, ProgressRing):
        progress.sweep_stops = (GradientStop(0, Color(1, 0, 0)), GradientStop(1, Color(0, 0, 1)))
    mount(window, progress)
    changes = []
    progress.on("changed", lambda e: changes.append((e.data["value"], progress.accessible_value)))

    def check_paint(fraction):
        nodes = next(n for n in window.scene.walk() if n.key == "job").children
        if isinstance(progress, ProgressBar):
            assert nodes[0].bounds.width == pytest.approx(100 * fraction)
            return
        # The GPU record and the fallback paths must track the same moving edge.
        track, _, _, sweep, _ = nodes[0].ring
        assert sweep == pytest.approx(fraction)
        tip = next(n for n in reversed(nodes) if n.fill != track).path.points[1]
        angle = math.atan2(tip.x - 50, 50 - tip.y) % math.tau
        assert angle == pytest.approx(math.tau * fraction)

    progress.value = 80
    assert (progress.value, progress.progress, progress.accessible_value_text) == (80, .75, "75%")
    assert changes == [(80, 80)]
    check_paint(.25)
    assert clock.tick(.25) == 1
    check_paint(.25 + .5 / 16)  # Cubic easing at the first quarter.
    progress.value = 80
    clock.tick(.25)
    check_paint(.5)
    progress.value = 40
    check_paint(.5)
    assert clock.tick(.5) == 1
    check_paint(.375)
    assert clock.tick(.5) == 0
    check_paint(.25)
    assert changes == [(80, 80), (40, 40)]
    clock.dispose()


@pytest.mark.parametrize("widget", [ProgressBar, ProgressRing])
@pytest.mark.parametrize("stop", ["reduced", "zero", "disabled", "hidden", "unmount", "dispose"])
def test_progress_settles_and_stays_immediate_when_motion_stops(widget, stop):
    window = Window()
    clock = AnimationController(App(), window)
    root = Component(theme=replace(FUTURE_LIGHT, motion_duration=1))
    progress = widget(bounds=Rect(0, 0, 100, 100), animations=clock)
    root.add(progress)
    mount(window, root)
    progress.value = 100
    assert clock.tick(.5) == 1
    if stop == "reduced":
        root.theme = replace(root.theme, reduced_motion=True)
    elif stop == "zero":
        root.theme = replace(root.theme, motion_duration=0)
    elif stop == "disabled":
        progress.enabled = False
    elif stop == "hidden":
        progress.visible = False
    elif stop == "unmount":
        root.remove(progress)
    else:
        clock.dispose()

    def painted_fraction():
        first = progress.build_scene_node().children[0]
        return first.ring[3] if isinstance(progress, ProgressRing) else first.bounds.width / 100

    assert clock.active_count == 0 and painted_fraction() == 1
    progress.value = 25
    assert clock.active_count == 0 and painted_fraction() == .25
    clock.dispose()


def test_synchronized_progress_paints_once_and_dragging_can_snap_to_the_same_value():
    window = Window()
    clock = AnimationController(App(), window)
    root = Component(theme=replace(FUTURE_LIGHT, motion_duration=1))
    bar = ProgressBar(bounds=Rect(0, 0, 100, 8), animations=clock)
    ring = ProgressRing(bounds=Rect(0, 20, 100, 100), animations=clock)
    root.add(bar, ring)
    runtime = mount(window, root)
    changes = []
    bar.on("changed", lambda e: changes.append(e.data["value"]))
    bar.value = ring.value = 100
    before = runtime.generation
    assert clock.tick(.5) == 2
    assert runtime.generation == before + 1
    assert bar.build_scene_node().children[0].bounds.width == 50
    assert ring.build_scene_node().children[0].ring[3] == .5
    with state_transaction():
        clock.tick(.1)
        bar.set_value(100, animate=False)
        ring.set_value(35, animate=False)
        assert runtime.generation == before + 1
    assert runtime.generation == before + 2
    assert bar.build_scene_node().children[0].bounds.width == 100
    assert ring.build_scene_node().children[0].ring[3] == .35
    assert clock.active_count == 0 and changes == [100]
    clock.dispose()


@pytest.mark.parametrize("dispose", [True, False])
def test_cancellation_observer_can_commit_a_fresh_target(dispose):
    window = Window()
    clock = AnimationController(App(), window)
    bar = ProgressBar(bounds=Rect(0, 0, 100, 8), animations=clock)
    mount(window, bar)
    bar.value = 100

    def retarget(event):
        if event.data["reason"] == "progress_position":
            bar.value = 25

    bar.on("invalidated", retarget)
    if dispose:
        clock.dispose()
    else:
        assert clock.cancel_all() == 1
        assert clock.active_count == 1
        clock.tick(1)
    assert clock.active_count == 0 and bar.value == 25
    assert bar.build_scene_node().children[0].bounds.width == 25
    clock.dispose()


@pytest.mark.parametrize("attribute", ["enabled", "visible"])
def test_progress_stops_under_inactive_parent_and_ignores_other_windows(attribute):
    window = Window()
    clock = AnimationController(App(), window)
    root = Component()
    bar = ProgressBar(bounds=Rect(0, 0, 100, 8), animations=clock)
    root.add(bar)
    runtime = mount(window, root)
    bar.value = 100
    clock.tick(.05)
    setattr(root, attribute, False)
    assert clock.tick(.01) == 0
    assert bar.build_scene_node().children[0].bounds.width == 100
    if root.visible:
        rendered = next(node for node in window.scene.walk() if node.key == bar.key)
        assert rendered.children[0].bounds.width == 100
    bar.value = 20
    assert clock.active_count == 0
    runtime.unmount()
    setattr(root, attribute, True)
    mount(Window(), root)
    bar.value = 80
    assert bar.build_scene_node().children[0].bounds.width == 80
    assert clock.active_count == 0
    clock.dispose()


def test_rounded_endpoint_cannot_steal_the_next_animation():
    window = Window()
    clock = AnimationController(App(), window)
    bar = ProgressBar(bounds=Rect(0, 0, 100, 8), animations=clock,
                      theme=replace(FUTURE_LIGHT, motion_duration=1))
    mount(window, bar)
    bar.value = 100
    clock.tick(1 - 1e-8)
    bar.set_value(0, animate=False)
    bar.value = 100
    assert clock.tick(.25) == 1
    assert bar.build_scene_node().children[0].bounds.width == pytest.approx(6.25)
    clock.dispose()


def test_progress_widgets_validate_configuration() -> None:
    invalid = [
        lambda: ProgressBar(bounds=Rect(0.0, 0.0, 100.0, 10.0), maximum=0.0),
        lambda: ProgressRing(
            bounds=Rect(0.0, 0.0, 40.0, 40.0),
            thickness=0.0,
        ),
        lambda: ProgressRing(
            bounds=Rect(0.0, 0.0, 40.0, 40.0),
            segments=4,
        ),
    ]
    for build in invalid:
        try:
            build()
        except ValueError:
            pass
        else:
            raise AssertionError("invalid progress configuration must raise ValueError")
