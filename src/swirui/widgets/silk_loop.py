"""A folded loop with a theme-aware face and a contrasting reverse."""

from __future__ import annotations

import colorsys
import math
from functools import lru_cache
from typing import TYPE_CHECKING

from swirui.animation import AnimationController, AnimationStatus, _SettlingTween, ease_in_out_cubic
from swirui.core import Component
from swirui.rendering import Color, Path2D, Point, Rect, SceneNode, SceneNodeKind
from swirui.rendering.scene import _PaintGroup, _SilkLoopBand
from swirui.theme import FUTURE_DARK, Theme

from .base import Widget

if TYPE_CHECKING:
    from swirui.window import Window

_SECTORS = 72
_STRIPS = 8


def _check_color(color: Color | None) -> None:
    if color is not None and (not isinstance(color, Color) or not all(
        math.isfinite(c) for c in (color.r, color.g, color.b, color.a)
    )):
        raise ValueError("Expected a finite Color or None.")


def _reverse(color: Color) -> Color:
    hue, saturation, value = colorsys.rgb_to_hsv(color.r, color.g, color.b)
    return Color(*colorsys.hsv_to_rgb((hue + .119) % 1, saturation, value), color.a)


@lru_cache(maxsize=3)
def _mesh(size: float, phase: float, twist: float) -> tuple[tuple[Path2D, ...], ...]:
    """Share vertices across sectors and both faces, including the wrap at 2π."""
    rows = []
    for sector in range(_SECTORS):
        a = sector * math.tau / _SECTORS
        inner = (.338 + (.031 + .066 * twist) * math.cos(3 * a + phase + 2.7)
                 + .043 * math.sin(2 * a + phase - .42))
        outer = (.855 + (.043 + .078 * twist) * math.cos(3 * a - phase + .85)
                 + .02 * math.sin(2 * a - phase))
        t = .445 + (.135 + .245 * twist) * math.sin(3 * a + phase - .68)
        fold = inner + (outer - inner) * t
        x, y = math.cos(a), math.sin(a)
        row = []
        for i in range(-_STRIPS, _STRIPS + 1):
            radius = fold + ((inner if i < 0 else outer) - fold) * abs(i) / _STRIPS
            row.append(Point((1 + x * radius) * size / 2, (1 + y * radius) * size / 2))
        rows.append(row)
    return tuple(
        tuple(Path2D((left[i], left[i + 1], right[i + 1], right[i]))
              for i in range(2 * _STRIPS))
        for left, right in zip(rows, rows[1:] + rows[:1], strict=True)
    )


def _blend(first: Color, second: Color, tint: float) -> Color:
    # Mix premultiplied pigments. A transparent reverse must not tint the face.
    x, y = first.a * (1 - tint), second.a * tint
    alpha = x + y
    if not alpha:
        return Color(0, 0, 0, 0)
    return Color((first.r * x + second.r * y) / alpha,
                 (first.g * x + second.g * y) / alpha,
                 (first.b * x + second.b * y) / alpha, alpha)


def _bands(
    key: str, box: Rect, material: tuple[Color, Color, float, float],
) -> list[SceneNode]:
    """Sample the two faces of rectangles.wgsl on a portable polar mesh."""
    first, second, turns, twist = material
    phase = turns * math.tau
    nodes: list[SceneNode] = []
    for sector, row in enumerate(_mesh(box.width, phase, twist)):
        a = (sector + .5) * math.tau / _SECTORS
        shine = .5 + .5 * math.cos(a + 1.96 - phase)
        roll = 3 * a + phase - .68
        bend = math.sin(roll - .87)
        for i, path in enumerate(row):
            front = i >= _STRIPS
            u = abs((i + .5) / _STRIPS - 1)
            if front:
                tint, ridge = .08 - .08 * bend, .54 + .26 * bend
                spread, light = .30, .04 + .96 * shine
            else:
                tint, ridge = .62 + .36 * bend, .40 - .27 * bend
                spread, light = .29, .77 - .70 * shine
            soft = math.exp(-((u - ridge) / (spread + .12 * math.sin(roll))) ** 2)
            rim = math.exp(-14 * (1 - u))
            shade = (.011 + .24 * u + 1.14 * soft if front else .006 + .14 * u + .72 * soft)
            glint = (.15 * soft ** 2 + .71 * soft ** 17 + .31 * rim) * light
            base = _blend(first, second, tint)
            amount = (shade + (.38 if front else .28) * rim) * (1 - glint)
            fill = Color(min(1., amount * base.r + .88 * glint),
                         min(1., amount * base.g + .97 * glint),
                         min(1., amount * base.b + glint), base.a)
            nodes.append(_SilkLoopBand(
                f"{key}:fold:{sector}:{i}", SceneNodeKind.PATH, box,
                path=path, fill=fill, hit_testable=False, silk_loop=None if nodes else material,
            ))
    return nodes


