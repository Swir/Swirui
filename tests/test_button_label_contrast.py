"""Contrast follows the part of an opaque gradient covered by the button label."""

import pytest

from swirui import Button, IconButton
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Color, LinearGradient, Point, Rect, SceneNodeKind
from swirui.rendering.geometry import linear_contrast_ratio

BOX = Rect(19, 27, 300, 84)
BLACK, WHITE = Color(0, 0, 0), Color(1, 1, 1)
DARK = Color.from_srgb_hex("#341061")
RAMP = LinearGradient.from_srgb_hex(
    "#895CFF", "#341061", "#341061", "#FEFFB0", offsets=(0, .30, .70, 1),
)


def _ink(button):
    return next(n.fill for n in button.build_scene_node().children if n.kind is SceneNodeKind.TEXT)


def test_center_uses_the_dark_plateau_and_tracks_alignment_size_and_text():
    button = Button("Go", bounds=BOX, fill_gradient=RAMP, text_align="center")
    assert _ink(button) == WHITE
    assert button.gradient_label_contrast == pytest.approx(linear_contrast_ratio(WHITE, DARK))
    with pytest.raises(AttributeError):
        button.gradient_label_contrast = 3
    button.text_align = "right"
    assert _ink(button) == BLACK and button.gradient_label_contrast > 10
    button.text_align = "left"
    assert _ink(button) == WHITE and button.gradient_label_contrast < 6
    button.text_align = "center"
    button.text = "Confirm"
    assert button.gradient_label_contrast > 14
    button.bounds = Rect(19, 27, 84, 48)
    assert button.gradient_label_contrast < 3
    button.text = "+"
    assert button.gradient_label_contrast > 14


def test_icon_and_non_horizontal_axes_use_their_own_label_footprints():
    icon = IconButton("+", bounds=Rect(0, 0, 80, 48), accessible_name="Add", fill_gradient=RAMP)
    assert _ink(icon) == WHITE and icon.gradient_label_contrast > 14
    button = Button("Go", bounds=BOX, text_align="right")
    for angle, ink in ((0, BLACK), (45, WHITE), (90, WHITE), (180, WHITE)):
        button.fill_gradient = LinearGradient.from_srgb_hex(
            "#895CFF", "#341061", "#341061", "#FEFFB0", offsets=(0, .30, .70, 1), angle=angle,
        )
        assert _ink(button) == ink
        if angle == 90:
            assert button.gradient_label_contrast > 14


def test_narrow_interior_stop_is_not_missed_by_sampling_the_center_and_edges():
    ramp = LinearGradient.from_srgb_hex(
        "#BBBBBB", "#BBBBBB", "#000000", "#BBBBBB", "#BBBBBB",
        offsets=(0, .5142, .5143, .5144, 1),
    )
    button = Button("Go", bounds=BOX, text_align="center", fill_gradient=ramp)
    assert _ink(button) == WHITE
    expected = linear_contrast_ratio(WHITE, ramp.color_at(0))
    assert button.gradient_label_contrast == pytest.approx(expected)


@pytest.mark.parametrize(("middle", "ink"), [("#707070", WHITE), ("#7C7C7C", BLACK)])
def test_focus_and_interaction_keep_the_idle_estimate_and_limit_the_actual_tint(middle, ink):
    ramp = LinearGradient.from_srgb_hex(
        "#000000", middle, middle, "#FFFFFF", offsets=(0, .3, .7, 1),
    )
    button = Button("Go", bounds=BOX, text_align="center", fill_gradient=ramp)
    idle = linear_contrast_ratio(ink, ramp.color_at(.5))
    assert button.gradient_label_contrast == pytest.approx(idle)
    button.emit("focus_gained")
    assert button.focused and button.gradient_label_contrast == pytest.approx(idle)
    button.emit("pointer_enter")
    assert button.hovered and _ink(button) == ink
    if ink == BLACK:
        button.emit("key_down", event=PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x20,
        ))
        assert button.pressed and _ink(button) == ink
    assert button.gradient_label_contrast == pytest.approx(idle)
    face_color = next(
        n.fill for n in button.build_scene_node().walk()
        if n.path and n.path.contains(Point(n.bounds.width / 2, n.bounds.height / 2))
    )
    assert linear_contrast_ratio(ink, face_color) == pytest.approx(4.5)


def test_no_automatic_estimate_for_explicit_ink_or_unknown_backdrop():
    custom = Color.from_srgb_hex("#76F4FF")
    button = Button("Go", bounds=BOX, fill_gradient=RAMP, foreground=custom)
    assert _ink(button) == custom and button.gradient_label_contrast is None
    button = Button("Go", bounds=BOX, text_align="center")
    assert button.gradient_label_contrast is None
    button.fill_gradient = LinearGradient.from_srgb_hex("#000000", "#FFFFFF80")
    assert button.gradient_label_contrast is None
