"""Exercise precision gestures through the mounted window's logical pointer routing."""

import pytest

from swirui import ColorPicker, ColorPlane, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Color, Point, Rect

DOWN = PlatformEventKind.POINTER_DOWN
MOVE = PlatformEventKind.POINTER_MOVE
UP = PlatformEventKind.POINTER_UP
HANDLE = NativeWindowHandle(1)
BOX = Rect(16, 20, 384, 280)


def _mount(control):
    picker = control(bounds=BOX, value=Color.from_hex("#40804080"))
    window = Window(width=520, height=400)
    mount(window, picker)
    changes = []
    picker.on("color_changed", changes.append)
    return window, picker, changes


def _send(window, kind, x, y, *, shift=False):
    window._apply_platform_event(PlatformEvent(
        kind, HANDLE, x=x * window.scale, y=y * window.scale, shift=shift,
        button=None if kind == MOVE else PointerButton.LEFT,
    ))


@pytest.mark.parametrize("control", [ColorPicker, ColorPlane])
def test_displayed_tracks_keep_grab_and_precision_after_scaling_and_translation(control):
    window, picker, changes = _mount(control)
    window._set_scale(1.5)
    picker.visual_scale = .8
    picker.visual_offset = Point(64, 25)
    track = picker.track_bounds("alpha")
    x = 208 + 64 + .8 * (track.x + track.width * picker.value.a - 208)
    y = 160 + 25 + .8 * (track.y + track.height / 2 - 160)
    _send(window, DOWN, x, y)
    assert window.pointer_capture_component is picker and not changes
    _send(window, MOVE, x + track.width * .08, y)
    assert picker.value.a == pytest.approx(128 / 255 + .1)
    _send(window, UP, x + track.width * .48, y, shift=True)
    assert picker.value.a == pytest.approx(128 / 255 + .15)
    assert window.pointer_capture_component is None


def test_collapsed_plane_releases_pointer_without_recoloring():
    window, picker, changes = _mount(ColorPlane)
    plane = picker.plane_bounds()
    x, y = plane.x + .5 * plane.width, plane.y + (1 - 128 / 255) * plane.height
    _send(window, DOWN, x, y)
    assert window.pointer_capture_component is picker
    picker.visual_scale = 0
    _send(window, UP, 1, 1)
    assert window.pointer_capture_component is None and not changes


@pytest.mark.parametrize(("control", "channel"), [
    (ColorPicker, "hue"), (ColorPicker, "saturation"), (ColorPicker, "value"),
    (ColorPicker, "alpha"), (ColorPlane, "hue"), (ColorPlane, "alpha"),
])
def test_shift_track_press_is_absolute_then_drag_is_one_tenth(control, channel):
    window, picker, changes = _mount(control)
    window._set_scale(1.5)
    track = picker.track_bounds(channel)
    x, y = track.x + .25 * track.width, track.y + track.height / 2
    _send(window, DOWN, x, y, shift=True)
    assert picker.channel_value(channel) == pytest.approx(.25)
    assert window.pointer_capture_component is picker
    x += .4 * track.width
    _send(window, MOVE, x, y, shift=True)
    assert picker.channel_value(channel) == pytest.approx(.29)
    assert changes[-1].data["input_event"].data["event"].shift
    # Let go of Shift before releasing. The thumb is now far from the pointer.
    after_drag = picker.value
    _send(window, UP, x, y)
    assert picker.value == after_drag and len(changes) == 2
    assert window.pointer_capture_component is None


def test_plane_switches_speeds_while_moving_without_losing_the_grab_offset():
    window, plane, changes = _mount(ColorPlane)
    box = plane.plane_bounds()
    brightness = plane.channel_value("value")
    x = box.x + .5 * box.width + 3
    y = box.y + (1 - brightness) * box.height - 2
    _send(window, DOWN, x, y)
    assert not changes
    for shift, delta, expected in ((False, .1, .1), (True, .3, .13), (False, -.2, -.07)):
        x += delta * box.width
        y -= delta * box.height
        _send(window, MOVE, x, y, shift=shift)
        assert plane.channel_value("saturation") == pytest.approx(.5 + expected)
        assert plane.channel_value("value") == pytest.approx(brightness + expected)
    _send(window, UP, x, y)
    assert len(changes) == 3
    for previous, current in zip(changes[:2], changes[1:], strict=True):
        assert previous.data["value"] == current.data["old_value"]


