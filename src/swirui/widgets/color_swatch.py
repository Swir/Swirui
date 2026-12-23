"""A pressable sRGB color sample with a live hexadecimal label."""

from __future__ import annotations

import math
from string import hexdigits

from swirui.core import AccessibilityNode, Component, build_accessibility_tree, state_transaction
from swirui.rendering.geometry import (
    Color,
    CornerRadius,
    Rect,
    linear_contrast_ratio,
    mix_linear_colors,
)
from swirui.rendering.scene import SceneNode, SceneNodeKind
from swirui.theme import DEFAULT_THEME, ButtonVariant, Theme

from .button import Button
from .color_picker import _linear_color
from .toggle import _checkmark_path

_LIGHT = Color.from_srgb_hex("#E8ECF4")
_DARK = Color.from_srgb_hex("#A0A9BB")
_BLACK, _WHITE = Color(0, 0, 0), Color(1, 1, 1)


def _color(value: Color | str) -> Color:
    if isinstance(value, Color):
        if not all(math.isfinite(c) for c in (value.r, value.g, value.b, value.a)):
            raise ValueError("Swatch color channels must be finite.")
        return value
    if not isinstance(value, str):
        raise TypeError("ColorSwatch requires a Color or a hexadecimal string.")
    code = value.strip().removeprefix("#")
    if len(code) not in (6, 8) or any(c not in hexdigits for c in code):
        raise ValueError("Use #RRGGBB or #RRGGBBAA for a color swatch.")
    return Color.from_hex(code)


