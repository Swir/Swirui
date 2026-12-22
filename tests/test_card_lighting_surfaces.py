"""Exercise lighting inheritance through live components, materials and renderer payloads."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

import swirui as ui
from swirui.rendering import Bloom, CornerRadius, DynamicShadow, Point, Rect, WgpuRenderer
from swirui.widgets import compile_component_scene

BOX = Rect(80, 80, 240, 140)
LIGHT = ui.CardLighting(radius=36, angle=90, offset=14, intensity=.65)
BLOOM = replace(LIGHT, profile="bloom", glow_color="#50E7A8", shadow_color="#E4517D", angle=240)
DARK = replace(ui.FUTURE_DARK, card_lighting=LIGHT)
DAY = replace(ui.FUTURE_LIGHT, card_lighting=BLOOM)
OFF = replace(DARK, card_lighting=replace(LIGHT, enabled=False))


def test_card_resolves_each_theme_change_and_recovers_its_original_defaults():
    card = ui.Card(bounds=BOX)
    default = card.shadow, card.glow
    first = ui.Component(theme=DARK).add(card)
    assert (card.shadow, card.glow) == LIGHT.effects()
    second = ui.Component(theme=DAY).add(card)
    assert not first.children
    assert (card.shadow, card.glow) == BLOOM.effects()
    card.theme = OFF
    assert card.shadow is card.glow is None
    second.theme = DARK
    assert card.shadow is card.glow is None
    card.theme = None
    assert (card.shadow, card.glow) == LIGHT.effects()
    second.remove(card)
    assert (card.shadow, card.glow) == default
    assert default[0] is not None and default[1] is None


def test_card_keeps_local_layers_and_independent_runtime_opt_outs():
    shadow, glow = DynamicShadow(elevation=4), Bloom(steps=8)
    pinned = ui.Card(bounds=BOX, theme=DARK, shadow=shadow)
    hidden = ui.Card(bounds=BOX, theme=DARK, show_shadow=False)
    custom = ui.Card(bounds=BOX, theme=DARK, glow=glow)
    assert pinned.shadow is shadow and pinned.glow == LIGHT.effects()[1]
    assert hidden.shadow is None and hidden.glow == LIGHT.effects()[1]
    assert custom.shadow == LIGHT.effects()[0] and custom.glow is glow
    pinned.glow = None
    for card in (pinned, hidden, custom):
        card.theme = DAY
    assert pinned.shadow is shadow and pinned.glow is None
    assert hidden.shadow is None and hidden.glow == BLOOM.effects()[1]
    assert custom.shadow == BLOOM.effects()[0] and custom.glow is glow
    hidden.shadow = shadow
    hidden.theme = OFF
    assert hidden.shadow is shadow and hidden.glow is None


def test_same_value_assignment_pins_the_effect_but_rejected_writes_do_not():
    card = ui.Card(bounds=BOX, theme=OFF)
    changed = []
    card.on("invalidated", changed.append)
    card.shadow = None
    with pytest.raises(TypeError):
        card.glow = DynamicShadow()
    assert not changed
    card.theme = DARK
    assert card.shadow is None and card.glow == LIGHT.effects()[1]
    local = card.glow
    card.glow = local
    card.theme = DAY
    assert card.glow is local and card.shadow is None


@pytest.mark.parametrize("widget", [ui.Card, ui.ThemeSurface])
def test_mounted_lighting_change_keeps_focus_bounds_and_pointer_targets(widget):
    root = ui.Component(theme=DARK)
    panel = widget(bounds=BOX, key="card")
    button = ui.Button("Open", bounds=Rect(105, 105, 100, 42), key="button")
    root.add(panel.add(button))
    window = ui.Window(width=400, height=300)
    runtime = ui.mount(window, root)
    try:
        window.focus_component(button)
        before = window.scene
        generation = runtime.generation
        root.theme = DAY
        assert runtime.generation == generation + 1
        assert window.focused_component is button and panel.bounds == BOX
        assert "card:glow:core" in {n.key for n in window.scene.walk()}
        assert "card:glow:core" not in {n.key for n in before.walk()}
        assert window.scene.hit_test(Point(120, 120)).key == "button"
        assert window.scene.hit_test(Point(72, 120)) is None
        root.theme = OFF
        assert not any(n.key.startswith(("card:shadow", "card:glow")) for n in window.scene.walk())
    finally:
        runtime.unmount()


@pytest.mark.parametrize("kind", ["solid", "glass", "acrylic"])
def test_surface_lighting_replaces_standard_layers_and_preserves_material_and_depth(kind):
    style = ui.SurfaceStyle(kind=kind, elevation=16, glow_radius=25, depth_layers=2,
                            reflection=.75)
    node = style.to_scene_node("card", BOX, DAY)
    bare = style.to_scene_node("card", BOX, OFF)
    shade, halo = BLOOM.effects()
    radius = CornerRadius.uniform(DAY.control_radius)
    layers = {n.key: n for n in node.children}
    assert layers["card:shadow"] == shade.to_scene_node(
        "card:shadow", BOX, corner_radius=radius, z_index=-60,
    )
    assert layers["card:glow"] == halo.to_scene_node(
        "card:glow", BOX, corner_radius=radius, z_index=-50,
    )
    keys = [n.key for n in node.walk()]
    face = "card:surface" if kind == "solid" else "card:material"
    assert keys.index("card:depth:1") < keys.index("card:shadow") < keys.index("card:glow")
    assert keys.index("card:glow:core") < keys.index(face)
    assert all(not n.hit_testable for n in node.walk())
    assert not any(n.key.startswith(("card:shadow", "card:glow")) for n in bare.walk())
    expected = replace(style, elevation=0, glow_radius=0).to_scene_node("card", BOX, ui.FUTURE_DARK)
    assert bare == expected


@pytest.mark.parametrize("theme,count", [(DARK, 2), (DAY, 3)])
def test_themed_card_and_flat_surface_send_the_same_soft_lobes_to_wgpu(theme, count):
    window = ui.Window(width=400, height=300)
    renderer = WgpuRenderer(native_module=SimpleNamespace(supports_soft_effects=True))
    effects = []
    for widget in (ui.Card(bounds=BOX, theme=theme, corner_radius=theme.control_radius),
                   ui.ThemeSurface(bounds=BOX, theme=theme, style=ui.SurfaceStyle(elevation=0))):
        scene = compile_component_scene(widget, width=400, height=300)
        rectangles, _, _, _, _ = renderer._ordered_payload(window, scene).payload
        lobes = [r for batch in rectangles for r in batch if len(r) == 20]
        assert len(lobes) == count
        effects.append(lobes)
    assert effects[0] == effects[1]