@pytest.mark.parametrize("start_fine", [False, True])
def test_fine_thumb_grab_survives_reflow_and_dpi_change(start_fine):
    window, plane, changes = _mount(ColorPlane)
    start = plane.value
    brightness = plane.channel_value("value")

    def grab():
        box = plane.plane_bounds()
        return box.x + .5 * box.width - 4, box.y + (1 - brightness) * box.height + 3

    _send(window, DOWN, *grab(), shift=start_fine)
    plane.stacked = True
    plane.bounds = Rect(20, 16, 256, 200)
    window._set_scale(2)
    x, y = grab()
    _send(window, MOVE, x, y, shift=True)
    assert plane.value == start and not changes
    _send(window, UP, x + 40, y + 20, shift=True)
    box = plane.plane_bounds()
    assert plane.channel_value("saturation") == pytest.approx(.5 + 4 / box.width)
    assert plane.channel_value("value") == pytest.approx(brightness - 2 / box.height)
    assert len(changes) == 1


def test_releasing_shift_outside_the_window_does_not_emit_rounding_noise():
    window, plane, changes = _mount(ColorPlane)
    plane.bounds = Rect(5, 10, 368, 269)
    plane.set_hex("#C6A047")
    changes.clear()
    window._set_scale(1.5)
    box = plane.plane_bounds()
    x = box.x + plane.channel_value("saturation") * box.width
    y = box.y + (1 - plane.channel_value("value")) * box.height
    _send(window, DOWN, x, y, shift=True)
    _send(window, MOVE, -146 / 1.5, y, shift=True)
    color = plane.value
    _send(window, UP, -146 / 1.5, y)
    assert len(changes) == 1 and plane.value == color


@pytest.mark.parametrize("key", [0x10, 0xFFE1])
def test_stationary_shift_notifies_the_preview_without_changing_the_color(key):
    samples = []

    class Probe(ColorPicker):
        def _drag_changed(self):
            samples.append((self._drag_position, self._drag_fine, self.value))

    window, picker, changes = _mount(Probe)
    start = picker.value
    track = picker.track_bounds("value")
    x, y = track.x + .25 * track.width, track.y + 8
    _send(window, DOWN, x, y)
    selected = picker.value
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        window._apply_platform_event(PlatformEvent(kind, HANDLE, key_code=key))
    _send(window, UP, x, y)
    assert samples == [(Point(x, y), False, start), (Point(x, y), True, selected),
                       (Point(x, y), False, selected), (None, False, selected)]
    assert len(changes) == 1


@pytest.mark.parametrize("interruption", ["capture", "focus", "enabled", "visible"])
def test_interrupted_fine_drag_does_not_resume(interruption):
    window, plane, changes = _mount(ColorPlane)
    box = plane.plane_bounds()
    _send(window, DOWN, box.x, box.bottom, shift=True)
    _send(window, MOVE, box.right + 12 * box.width, box.y - 12 * box.height, shift=True)
    assert plane.channel_value("value") == plane.channel_value("saturation") == 1
    if interruption == "capture":
        window.release_pointer_capture()
    elif interruption == "focus":
        window.focus_component(None)
    else:
        setattr(plane, interruption, False)
        setattr(plane, interruption, True)
    assert window.pointer_capture_component is None
    assert plane._drag_position is None and not plane._drag_fine
    _send(window, MOVE, box.x, box.bottom)
    _send(window, UP, box.x, box.bottom)
    assert len(changes) == 2
    _send(window, DOWN, box.x, box.bottom)
    _send(window, MOVE, box.right, box.y)
    _send(window, UP, box.right, box.y)
    assert plane.channel_value("value") == plane.channel_value("saturation") == 1
    assert len(changes) == 4
