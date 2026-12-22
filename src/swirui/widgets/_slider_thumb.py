"""Shared glass handle for linear sliders and radial dials."""

from functools import lru_cache

from swirui.rendering import (
    Color,
    CornerRadius,
    GradientStop,
    LinearGradient,
    Point,
    Rect,
    SceneNode,
    SceneNodeKind,
)
from swirui.rendering.geometry import mix_linear_colors

from .base import _gradient_track_fill

_RIM = LinearGradient.from_srgb_hex(
    "#FFFFFF", "#E7F0FF", "#9DADCA", "#EDF6FF", "#8395B6",
    offsets=(0, .32, .58, .81, 1), angle=68,
)
_DARK = Color.from_srgb_hex("#111727")
_WHITE = Color(1, 1, 1)


@lru_cache(maxsize=32)
def _lens(color: Color) -> LinearGradient:
    return LinearGradient(Point(.38, 0), Point(.62, 1), (
        GradientStop(0, mix_linear_colors(color, _WHITE, .75)),
        GradientStop(.38, mix_linear_colors(color, _WHITE, .2)),
        GradientStop(.45, color),
        GradientStop(.82, mix_linear_colors(color, _DARK, .62)),
        GradientStop(1, color),
    ))


def _add_glass_thumb(
    root: SceneNode, key: str, center: Point, radius: float, ink: Color,
    *, pressed: bool, hovered: bool = False, z_index: int = 1,
) -> None:
    """Draw one handle in stable paint order, above the rail and below any marker."""
    light = -1. if pressed else (.9 if hovered else .45)

    def disc(name: str, size: float, color: Color | LinearGradient) -> None:
        r = radius * size
        box = Rect(center.x - r, center.y - r, 2 * r, 2 * r)
        part = f"{key}:{name}"
        corners = CornerRadius.uniform(r)
        if isinstance(color, LinearGradient):
            node = _gradient_track_fill(color, part, box, box, corners, gloss=.78, light=light)
            node.z_index = z_index
        else:
            node = SceneNode(part, SceneNodeKind.RECTANGLE, box, fill=color,
                             corner_radius=corners, z_index=z_index, hit_testable=False)
        root.add(node)

    disc("thumb", 1, _RIM)
    disc("rim", .84, _DARK)
    disc("lens", .68 if pressed else .73, _lens(ink))
