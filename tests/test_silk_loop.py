"""Portable SilkLoop paint, theme inheritance and animation controls."""

import math
from dataclasses import replace

import pytest

import swirui as ui
from swirui.rendering import Color, Point, Rect, SceneNodeKind

BOX = Rect(3, 12, 320, 104)
INK = Color(.25, .5, .75, .8)
LIGHT = Color(.9, .4, .2, .5)


def _material(loop):
    marker, = loop.build_scene_node()._retained_children()
    return marker.silk_loop


def test_wrapped_turns_and_twist_only_invalidate_for_visible_changes():
    loop = ui.SilkLoop(bounds=BOX, phase=-.25)
    assert (loop.phase, loop.twist) == (.75, .6)
    updates = []
    loop.on("invalidated", lambda _: updates.append((loop.phase, loop.twist)))
    loop.phase = 2.75
    loop.phase = 1
    loop.phase = 0
    loop.phase = -1e-20  # The remainder rounds up to one and should stay at zero.
    loop.twist = 0
    loop.twist = 1
    loop.twist = 1
    assert updates == [(0, .6), (0, 0), (0, 1)]
    assert _material(loop)[2:] == (0, 1)


@pytest.mark.parametrize("name, bad", [
    ("phase", math.inf), ("phase", -math.inf), ("phase", math.nan),
    ("twist", math.nan), ("twist", math.inf), ("twist", -.01), ("twist", 1.01),
    ("color", "#FF0055"), ("secondary", Color(0, math.nan, 0)),
])
def test_invalid_material_never_reaches_the_scene(name, bad):
    with pytest.raises(ValueError):
        ui.SilkLoop(bounds=BOX, **{name: bad})
    loop = ui.SilkLoop(bounds=BOX, color=INK, secondary=LIGHT, phase=.25, twist=.8)
    updates = []
    loop.on("invalidated", updates.append)
    with pytest.raises(ValueError):
        setattr(loop, name, bad)
    assert _material(loop) == (INK, LIGHT, .25, .8)
    assert not updates


def test_color_overrides_are_independent_and_can_return_to_the_parent_theme():
    panel = ui.Panel(bounds=BOX, theme=ui.FUTURE_DARK)
    loop = ui.SilkLoop(bounds=BOX)
    panel.add(loop)
    assert loop.color is loop.secondary is None
    assert _material(loop)[0] == ui.FUTURE_DARK.decorative_color("accent")
    loop.color = INK
    loop.secondary = LIGHT
    panel.theme = ui.FUTURE_LIGHT.with_accent("#ED503B")
    assert _material(loop)[:2] == (INK, LIGHT)
    loop.color = None
    accent = panel.theme.decorative_color("accent")
    assert _material(loop)[:2] == (accent, LIGHT)
    loop.secondary = None
    fresh = ui.SilkLoop(bounds=BOX)
    panel.add(fresh)
    assert _material(loop) == _material(fresh)


@pytest.mark.parametrize("bounds, square", [
    (BOX, Rect(111, 12, 104, 104)),
    (Rect(3, 12, 101, 160), Rect(3, 41.5, 101, 101)),
])
def test_portable_loop_is_centered_and_never_intercepts_input(bounds, square):
    loop = ui.SilkLoop(bounds=bounds, opacity=.4, z_index=7)
    group = loop.build_scene_node()
    assert not loop.focusable and not group.hit_testable
    assert (group.bounds, group.opacity, group.z_index) == (bounds, .4, 7)
    point = Point(square.x + square.width * .8, square.y + square.height / 2)
    assert group.hit_test(point) is None
    marker, = group._retained_children()
    assert marker.bounds == square and not marker.hit_testable
    bands = group.children
    assert len(bands) > 1 and bands[0].silk_loop == marker.silk_loop
    assert all(b.kind is SceneNodeKind.PATH and b.bounds == square for b in bands)
    assert all(b.path.triangle_count and not b.hit_testable for b in bands)
    assert len({b.fill for b in bands}) > 1
    assert group.hit_test(point) is None


def test_delayed_portable_paint_uses_the_original_geometry_and_colors():
    loop = ui.SilkLoop(bounds=BOX, color=INK, secondary=LIGHT, phase=.25, twist=.8)
    expected = loop.build_scene_node().children
    original = loop.build_scene_node()
    loop.bounds = Rect(0, 0, 40, 40)
    loop.phase = .5
    loop.twist = 0
    loop.color = LIGHT
    loop.secondary = INK
    assert original.children == expected
    assert _material(loop) == (LIGHT, INK, .5, 0)


def test_recoloring_reuses_paths_and_a_transparent_reverse_cannot_tint_the_face():
    loop = ui.SilkLoop(bounds=BOX, color=INK, secondary=Color(1, 0, 0, 0))
    red = loop.build_scene_node().children
    loop.secondary = Color(0, 1, 0, 0)
    green = loop.build_scene_node().children
    assert all(a.path is b.path for a, b in zip(red, green, strict=True))
    assert [band.fill for band in red] == [band.fill for band in green]
    loop.secondary = Color(0, 1, 0)
    opaque = loop.build_scene_node().children
    assert any(a.fill != b.fill for a, b in zip(green, opaque, strict=True))


