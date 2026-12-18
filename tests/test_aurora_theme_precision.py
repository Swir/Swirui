"""Round-trip themes authored in Python, including values between Aurora slider ticks."""

import runpy
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    App,
    SurfaceStyle,
    ThemePackage,
    build_accessibility_tree,
)
from swirui.platforms import NullPlatformBackend

EXAMPLE = Path(__file__).parents[1] / "examples" / "aurora_theme_editor.py"


@pytest.fixture
def open_editor():
    app = App(platform_backend=NullPlatformBackend())
    cls = runpy.run_path(str(EXAMPLE))["Aurora"]
    artwork = Mock(width=900, height=800)

    def open_package(package):
        source = ThemePackage.loads(package.dumps())
        assert source == package
        return cls(app, app.renderer, source, artwork=artwork)

    try:
        yield open_package
    finally:
        app.stop()


@pytest.mark.parametrize("default", ["dark", "light"])
def test_fractional_designs_survive_switch_edit_export_and_reset(open_editor, default):
    glass = SurfaceStyle(
        kind="glass",
        blur_radius=0.5,
        tint_opacity=0.325,
        depth_layers=8,
        depth_spacing=23.5,
        tilt_x=1.25,
        tilt_y=-9.8,
        elevation=63.5,
        glow_radius=55.2,
        glow_opacity=0.255555555555,
        border_opacity=0.827,
        border_width=0.375,
    )
    acrylic = replace(glass, kind="acrylic", tint_opacity=0.767, depth_spacing=0, grain_samples=96)
    dark = replace(FUTURE_DARK, control_radius=8.5, surface_style=glass)
    light = replace(FUTURE_LIGHT, control_radius=11.75, surface_style=acrylic)
    source = ThemePackage(
        "Półtony", {"dark": dark, "light": light, "extra": FUTURE_DARK}, default, author="Łukasz"
    )
    editor = open_editor(source)
    assert editor.separate.checked
    assert editor.card.theme == source.default
    editor.light.toggle()
    assert editor.card.theme == (light if default == "dark" else dark)
    editor.light.toggle()
    assert editor.package() == source

    editor.effects_button.emit("click")
    editor.effect_rows["tilt_y"][2].value = 14
    changed = replace(
        source.default, surface_style=replace(source.default.surface_style, tilt_y=14)
    )
    expected = replace(source, themes={**source.themes, default: changed})
    assert editor.card.theme == changed
    editor.light.toggle()
    editor.light.toggle()
    assert editor.package() == expected
    reopened = open_editor(editor.package())
    assert reopened.package() == expected
    assert reopened.card.theme == changed
    editor.reset.emit("click")
    assert editor.package() == source


def test_surface_limits_survive_an_unrelated_shared_edit(open_editor):
    style = SurfaceStyle(
        kind="acrylic",
        depth_layers=8,
        depth_spacing=24,
        elevation=64,
        tilt_x=-35,
        tilt_y=35,
        tint_opacity=0,
        glow_radius=64,
        blur_radius=64,
        grain_samples=0,
    )
    dark = replace(FUTURE_DARK, surface_style=style)
    light = replace(FUTURE_LIGHT, surface_style=replace(style, tint_opacity=1, depth_spacing=0))
    source = ThemePackage("Granice", {"dark": dark, "light": light}, "dark")
    editor = open_editor(source)
    assert editor.package() == source
    editor.separate.checked = False
    editor.motion.checked = False
    expected = {k: replace(theme, reduced_motion=True) for k, theme in source.themes.items()}
    assert ThemePackage.loads(editor.package().dumps()) == replace(source, themes=expected)


def test_nearby_tints_remain_independent_until_edited(open_editor):
    # Multiplying 0.827 by 100 and dividing back changes its binary floating-point value.
    glass = SurfaceStyle(kind="glass", tint_opacity=0.827)
    dark = replace(FUTURE_DARK, surface_style=glass)
    light = replace(FUTURE_LIGHT, surface_style=replace(glass, tint_opacity=0.83))
    source = ThemePackage("Mgła", {"dark": dark, "light": light}, "light")
    editor = open_editor(source)
    assert editor.separate.checked
    editor.light.toggle()
    assert editor.card.theme == dark
    editor.change(kind="solid")
    assert editor.tint.value == 100 and not editor.tint.enabled
    editor.change(kind="glass")
    assert editor.card.theme == dark
    editor.light.toggle()
    assert editor.package() == source
    editor.tint.value = 61
    edited = replace(light, surface_style=replace(light.surface_style, tint_opacity=0.61))
    expected = replace(source, themes={"dark": dark, "light": edited})
    assert open_editor(editor.package()).package() == expected


