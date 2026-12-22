"""Text contrast must not turn gradients and toast accents black or white."""

from dataclasses import replace
from pathlib import Path

import pytest

from swirui import ThemePackage, ThemeTransition, Toast
from swirui.animation import linear
from swirui.rendering import Color, Rect
from swirui.rendering.geometry import linear_contrast_ratio, mix_linear_colors

CHROMA = ThemePackage.load(Path(__file__).parents[1] / "examples/themes/chroma.swirui-theme.json")
PEARL = CHROMA.themes["pearl"]
TIDE = CHROMA.themes["tide"]


def sample(source, target, t=.5, guard=True):
    frames = []
    ThemeTransition(source, target, 1, frames.append, easing=linear,
                    protect_text_contrast=guard).start().advance(t)
    return frames[-1]


@pytest.mark.parametrize("role", ["success", "warning", "error"])
def test_guarded_status_label_and_toast_stripe_have_independent_colors(role):
    toast = Toast("Message", bounds=Rect(0, 0, 300, 90), kind=role, theme=PEARL)
    for fraction in (.25, .5, .75):
        frame = sample(PEARL, TIDE, fraction)
        raw = sample(PEARL, TIDE, fraction, guard=False)
        toast.theme = frame
        accent = next(n for n in toast.build_scene_node().walk() if n.key.endswith(":accent"))
        assert accent.fill == frame.decorative_color(role) == raw.surface_color(role)
        assert frame.text_color(role) == Color.from_hex(getattr(frame.palette, role))
        if fraction == .5:
            ink = frame.surface_color(role)
            assert ink != accent.fill
            assert linear_contrast_ratio(ink, frame.surface_color("surface")) >= 4.5
    assert toast.effective_theme is frame


@pytest.mark.parametrize("guard", [True, False])
@pytest.mark.parametrize("reverse", [True, False])
def test_retarget_interpolates_from_visible_paint_in_either_direction(guard, reverse):
    frame = sample(PEARL, TIDE)
    left, right = (TIDE, frame) if reverse else (frame, TIDE)
    again = sample(left, right, .25, guard=guard)
    for role in ("error", "warning", "success", "text", "accent", "canvas"):
        expected = mix_linear_colors(left.decorative_color(role), right.decorative_color(role), .25)
        assert again.decorative_color(role).to_srgb_hex() == expected.to_srgb_hex()


def test_explicit_swatch_edit_and_theme_export_do_not_leak_frame_colors():
    frame = sample(PEARL, TIDE)
    edited = replace(frame, palette=replace(frame.palette, warning="#DEADBE"))
    assert edited.decorative_color("warning") == edited.surface_color("warning")
    assert edited.decorative_color("error") == frame.decorative_color("error")
    saved = ThemePackage("Test", {"mid": frame}, "mid").dumps()
    assert "decorations" not in saved
    loaded = ThemePackage.loads(saved).default
    assert loaded.surface_color("error") == frame.surface_color("error")
    assert loaded.decorative_color("error") == loaded.surface_color("error")


def test_reduced_motion_keeps_authored_roles_and_has_no_intermediate_frame():
    target = replace(TIDE, reduced_motion=True)
    visible = []
    ThemeTransition(PEARL, target, 1, visible.append).start()
    assert visible[-1] is target
    assert all(frame is PEARL or frame is target for frame in visible)
    assert target.decorative_color("error") == target.surface_color("error")
