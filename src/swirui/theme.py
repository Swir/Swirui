"""Immutable semantic styling shared by native retained widgets.

Themes are explicit per widget: separate windows can use different themes without
process-wide state. Existing explicit color overrides continue to take priority.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, fields, replace
from enum import StrEnum
from functools import lru_cache
from typing import Literal

from .card_lighting import CardLighting
from .rendering.geometry import Color, linear_contrast_ratio
from .rendering.gradients import LinearGradient
from .surface_style import SurfaceStyle

ColorRole = Literal[
    "canvas",
    "surface",
    "raised",
    "hover",
    "pressed",
    "border",
    "focus",
    "accent",
    "accent_hover",
    "accent_pressed",
    "on_accent",
    "text",
    "muted",
    "disabled",
    "disabled_text",
    "selection",
    "success",
    "warning",
    "error",
]


class ButtonVariant(StrEnum):
    PRIMARY = "primary"
    SECONDARY = "secondary"
    GHOST = "ghost"


def _style_number(name: str, value: float) -> float:
    if type(value) not in (int, float):
        raise TypeError(f"ButtonStyle {name} must be a number.")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"ButtonStyle {name} is too large.") from error
    if not math.isfinite(number):
        raise ValueError(f"ButtonStyle {name} must be finite.")
    return number


@lru_cache(maxsize=128)
def _button_gradient(colors: tuple[str, ...], angle: float,
                     offsets: tuple[float, ...] | None) -> LinearGradient:
    return LinearGradient.from_srgb_hex(*colors, angle=angle, offsets=offsets)


@dataclass(frozen=True, slots=True)
class ButtonStyle:
    """Reusable primary button finish. Empty colors keep the theme's solid accent."""

    colors: tuple[str, ...] = ()
    offsets: tuple[float, ...] | None = None
    angle: float = 0.0
    gloss: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.colors, (tuple, list)):
            raise TypeError("ButtonStyle colors must be a sequence of hex swatches.")
        if self.colors and not 2 <= len(self.colors) <= 32:
            raise ValueError("ButtonStyle requires either no colors or 2 to 32 colors.")
        if any(not isinstance(c, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?", c)
               for c in self.colors):
            raise ValueError("ButtonStyle colors must be #RRGGBB or #RRGGBBAA.")
        object.__setattr__(self, "colors", tuple(self.colors))
        object.__setattr__(self, "angle", _style_number("angle", self.angle))
        gloss = _style_number("gloss", self.gloss)
        if not 0 <= gloss <= 1:
            raise ValueError("ButtonStyle gloss must be between 0 and 1.")
        object.__setattr__(self, "gloss", gloss)
        if self.offsets is not None:
            if not isinstance(self.offsets, (tuple, list)):
                raise TypeError("ButtonStyle offsets must be a sequence or None.")
            if not self.colors or len(self.offsets) != len(self.colors):
                raise ValueError("ButtonStyle needs one offset per gradient color.")
            offsets = tuple(_style_number("offset", value) for value in self.offsets)
            object.__setattr__(self, "offsets", offsets)
        if self.colors:
            # Check stop order and bounds while loading, before a widget uses this style.
            _button_gradient(self.colors, self.angle, self.offsets)

    @property
    def gradient(self) -> LinearGradient | None:
        """Resolved linear-light paint shared across instances of the style."""
        return _button_gradient(self.colors, self.angle, self.offsets) if self.colors else None

    def with_text_contrast(self, minimum: float = 4.5) -> ButtonStyle:
        """Adjust opaque stops for one black or white label across the resting gradient.

        Keep passing swatches verbatim. Try both inks and prefer the smaller
        total squared change in sRGB bytes, choosing black text on a tie.
        A solid accent or translucent stop requires a known background.
        """
        minimum = _style_number("minimum", minimum)
        if not 1 <= minimum <= 21:
            raise ValueError("ButtonStyle minimum must be between 1 and 21.")
        gradient = self.gradient
        if gradient is None or any(stop.color.a != 1 for stop in gradient.stops):
            raise ValueError("ButtonStyle text contrast requires an opaque gradient.")

        black, white = Color(0, 0, 0), Color(1, 1, 1)
        stops = gradient.stops
        if any(all(linear_contrast_ratio(ink, s.color) >= minimum for s in stops)
               for ink in (black, white)):
            return self

        def candidate(ink: Color, target: Color) -> tuple[int, tuple[str, ...]]:
            result = []
            cost = 0
            for original, stop in zip(self.colors, stops, strict=True):
                if linear_contrast_ratio(ink, stop.color) >= minimum:
                    result.append(original)
                    continue
                best = _adjust_swatch(stop.color, target, ink, minimum)
                result.append(best + original[7:])
                before, after = bytes.fromhex(original[1:7]), bytes.fromhex(best[1:])
                cost += sum((a - b) ** 2 for a, b in zip(before, after, strict=True))
            return cost, tuple(result)

        _, colors = min(candidate(black, white), candidate(white, black), key=lambda pair: pair[0])
        return replace(self, colors=colors)


def _adjust_swatch(color: Color, target: Color, ink: Color, minimum: float) -> str:
    # Lift in the same RGB proportions until the strongest channel saturates.
    # Only mix toward white when that still leaves the label too dark.
    peak = max(color.r, color.g, color.b)
    if target.r == 1 and 0 < peak < 1:
        bright = Color(color.r / peak, color.g / peak, color.b / peak)
        if linear_contrast_ratio(ink, Color.from_srgb_hex(bright.to_srgb_hex())) >= minimum:
            target = bright
        else:
            color = bright
    # An exact luminance cutoff can round to the wrong side. Check every
    # candidate after encoding to the 8-bit swatch stored in the theme.
    low, high = 0.0, 1.0
    best = target.to_srgb_hex()
    for _ in range(16):
        amount = (low + high) / 2
        code = _mix(color, target, amount).to_srgb_hex()
        if linear_contrast_ratio(ink, Color.from_srgb_hex(code)) >= minimum:
            high, best = amount, code
        else:
            low = amount
    return best


@dataclass(frozen=True, slots=True)
class Palette:
    """Authored sRGB swatches for the Midnight visual system."""

    canvas: str = "#0C0D12"
    surface: str = "#15171F"
    raised: str = "#1D202B"
    hover: str = "#292D3D"
    pressed: str = "#353B50"
    border: str = "#34394B"
    focus: str = "#BEACFF"
    accent: str = "#B6A0FF"
    accent_hover: str = "#C8B8FF"
    accent_pressed: str = "#9A7FE5"
    on_accent: str = "#171125"
    text: str = "#F3F1FA"
    muted: str = "#A4A8BB"
    disabled: str = "#222530"
    disabled_text: str = "#777D91"
    selection: str = "#514274"
    success: str = "#89E3C1"
    warning: str = "#F4CF86"
    error: str = "#FF99AC"

    def __post_init__(self) -> None:
        for item in fields(Palette):
            Color.from_hex(getattr(self, item.name))


@dataclass(frozen=True, slots=True, kw_only=True)
class _FramePalette(Palette):
    """Transient (role, guarded ink, original paint) entries outside the package schema."""

    decorations: tuple[tuple[ColorRole, str, str], ...]


@lru_cache(maxsize=256)
def _swatch(value: str, linear: bool) -> Color:
    return Color.from_srgb_hex(value) if linear else Color.from_hex(value)


def _hex(color: Color) -> str:
    return "#" + "".join(f"{round(channel * 255):02X}" for channel in
                         (color.r, color.g, color.b))


def _mix(first: Color, second: Color, amount: float) -> Color:
    return Color(*(a + (b - a) * amount for a, b in zip(
        (first.r, first.g, first.b), (second.r, second.g, second.b), strict=True,
    )))


def _luminance(color: Color) -> float:
    channels = (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
                for v in (color.r, color.g, color.b))
    return sum(c * weight for c, weight in zip(channels, (.2126, .7152, .0722), strict=True))


def _contrast(first: Color, second: Color) -> float:
    a, b = sorted((_luminance(first), _luminance(second)))
    return (b + .05) / (a + .05)


@dataclass(frozen=True, slots=True)
class Theme:
    """Shared color, typography, geometry and motion choices.

    ``surface_color`` supplies linear channels for the native GPU shape pipeline;
    ``text_color`` supplies encoded sRGB for native shaped text. This distinction
    keeps a swatch visually consistent across text, controls and raster images.
    The theme does not change the historical ``Color.from_hex`` contract.
    """

    palette: Palette = field(default_factory=Palette)
    font_family: str = "Segoe UI"
    control_radius: float = 12.0
    motion_duration: float = 0.16
    reduced_motion: bool = False
    monospace_family: str = "Cascadia Mono"
    surface_style: SurfaceStyle | None = None
    button_style: ButtonStyle | None = None
    card_lighting: CardLighting | None = None

    def __post_init__(self) -> None:
        if self.card_lighting is not None and not isinstance(self.card_lighting, CardLighting):
            raise TypeError("Theme card_lighting must be a CardLighting or None.")
        if self.button_style is not None and not isinstance(self.button_style, ButtonStyle):
            raise TypeError("Theme button_style must be a ButtonStyle or None.")
        if self.surface_style is not None and not isinstance(self.surface_style, SurfaceStyle):
            raise TypeError("Theme surface_style must be a SurfaceStyle or None.")
        if not self.font_family.strip():
            raise ValueError("Theme font_family cannot be empty.")
        if not self.monospace_family.strip():
            raise ValueError("Theme monospace_family cannot be empty.")
        for name in ("control_radius", "motion_duration"):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"Theme {name} must be finite and non-negative.")

    def surface_color(self, role: ColorRole) -> Color:
        return _swatch(getattr(self.palette, role), True)

    def decorative_color(self, role: ColorRole) -> Color:
        """Linear paint for decoration, unaffected by animated text contrast.

        Use for nonessential details such as a gradient or a glow. Text and
        meaningful foregrounds should keep the ordinary guarded palette.
        """
        if isinstance(self.palette, _FramePalette):
            for name, ink, paint in self.palette.decorations:
                if name == role and getattr(self.palette, role) == ink:
                    return _swatch(paint, True)
        return self.surface_color(role)

    def text_color(self, role: ColorRole) -> Color:
        return _swatch(getattr(self.palette, role), False)

    def with_accent(self, color: str) -> Theme:
        """Return a branded copy with coordinated accent, states, focus and selection.

        Accepts opaque RRGGBB/RRGGBBAA sRGB (optional #). The canvas must also
        be opaque. Black/white on_accent has at least 4.5:1 contrast against
        all three generated accent states; focus has at least 3:1 against canvas.
        These token-level checks do not certify an application's accessibility.
        Other palette roles, typography, motion and SurfaceStyle are preserved.
        """
        accent = Color.from_hex(color)
        canvas = self.text_color("canvas")
        if accent.a != 1 or canvas.a != 1:
            raise ValueError("Accent authoring requires opaque accent and canvas colors.")
        black, white = Color(0, 0, 0), Color(1, 1, 1)
        foreground = max((black, white), key=lambda c: _contrast(c, accent))
        # Prefer movement towards the label (also works for pure black/white),
        # but move away if the quantized pressed state would lose text contrast.
        away = white if foreground == black else black
        target = foreground if _contrast(
            foreground, Color.from_hex(_hex(_mix(accent, foreground, .24)))
        ) >= 4.5 else away
        endpoint = max((black, white), key=lambda c: _contrast(c, canvas))
        focus = _hex(accent)
        for step in range(21):
            focus = _hex(_mix(accent, endpoint, step / 20))
            if _contrast(Color.from_hex(focus), canvas) >= 3:
                break
        return replace(self, palette=replace(
            self.palette, accent=_hex(accent),
            accent_hover=_hex(_mix(accent, target, .12)),
            accent_pressed=_hex(_mix(accent, target, .24)),
            on_accent=_hex(foreground), focus=focus,
            selection=_hex(_mix(canvas, accent, .24)),
        ))


@dataclass(frozen=True, slots=True, kw_only=True)
class _MaterialFrame(Theme):
    """In-flight overlay for a glass/acrylic blend, outside the package schema."""

    acrylic_amount: float
    acrylic_samples: int

    def without_overlay(self) -> Theme:
        return Theme(**{item.name: getattr(self, item.name) for item in fields(Theme)})


DEFAULT_THEME = Theme()
FUTURE_DARK = DEFAULT_THEME
FUTURE_LIGHT = Theme(
    palette=Palette(
        canvas="#F4F5FA",
        surface="#FFFFFF",
        raised="#E9EBF3",
        hover="#DFE2EE",
        pressed="#D2D6E6",
        border="#BDC3D6",
        focus="#6D45CE",
        accent="#7049D3",
        accent_hover="#8059E3",
        accent_pressed="#5734B2",
        on_accent="#FFFFFF",
        text="#171B2A",
        muted="#596176",
        disabled="#E2E5EE",
        disabled_text="#7C8497",
        selection="#D4C6F3",
        success="#146F52",
        warning="#8A5900",
        error="#BC304D",
    )
)
