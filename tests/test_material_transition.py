"""Material changes keep a single backdrop and fade only the acrylic overlay."""

from dataclasses import replace

import pytest

import swirui as ui
from swirui.animation import linear
from swirui.rendering import Rect, SceneNodeKind

GLASS = replace(ui.FUTURE_DARK, surface_style=ui.SurfaceStyle(
    kind="glass", blur_radius=10, grain_samples=0, tint_opacity=.2,
))
ACRYLIC = replace(ui.FUTURE_DARK, surface_style=ui.SurfaceStyle(
    kind="acrylic", blur_radius=30, grain_samples=7, tint_opacity=.8,
))


def sample(source, target, progress):
    frames = []
    motion = ui.ThemeTransition(source, target, 1, frames.append, easing=linear).start()
    motion.advance(progress)
    assert frames[0] is source
    middle = frames[-1]
    motion.advance(1)
    assert frames[-1] is target
    return middle


def layers(theme, *, style=None, hover=0):
    card = ui.ThemeSurface(bounds=Rect(0, 0, 130, 72), key="card", theme=theme, style=style)
    card._interaction_progress = hover
    nodes = list(card.build_scene_node().walk())
    assert sum(n.kind is SceneNodeKind.BACKDROP_BLUR for n in nodes) == 1
    return {n.key.removeprefix("card:material"): n for n in nodes}


@pytest.mark.parametrize("source,target,amount", [(GLASS, ACRYLIC, .25), (ACRYLIC, GLASS, .75)])
@pytest.mark.parametrize("hover", [0, .5])
def test_acrylic_overlay_shares_one_blur_while_hovering(source, target, amount, hover):
    frame = sample(source, target, .25)
    nodes = layers(frame, hover=hover)
    assert nodes[""].blur_radius == pytest.approx(10 + 20 * amount)
    assert frame.surface_style.tint_opacity == pytest.approx(.2 + .6 * amount)
    assert nodes[":luminosity"].fill.a == pytest.approx(.075 * amount)
    assert nodes[":grain:0"].fill.a == pytest.approx(.045 * amount)
    assert len(nodes[":grain"].children) == 7
    assert ":luminosity" not in layers(frame, style=GLASS.surface_style, hover=hover)
    assert layers(frame, style=ACRYLIC.surface_style)[":luminosity"].fill.a == .075


def test_interrupt_reverse_and_export_leave_no_interpolation_tokens():
    middle = sample(GLASS, ACRYLIC, .5)
    reverse = sample(middle, GLASS, .5)
    assert layers(reverse)[":luminosity"].fill.a == pytest.approx(.075 * .25)
    again = sample(reverse, ACRYLIC, .5)
    assert layers(again)[":grain:0"].fill.a == pytest.approx(.045 * .625)
    encoded = ui.ThemePackage("Preview", {"frame": again}, "frame").dumps()
    assert "acrylic_amount" not in encoded and "acrylic_samples" not in encoded
    assert ui.ThemePackage.loads(encoded).default.surface_style == again.surface_style


def test_local_override_can_share_style_identity_with_transition():
    other = replace(ACRYLIC, surface_style=replace(ACRYLIC.surface_style, kind="glass"))
    frame = sample(ACRYLIC, other, .5)
    assert frame.surface_style is ACRYLIC.surface_style
    assert layers(frame)[":luminosity"].fill.a == pytest.approx(.075 / 2)
    assert layers(frame, style=ACRYLIC.surface_style)[":luminosity"].fill.a == .075


def test_custom_painter_runs_on_every_frame_including_hover():
    calls = []

    class PaintedGlass(ui.SurfaceStyle):
        def to_scene_node(self, key, bounds, theme):
            calls.append(key)
            return super().to_scene_node(key, bounds, theme)

    local = PaintedGlass(kind="glass")
    frame = sample(GLASS, ACRYLIC, .5)
    for theme in (GLASS, frame, ACRYLIC):
        assert ":luminosity" not in layers(theme, style=local, hover=.25)
    assert calls == ["card"] * 3
    custom = replace(GLASS, surface_style=local)
    halfway = sample(custom, ACRYLIC, .5)
    assert layers(halfway, hover=.25)[":luminosity"].fill.a == pytest.approx(.075 / 2)
    assert calls == ["card"] * 4
