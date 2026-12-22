"""Versioned storage for reusable card lighting without changing earlier themes."""

import json
from dataclasses import replace

import pytest

import swirui as ui


def _package(theme):
    return ui.ThemePackage("Studio", {"main": theme}, "main")


def test_v5_keeps_disabled_lights_and_unrelated_variants_in_both_orders(tmp_path):
    button = ui.ButtonStyle(colors=("#1C88D9", "#44FAE4"), gloss=.83)
    style = ui.SurfaceStyle(kind="glass", reflection=.79, depth_layers=2)
    light = ui.CardLighting(
        glow_color="#Bb7af9", shadow_color="#ffd589", profile="bloom",
        radius=151.5, intensity=.275, offset=28.25, angle=359.8,
    )
    day = replace(ui.FUTURE_LIGHT, button_style=button)
    night = replace(ui.FUTURE_DARK, card_lighting=light, button_style=button, surface_style=style)
    off = replace(day, card_lighting=replace(light, enabled=False))
    variants = {"day": day, "night": night, "off": off, "plain": ui.FUTURE_LIGHT}
    for themes in (variants, dict(reversed(variants.items()))):
        package = ui.ThemePackage("Światło", themes, "night", version="1.2", author="Studio")
        path = tmp_path / "światło.swirui-theme.json"
        package.save(path)
        restored = ui.ThemePackage.load(path)
        assert restored == package
        assert restored.dumps() == path.read_text(encoding="utf-8")
        assert restored.default.with_accent("#42E3CC").card_lighting == light
        assert restored.themes["off"].card_lighting.effects() == (None, None)
        doc = json.loads(restored.dumps())
        assert doc["format_version"] == 5
        data = doc["themes"]
        assert data["day"]["card_lighting"] is None
        assert data["plain"]["card_lighting"] is None
        assert data["night"]["card_lighting"] == {
            "glow_color": "#Bb7af9", "shadow_color": "#ffd589", "profile": "bloom",
            "radius": 151.5, "intensity": .275, "offset": 28.25, "angle": 359.8, "enabled": True,
        }


@pytest.mark.parametrize(("version", "theme"), [
    (1, ui.FUTURE_DARK),
    (2, replace(ui.FUTURE_DARK, surface_style=ui.SurfaceStyle())),
    (3, replace(ui.FUTURE_DARK, surface_style=ui.SurfaceStyle(kind="glass", reflection=.1))),
    (4, replace(ui.FUTURE_DARK, button_style=ui.ButtonStyle(gloss=.35))),
])
def test_legacy_format_is_unchanged_after_removing_lighting(version, theme):
    legacy = _package(theme).dumps()
    old = json.loads(legacy)
    assert old["format_version"] == version and "card_lighting" not in old["themes"]["main"]
    old["themes"]["main"]["card_lighting"] = None
    with pytest.raises(ValueError, match="exactly"):
        ui.ThemePackage.loads(json.dumps(old))

    disabled = replace(theme, card_lighting=ui.CardLighting(enabled=False))
    new = json.loads(_package(disabled).dumps())
    assert new["format_version"] == 5
    del new["themes"]["main"]["card_lighting"]
    with pytest.raises(ValueError, match="exactly"):
        ui.ThemePackage.loads(json.dumps(new))
    new["themes"]["main"]["card_lighting"] = None
    assert ui.ThemePackage.loads(json.dumps(new)).dumps() == legacy


def test_theme_rejects_raw_lighting_dict_and_requires_complete_json_tokens():
    with pytest.raises(TypeError, match="CardLighting"):
        ui.Theme(card_lighting={})
    doc = json.loads(_package(ui.Theme(card_lighting=ui.CardLighting())).dumps())
    theme = doc["themes"]["main"]
    tokens = theme["card_lighting"]
    for field in tokens:
        theme["card_lighting"] = {k: v for k, v in tokens.items() if k != field}
        with pytest.raises(ValueError, match="CardLighting"):
            ui.ThemePackage.loads(json.dumps(doc))
    for value in (False, 0, "off", [], {**tokens, "script": "custom.py"}):
        theme["card_lighting"] = value
        with pytest.raises(ValueError, match="CardLighting"):
            ui.ThemePackage.loads(json.dumps(doc))


@pytest.mark.parametrize(("field", "bad"), [
    ("profile", ["bloom"]), ("profile", "ambient"), ("glow_color", "#10102000"),
    ("shadow_color", "112233"), ("glow_color", 0), ("radius", False), ("radius", 193),
    ("intensity", "0.6"), ("intensity", 1.2), ("offset", -1), ("offset", 10**400),
    ("angle", 360), ("enabled", 0), ("enabled", "false"),
])
def test_invalid_lighting_in_non_default_variant_rejects_whole_package(field, bad):
    lit = ui.Theme(card_lighting=ui.CardLighting())
    package = ui.ThemePackage("Studio", {"main": ui.FUTURE_DARK, "other": lit}, "main")
    doc = json.loads(package.dumps())
    doc["themes"]["other"]["card_lighting"][field] = bad
    with pytest.raises(ValueError):
        ui.ThemePackage.loads(json.dumps(doc))
