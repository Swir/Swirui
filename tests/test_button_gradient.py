from dataclasses import replace

import pytest

from swirui import (
    FUTURE_DARK,
    AnimationController,
    App,
    Button,
    Component,
    IconButton,
    Window,
    mount,
)
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Color, CornerRadius, GradientStop, LinearGradient, Point, Rect
from swirui.rendering.geometry import linear_contrast_ratio

BOUNDS = Rect(12, 16, 180, 48)
BRIGHT = LinearGradient(Point(0, 0), Point(1, 1), (
    GradientStop(0, Color(.4, .6, 1)),
    GradientStop(.35, Color(.3, .8, .7)),
    GradientStop(1, Color(.9, .7, .5)),
))
HANDLE = NativeWindowHandle(1)


def _child(node, suffix):
    return next(child for child in node.children if child.key == f"{node.key}:{suffix}")


def _space(window, kind):
    window._apply_platform_event(PlatformEvent(kind, HANDLE, key_code=0x20))


def test_gradient_face_preserves_hit_target_label_and_live_edits():
    window = Window()
    button = Button("Launch", bounds=BOUNDS, key="run", corner_radius=7, theme=FUTURE_DARK)
    runtime = mount(window, button)
    try:
        def target():
            return window.scene.hit_test(Point(96, 32))

        label = _child(target(), "content").bounds
        button.fill_gradient = BRIGHT
        face = _child(target(), "face")
        assert target().key == "run" and target().fill is None
        assert face.bounds == BOUNDS and face.z_index < _child(target(), "content").z_index
        assert not any(n.hit_testable for n in face.walk())
        assert face.children[0].gradient == BRIGHT
        assert face.children[0].corner_radius == CornerRadius.uniform(7)
        assert _child(target(), "content").fill == Color(0, 0, 0)
        assert _child(target(), "content").bounds == label and button.accessible_name == "Launch"
        generation = runtime.generation
        button.fill_gradient = replace(BRIGHT)
        with pytest.raises(TypeError, match="fill_gradient"):
            button.fill_gradient = "blue"
        assert runtime.generation == generation and button.fill_gradient == BRIGHT
        button.fill_gradient = None
        assert target().fill == FUTURE_DARK.surface_color("accent")
        assert len(target().children) == 1
    finally:
        runtime.unmount()


def test_icon_ink_accounts_for_interior_stops_and_respects_explicit_styles():
    mid = Color(.25, .25, .25)
    gradient = replace(BRIGHT, stops=(
        GradientStop(0, mid), GradientStop(.6, Color(0, 0, 0)), GradientStop(1, mid),
    ))
    icon = IconButton("+", accessible_name="Add", bounds=BOUNDS, theme=FUTURE_DARK,
                      fill_gradient=gradient)
    assert _child(icon.build_scene_node(), "content").fill == Color(1, 1, 1)
    icon.fill_gradient = LinearGradient.two_color(mid, Color(.2, .2, .2, .5))
    assert _child(icon.build_scene_node(), "content").fill == FUTURE_DARK.text_color("on_accent")
    button = Button("Save", bounds=BOUNDS, theme=FUTURE_DARK, fill_gradient=BRIGHT,
                    foreground=mid, hover_background=mid)
    assert _child(button.build_scene_node(), "content").fill == mid
    button.emit("pointer_enter")
    assert button.build_scene_node().fill == mid
    button.enabled = False
    assert button.build_scene_node().fill == FUTURE_DARK.surface_color("disabled")
    assert len(button.build_scene_node().children) == 1


def test_keyboard_feedback_keeps_ring_gap_and_gradient_inside_the_face():
    window = Window()
    root = Component(theme=FUTURE_DARK)
    button = Button("Launch", bounds=BOUNDS, fill_gradient=BRIGHT)
    root.add(button)
    clicks = []
    button.on("click", clicks.append)
    runtime = mount(window, root)
    try:
        window.focus_component(button)
        _space(window, PlatformEventKind.KEY_DOWN)
        node = window.scene.hit_test(Point(96, 32))
        gap = _child(node, "focus-gap")
        face = _child(node, "focus-surface")
        assert node.fill == FUTURE_DARK.surface_color("focus")
        assert gap.fill == FUTURE_DARK.surface_color("canvas")
        assert gap.z_index < face.z_index < _child(node, "content").z_index
        assert face.bounds == Rect(15, 19, 174, 42)
        pressed = face.children[0].gradient
        assert (pressed.start, pressed.end) == (BRIGHT.start, BRIGHT.end)
        for a, b in zip(pressed.stops, BRIGHT.stops, strict=True):
            assert a.offset == b.offset and a.color.r < b.color.r
        _space(window, PlatformEventKind.KEY_UP)
        assert len(clicks) == 1 and window.focused_component is button
        assert _child(button.build_scene_node(), "focus-surface").children[0].gradient == BRIGHT
    finally:
        runtime.unmount()


