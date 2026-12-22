"""Exercise a bounded radial slider through the desktop-free window dispatcher."""

import math

import pytest

import swirui as ui
from swirui.core import AccessibilityRole
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import NullRenderer, Point, Rect

DOWN = PlatformEventKind.POINTER_DOWN
MOVE = PlatformEventKind.POINTER_MOVE
UP = PlatformEventKind.POINTER_UP
BOX = Rect(30, 18, 200, 160)
CENTER = Point(130, 98)


@pytest.fixture
def controls():
    app = ui.App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(ui.Window(width=400, height=220))
    dial = ui.RadialSlider(bounds=BOX, value=50, thickness=12, key="level", accessible_name="Level")
    other = ui.Button("Apply", bounds=Rect(250, 76, 110, 44))
    ui.mount(window, ui.Component().add(dial, other))
    with app:
        yield window, dial, other


def _point(percent, radius):
    angle = math.tau * percent / 100
    return Point(CENTER.x + radius * math.sin(angle), CENTER.y - radius * math.cos(angle))


def _radius(dial):
    thumb = dial.thumb_center()
    return math.hypot(thumb.x - CENTER.x, thumb.y - CENTER.y)


def _pointer(window, kind, point, button=PointerButton.LEFT):
    window._apply_platform_event(PlatformEvent(
        kind, window.native_handle, x=point.x * window.scale, y=point.y * window.scale,
        button=button if kind != MOVE else None,
    ))


def _key(window, code, **modifiers):
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.KEY_DOWN, window.native_handle, key_code=code, **modifiers,
    ))


@pytest.mark.parametrize("scale", [1, 1.5, 2])
def test_clockwise_drag_and_release_outside_non_square_bounds(controls, scale):
    window, dial, other = controls
    window._set_scale(scale)
    window.focus_component(other)
    radius = _radius(dial)
    assert 0 < radius < BOX.height / 2
    changes = []
    dial.on("changed", changes.append)
    _pointer(window, DOWN, _point(25, radius))
    assert window.focused_component is dial and window.pointer_capture_component is dial
    assert dial.value == 25
    _pointer(window, MOVE, _point(50, radius))
    _pointer(window, MOVE, _point(50, radius))
    _pointer(window, UP, _point(75, 120))
    assert dial.value == 75 and window.pointer_capture_component is None
    thumb = dial.thumb_center()
    assert (thumb.x, thumb.y) == pytest.approx((CENTER.x - radius, CENTER.y))
    assert [(e.data["old_value"], e.data["value"], e.data["input_event"].type)
            for e in changes] == [
        (50, 25, "pointer_down"), (25, 50, "pointer_move"), (50, 75, "pointer_up"),
    ]


@pytest.mark.parametrize("start,overshoot,limit,back", [(95, 4, 100, 98), (5, 96, 0, 2)])
def test_crossing_twelve_clamps_until_the_pointer_returns(controls, start, overshoot, limit, back):
    window, dial, _ = controls
    dial.value = start
    radius = _radius(dial)
    _pointer(window, DOWN, dial.thumb_center())
    _pointer(window, MOVE, _point(overshoot, radius))
    assert dial.value == limit
    _pointer(window, MOVE, _point(0, radius))
    assert dial.value == limit
    _pointer(window, UP, _point(back, radius))
    assert dial.value == back


def test_off_center_grab_preserves_angle_offset(controls):
    window, dial, _ = controls
    radius = _radius(dial)
    _pointer(window, DOWN, _point(51, radius))
    assert dial.value == 50
    _pointer(window, MOVE, _point(61, radius))
    assert dial.value == 60
    _pointer(window, UP, _point(51, radius))
    assert dial.value == 50


def test_center_and_secondary_button_cannot_start_drag(controls):
    window, dial, _ = controls
    side = _point(75, _radius(dial))
    for point, button in ((CENTER, PointerButton.LEFT), (side, PointerButton.RIGHT)):
        _pointer(window, DOWN, point, button)
        assert window.pointer_capture_component is None
        _pointer(window, MOVE, side)
        _pointer(window, UP, side, button)
        assert dial.value == 50


