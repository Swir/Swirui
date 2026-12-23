"""Lighting preset selection should agree with the preview and preserve imported designs."""

import runpy
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import FUTURE_DARK, FUTURE_LIGHT, App, ButtonVariant, SurfaceStyle, ThemePackage
from swirui.platforms import NullPlatformBackend

EXAMPLE = Path(__file__).parents[1] / "examples" / "aurora_theme_editor.py"


@pytest.fixture
def open_editor():
    app = App(platform_backend=NullPlatformBackend())
    cls = runpy.run_path(str(EXAMPLE))["Aurora"]
    artwork = Mock(width=900, height=800)

    def open_package(default="dark", glow=0.74):
        neon = SurfaceStyle(
            kind="glass", glow_radius=64, glow_opacity=glow, border_width=2.5, border_opacity=0.95
        )
        satin = SurfaceStyle(
            kind="acrylic",
            glow_radius=12,
            glow_opacity=0.06,
            border_width=0.75,
            border_opacity=0.43,
        )
        themes = {
            "dark": replace(FUTURE_DARK, surface_style=neon),
            "light": replace(FUTURE_LIGHT, surface_style=satin),
        }
        source = ThemePackage.loads(ThemePackage("Światła", themes, default).dumps())
        editor = cls(app, app.renderer, source, artwork=artwork)
        editor.lighting_button.emit("click")
        return editor, source

    try:
        yield open_package
    finally:
        app.stop()


@pytest.mark.parametrize(("default", "name"), [("dark", "Neon"), ("light", "Satyna")])
def test_reselecting_active_preset_does_not_replace_the_other_variant(open_editor, default, name):
    editor, source = open_editor(default)
    assert editor.separate.checked
    editor.separate.toggle()
    button = editor.presets[name]
    assert button.variant == ButtonVariant.PRIMARY and button.accessible_description == "Wybrano"
    button.emit("click")
    assert editor.card.theme == source.default
    assert editor.package() == source

    # A genuinely different selection should still apply to both designs.
    editor.presets["Łuna"].emit("click")
    for key, theme in editor.package().themes.items():
        assert theme.surface_style.glow_radius == 38
        assert theme.surface_style.kind == source.themes[key].surface_style.kind


@pytest.mark.parametrize(
    ("glow", "label", "selected"),
    [(0.7400000000000001, "74%", True), (0.74000000002, "≈74%", False), (0.741, "≈74%", False)],
)
def test_imported_preset_uses_the_same_tolerance_as_its_label(open_editor, glow, label, selected):
    editor, source = open_editor(glow=glow)
    neon = editor.presets["Neon"]

    def check_dark():
        assert editor.light_rows["glow_opacity"][1].text == label
        assert (neon.variant == ButtonVariant.PRIMARY) == selected
        assert neon.accessible_description == ("Wybrano" if selected else "Nie wybrano")
        assert editor.card.theme == source.default and editor.package() == source

    check_dark()
    editor.light.toggle()
    assert editor.presets["Satyna"].accessible_description == "Wybrano"
    assert neon.accessible_description == "Nie wybrano"
    editor.light.toggle()
    check_dark()
    neon.emit("click")
    assert neon.accessible_description == "Wybrano"
    assert editor.package().default.surface_style.glow_opacity == (glow if selected else 0.74)
    editor.reset.emit("click")
    check_dark()