@pytest.mark.parametrize(("linear", "ink", "pressed"), [
    (.16, Color(1, 1, 1), False), (.2, Color(0, 0, 0), True),
])
def test_interaction_preserves_readable_gradient_stops(linear, ink, pressed):
    stop = Color(linear, linear, linear)
    ramp = LinearGradient.two_color(stop, stop)
    button = Button("Save", bounds=BOUNDS, fill_gradient=ramp)
    if pressed:
        button.emit("key_down", event=PlatformEvent(PlatformEventKind.KEY_DOWN, HANDLE,
                                                    key_code=0x20))
    else:
        button.emit("pointer_enter")
    node = button.build_scene_node()
    assert _child(node, "content").fill == ink
    changed = _child(node, "face").children[0].gradient.stops[0].color
    assert changed != stop and linear_contrast_ratio(changed, ink) == pytest.approx(4.5)


def test_gradient_handles_empty_bounds_and_retains_off_axis_fallback():
    ramp = replace(BRIGHT, start=Point(-.5, 0))
    button = Button("", bounds=Rect(0, 0, 0, 40), fill_gradient=ramp)
    assert not button.build_scene_node().children
    button.bounds = BOUNDS
    face = _child(button.build_scene_node(), "face")
    # The rounded outline can clip away entire bands at the corners.
    expected = ramp.to_scene_node("reference", BOUNDS, steps=64,
                                  corner_radius=CornerRadius.uniform(8))
    assert face.children and [(n.path, n.fill) for n in face.children] == [
        (n.path, n.fill) for n in expected.children
    ]
    assert all(child.path and not child.hit_testable for child in face.children)


def test_gloss_is_a_paint_only_edit_and_rejects_invalid_strength():
    button = Button("Apply", bounds=BOUNDS, gloss=.25)
    assert button.gloss == .25
    events = []
    button.on("invalidated", events.append)
    revision = button._layout_revision
    button.gloss = .75
    button.gloss = .75
    for bad in (-.1, 1.1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="gloss"):
            button.gloss = bad
        with pytest.raises(ValueError, match="gloss"):
            Button("Apply", bounds=BOUNDS, gloss=bad)
    assert button.gloss == .75 and button._layout_revision == revision
    assert len(events) == 1


def test_solid_gloss_animation_retargets_without_moving_the_label_or_leaking_a_clock():
    window = Window()
    clock = AnimationController(App(), window)
    button = Button("Apply", bounds=BOUNDS, animations=clock, gloss=.8,
                    theme=replace(FUTURE_DARK, motion_duration=1))
    runtime = mount(window, button)
    try:
        window.focus_component(button)
        button.emit("pointer_enter")
        assert clock.tick(.3) == 1
        initial = button.build_scene_node()
        light = _child(initial, "focus-surface").light
        assert 0 < light < 1
        button.gloss = .4
        _space(window, PlatformEventKind.KEY_DOWN)
        assert _child(button.build_scene_node(), "focus-surface").light == light
        assert clock.tick(.5) == 0
        pressed = button.build_scene_node()
        assert _child(pressed, "focus-surface").light == -1
        assert _child(pressed, "content").bounds == _child(initial, "content").bounds
        _space(window, PlatformEventKind.KEY_UP)
        assert clock.active_count == 1
        button.gloss = 0
        assert clock.active_count == 0
        button.theme = replace(FUTURE_DARK, reduced_motion=True)
        button.gloss = 1
        _space(window, PlatformEventKind.KEY_DOWN)
        assert _child(button.build_scene_node(), "focus-surface").light == -1
        assert clock.active_count == 0
    finally:
        runtime.unmount()
        clock.dispose()


@pytest.mark.parametrize("interrupt", ["reduce", "hide", "unmount", "clear"])
def test_animated_face_reverses_without_jumping_and_stops_on_interrupt(interrupt):
    window = Window()
    clock = AnimationController(App(), window)
    root = Component(theme=replace(FUTURE_DARK, motion_duration=1))
    button = Button("Launch", bounds=BOUNDS, fill_gradient=BRIGHT, animations=clock)
    root.add(button)
    runtime = mount(window, root)
    try:
        def face_color():
            node = window.scene.hit_test(Point(96, 32))
            return _child(node, "focus-surface").children[0].gradient.stops[0].color

        window.focus_component(button)
        idle = face_color()
        move = PlatformEvent(PlatformEventKind.POINTER_MOVE, HANDLE, x=96, y=32)
        window._apply_platform_event(move)
        assert clock.tick(.25) == 1
        halfway = face_color()
        assert halfway.r > idle.r
        _space(window, PlatformEventKind.KEY_DOWN)
        assert face_color() == halfway and clock.active_count == 1
        if interrupt == "reduce":
            root.theme = replace(root.theme, reduced_motion=True)
            assert face_color().r < idle.r
            _space(window, PlatformEventKind.KEY_UP)
            assert face_color().r > halfway.r
        elif interrupt == "hide":
            button.visible = False
        elif interrupt == "unmount":
            root.remove(button)
        else:
            button.fill_gradient = None
        assert clock.active_count == 0
    finally:
        runtime.unmount()
        clock.dispose()