class SilkLoop(Widget):
    """Decorative folded satin in a centered square. No animation runs by default.

    Set phase in turns to move the fold and its highlights. Twist controls
    how far the fold travels between the edges (0 to 1). Colors are linear.
    With no overrides the face follows the theme accent and the reverse uses
    a neighboring hue. Both accept transparency.
    """

    def __init__(
        self, *, bounds: Rect, color: Color | None = None, secondary: Color | None = None,
        phase: float = 0., twist: float = .6, key: str | None = None,
        opacity: float = 1., z_index: int = 0, theme: Theme | None = None,
        animations: AnimationController | None = None,
    ) -> None:
        super().__init__(bounds=bounds, key=key, opacity=opacity, z_index=z_index)
        self._animations = animations
        self._turn: _SettlingTween | None = None
        self._color: Color | None = None
        self._secondary: Color | None = None
        self._phase = 0.
        self._twist = .6
        self.color = color
        self.secondary = secondary
        self.phase = phase
        self.twist = twist
        if theme is not None:
            self.theme = theme

    @property
    def color(self) -> Color | None:
        return self._color

    @color.setter
    def color(self, value: Color | None) -> None:
        _check_color(value)
        if self._color != value:
            self._color = value
            self.invalidate(reason="color")

    @property
    def secondary(self) -> Color | None:
        return self._secondary

    @secondary.setter
    def secondary(self, value: Color | None) -> None:
        _check_color(value)
        if self._secondary != value:
            self._secondary = value
            self.invalidate(reason="color")

    @property
    def phase(self) -> float:
        return self._phase

    @phase.setter
    def phase(self, turns: float) -> None:
        if not math.isfinite(turns):
            raise ValueError("phase must be finite.")
        self._cancel_turn()
        self._set_phase(turns)

    def _set_phase(self, turns: float) -> None:
        value = turns % 1.
        if value == 1.:  # A small negative fraction can round up after wrapping.
            value = 0.
        if value != self._phase:
            self._phase = value
            self.invalidate(reason="effect")

    @property
    def twist(self) -> float:
        return self._twist

    @twist.setter
    def twist(self, value: float) -> None:
        if not 0. <= value <= 1.:
            raise ValueError("twist must be between 0 and 1.")
        if self._twist != value:
            self._twist = float(value)
            self.invalidate(reason="effect")

    def turn_by(self, turns: float = .25, *, duration: float = 1.6) -> None:
        """Advance from the current fold, optionally easing over duration seconds.

        One turn returns to the starting pose. Assign phase to scrub directly.
        A reduced-motion theme or missing animation clock applies the end pose.
        """
        if not math.isfinite(turns) or not math.isfinite(duration) or duration < 0:
            raise ValueError("Expected finite turns and a finite, non-negative duration.")
        self._cancel_turn()
        clock = self._animations
        theme = self.effective_theme or FUTURE_DARK
        target = self.phase + turns
        if (not duration or not turns or clock is None or clock.disposed
                or self.mounted_window is not clock.window or not self._motion_allowed()
                or theme.reduced_motion or not theme.motion_duration):
            self._set_phase(target)
            return
        # Wrap samples, not the target. A turn from .9 to 1.1 crosses zero.
        self._turn = _SettlingTween(self.phase, target, duration, self._sample,
                                    easing=ease_in_out_cubic)
        clock.play(self._turn)

    def _motion_allowed(self) -> bool:
        node: Component | None = self
        while node is not None:
            if not node.enabled or not node.visible:
                return False
            node = node.parent
        return True

    def _sample(self, turns: float) -> None:
        motion = self._turn
        if motion is None:
            return
        if motion.progress == 1. or motion.status is AnimationStatus.CANCELLED:
            self._turn = None
        elif not self._motion_allowed():
            self._cancel_turn(finish=True)
            return
        self._set_phase(turns)

    def _cancel_turn(self, *, finish: bool = False) -> None:
        if self._turn is not None and self._animations is not None:
            old, self._turn = self._turn, None
            self._animations.cancel(old)
            if finish:
                self._set_phase(old.to_value)

    def on_update(self, *, reason: str, source: Component) -> None:
        super().on_update(reason=reason, source=source)
        if reason in ("enabled", "visible") and not (self.enabled and self.visible):
            self._cancel_turn(finish=True)

    def on_unmount(self, window: Window) -> None:
        self._cancel_turn(finish=True)
        super().on_unmount(window)

    def on_theme_changed(self, previous: Theme | None, current: Theme | None) -> None:
        super().on_theme_changed(previous, current)
        if current and (current.reduced_motion or not current.motion_duration):
            self._cancel_turn(finish=True)

    def build_scene_node(self) -> SceneNode:
        b, key = self.bounds, self.key
        group = _PaintGroup(key, SceneNodeKind.GROUP, b, opacity=self.opacity,
                            z_index=self.z_index, hit_testable=False)
        size = min(b.width, b.height)
        if size < 1.:
            return group
        box = Rect(b.x + (b.width - size) / 2, b.y + (b.height - size) / 2, size, size)
        color = self.color or (self.effective_theme or FUTURE_DARK).decorative_color("accent")
        material = color, self.secondary or _reverse(color), self.phase, self.twist
        group.children.append(_SilkLoopBand(
            key, SceneNodeKind.RECTANGLE, box, hit_testable=False, silk_loop=material,
        ))
        group.defer_paint(_SilkLoopBand, lambda: _bands(key, box, material))
        return group
