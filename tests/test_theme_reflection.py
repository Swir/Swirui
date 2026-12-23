"""Surface reflection is optional on the wire and continuous during transitions."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from swirui import FUTURE_DARK, FUTURE_LIGHT, SurfaceStyle, ThemePackage, ThemeTransition


def test_laguna_example_preserves_independent_glass_and_acrylic_reflections():
    sample = Path(__file__).parents[1] / "examples/themes/laguna.swirui-theme.json"
    package = ThemePackage.load(sample)
    assert package.default_theme == "dark"
    for name, kind, strength in (("dark", "glass", 0.9), ("light", "acrylic", 0.73)):
        style = package.themes[name].surface_style
        assert style.kind == kind and style.reflection == strength
    assert ThemePackage.loads(package.dumps()) == package


def _package(reflection):
    plain = replace(FUTURE_DARK, surface_style=SurfaceStyle(kind="glass"))
    lit = replace(FUTURE_LIGHT, surface_style=SurfaceStyle(kind="acrylic", reflection=reflection))
    return ThemePackage("Światło", {"plain": plain, "lit": lit, "basic": FUTURE_DARK}, "plain")


def test_nondefault_reflection_selects_v3_for_the_entire_package():
    package = _package(0.255555555555)
    source = package.dumps()
    document = json.loads(source)
    assert document["format_version"] == 3
    variants = document["themes"]
    assert variants["lit"]["surface_style"]["reflection"] == 0.255555555555
    assert variants["plain"]["surface_style"]["reflection"] == 0
    assert variants["basic"]["surface_style"] is None
    restored = ThemePackage.loads(source)
    assert restored == package and restored.dumps() == source

    variants["lit"]["surface_style"]["reflection"] = 0
    downgraded = ThemePackage.loads(json.dumps(document))
    assert downgraded == _package(0.0)
    assert json.loads(downgraded.dumps())["format_version"] == 2
    assert '"reflection"' not in downgraded.dumps()


def test_v3_requires_reflection_even_on_unlit_styles_and_rejects_unknown_tokens():
    document = json.loads(_package(1).dumps())
    style = document["themes"]["plain"]["surface_style"]
    del style["reflection"]
    with pytest.raises(ValueError, match="exactly"):
        ThemePackage.loads(json.dumps(document))
    style.update(reflection=0, future_setting=1)
    with pytest.raises(ValueError, match="exactly"):
        ThemePackage.loads(json.dumps(document))


def test_older_formats_do_not_accept_new_fields():
    document = json.loads(_package(0).dumps())
    assert document["format_version"] == 2
    document["themes"]["plain"]["surface_style"]["reflection"] = 0
    with pytest.raises(ValueError, match="exactly"):
        ThemePackage.loads(json.dumps(document))
    document = json.loads(ThemePackage("Basic", {"main": FUTURE_LIGHT}, "main").dumps())
    assert document["format_version"] == 1
    document["themes"]["main"]["surface_style"] = None
    with pytest.raises(ValueError, match="exactly"):
        ThemePackage.loads(json.dumps(document))


@pytest.mark.parametrize("value", [True, -0.01, 1.01, "0.5", None, float("inf"), float("nan")])
def test_reflection_must_be_a_finite_number_from_zero_to_one(value):
    document = json.loads(_package(1).dumps())
    document["themes"]["lit"]["surface_style"]["reflection"] = value
    with pytest.raises(ValueError):
        ThemePackage.loads(json.dumps(document))


@pytest.mark.parametrize("kind", ["glass", "acrylic", "solid"])
def test_matching_materials_interpolate_reflection_in_both_directions(kind):
    plain = replace(FUTURE_DARK, surface_style=SurfaceStyle(kind=kind))
    lit = replace(plain, surface_style=replace(plain.surface_style, reflection=1))
    for source, target in ((plain, lit), (lit, plain)):
        snapshots = []
        transition = ThemeTransition(source, target, 1, snapshots.append).start()
        transition.advance(0.5)
        assert snapshots[-1].surface_style == replace(plain.surface_style, reflection=0.5)
        transition.advance(0.5)
        assert snapshots[-1] is target
