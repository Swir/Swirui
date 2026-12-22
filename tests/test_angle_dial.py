"""Exercise AngleDial through the retained window dispatcher without a desktop."""

import math

import pytest

import swirui as ui
from swirui.core import AccessibilityRole
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import NullRenderer, Point, Rect

DOWN = PlatformEventKind.POINTER_DOWN
MOVE = PlatformEventKind.POINTER_MOVE
UP = PlatformEventKind.POINTER_UP
BOX = Rect(30, 18, 160, 160)
CENTER = Point(110, 98)


@pytest.fixture
def controls():
    app = ui.App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(ui.Window(width=380, height=210))
    dial = ui.AngleDial(bounds=BOX, value=45, key="angle", accessible_name="Gradient angle")
    other = ui.Button("Apply", bounds=Rect(225, 76, 110, 44))
    ui.mount(window, ui.Component().add(dial, other))
    with app:
        yield window, dial, other


def _pointer(window, kind, x, y):
    window._apply_platform_event(PlatformEvent(
        kind, window.native_handle, x=x * window.scale, y=y * window.scale,
        button=PointerButton.LEFT,
    ))


def _key(window, code, **modifiers):
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.KEY_DOWN, window.native_handle, key_code=code, **modifiers,
    ))


def test_value_wraps_without_duplicate_notifications():
    dial = ui.AngleDial(bounds=BOX, value=-1)
    assert dial.value == 359
    events = []
    dial.on("changed", events.append)
    for value in (719, 360, -720, 765, -90):
        dial.value = value
    assert [(e.data["old_value"], e.data["value"]) for e in events] == [
        (359, 0), (0, 45), (45, 270),
    ]
    for invalid in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            dial.value = invalid
    assert dial.value == 270 and len(events) == 3


def test_drag_reuses_tick_geometry_without_sharing_mutable_scene_nodes(controls):
    window, dial, other = controls
    window.focus_component(other)
    dial.theme = ui.FUTURE_DARK

    def ticks():
        return dial.build_scene_node().children[:-3]

    first = ticks()
    dial.value = 315
    second = ticks()
    assert len(first) == len(second) == 36
    for old, current in zip(first, second, strict=True):
        assert old is not current and old.bounds is current.bounds
    first[0].bounds = Rect(0, 0, 0, 0)
    assert ticks()[0].bounds == second[0].bounds
    window.focus_component(dial)
    assert ticks()[0].bounds.width > second[0].bounds.width
    dial.theme = ui.FUTURE_LIGHT
    assert ticks()[0].fill == ui.FUTURE_LIGHT.surface_color("accent")
    dial.bounds = Rect(15, 10, 64, 64)
    assert len(ticks()) == 12
    assert all(dial.bounds.contains(Point(t.bounds.x, t.bounds.y)) for t in ticks())


def test_tab_navigation_clockwise_keys_and_accessible_degree_value(controls):
    window, dial, other = controls
    window.focus_component(other)
    _key(window, 0x09, shift=True)
    assert window.focused_component is dial
    for modifier in ("ctrl", "alt", "meta"):
        _key(window, 0x27, **{modifier: True})
    assert dial.value == 45
    for key, value in (
        (0x24, 0), (0x25, 359), (0x27, 0),  # Home, Left, Right
        (0x28, 359), (0x26, 0), (0x23, 359),  # Down, Up, End
        (0x21, 9), (0x22, 359),  # Page Up, Page Down
    ):
        _key(window, key)
        assert dial.value == value
    node = ui.build_accessibility_tree(window.root, focused=window.focused_component).find("angle")
    assert node.role is AccessibilityRole.SLIDER and node.name == "Gradient angle" and node.focused
    assert (node.min_value, node.max_value, node.value, node.value_text) == (0, 359, 359, "359°")
    _key(window, 0x09)
    assert window.focused_component is other


@pytest.mark.parametrize("scale", [1, 1.5, 2])
def test_clockwise_pointer_projection_and_capture_outside_the_dial(controls, scale):
    window, dial, other = controls
    window._set_scale(scale)
    window.focus_component(other)
    _pointer(window, DOWN, CENTER.x + 60, CENTER.y)
    assert window.focused_component is dial and window.pointer_capture_component is dial
    radius = dial.thumb_center().x - CENTER.x
    assert 0 < radius < BOX.width / 2
    for dx, dy, degrees in ((1, 0, 0), (0, 1, 90), (-1, 0, 180), (0, -1, 270)):
        _pointer(window, MOVE, CENTER.x + 60 * dx, CENTER.y + 60 * dy)
        thumb = dial.thumb_center()
        assert dial.value == degrees
        assert (thumb.x, thumb.y) == pytest.approx((CENTER.x + radius * dx, CENTER.y + radius * dy))
    _pointer(window, MOVE, CENTER.x + 120, CENTER.y - 60)
    assert dial.value == 333
    _pointer(window, MOVE, CENTER.x, CENTER.y)
    assert dial.value == 333
    _pointer(window, UP, CENTER.x + 120, CENTER.y - 60)
    assert window.pointer_capture_component is None and dial.value == 333


def test_center_and_off_center_thumb_grab_do_not_change_value(controls):
    window, dial, _ = controls
    changes = []
    dial.on("changed", changes.append)
    thumb = dial.thumb_center()
    for point in (CENTER, Point(thumb.x - 3, thumb.y + 2)):
        for kind in (DOWN, MOVE, UP):
            _pointer(window, kind, point.x, point.y)
    assert dial.value == 45 and not changes


@pytest.mark.parametrize("interruption", ["capture_lost", "enabled", "visible"])
def test_interrupted_drag_cannot_resume_on_a_later_move(controls, interruption):
    window, dial, _ = controls
    _pointer(window, DOWN, CENTER.x, CENTER.y + 60)
    assert window.pointer_capture_component is dial and dial.value == 90
    if interruption == "capture_lost":
        window.release_pointer_capture(dial)
    else:
        setattr(dial, interruption, False)
        assert window.pointer_capture_component is None
        _key(window, 0x27)
        _pointer(window, DOWN, CENTER.x - 60, CENTER.y)
        assert window.pointer_capture_component is None and dial.value == 90
        setattr(dial, interruption, True)
    _pointer(window, MOVE, CENTER.x - 60, CENTER.y)
    _pointer(window, UP, CENTER.x - 60, CENTER.y)
    assert dial.value == 90


@pytest.mark.parametrize("size", [(0, 0), (1, 2), (14, 14), (68, 32)])
def test_compact_dial_keeps_its_thumb_in_bounds(size):
    bounds = Rect(14, 25, *size)
    dial = ui.AngleDial(bounds=bounds, value=317)
    assert dial.build_scene_node().bounds == bounds
    assert bounds.contains(dial.thumb_center())


def test_rekeying_the_dial_updates_the_cached_tick_names():
    dial = ui.AngleDial(bounds=Rect(0, 0, 150, 150), key="first")
    first = dial.build_scene_node()
    dial.key = "second"
    second = dial.build_scene_node()
    assert all(n.key.startswith("first:") for n in first.children)
    assert all(n.key.startswith("second:") for n in second.children)