@pytest.mark.parametrize("reason", ["focus", "capture", "enabled", "visible"])
def test_interruption_does_not_resume_a_stale_drag(controls, reason):
    window, dial, other = controls
    side = _point(25, _radius(dial))
    _pointer(window, DOWN, dial.thumb_center())
    assert window.pointer_capture_component is dial
    if reason == "focus":
        window.focus_component(other)
    elif reason == "capture":
        window.release_pointer_capture(dial)
    else:
        setattr(dial, reason, False)
        _pointer(window, DOWN, side)
        _key(window, 0x27)
        setattr(dial, reason, True)
    assert window.pointer_capture_component is None
    _pointer(window, MOVE, side)
    _pointer(window, UP, side)
    assert dial.value == 50


def test_tab_keyboard_and_accessibility_stay_bounded(controls):
    window, dial, other = controls
    window.focus_component(other)
    _key(window, 0x09, shift=True)
    assert window.focused_component is dial
    for modifier in ("ctrl", "alt", "meta"):
        _key(window, 0x27, **{modifier: True})
    assert dial.value == 50
    for key, expected in (
        (0x24, 0), (0x25, 0), (0x27, 1), (0x21, 11), (0x22, 1),
        (0x23, 100), (0x26, 100), (0x28, 99),
    ):
        _key(window, key)
        assert dial.value == expected
    node = ui.build_accessibility_tree(window.root, focused=dial).find("level")
    assert node.role is AccessibilityRole.SLIDER and node.name == "Level" and node.focused
    assert (node.min_value, node.max_value, node.value) == (0, 100, 99)
    _key(window, 0x09)
    assert window.focused_component is other


def test_non_integral_last_step_and_programmatic_edits():
    dial = ui.RadialSlider(bounds=BOX, minimum=-.5, maximum=.6, step=.25, value=.52)
    window = ui.Window()
    ui.mount(window, dial)
    window.focus_component(dial)
    assert dial.value == .5
    changes = []
    dial.on("changed", changes.append)
    dial.value = .59
    dial.value = 100
    assert dial.value == .6 and len(changes) == 1
    assert changes[0].data["input_event"] is None
    for value in (.5, .25, 0, -.25, -.5, -.5):
        _key(window, 0x25)
        assert dial.value == dial.accessible_value == value
    with pytest.raises(ValueError):
        dial.value = math.nan
    assert dial.value == -.5


@pytest.mark.parametrize("widget", [ui.ProgressRing, ui.ProgressBar, ui.RadialSlider])
def test_nested_invalidation_keeps_each_committed_value(widget):
    control = widget(bounds=BOX)
    changes = []

    def edit_again(event):
        if event.data.get("reason") == "value" and control.value == 10:
            control.value = 20

    control.on("invalidated", edit_again)
    control.on("changed", lambda e: changes.append((e.data["old_value"], e.data["value"])))
    control.value = 10
    assert control.value == 20
    assert sorted(changes) == [(0, 10), (10, 20)]


@pytest.mark.parametrize("interrupt", ["detach", "prevent", "redirect", "hide", "disable"])
def test_interrupted_press_cannot_steal_focus_or_start_a_drag(controls, interrupt):
    window, dial, other = controls
    root = window.root

    def capturing(event):
        if interrupt == "detach":
            root.remove(dial)
        elif interrupt == "redirect":
            window.focus_component(other)
        elif interrupt == "prevent":
            event.prevent_default()
        elif interrupt == "hide":
            root.visible = False
        else:
            root.enabled = False

    root.on("pointer_down", capturing, capture=True)
    _pointer(window, DOWN, _point(25, _radius(dial)))
    assert dial.value == 50
    assert window.pointer_capture_component is None


