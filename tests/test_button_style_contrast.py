"""Contrasting opaque gradients should survive an sRGB theme round trip."""

import math

import pytest

from swirui import ButtonStyle
from swirui.rendering import Color
from swirui.rendering.geometry import linear_contrast_ratio


def _contrast(style):
    return max(min(linear_contrast_ratio(ink, stop.color) for stop in style.gradient.stops)
               for ink in (Color(0, 0, 0), Color(1, 1, 1)))


@pytest.mark.parametrize("colors", [
    ("#88aaff", "#FFFFFFff"),
    ("#000000", "#351437"),
    ("#757575", "#767676"),
])
def test_readable_styles_are_returned_unchanged(colors):
    style = ButtonStyle(colors)
    assert style.with_text_contrast() is style


def test_lift_only_failing_interior_stop_with_rounding_and_alpha_preserved():
    style = ButtonStyle(("#ffFeDd", "#000000FF", "#ffFFFFff"), (0, .23, 1), -42.5, .73)
    adjusted = style.with_text_contrast()
    assert adjusted == ButtonStyle(("#ffFeDd", "#757575FF", "#ffFFFFff"),
                                   style.offsets, style.angle, style.gloss)
    assert style.colors[1] == "#000000FF"
    assert _contrast(adjusted) >= 4.5
    assert adjusted.with_text_contrast() is adjusted


def test_a_deep_green_keeps_its_saturation_when_brightened():
    style = ButtonStyle(("#FFFFFF", "#003300", "#E7FFDA"))
    adjusted = style.with_text_contrast()
    assert _contrast(adjusted) >= 4.5
    green = adjusted.gradient.stops[1].color
    assert green.g > .2 and green.r == green.b == 0


def test_darkening_can_change_less_of_the_palette_than_lifting():
    style = ButtonStyle(("#000000", "#ffffffFf", "#000000"))
    assert style.with_text_contrast().colors == ("#000000", "#767676Ff", "#000000")


@pytest.mark.parametrize("minimum", [1, 4.5, 7, 9.875, math.nextafter(21, 0), 21])
def test_all_encoded_stops_contrast_against_one_ink(minimum):
    style = ButtonStyle(tuple(f"#{i * 527001:06x}" for i in range(32)))
    adjusted = style.with_text_contrast(minimum)
    assert _contrast(adjusted) >= minimum
    assert adjusted.with_text_contrast(minimum) is adjusted
    assert style.with_text_contrast(minimum) == adjusted


def test_extreme_contrast_breaks_ties_in_favor_of_black_text():
    for colors in (("#000000", "#FFFFFF"), ("#FFFFFF", "#000000")):
        assert ButtonStyle(colors).with_text_contrast(21).colors == ("#FFFFFF", "#FFFFFF")


@pytest.mark.parametrize("colors", [(), ("#FFFFFF", "#000000FE"), ("#00000000", "#FF0000")])
def test_unknown_backdrops_are_rejected_even_for_the_smallest_ratio(colors):
    with pytest.raises(ValueError, match="opaque"):
        ButtonStyle(colors).with_text_contrast(1)


@pytest.mark.parametrize("minimum", [0.99, 21.01, math.nan, math.inf, -math.inf, 10 ** 500])
def test_rejects_invalid_contrast_ratios(minimum):
    with pytest.raises(ValueError, match="minimum"):
        ButtonStyle(("#000000", "#FFFFFF")).with_text_contrast(minimum)


@pytest.mark.parametrize("minimum", [True, False, "4.5", None])
def test_does_not_coerce_non_numeric_values(minimum):
    with pytest.raises(TypeError, match="minimum"):
        ButtonStyle(("#000000", "#FFFFFF")).with_text_contrast(minimum)
