"""Route real window events to the displayed rail, including during capture."""

from math import pi

import pytest

from swirui import ButtonStyle, GradientEditor, RangeSlider, ScrollView, Slider, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Point, Rect

DOWN = PlatformEventKind.POINTER_DOWN
MOVE = PlatformEventKind.POINTER_MOVE
UP = PlatformEventKind.POINTER_UP
BOX = Rect(87, 180, 226, 40)  # Glass rail from (100, 200) to (300, 200).


def _pointer(window, kind, x, y, *, shift=False):
    window._apply_platform_event(
        PlatformEvent(
            kind,
            NativeWindowHandle(1),
            x=x * window.scale,
            y=y * window.scale,
            button=None if kind == MOVE else PointerButton.LEFT,
            shift=shift,
        )
    )


@pytest.mark.parametrize("interval", [False, True])
def test_offset_scaled_glass_thumb_preserves_grab_and_fine_drag_outside(interval):
    window = Window(width=520, height=400)
    slider = (
        RangeSlider(bounds=BOX, glass_thumb=True)
        if interval
        else Slider(bounds=BOX, glass_thumb=True, value=25)
    )
    slider.visual_scale = 1.5
    slider.visual_offset = Point(40, -10)
    mount(window, slider)
    window._set_scale(1.5)
    changes = []
    slider.on("changed", lambda _: changes.append(slider.lower_value if interval else slider.value))
    # The displayed rail spans x=90..390. Grab 9 DIPs right of the 25% thumb.
    _pointer(window, DOWN, 174, 190)
    assert window.pointer_capture_component is slider and not changes
    _pointer(window, MOVE, 204, 20)
    _pointer(window, MOVE, 354, 20, shift=True)
    _pointer(window, UP, 369, 20)
    assert changes == [35, 40, 45]
    assert window.pointer_capture_component is None
    if interval:
        assert slider.active_thumb == "lower" and slider.upper_value == 75


def test_vertical_track_click_and_release_follow_height():
    window = Window(width=400, height=400)
    slider = Slider(bounds=BOX, glass_thumb=True)
    slider.visual_rotation = -pi / 2
    mount(window, slider)
    _pointer(window, DOWN, 200, 140)
    assert slider.value == 80
    _pointer(window, UP, 200, 280)
    assert slider.value == 10 and window.pointer_capture_component is None


def test_vertical_range_tip_tracks_pointer_without_moving_keyboard_focus():
    window = Window(width=400, height=400)
    slider = RangeSlider(
        bounds=Rect(87, 167, 226, 66), glass_thumb=True, value_tip=lambda v: f"{v:g}%"
    )
    slider.visual_rotation = -pi / 2
    mount(window, slider)
    window.focus_component(slider)
    # The reserved tip row moves the rail 13 DIPs right of the rotation center.
    for y, text in ((250, "25%"), (150, "75%"), (250, "25%")):
        _pointer(window, MOVE, 213, y)
        tips = [n.text for n in window.scene.walk() if n.key.endswith(":tip:text")]
        assert tips == [text] and slider.active_thumb == "lower"


def test_translated_editor_swatch_selects_the_visible_stop_without_moving_it():
    window = Window(width=600, height=240)
    style = ButtonStyle(("#111111", "#777777", "#FFFFFF"))
    editor = GradientEditor(style, bounds=Rect(10, 20, 300, 100), show_swatches=True)
    editor.visual_offset = Point(150, 60)
    mount(window, editor)
    _pointer(window, DOWN, 310, 165)
    _pointer(window, UP, 310, 165)
    assert editor.selected_index == 1 and editor.value == style


def test_noninvertible_scale_still_finishes_capture_without_editing():
    window = Window(width=500, height=400)
    slider = Slider(bounds=BOX, glass_thumb=True, value=25)
    mount(window, slider)
    _pointer(window, DOWN, 150, 200)
    assert window.pointer_capture_component is slider
    slider.visual_scale = 0
    _pointer(window, MOVE, 230, 200)
    _pointer(window, UP, 300, 200)
    assert slider.value == 25 and window.pointer_capture_component is None


def test_slider_and_scrolled_parent_each_invert_their_own_transform_once():
    window = Window(width=520, height=410)
    view = ScrollView(
        bounds=Rect(60, 40, 360, 320),
        content_width=440,
        content_height=400,
        scroll_x=20,
        scroll_y=40,
    )
    view.visual_scale = 0.8
    view.visual_offset = Point(20, -15)
    view.visual_rotation = pi / 2
    slider = RangeSlider(bounds=BOX, glass_thumb=True)
    slider.visual_scale = 1.25
    slider.visual_offset = Point(-20, 10)
    slider.visual_rotation = -pi / 2
    view.add(slider)
    mount(window, view)
    # The two rotations and scales cancel, leaving the rail centered at (252, 169).
    _pointer(window, DOWN, 302, 169)
    assert window.pointer_capture_component is slider and slider.active_thumb == "upper"
    assert slider.upper_value == 75
    _pointer(window, UP, 332, 169)
    assert (slider.lower_value, slider.upper_value) == (25, 90)
