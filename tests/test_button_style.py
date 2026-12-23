from dataclasses import replace

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    AnimationController,
    App,
    Button,
    ButtonStyle,
    ButtonVariant,
    Chip,
    Component,
    IconButton,
    Window,
    mount,
)
from swirui.rendering import Color, LinearGradient, Rect

BOUNDS = Rect(10, 10, 240, 52)
SKY = ButtonStyle(("#71FFC9", "#58CEFF", "#AA99FF"), (0, .41, 1), angle=25, gloss=.6)
INDIGO = ButtonStyle(("#193687", "#5E3B9C"), gloss=.9)
DARK = replace(FUTURE_DARK, button_style=SKY)
LIGHT = replace(FUTURE_LIGHT, button_style=INDIGO)


def test_style_freezes_its_inputs_and_shares_paint_across_buttons():
    colors = list(SKY.colors)
    offsets = [0, .41, 1]
    style = ButtonStyle(colors, offsets, angle=25, gloss=.6)
    colors.clear()
    offsets.clear()
    assert style == SKY and hash(style) == hash(SKY)
    assert style.gradient is SKY.gradient
    assert style.gradient == LinearGradient.from_srgb_hex(
        *SKY.colors, offsets=SKY.offsets, angle=25,
    )
    assert DARK.with_accent("#223344").button_style is SKY
    with pytest.raises(TypeError, match="button_style"):
        replace(FUTURE_DARK, button_style={"gloss": .5})


def test_only_primary_faces_inherit_and_live_variant_changes_keep_local_overrides():
    root = Component(theme=DARK)
    primary = Button("Save", bounds=BOUNDS)
    icon = IconButton("+", accessible_name="Add", bounds=BOUNDS)
    chip = Chip("Filter", selected=True, bounds=BOUNDS, theme=DARK)
    solid = Button("Solid", background=Color(.2, .3, .4), bounds=BOUNDS)
    ghost = Button("Back", variant=ButtonVariant.GHOST, bounds=BOUNDS)
    root.add(primary, icon, chip, solid, ghost)
    for button in (primary, icon):
        assert button.fill_gradient is SKY.gradient and button.gloss == .6
    for button in (chip, solid, ghost):
        assert button.fill_gradient is None and button.gloss == 0
    primary.variant = ButtonVariant.SECONDARY
    assert primary.fill_gradient is None and primary.gloss == 0
    primary.variant = ButtonVariant.PRIMARY
    assert primary.fill_gradient is SKY.gradient and primary.gloss == .6
    icon.gloss = 0
    ghost.variant = ButtonVariant.PRIMARY
    root.theme = LIGHT
    assert icon.gloss == 0 and icon.fill_gradient is INDIGO.gradient
    assert ghost.fill_gradient is INDIGO.gradient and ghost.gloss == .9
    root.remove(ghost)
    assert ghost.fill_gradient is None and ghost.gloss == 0


def test_equal_local_values_pin_independently_without_rebuilding_until_visible_change():
    root, window = Component(theme=DARK), Window()
    button = Button("Apply", bounds=BOUNDS)
    root.add(button)
    runtime = mount(window, root)
    try:
        window.focus_component(button)
        generation = runtime.generation
        button.gloss = button.gloss
        button.fill_gradient = button.fill_gradient
        assert runtime.generation == generation
        root.theme = LIGHT
        assert runtime.generation == generation + 1
        assert button.fill_gradient is SKY.gradient and button.gloss == .6
        button.gloss = None
        assert button.gloss == .9 and button.fill_gradient is SKY.gradient
        button.fill_gradient = None
        assert button.fill_gradient is INDIGO.gradient and window.focused_component is button
        label = next(n for n in window.scene.walk() if n.text == "Apply")
        assert label.fill == Color(1, 1, 1)
        button.theme = FUTURE_DARK
        assert button.fill_gradient is None and button.gloss == 0
        button.theme = None
        assert button.fill_gradient is INDIGO.gradient
    finally:
        runtime.unmount()


def test_switching_to_a_plain_theme_stops_motion_and_restores_the_solid_hover():
    window = Window()
    clock = AnimationController(App(), window)
    root = Component(theme=DARK)
    button = Button("Apply", bounds=BOUNDS, animations=clock)
    root.add(button)
    runtime = mount(window, root)
    try:
        button.emit("pointer_enter")
        assert clock.tick(.03) == 1
        root.theme = FUTURE_DARK
        assert clock.active_count == 0 and button.hovered
        assert button.build_scene_node().fill == FUTURE_DARK.surface_color("accent_hover")
        root.theme = replace(FUTURE_DARK, button_style=ButtonStyle(gloss=.75))
        assert button.gloss == .75 and button.fill_gradient is None
        assert button.build_scene_node().children[0].light == 1
    finally:
        runtime.unmount()
        clock.dispose()
