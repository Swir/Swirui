"""Vertical faders increase upwards in both the rendered scene and window input."""

import pytest

from swirui import RangeSlider, Slider, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import LinearGradient, Rect

BOX = Rect(20, 20, 44, 218)  # Flat handle travels from y=229 to y=29.
DOWN = PlatformEventKind.POINTER_DOWN
MOVE = PlatformEventKind.POINTER_MOVE
UP = PlatformEventKind.POINTER_UP


def _mount(slider):
    window = Window(width=100, height=300)
    mount(window, slider)
    window._set_scale(1.5)
    return window


def _send(window, kind, y, *, shift=False):
    window._apply_platform_event(PlatformEvent(
        kind, NativeWindowHandle(1), x=42 * window.scale, y=y * window.scale,
        button=None if kind == MOVE else PointerButton.LEFT, shift=shift,
    ))


def _node(window, key):
    return next(node for node in window.scene.walk() if node.key == key)


@pytest.mark.parametrize("control", [Slider, RangeSlider])
def test_orientation_defaults_to_horizontal_and_rejects_invalid_axes(control):
    assert control(bounds=BOX).orientation == "horizontal"
    with pytest.raises(ValueError, match="orientation"):
        control(bounds=BOX, orientation="diagonal")


def test_switching_axes_during_drag_releases_capture_and_preserves_value():
    slider = Slider(key="v", bounds=BOX, orientation="vertical", value=25)
    window = _mount(slider)
    _send(window, DOWN, 179)
    assert window.pointer_capture_component is slider
    slider.orientation = "horizontal"
    assert window.pointer_capture_component is None
    assert _node(window, "v:track").bounds == Rect(29, 126, 26, 6)
    _send(window, UP, 30)
    assert slider.value == 25


def test_track_press_drag_and_fine_adjustment_keep_the_grab_offset():
    slider = Slider(key="v", bounds=BOX, orientation="vertical")
    window = _mount(slider)
    assert _node(window, "v:track").bounds == Rect(39, 29, 6, 200)
    _send(window, DOWN, 179)
    _send(window, UP, 179)
    assert slider.value == 25
    assert _node(window, "v:fill").bounds == Rect(39, 179, 6, 50)
    _send(window, DOWN, 185)
    _send(window, MOVE, 145)
    assert slider.value == 45
    _send(window, UP, 45, shift=True)
    assert slider.value == slider.accessible_value == 50
    assert window.pointer_capture_component is None


@pytest.mark.parametrize("y,expected", [(79, (50, 75)), (179, (25, 50))])
def test_coincident_handles_open_in_drag_direction(y, expected):
    slider = RangeSlider(key="r", bounds=BOX, orientation="vertical", lower_value=50,
                         upper_value=50)
    window = _mount(slider)
    _send(window, DOWN, 129)
    _send(window, UP, y)
    assert (slider.lower_value, slider.upper_value) == expected
    assert _node(window, "r:fill").bounds == Rect(39, min(y, 129), 6, 50)


def test_range_hover_follows_y_without_switching_the_keyboard_thumb():
    slider = RangeSlider(key="r", bounds=BOX, orientation="vertical",
                         value_tip=lambda value: f"{value:g}")
    window = _mount(slider)
    window.focus_component(slider)
    for y, name in [(70, "upper"), (195, "lower")]:
        _send(window, MOVE, y)
        assert _node(window, f"r:{name}:tip").bounds.y == BOX.y
        assert slider.active_thumb == "lower"


@pytest.mark.parametrize("interval", [False, True])
def test_glass_samples_the_full_bottom_to_top_ramp(interval):
    ramp = LinearGradient.from_srgb_hex("#FD2345", "#1AFD90", angle=270)
    options = dict(key="v", bounds=BOX, orientation="vertical", glass_thumb=True,
                   fill_gradient=ramp, minimum=-20, maximum=20)
    if interval:
        slider = RangeSlider(lower_value=-10, upper_value=5, **options)
        samples = [("v:lower:lens", .25), ("v:upper:lens", .625)]
    else:
        slider = Slider(value=5, **options)
        samples = [("v:lens", .625)]
    window = _mount(slider)
    assert _node(window, "v:fill").children[0].bounds == Rect(39, 33, 6, 192)
    for key, ratio in samples:
        lens = _node(window, key)
        assert lens.bounds.x + lens.bounds.width / 2 == 42
        assert lens.bounds.y + lens.bounds.height / 2 == 33 + 192 * (1 - ratio)
        assert lens.children[0].gradient.color_at(.45) == ramp.color_at(ratio)


def test_glass_thumb_keyboard_steps_and_endpoints_clear_the_tip():
    slider = Slider(key="v", bounds=BOX, orientation="vertical", step=5, glass_thumb=True,
                    value_tip=lambda value: f"{value:g}")
    window = _mount(slider)
    start = _node(window, "v:thumb").bounds
    assert start == Rect(29, 212, 26, 26)
    window.focus_component(slider)
    assert _node(window, "v:focus").bounds == start
    for code, value in [(0x26, 5), (0x28, 0), (0x23, 100), (0x24, 0)]:
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=code,
        ))
        assert slider.value == value
        if value == 100:
            assert _node(window, "v:tip").bounds.bottom <= _node(window, "v:focus").bounds.y