@pytest.mark.parametrize("twist", [0, 1])
def test_smallest_loop_keeps_its_center_open_at_both_twist_limits(twist):
    loop = ui.SilkLoop(bounds=Rect(0, 0, 1, 1), phase=.375, twist=twist)
    bands = loop.build_scene_node().children
    assert bands and all(not band.path.contains(Point(.5, .5)) for band in bands)
    assert all(0 <= p.x <= 1 and 0 <= p.y <= 1 for band in bands for p in band.path.points)


def test_sub_dip_loop_emits_no_geometry():
    loop = ui.SilkLoop(bounds=Rect(0, 0, .5, 120))
    assert not loop.build_scene_node().children
    loop.bounds = Rect(0, 0, 40, 0)
    assert not loop.build_scene_node()._retained_children()


@pytest.fixture
def animated_loop():
    window = ui.Window()
    clock = ui.AnimationController(ui.App(), window)
    root = ui.Component(theme=ui.FUTURE_DARK)
    loop = ui.SilkLoop(bounds=BOX, phase=.875, animations=clock)
    root.add(loop)
    runtime = ui.mount(window, root)
    yield loop, root, clock
    runtime.unmount()
    clock.dispose()


def test_turn_crosses_one_without_reversing_and_retargets_from_the_visible_phase(animated_loop):
    loop, root, clock = animated_loop

    def painted():
        group, = clock.window.scene.root._retained_children()
        marker, = group._retained_children()
        return marker.silk_loop

    loop.turn_by()
    assert clock.tick(.4) == 1
    assert painted()[2] == pytest.approx(.875 + .25 / 16)
    root.theme = root.theme.with_accent("#F13690")
    assert painted()[0] == root.theme.decorative_color("accent")
    assert clock.tick(.4) == 1
    assert painted()[2] == pytest.approx(0)
    assert clock.tick(.4) == 1
    current = .125 - .25 / 16
    assert painted()[2] == pytest.approx(current)
    loop.turn_by(-.5, duration=1)
    assert clock.active_count == 1 and painted()[2] == pytest.approx(current)
    assert clock.tick(.5) == 1
    assert painted()[2] == pytest.approx((current - .25) % 1)
    assert clock.tick(.5) == 0
    assert painted()[2] == pytest.approx((current - .5) % 1)


def test_manual_scrub_at_the_painted_phase_cancels_even_a_full_turn(animated_loop):
    loop, _, clock = animated_loop
    loop.turn_by(1, duration=1)
    assert clock.tick(.5) == 1 and loop.phase == .375
    loop.phase = loop.phase
    assert clock.active_count == 0
    clock.tick(1)
    assert loop.phase == .375
    loop.turn_by()
    loop.phase = .625
    assert clock.tick(2) == 0 and loop.phase == .625


@pytest.mark.parametrize("stop", ["reduced", "zero", "hide", "parent", "unmount", "cancel"])
def test_turn_settles_and_releases_the_clock_when_motion_stops(animated_loop, stop):
    loop, root, clock = animated_loop
    loop.turn_by(.5, duration=1)
    assert clock.tick(.5) == 1 and loop.phase == .125
    if stop == "reduced":
        root.theme = replace(root.theme, reduced_motion=True)
    elif stop == "zero":
        root.theme = replace(root.theme, motion_duration=0)
    elif stop == "hide":
        loop.visible = False
    elif stop == "parent":
        root.visible = False
        clock.tick(.01)
    elif stop == "unmount":
        root.remove(loop)
    else:
        assert clock.cancel_all() == 1
    assert clock.active_count == 0 and loop.phase == .375
    if stop != "cancel":
        loop.turn_by(-.5)
        assert clock.active_count == 0 and loop.phase == .875


def test_turn_without_clock_or_duration_applies_immediately(animated_loop):
    loop, _, clock = animated_loop
    loop.turn_by(-.25, duration=0)
    assert loop.phase == .625 and clock.active_count == 0
    still = ui.SilkLoop(bounds=BOX)
    ui.mount(ui.Window(), still)
    still.turn_by(-.25)
    assert still.phase == .75


@pytest.mark.parametrize("turns, duration", [
    (math.inf, 1), (-math.inf, 1), (math.nan, 1), (1, math.inf), (1, math.nan), (1, -.1),
])
def test_invalid_turn_preserves_an_active_animation(animated_loop, turns, duration):
    loop, _, clock = animated_loop
    loop.turn_by(.25, duration=1)
    with pytest.raises(ValueError):
        loop.turn_by(turns, duration=duration)
    assert clock.active_count == 1 and loop.phase == .875
    assert clock.tick(1) == 0 and loop.phase == .125
