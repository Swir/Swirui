"""Captured color drags should recompile only when the display changes."""

import pytest

import swirui as ui
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Color, Point, Rect

DOWN = PlatformEventKind.POINTER_DOWN
MOVE = PlatformEventKind.POINTER_MOVE
UP = PlatformEventKind.POINTER_UP


def _mount():
    window = ui.Window(width=520, height=400)
    plane = ui.ColorPlane(
        key="ink", bounds=Rect(24, 24, 420, 234), value=Color.from_hex("#80408080"),
        drag_preview=True, stacked=True,
    )
    runtime = ui.mount(window, plane)
    changes = []
    plane.on("color_changed", changes.append)
    return window, plane, runtime, changes


def _send(window, kind, x, y, *, shift=False):
    window._apply_platform_event(PlatformEvent(
        kind, NativeWindowHandle(1), x=x * window.scale, y=y * window.scale, shift=shift,
        button=None if kind == MOVE else PointerButton.LEFT,
    ))


def _preview(window, part):
    key = f"ink:drag-preview:{part}"
    return next(node for node in window.scene.walk() if node.key == key)


@pytest.mark.parametrize("channel", ["saturation", "hue", "alpha"])
def test_capture_outside_a_clamped_track_stays_live_without_rebuilding(channel):
    window, plane, runtime, changes = _mount()
    window._set_scale(1.5)
    track = plane.track_bounds(channel)
    x, y = track.x + 48, track.y + track.height / 2
    _send(window, DOWN, x, y)
    _send(window, MOVE, -8, -8)
    assert plane.channel_value(channel) == 0
    changes.clear()
    generation = runtime.generation
    for i in range(1, 121):
        _send(window, MOVE, -8 - i, -8 - i)
    assert runtime.generation == generation
    assert not changes and window.pointer_capture_component is plane
    _send(window, MOVE, x, y)
    assert runtime.generation == generation + 1
    assert len(changes) == 1 and plane.channel_value(channel) > 0
    _send(window, UP, x, y)
    assert window.pointer_capture_component is None


def test_shift_after_clamping_grabs_the_last_sample_without_a_jump():
    window, plane, runtime, changes = _mount()
    box = plane.plane_bounds()
    _send(window, DOWN, box.x + 54, box.y + 24)
    _send(window, MOVE, -12, -12)
    generation = runtime.generation
    edge = _preview(window, "edge").fill
    changes.clear()
    _send(window, MOVE, -120, -100)
    assert runtime.generation == generation
    _send(window, MOVE, -120, -100, shift=True)
    assert not changes and runtime.generation == generation + 1
    assert _preview(window, "edge").fill != edge
    _send(window, MOVE, -80, -80, shift=True)
    assert plane.channel_value("saturation") == pytest.approx(4 / box.width)
    assert plane.channel_value("value") == pytest.approx(1 - 2 / box.height)
    assert len(changes) == 1
    _send(window, UP, -80, -80, shift=True)


def test_pointer_can_move_the_preview_without_changing_the_hue():
    window, plane, runtime, changes = _mount()
    track = plane.track_bounds("hue")
    x, y = track.x + track.width / 2, track.y + track.height / 2
    _send(window, DOWN, x, y)
    original = _preview(window, "surface").bounds
    changes.clear()
    generation = runtime.generation
    _send(window, MOVE, x, y + 20)
    assert runtime.generation == generation
    pointer = Point(x, original.y + 15)
    assert original.contains(pointer)
    _send(window, MOVE, x, pointer.y)
    assert runtime.generation == generation + 1
    assert not _preview(window, "surface").bounds.contains(pointer)
    _send(window, MOVE, x, y)
    assert runtime.generation == generation + 2 and not changes
    assert _preview(window, "surface").bounds == original
    _send(window, UP, x, y)


@pytest.mark.parametrize("color", ["#408040FF", "#000000FF"])
def test_moving_a_channel_places_the_preview_only_during_paint(monkeypatch, color):
    window, plane, runtime, changes = _mount()
    plane.set_hex(color)
    track = plane.track_bounds("hue")
    x, y = track.x + 40, track.y + track.height / 2
    _send(window, DOWN, x, y)
    before = _preview(window, "channels").text
    generation = runtime.generation
    placements = []
    locate = plane._preview_bounds

    def count(*args):
        placements.append(locate(*args))
        return placements[-1]

    monkeypatch.setattr(plane, "_preview_bounds", count)
    changes.clear()
    _send(window, MOVE, x + 60, y)
    assert runtime.generation == generation + 1
    assert placements == [_preview(window, "surface").bounds]
    assert _preview(window, "channels").text != before
    # For black, the hue changes even though no new RGB value is published.
    assert len(changes) == (0 if color == "#000000FF" else 1)
    _send(window, UP, x + 60, y)
