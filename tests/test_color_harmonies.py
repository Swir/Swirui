"""Color harmonies sample encoded HSV without editing the current selection."""

import colorsys

import pytest

from swirui import ColorPicker, ColorPlane, ColorWheel
from swirui.rendering import Color, Rect

BOX = Rect(20, 20, 320, 400)
RED = Color(0.8, 0.2, 0.2, 0.375)


@pytest.mark.parametrize(
    "scheme,expected",
    [
        ("analogous", [(0.8, 0.2, 0.5), (0.8, 0.5, 0.2)]),
        ("triadic", [(0.2, 0.2, 0.8), (0.2, 0.8, 0.2)]),
        ("split-complementary", [(0.2, 0.5, 0.8), (0.2, 0.8, 0.5)]),
        ("complementary", [(0.2, 0.8, 0.8)]),
        ("square", [(0.5, 0.8, 0.2), (0.2, 0.8, 0.8), (0.5, 0.2, 0.8)]),
    ],
)
def test_ordered_harmonies_preserve_saturation_brightness_and_alpha(scheme, expected):
    wheel = ColorWheel(bounds=BOX, value=RED)
    colors = wheel.harmony_colors(scheme)
    assert isinstance(colors, tuple) and colors[0] == wheel.value
    for color, rgb in zip(colors[1:], expected, strict=True):
        assert (color.r, color.g, color.b, color.a) == pytest.approx((*rgb, RED.a))


@pytest.mark.parametrize("widget", [ColorPicker, ColorPlane, ColorWheel])
def test_default_triad_wraps_without_moving_or_notifying_the_picker(widget):
    picker = widget(bounds=BOX, value=RED)
    picker.set_channel_value("hue", 350 / 360)
    before = picker.value
    events = []
    picker.on("color_changed", events.append)
    picker.on("invalidated", events.append)
    colors = picker.harmony_colors()
    assert colors == picker.harmony_colors("triadic")
    for color, degrees in zip(colors, (350, 230, 110), strict=True):
        hue, _, _ = colorsys.rgb_to_hsv(color.r, color.g, color.b)
        assert hue * 360 == pytest.approx(degrees)
    with pytest.raises(ValueError):
        picker.harmony_colors("unknown")
    assert picker.value == before and not events


def test_visible_markers_match_the_scheme_and_yield_to_the_handle_near_gray():
    wheel = ColorWheel(bounds=BOX, value=RED, key="ink", harmony="complementary")
    b = wheel.wheel_bounds()
    r = b.width / 2

    def guides():
        return [node for node in wheel.build_scene_node()._retained_children()
                if ":harmony:" in node.key and node.key.endswith(":color")]

    opposite, = guides()
    assert opposite.bounds.x + opposite.bounds.width / 2 == pytest.approx(b.x + r)
    assert opposite.bounds.y + opposite.bounds.height / 2 == pytest.approx(b.y + r * 1.75)
    assert wheel.harmony_colors() == wheel.harmony_colors("complementary")
    wheel.harmony = "square"
    assert len(guides()) == 3
    with pytest.raises(ValueError, match="harmony"):
        wheel.harmony = "unknown"
    assert wheel.harmony == "square"
    wheel.set_channel_value("saturation", .01)
    assert not guides() and len(wheel.harmony_colors()) == 4
    wheel.harmony = None
    wheel.value = RED
    assert not guides()


def test_gray_keeps_all_slots_and_remembers_its_hue():
    picker = ColorPlane(bounds=BOX, value=RED)
    picker.set_channel_value("hue", 0.75)
    picker.set_channel_value("saturation", 0)
    assert picker.harmony_colors("square") == (picker.value,) * 4
    assert picker.channel_value("hue") == 0.75
