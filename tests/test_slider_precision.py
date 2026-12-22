"""Check fine drags through the window's logical pointer routing."""

import pytest

from swirui import RangeSlider, Slider, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect

DOWN = PlatformEventKind.POINTER_DOWN
MOVE = PlatformEventKind.POINTER_MOVE
UP = PlatformEventKind.POINTER_UP
BOX = Rect(20, 20, 218, 40)  # The track spans 29..229, two logical pixels per unit.


def _send(window, kind, x, *, shift=False):
    window._apply_platform_event(PlatformEvent(
        kind, NativeWindowHandle(1), x=x * window.scale, y=40 * window.scale,
        button=None if kind == MOVE else PointerButton.LEFT, shift=shift,
    ))


@pytest.mark.parametrize("thumb", ["value", "lower_value", "upper_value"])
def test_switching_speed_preserves_the_grab_offset_and_thumb(thumb):
    slider = Slider(bounds=BOX, value=25) if thumb == "value" else RangeSlider(bounds=BOX)
    window = Window(width=400, height=100)
    mount(window, slider)
    window._set_scale(1.5)
    changes = []
    slider.on("changed", lambda _: changes.append(getattr(slider, thumb)))
    start = getattr(slider, thumb)
    x = 29 + 2 * start + 6
    _send(window, DOWN, x)
    _send(window, MOVE, x + 20)
    _send(window, MOVE, x + 120, shift=True)
    _send(window, MOVE, x + 120)
    _send(window, UP, x + 102)
    assert changes == [start + 10, start + 15, start + 6]
    assert window.pointer_capture_component is None
    if isinstance(slider, RangeSlider):
        assert slider.active_thumb == thumb.removesuffix("_value")


@pytest.mark.parametrize("control", [Slider, RangeSlider])
def test_shift_track_press_is_absolute_then_small_moves_accumulate(control):
    slider = control(bounds=BOX)
    window = Window(width=400, height=100)
    mount(window, slider)
    changes = []
    slider.on("changed", lambda _: changes.append(
        slider.value if isinstance(slider, Slider) else slider.upper_value))
    _send(window, DOWN, 149, shift=True)
    assert changes == [60]
    for x in range(150, 190):
        _send(window, MOVE, x, shift=True)
    _send(window, UP, 189)
    assert changes == [60, 61, 62]


def test_fine_release_uses_the_last_partial_decimal_step():
    # 220 px of travel over 1.1 units. The last tick spans just 0.1 units.
    slider = Slider(bounds=Rect(20, 20, 238, 40), minimum=-.5, maximum=.6, step=.25, value=.5)
    window = Window(width=280, height=100)
    mount(window, slider)
    _send(window, DOWN, 229)
    _send(window, MOVE, 327, shift=True)
    assert slider.value == .5
    _send(window, UP, 330, shift=True)
    assert slider.value == slider.accessible_value == .6


@pytest.mark.parametrize("direction", [-1, 1])
def test_coincident_handles_reopen_and_capture_loss_clears_the_offset(direction):
    slider = RangeSlider(bounds=BOX, lower_value=50, upper_value=50)
    window = Window(width=320, height=100)
    mount(window, slider)
    _send(window, DOWN, 129)
    _send(window, MOVE, 129 + direction * 60, shift=True)
    expected = (47, 50) if direction < 0 else (50, 53)
    assert (slider.lower_value, slider.upper_value) == expected
    window.release_pointer_capture(slider)
    _send(window, UP, 129)
    assert (slider.lower_value, slider.upper_value) == expected
    _send(window, DOWN, 129)
    _send(window, UP, 129 - direction * 20)
    assert (slider.lower_value, slider.upper_value) == (
        (47, 60) if direction < 0 else (40, 53)
    )