def test_zero_change_on_cancellation_inside_pointer_down(controls):
    window, dial, _ = controls

    def cancel(event):
        if event.data.get("reason") == "pointer_down":
            dial.enabled = False

    dial.on("invalidated", cancel)
    _pointer(window, DOWN, _point(25, _radius(dial)))
    assert dial.value == 50 and window.pointer_capture_component is None


def test_drag_maps_the_rotated_scaled_and_translated_control(controls):
    window, dial, _ = controls
    radius = _radius(dial) * .75
    dial.visual_offset = Point(38, -4)
    dial.visual_scale = .75
    dial.visual_rotation = math.pi / 2
    x, y = CENTER.x + 38, CENTER.y - 4
    _pointer(window, DOWN, Point(x, y + radius))
    assert dial.value == 25
    _pointer(window, MOVE, Point(x - radius, y))
    assert dial.value == 50
    _pointer(window, UP, Point(x, y - radius))
    assert dial.value == 75


def test_shift_and_center_crossing_do_not_jump(controls):
    window, dial, _ = controls
    radius = _radius(dial)
    _pointer(window, DOWN, dial.thumb_center())
    p = _point(70, radius)
    window._apply_platform_event(PlatformEvent(
        MOVE, window.native_handle, x=p.x * window.scale, y=p.y * window.scale, shift=True,
    ))
    assert dial.value == 52
    _pointer(window, MOVE, p)
    assert dial.value == 52
    _pointer(window, MOVE, CENTER)
    _pointer(window, MOVE, _point(20, radius))
    assert dial.value == 52
    _pointer(window, UP, _point(25, radius))
    assert dial.value == 57


def test_animated_handle_stays_on_the_edge_and_accepts_a_midflight_grab():
    from dataclasses import replace

    window = ui.Window()
    clock = ui.AnimationController(ui.App(platform_backend=NullPlatformBackend()), window)
    dial = ui.RadialSlider(
        bounds=BOX, step=.5, animations=clock,
        theme=replace(ui.FUTURE_DARK, motion_duration=1),
    )
    ui.mount(window, dial)
    window.focus_component(dial)
    radius = _radius(dial)
    dial.value = 50
    assert dial.value == 50 and dial.thumb_center().y == pytest.approx(CENTER.y - radius)
    assert clock.tick(.5) == 1
    halfway = dial.thumb_center()
    assert halfway.x == pytest.approx(CENTER.x + radius)
    assert halfway.y == pytest.approx(CENTER.y)
    _pointer(window, DOWN, halfway)
    assert dial.value == 25 and dial.thumb_center() == halfway
    assert clock.tick(.5) == 0
    _pointer(window, UP, _point(50, radius))
    assert dial.value == 50
    dial.value = 100
    dial.theme = replace(ui.FUTURE_DARK, reduced_motion=True)
    assert clock.tick(.5) == 0
    assert dial.thumb_center().y == pytest.approx(CENTER.y - radius)
    dial.value = 75
    assert dial.thumb_center().x == pytest.approx(CENTER.x - radius)
    clock.dispose()


def test_tiny_and_empty_bounds_are_safe():
    for size in (0, .01, 1, 8, 24):
        dial = ui.RadialSlider(bounds=Rect(0, 0, size, size), thickness=10, segments=8)
        for value in (0, 13, 100):
            dial.value = value
            assert dial.build_scene_node().bounds == dial.bounds
            assert 0 <= dial.thumb_center().x <= size
            assert 0 <= dial.thumb_center().y <= size
    for step in (0, -1, math.inf, math.nan):
        with pytest.raises(ValueError):
            ui.RadialSlider(bounds=BOX, step=step)


def test_cancelled_release_clears_capture_and_ignores_late_input(controls):
    window, dial, _ = controls
    _pointer(window, DOWN, dial.thumb_center())
    window.root.on("pointer_up", lambda e: e.prevent_default(), capture=True)
    _pointer(window, UP, _point(75, _radius(dial)))
    assert window.pointer_capture_component is None
    _pointer(window, MOVE, _point(70, _radius(dial)))
    assert dial.value == 50
