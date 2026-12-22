"""Elapsed-time theme transitions with linear-light palette interpolation."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields, replace
from functools import lru_cache
from math import nextafter
from typing import cast

from .animation import AnimationStatus, Easing, Tween, ease_in_out_cubic
from .card_lighting import CardLighting
from .rendering.geometry import Color, linear_contrast_ratio, mix_linear_colors
from .rendering.gradients import GradientStop, LinearGradient
from .surface_style import SurfaceStyle
from .theme import ButtonStyle, ColorRole, Palette, Theme, _FramePalette, _MaterialFrame

_ROLES = tuple(cast(ColorRole, item.name) for item in fields(Palette))
_TEXT_BACKGROUNDS = {
    "text": ("canvas", "surface", "raised", "hover", "pressed", "selection"),
    "muted": ("canvas", "surface", "raised"),
    "on_accent": ("accent", "accent_hover", "accent_pressed"),
    "success": ("surface", "raised"),
    "warning": ("surface", "raised"),
    "error": ("surface", "raised"),
}


def _mix_angle(start: float, end: float, progress: float) -> float:
    # Reduce before subtracting so even very large finite angles stay finite.
    angle = start % 360
    delta = end % 360 - angle
    if abs(delta) > 180:
        delta += -360 if delta > 0 else 360
    return (angle + progress * delta) % 360


def _mix_lighting(
    source: CardLighting | None, target: CardLighting | None, progress: float,
) -> CardLighting | None:
    if source == target:
        return source
    # A dormant preset can have unrelated colors and geometry. Fade the
    # visible preset in place, keeping the hidden settings for the endpoint.
    if source is None or not source.enabled or not source.intensity:
        if target is None or not target.enabled or not target.intensity:
            return source
        return replace(target, intensity=target.intensity * progress)
    if target is None or not target.enabled or not target.intensity:
        return replace(source, intensity=source.intensity * (1 - progress))

    def swatch(start: str, end: str) -> str:
        if start == end:
            return start
        a, b = Color.from_srgb_hex(start), Color.from_srgb_hex(end)
        return mix_linear_colors(a, b, progress).to_srgb_hex()

    angle = _mix_angle(source.angle, target.angle, progress)
    return replace(
        source,
        glow_color=swatch(source.glow_color, target.glow_color),
        shadow_color=swatch(source.shadow_color, target.shadow_color),
        radius=source.radius + progress * (target.radius - source.radius),
        offset=source.offset + progress * (target.offset - source.offset),
        intensity=source.intensity + progress * (target.intensity - source.intensity),
        # The remainder of a tiny negative fraction can round up to 360.
        angle=0 if angle == 360 else angle,
    )


def _expand_stops(short: LinearGradient, long: LinearGradient) -> tuple[GradientStop, ...]:
    """Add samples to the shorter ramp without moving any of its authored stops."""
    stops = {s.offset: s for s in short.stops}
    # Prefer the farthest available offset. Refreshing the nearest distances
    # after each insertion spreads the samples out and keeps the work quadratic.
    distances = {
        s.offset: min(abs(s.offset - t) for t in stops)
        for s in long.stops if s.offset not in stops
    }
    for _ in range(len(long.stops) - len(stops)):
        offset = max(distances, key=distances.__getitem__)
        del distances[offset]
        stops[offset] = GradientStop(offset, short.color_at(offset))
        for t in distances:
            distances[t] = min(distances[t], abs(t - offset))
    return tuple(stops[t] for t in sorted(stops))


@lru_cache(maxsize=64)
def _button_stop_pairs(
    left: LinearGradient, right: LinearGradient,
) -> tuple[tuple[GradientStop, GradientStop], ...]:
    """Plan the correspondence once for a pair of immutable gradients."""
    a, b = left.stops, right.stops
    if len(a) != len(b):
        offsets = sorted({s.offset for s in (*a, *b)})
        if len(offsets) <= 32:
            return tuple(
                (GradientStop(t, left.color_at(t)), GradientStop(t, right.color_at(t)))
                for t in offsets
            )
        if len(a) < len(b):
            a = _expand_stops(left, right)
        else:
            b = _expand_stops(right, left)
    return tuple(zip(a, b, strict=True))


def _mix_stop_offsets(
    pairs: tuple[tuple[GradientStop, GradientStop], ...], progress: float,
) -> tuple[float, ...]:
    offsets = [
        a.offset if a.offset == b.offset else (1 - progress) * a.offset + progress * b.offset
        for a, b in pairs
    ]
    # Repair only neighbors that round together. A cluster at 1 may need
    # space on its left once no larger representable offset is available.
    for i in range(1, len(offsets)):
        if offsets[i] <= offsets[i - 1]:
            offsets[i] = nextafter(offsets[i - 1], 1.)
    if offsets[-2] == 1:
        for i in range(len(offsets) - 2, -1, -1):
            if offsets[i] >= offsets[i + 1]:
                offsets[i] = nextafter(offsets[i + 1], 0.)
    return tuple(offsets)


def _mix_buttons(source: Theme, target: Theme, progress: float) -> ButtonStyle | None:
    if source.button_style == target.button_style:
        return source.button_style
    start = source.button_style or ButtonStyle()
    end = target.button_style or ButtonStyle()
    gloss = (1 - progress) * start.gloss + progress * end.gloss
    left, right = start.gradient, end.gradient
    if left == right:
        return replace(start, gloss=gloss)

    def mix(a: Color, b: Color) -> str:
        return mix_linear_colors(a, b, progress).to_srgb_hex()

    # A solid accent fades in place along the other face's authored axis.
    if left is None:
        assert right is not None
        accent = source.surface_color("accent")
        return replace(end, colors=tuple(mix(accent, s.color) for s in right.stops), gloss=gloss)
    if right is None:
        accent = target.surface_color("accent")
        return replace(start, colors=tuple(mix(s.color, accent) for s in left.stops), gloss=gloss)

    angle = _mix_angle(start.angle, end.angle, progress)
    pairs = _button_stop_pairs(left, right)
    colors = tuple(mix(a.color, b.color) for a, b in pairs)
    if len(left.stops) == len(right.stops) and start.offsets == end.offsets:
        return replace(start, colors=colors, angle=angle, gloss=gloss)
    offsets = _mix_stop_offsets(pairs, progress)
    return ButtonStyle(colors=colors, offsets=offsets, angle=angle, gloss=gloss)


def _mix_material(source: SurfaceStyle | None, target: SurfaceStyle | None,
                  progress: float) -> SurfaceStyle | None:
    if source is None or target is None or source == target:
        return source
    if source.kind != target.kind and "solid" in (source.kind, target.kind):
        return source

    def blend(start: float, end: float) -> float:
        # Work from the nearer endpoint so a tiny positive blur stays positive.
        if progress <= .5:
            return start + (end - start) * progress
        return end + (start - end) * (1 - progress)

    style = replace(
        source,
        blur_radius=blend(source.blur_radius, target.blur_radius),
        tint_opacity=blend(source.tint_opacity, target.tint_opacity),
        border_width=blend(source.border_width, target.border_width),
        border_opacity=blend(source.border_opacity, target.border_opacity),
        reflection=blend(source.reflection, target.reflection),
        elevation=blend(source.elevation, target.elevation),
        glow_radius=blend(source.glow_radius, target.glow_radius),
        glow_opacity=blend(source.glow_opacity, target.glow_opacity),
        depth_spacing=blend(source.depth_spacing, target.depth_spacing),
        tilt_x=blend(source.tilt_x, target.tilt_x),
        tilt_y=blend(source.tilt_y, target.tilt_y),
    )
    return source if style == source else style


def _overlay(theme: Theme) -> tuple[float, int] | None:
    """Read what is actually on screen, including a partially faded overlay."""
    style = theme.surface_style
    if not style or style.kind == "solid":
        return None
    if isinstance(theme, _MaterialFrame):
        return theme.acrylic_amount, theme.acrylic_samples
    return float(style.kind == "acrylic"), style.grain_samples


class ThemeTransition:
    """Interpolate colors, radius and the continuous settings of matching materials.

    RGB is blended in premultiplied linear light, then encoded to palette HEX.
    Button gradients and card lighting rotate along the shortest arc.
    Different stop counts use shared offsets up to 32 stops. Beyond that,
    the shorter gradient gains samples and the paired stops move together.
    Card lighting fades in and out in place. Between
    two active lights, the glow or bloom profile switches at completion.
    Glass and acrylic share one blur. The luminosity and grain fade over it.
    Font families, material kinds and discrete layer/grain counts switch at completion.
    Endpoints are the exact authored Theme objects. Either endpoint requesting
    reduced motion makes the transition immediate. By default, opaque text
    roles with poor intermediate contrast use the best of endpoint/black/white
    foregrounds. Arbitrary custom palettes cannot guarantee a universal ratio.
    """

    def __init__(
        self, from_value: Theme, to_value: Theme, duration: float,
        update: Callable[[Theme], None], *, easing: Easing = ease_in_out_cubic,
        protect_text_contrast: bool = True, on_complete: Callable[[], None] | None = None,
    ) -> None:
        self.from_value, self.to_value = from_value, to_value
        self.update = update
        self.protect_text_contrast = protect_text_contrast
        self._source = {role: from_value.surface_color(role) for role in _ROLES}
        self._target = {role: to_value.surface_color(role) for role in _ROLES}
        # On interruption a decorative stripe and its label can start with
        # different colors. Keep each on its own path to the new theme.
        self._paint: dict[ColorRole, tuple[Color, Color]] = {}
        if isinstance(from_value.palette, _FramePalette) or isinstance(
            to_value.palette, _FramePalette
        ):
            for role in _ROLES:
                pair = from_value.decorative_color(role), to_value.decorative_color(role)
                if pair != (self._source[role], self._target[role]):
                    self._paint[role] = pair
        start, end = _overlay(from_value), _overlay(to_value)
        self._overlay: tuple[float, float, int] | None = None
        if start and end and start[0] != end[0]:
            self._overlay = start[0], end[0], start[1] if start[0] else end[1]
        # Validate duration even when reduced motion will make it instantaneous.
        self._tween = Tween(0, 1, duration, self._publish, easing=easing, on_complete=on_complete)
        if from_value.reduced_motion or to_value.reduced_motion:
            self._tween.duration = 0

    @property
    def status(self) -> AnimationStatus:
        return self._tween.status

    @property
    def elapsed(self) -> float:
        return self._tween.elapsed

    @property
    def progress(self) -> float:
        return self._tween.progress

    def start(self) -> ThemeTransition:
        self._tween.start()
        return self

    def advance(self, delta_seconds: float) -> float:
        return self._tween.advance(delta_seconds)

    def cancel(self) -> bool:
        return self._tween.cancel()

    def _publish(self, progress: float) -> None:
        if progress <= 0:
            self.update(self.from_value)
            return
        if progress >= 1:
            self.update(self.to_value)
            return
        colors = {role: mix_linear_colors(self._source[role], self._target[role], progress)
                  for role in _ROLES}
        paint = {role: mix_linear_colors(a, b, progress) for role, (a, b) in self._paint.items()}
        if self.protect_text_contrast:
            for name, backgrounds in _TEXT_BACKGROUNDS.items():
                role = cast(ColorRole, name)
                surfaces = [colors[cast(ColorRole, bg)] for bg in backgrounds]
                if colors[role].a != 1 or any(bg.a != 1 for bg in surfaces):
                    continue

                def score(color: Color, surfaces: list[Color] = surfaces) -> float:
                    return min(linear_contrast_ratio(color, bg) for bg in surfaces)

                if score(colors[role]) < 4.5:
                    paint.setdefault(role, colors[role])
                    candidates = [colors[role], self._source[role], self._target[role],
                                  Color(0, 0, 0), Color(1, 1, 1)]
                    colors[role] = max((c for c in candidates if c.a == 1), key=score)
        swatches = {role: color.to_srgb_hex() for role, color in colors.items()}
        decorations = tuple((role, swatches[role], color.to_srgb_hex())
                            for role, color in paint.items() if color != colors[role])
        palette = (_FramePalette(**swatches, decorations=decorations)
                   if decorations else Palette(**swatches))
        radius = ((1 - progress) * self.from_value.control_radius
                  + progress * self.to_value.control_radius)
        style = _mix_material(self.from_value.surface_style, self.to_value.surface_style, progress)
        light = _mix_lighting(self.from_value.card_lighting, self.to_value.card_lighting, progress)
        theme = replace(self.from_value, palette=palette, control_radius=radius,
                        surface_style=style, card_lighting=light,
                        button_style=_mix_buttons(self.from_value, self.to_value, progress),
                        motion_duration=self.to_value.motion_duration)
        if self._overlay:
            start, end, samples = self._overlay
            theme = _MaterialFrame(
                **{f.name: getattr(theme, f.name) for f in fields(Theme)},
                acrylic_amount=start + (end - start) * progress, acrylic_samples=samples,
            )
        self.update(theme)