@pytest.mark.parametrize("material", ["glass", "acrylic"])
def test_zero_blur_is_valid_for_solid_and_never_used_for_a_translucent_card(open_editor, material):
    solid = SurfaceStyle(kind="solid", blur_radius=0, tint_opacity=0.325)
    dark = replace(FUTURE_DARK, surface_style=solid)
    light = replace(FUTURE_LIGHT, surface_style=SurfaceStyle(kind="glass", blur_radius=0.5))
    source = ThemePackage("Mat", {"dark": dark, "light": light}, "dark")
    editor = open_editor(source)
    assert editor.package() == source
    assert not editor.effect_rows["blur_radius"][2].enabled
    editor.light.toggle()
    editor.light.toggle()
    editor.motion.checked = False
    changed = replace(dark, reduced_motion=True)
    expected = replace(source, themes={"dark": changed, "light": light})
    assert open_editor(editor.package()).package() == expected
    editor.kinds[material].emit("click")
    style = editor.card.theme.surface_style
    assert style.kind == material and style.blur_radius > 0
    assert style.tint_opacity == solid.tint_opacity
    assert editor.package().themes["light"] == light
    editor.reset.emit("click")
    assert editor.package() == source


def test_single_line_display_preserves_imported_name_and_approximate_values(open_editor):
    style = SurfaceStyle(kind="glass", tint_opacity=0.827, blur_radius=0.5)
    dark = replace(FUTURE_DARK, control_radius=33.5, surface_style=style)
    light = replace(
        dark, control_radius=34, surface_style=replace(style, tint_opacity=0.83, blur_radius=1)
    )
    source = ThemePackage("  Noc\ni\u2028dzień ", {"dark": dark, "light": light}, "dark")
    editor = open_editor(source)
    assert editor.name.value == "Noc i dzień" and editor.package() == source

    rows = (editor.sliders[0], editor.sliders[2], editor.effect_rows["blur_radius"])
    assert [row[1].text for row in rows] == ["≈34 px", "≈83%", "≈1 px"]
    editor.light.toggle()
    assert [row[1].text for row in rows] == ["34 px", "83%", "1 px"]
    editor.light.toggle()
    editor.change(kind="solid")
    editor.change(kind="glass")
    assert [row[1].text for row in rows] == ["≈34 px", "≈83%", "≈1 px"]
    editor.name.value = "  Poranek  "
    assert editor.package() == replace(source, name="Poranek")


def test_slider_accessibility_tracks_precise_import_edit_and_history(open_editor):
    style = SurfaceStyle(kind="glass", tint_opacity=0.827, blur_radius=0.5)
    dark = replace(FUTURE_DARK, surface_style=style)
    light = replace(FUTURE_LIGHT, surface_style=replace(style, tint_opacity=0.83, blur_radius=1))
    source = ThemePackage("Mgła", {"dark": dark, "light": light}, "dark")
    editor = open_editor(source)

    def check(row, expected):
        _, label, slider, _ = row
        node = build_accessibility_tree(editor.root).find(slider.key)
        assert node is not None
        assert label.text == node.value_text == expected
        assert node.value == slider.value

    tint = editor.sliders[2]
    check(tint, "≈83%")
    editor.light.toggle()
    check(tint, "83%")
    editor.light.toggle()
    check(tint, "≈83%")
    editor.tint.value = 61
    check(tint, "61%")
    editor.undo_button.emit("click")
    check(tint, "≈83%")
    editor.redo_button.emit("click")
    check(tint, "61%")
    editor.effects_button.emit("click")
    blur = editor.effect_rows["blur_radius"]
    check(blur, "≈1 px")
    editor.light.toggle()
    check(blur, "1 px")
    editor.light.toggle()
    check(blur, "≈1 px")