class ColorSwatch(Button):
    """Preview an encoded sRGB color and listen for click to open your own editor.

    Setting value emits color_changed. Selection is controlled by the application
    and is independent of keyboard focus. Narrow tiles show just the sample.
    """

    _uses_button_style = False

    def __init__(
        self, value: Color | str, *, bounds: Rect, selected: bool = False,
        key: str | None = None, theme: Theme | None = None, opacity: float = 1,
        z_index: int = 0, accessible_name: str | None = None,
        accessible_description: str | None = None,
    ) -> None:
        self._value = _color(value)
        self._paint = _linear_color(self._value)
        self._selected = bool(selected)
        super().__init__(
            self.hex_value, bounds=bounds, key=key, theme=theme, variant=ButtonVariant.SECONDARY,
            font_size=15, padding=0, opacity=opacity, z_index=z_index,
            accessible_name=accessible_name, accessible_description=accessible_description,
        )
        self.accessible_checked = self.selected
        self.accessible_value_text = self.hex_value

    @property
    def value(self) -> Color:
        return self._value

    @value.setter
    def value(self, value: Color | str) -> None:
        old, new = self._value, _color(value)
        if old == new:
            return
        paint = _linear_color(new)
        with state_transaction():
            self._value, self._paint = new, paint
            code = self.hex_value
            self.accessible_value_text = code
            if code != self.text:
                self.text = code
            else:
                # A high precision picker can change color within one displayed byte.
                self.invalidate(reason="value")
            self.emit("color_changed", old_value=old, value=new, hex_value=code)

    @property
    def hex_value(self) -> str:
        c = self._value
        channels = (c.r, c.g, c.b) if c.a == 1 else (c.r, c.g, c.b, c.a)
        return "#" + "".join(f"{round(v * 255):02X}" for v in channels)

    def set_hex(self, value: str) -> ColorSwatch:
        if not isinstance(value, str):
            raise TypeError("set_hex requires a hexadecimal string.")
        self.value = value
        return self

    @property
    def selected(self) -> bool:
        return self._selected

    @selected.setter
    def selected(self, value: bool) -> None:
        if self._selected != bool(value):
            self._selected = bool(value)
            self.accessible_checked = self._selected
            self.invalidate(reason="selected")

    def accessibility_snapshot(self, *, focused: Component | None = None) -> AccessibilityNode:
        children = tuple(node for child in self.children
                         if (node := build_accessibility_tree(child, focused=focused)) is not None)
        return AccessibilityNode(
            key=self.key, role=self.accessibility_role, name=self.accessible_name or self.hex_value,
            description=self.accessible_description, enabled=self.enabled, focusable=self.focusable,
            focused=focused is self, checked=self.selected, selected=self.selected,
            value_text=self.accessible_value_text, children=children,
        )

    def _sample_bounds(self) -> Rect:
        b = self.bounds
        pad = min(8., min(b.width, b.height) * .18)
        if b.width < 116 or b.height < 26:
            return Rect(b.x + pad, b.y + pad, b.width - 2 * pad, b.height - 2 * pad)
        height = min(34., b.height - 2 * pad)
        width = min(height * 1.4, b.width * .25)
        return Rect(b.x + max(pad, (b.width - 190) / 2), b.y + (b.height - height) / 2,
                    width, height)

    def _content_bounds(self) -> Rect:
        b = self.bounds
        sample = self._sample_bounds()
        gap = min(20., b.height * .48)
        available = b.width - 2 * (sample.x - b.x) - sample.width - gap
        if available <= 0:
            return Rect(b.x, b.y, 0, 0)
        width = min(available, self._natural_label_width() + 3)
        height = self._font_size * 1.25
        return Rect(sample.right + gap + (available - width) / 2, b.y + (b.height - height) / 2,
                    width, height)

    def build_scene_node(self) -> SceneNode:
        root = super().build_scene_node()
        sample = self._sample_bounds()
        size = min(sample.width, sample.height)
        if size <= 0:
            return root
        theme = self.effective_theme or DEFAULT_THEME
        unit = min(1., size / 22)
        radius = min(self._corner_radius * .7, size / 3)

        def rect(key: str, box: Rect, fill: Color, rounding: float = 0.) -> None:
            root.children.append(SceneNode(
                f"{self.key}:{key}", SceneNodeKind.RECTANGLE, box, fill=fill,
                corner_radius=CornerRadius.uniform(rounding), hit_testable=False,
            ))

        for child in root.children:
            if child.kind is SceneNodeKind.TEXT:
                width = self._natural_label_width()
                child.font_size *= min(1., (child.bounds.width - 2) / width)
                background = self._current_background()
                ink = theme.surface_color("text")
                if (self.enabled and background.a == 1
                        and linear_contrast_ratio(ink, background) < 4.5):
                    child.fill = max(
                        (_BLACK, _WHITE), key=lambda c: linear_contrast_ratio(c, background),
                    )
                line = theme.surface_color("accent" if self.hovered else "border")
                x = sample.right + min(10., self.bounds.height * .24)
                divider = Rect(x, sample.y + size * .12, 1., sample.height - size * .24)
                rect("divider", divider, line)
                break

        if not self.enabled:
            root.opacity *= .72
        for layer, distance, ink in (
            ("selected", 3 * unit if self.selected else 0., theme.surface_color("accent")),
            ("rim", unit, theme.surface_color("text").with_alpha(.34)),
        ):
            if distance:
                rect(layer, Rect(sample.x - distance, sample.y - distance,
                                 sample.width + 2 * distance, sample.height + 2 * distance),
                     ink, radius + distance)
        if self.value.a < 1:
            # Odd grid counts leave all four corners to the rounded base.
            columns = 5 if sample.width >= sample.height * 5 / 3 else 3
            w, h = sample.width / columns, sample.height / 3
            rect("checker:0:0", sample, _LIGHT, radius)
            for row in range(3):
                for column in range(1 - row % 2, columns, 2):
                    rect(f"checker:{row}:{column}",
                         Rect(sample.x + w * column, sample.y + h * row, w, h), _DARK)
        rect("swatch", sample, self._paint, radius)
        if self.selected and size >= 12:
            # A color-matched rim can disappear. Keep a second cue even in grayscale.
            path = _checkmark_path(min(22., size * .84))
            width, height = path.bounds.width, path.bounds.height
            mark = Rect(sample.x + (sample.width - width) / 2,
                        sample.y + (sample.height - height) / 2, width, height)
            paint = self._paint.with_alpha(1)
            surfaces = [mix_linear_colors(tile, paint, self.value.a) for tile in (_LIGHT, _DARK)]
            ink = max((_BLACK, _WHITE), key=lambda c: min(
                linear_contrast_ratio(c, surface) for surface in surfaces
            ))
            root.children.append(SceneNode(
                f"{self.key}:mark", SceneNodeKind.PATH, mark, path=path, fill=ink,
                hit_testable=False, z_index=2,
            ))
        return root
