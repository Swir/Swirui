"""Editing one packaged theme must not revalidate every variant during a drag."""

from dataclasses import FrozenInstanceError, replace
from unittest.mock import patch

import pytest

import swirui.theme_package as packages
from swirui import FUTURE_DARK, FUTURE_LIGHT, ButtonStyle, CardLighting, SurfaceStyle, ThemePackage


def test_edit_validates_one_theme_even_in_a_full_package():
    themes = {f"variant{i}": replace(FUTURE_DARK, control_radius=i) for i in range(32)}
    original = ThemePackage("Collection", themes, "variant0")
    candidate = replace(FUTURE_LIGHT, control_radius=18.75)
    with patch.object(packages, "_parse_theme", wraps=packages._parse_theme) as parse:
        edited = original.with_variant("variant12", candidate)
    parse.assert_called_once()
    assert tuple(edited.themes) == tuple(themes)
    assert edited.default is original.default
    assert edited.themes["variant12"] is candidate
    for key, value in themes.items():
        assert original.themes[key] is value
        if key != "variant12":
            assert edited.themes[key] is value
    with pytest.raises(TypeError):
        edited.themes["variant12"] = FUTURE_DARK
    with pytest.raises(FrozenInstanceError):
        edited.default_theme = "variant12"


def test_edit_default_preserves_tokens_metadata_and_deterministic_export():
    original = ThemePackage(
        "Noc i dzień", {"day": FUTURE_LIGHT, "night": FUTURE_DARK}, "night",
        author="Świr", version="2.4.1", description="Two variants.\nOne project.",
    )
    candidate = replace(
        original.default, palette=replace(original.default.palette, accent="#4FA5D7CC"),
        font_family="Arial", monospace_family="Consolas", control_radius=13.5,
        motion_duration=.23, reduced_motion=True,
        surface_style=SurfaceStyle(kind="glass", reflection=.4),
        button_style=ButtonStyle(("#3311FF", "#22C8EE", "#FFAADC"), (0, .37, 1), -31.5, .6),
        card_lighting=CardLighting(profile="bloom", angle=277.5),
    )
    edited = original.with_variant("night", candidate)
    expected = replace(original, themes={"day": FUTURE_LIGHT, "night": candidate})
    assert edited.default is candidate and edited == expected
    assert edited.dumps() == expected.dumps()
    assert ThemePackage.loads(edited.dumps()) == expected
    assert edited.with_variant("night", FUTURE_DARK).dumps() == original.dumps()


def test_unknown_key_does_not_create_a_new_variant():
    original = ThemePackage("Night", {"night": FUTURE_DARK}, "night")
    with pytest.raises(KeyError):
        original.with_variant("day", FUTURE_LIGHT)
    assert tuple(original.themes) == ("night",)


@pytest.mark.parametrize("token", [
    {"control_radius": True}, {"motion_duration": False}, {"reduced_motion": 0},
])
def test_equal_but_invalid_candidate_cannot_bypass_package_validation(token):
    theme = replace(FUTURE_DARK, control_radius=1, motion_duration=0)
    original = ThemePackage("Night", {"night": theme}, "night")
    candidate = replace(theme, **token)
    assert candidate == theme
    with pytest.raises(ValueError):
        original.with_variant("night", candidate)
    assert original.default is theme


@pytest.mark.parametrize("candidate", [
    object(), replace(FUTURE_LIGHT, font_family="A" * 257),
    replace(FUTURE_LIGHT, palette=replace(FUTURE_LIGHT.palette, accent="AA33FF")),
])
def test_invalid_candidate_preserves_original(candidate):
    original = ThemePackage("Night", {"night": FUTURE_DARK}, "night")
    with pytest.raises(ValueError):
        original.with_variant("night", candidate)
    assert original.default is FUTURE_DARK
