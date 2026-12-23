"""Reusable two-color lighting for cards and themed surfaces."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from .rendering.bloom import Bloom
from .rendering.effects import DropShadow, Glow
from .rendering.geometry import Color, Point


@dataclass(frozen=True, slots=True)
class CardLighting:
    """A halo and directional shadow, as edited in Halo Lab.

    Colors use opaque sRGB #RRGGBB. Intensity sets their shared opacity.
    Radius and offset are logical pixels. Direction runs clockwise in degrees
    from the right. Disable the pair without losing its settings with
    ``dataclasses.replace(light, enabled=False)``.
    """

    glow_color: str = "#7345FF"
    shadow_color: str = "#FF6379"
    profile: Literal["glow", "bloom"] = "glow"
    radius: float = 152
    intensity: float = .9
    offset: float = 32
    angle: float = 45
    enabled: bool = True

    def __post_init__(self) -> None:
        for name in ("glow_color", "shadow_color"):
            code = getattr(self, name)
            if not isinstance(code, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", code):
                raise ValueError(f"CardLighting {name} must be #RRGGBB.")
        if self.profile not in ("glow", "bloom"):
            raise ValueError("CardLighting profile must be glow or bloom.")
        if type(self.enabled) is not bool:
            raise ValueError("CardLighting enabled must be a boolean.")
        for name, low, high in (
            ("radius", 4, 192), ("intensity", 0, 1), ("offset", 0, 64), ("angle", 0, 360),
        ):
            value = getattr(self, name)
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"CardLighting {name} must be in [{low}, {high}].")
        if self.angle == 360:
            raise ValueError("CardLighting angle must be less than 360 degrees.")

    def effects(self) -> tuple[DropShadow | None, Glow | Bloom | None]:
        """Return immutable shadow and halo effects, or two None values when disabled."""
        return _effects(self)


@lru_cache(maxsize=128)
def _effects(light: CardLighting) -> tuple[DropShadow | None, Glow | Bloom | None]:
    if not light.enabled:
        return None, None
    radians = math.radians(light.angle)
    displacement = Point(round(light.offset * math.cos(radians), 2),
                         round(light.offset * math.sin(radians), 2))
    shadow = DropShadow(
        color=Color.from_srgb_hex(light.shadow_color).with_alpha(light.intensity),
        offset=displacement, blur_radius=round(light.radius * .58, 2), steps=24,
    )
    effect = Bloom if light.profile == "bloom" else Glow
    halo = effect(
        color=Color.from_srgb_hex(light.glow_color).with_alpha(light.intensity),
        blur_radius=light.radius, spread=1, steps=32,
    )
    return shadow, halo
