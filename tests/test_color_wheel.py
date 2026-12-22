"""Check the hue wheel through mounted window input, including capture and DPI."""

import math

import pytest

import swirui as ui
from swirui.core import AccessibilityRole
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Color, Point, Rect

DOWN = PlatformEventKind.POINTER_DOWN
MOVE = PlatformEventKind.POINTER_MOVE
UP = PlatformEventKind.POINTER_UP
HANDLE = NativeWindowHandle(1)


def _mount(**options):
    window = ui.Window(width=640, height=560)
    wheel = ui.ColorWheel(bounds=Rect(120, 45, 340, 420), value=Color.from_hex("#80404080"),
                          **options)
    ui.mount(window, wheel)
    changes = []
    wheel.on("color_changed", changes.append)
    return window, wheel, changes


def _send(window, kind, x, y, *, shift=False):
    window._apply_platform_event(PlatformEvent(
        kind, HANDLE, x=x * window.scale, y=y * window.scale,
        button=None if kind == MOVE else PointerButton.LEFT, shift=shift,
    ))


def _key(window, key, *, shift=False):
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.KEY_DOWN, HANDLE, key_code=key, shift=shift,
    ))


def test_disc_ignores_corners_then_captures_and_clamps_to_the_rim():
    window, wheel, changes = _mount()
    box = wheel.wheel_bounds()
    assert box.width == box.height > 0
    x, y = box.x + box.width / 2, box.y + box.height / 2
    _send(window, DOWN, box.x + 1, box.y + 1)
    assert window.pointer_capture_component is None and not changes
    _send(window, UP, box.x + 1, box.y + 1)

    old = wheel.value
    _send(window, DOWN, x, box.y)
    assert window.pointer_capture_component is wheel
    assert wheel.hex_value == "#80000080"
    _send(window, MOVE, box.right + 60, y)
    assert wheel.channel_value("hue") == pytest.approx(.25)
    assert wheel.channel_value("saturation") == 1
    _send(window, UP, x, box.bottom + 80)
    assert window.pointer_capture_component is None
    assert [event.data["hex_value"] for event in changes] == [
        "#80000080", "#40800080", "#00808080",
    ]
    assert changes[0].data["old_value"] == old
    assert changes[-1].data["value"] == wheel.value
    assert all(event.data["input_event"] is not None for event in changes)


def test_full_keyboard_revolution_returns_to_zero_degrees():
    wheel = ui.ColorWheel(bounds=Rect(0, 0, 300, 400), value=Color(1, 0, 0))
    key = PlatformEvent(PlatformEventKind.KEY_DOWN, HANDLE, key_code=0x27)
    wheel.emit("key_down", event=key)
    assert wheel.channel_value("hue") == pytest.approx(1 / 360)
    for _ in range(359):
        wheel.emit("key_down", event=key)
    assert wheel.channel_value("hue") == 0
    assert wheel.accessibility_snapshot().children[0].value_text == "0°"


def test_center_remembers_last_hue_when_saturation_returns():
    window, wheel, _ = _mount()
    b = wheel.wheel_bounds()
    x, y = b.x + b.width / 2, b.y + b.height / 2
    _send(window, DOWN, b.x, y)
    _send(window, UP, x, y)
    assert wheel.hex_value == "#80808080"
    assert wheel.channel_value("hue") == pytest.approx(.75)
    _key(window, 0x26)  # Up
    assert wheel.channel_value("saturation") == pytest.approx(.01)
    assert wheel.channel_value("hue") == pytest.approx(.75)


def test_fine_drag_moves_in_cartesian_space_and_keeps_the_grab_offset():
    window, wheel, changes = _mount(drag_preview=True)
    b = wheel.wheel_bounds()
    r = b.width / 2
    x, y = b.x + r + 4, b.y + .5 * r + 2
    _send(window, DOWN, x, y)
    assert window.pointer_capture_component is wheel and not changes
    x, y = x + .3 * r, y + .1 * r
    _send(window, MOVE, x, y, shift=True)
    assert wheel.channel_value("saturation") == pytest.approx(math.hypot(.03, .49))
    assert wheel.channel_value("hue") == pytest.approx(math.atan2(.03, .49) / math.tau)
    _send(window, UP, x, y)
    assert window.pointer_capture_component is None and len(changes) == 1


def test_transformed_wheel_tracks_the_visible_disc_at_fractional_dpi():
    window, wheel, _ = _mount()
    window._set_scale(1.5)
    wheel.visual_scale = 1.25
    wheel.visual_rotation = math.pi / 2
    wheel.visual_offset = Point(30, -14)
    b = wheel.wheel_bounds()
    r = b.width / 2
    # Rotate about the widget's center (290, 255), then translate to (320, 241).
    x = 320 - 1.25 * (b.y + r - 255)
    y = 241 + 1.25 * (b.x + r - 290)
    _send(window, DOWN, x, y + 1.25 * r / 2)
    assert wheel.channel_value("hue") == pytest.approx(.25)
    _send(window, UP, x - 1.25 * r / 2, y)
    assert wheel.hex_value == "#40808080"
    assert window.pointer_capture_component is None


def test_value_and_alpha_strips_preserve_the_wheel_position():
    window, wheel, changes = _mount()
    bottom = wheel.wheel_bounds().bottom
    for channel, ratio in (("value", .25), ("alpha", .75)):
        track = wheel.track_bounds(channel)
        assert track.y > bottom
        bottom = track.bottom
        x, y = track.x + ratio * track.width, track.y + track.height / 2
        _send(window, DOWN, x, y)
        _send(window, UP, x, y)
        assert wheel.channel_value(channel) == pytest.approx(ratio)
    assert wheel.hex_value == "#402020BF" and len(changes) == 2


@pytest.mark.parametrize("alpha", [True, False])
def test_keyboard_wraps_hue_and_reports_each_channel_to_accessibility(alpha):
    window, wheel, _ = _mount(show_alpha=alpha)
    window.focus_component(wheel)
    _key(window, 0x25)  # Left
    assert wheel.channel_value("hue") == pytest.approx(359 / 360)
    _key(window, 0x27)  # Right
    _key(window, 0x28)  # Down
    _key(window, 0x21)  # Page Up
    _key(window, 0x22, shift=True)  # Shift + Page Down
    expected = [0, 49, 128 / 255 * 100 + 1]
    if alpha:
        expected.append(128 / 255 * 100 - 1)
    else:
        assert wheel.value.a == 1
        with pytest.raises(ValueError):
            wheel.track_bounds("alpha")
    tree = wheel.accessibility_snapshot(focused=window.focused_component)
    assert tree.focused and tree.value_text == wheel.hex_value
    assert all(child.role is AccessibilityRole.SLIDER for child in tree.children)
    assert [child.value for child in tree.children] == pytest.approx(expected)
