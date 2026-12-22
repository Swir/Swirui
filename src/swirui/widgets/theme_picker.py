"""Compact theme selection with live swatches and full accessible variant names."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from swirui.core import AccessibilityNode, AccessibilityRole, Component, Event, state_transaction
from swirui.platforms import PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import CornerRadius, Rect, SceneNode, SceneNodeKind
from swirui.theme import DEFAULT_THEME, Theme
from swirui.theme_package import ThemePackage

from .base import Widget
from .measurement import measure_line_width, shorten_middle

if TYPE_CHECKING:
    from swirui.window import Window


def _choices(
    package: ThemePackage, keys: Sequence[str] | None, selected: str | None,
) -> tuple[tuple[str, ...], str]:
    if not isinstance(package, ThemePackage):
        raise TypeError("Expected a ThemePackage.")
    if isinstance(keys, str):
        raise TypeError("Pass variant keys as a sequence of names.")
    names = tuple(package.themes if keys is None else keys)
    if (not names or any(not isinstance(k, str) or k not in package.themes for k in names)
            or len(set(names)) != len(names)):
        raise ValueError("Choose one or more distinct keys from this theme package.")
    if selected is None:
        selected = package.default_theme if package.default_theme in names else names[0]
    if selected not in names:
        raise ValueError("The selected key must be one of the available variants.")
    return names, selected


class ThemePicker(Widget):
    """Step through a theme package with arrows, Home, End or a click.

    Pass keys to select a subset in a particular order. The package default
    is selected if available, otherwise the first key. The changed event
    carries value and old_value (variant keys) only when the selection changes.
    The application controls where to apply the selected theme.
    """

    def __init__(
        self, package: ThemePackage, *, bounds: Rect, selected_key: str | None = None,
        keys: Sequence[str] | None = None, theme: Theme | None = None,
        key: str | None = None, opacity: float = 1.0, z_index: int = 0,
        accessible_name: str = "Theme variant", accessible_description: str | None = None,
    ) -> None:
        self._keys, self._selected_key = _choices(package, keys, selected_key)
        self._package = package
        self._fit_key: tuple[object, ...] | None = None
        self._caption = ("", 0.0)
        super().__init__(
            bounds=bounds, key=key, opacity=opacity, z_index=z_index,
            focusable=True, clip_to_bounds=True, accessibility_role=AccessibilityRole.GROUP,
            accessible_name=accessible_name, accessible_description=accessible_description,
        )
        self.accessible_value_text = self._selected_key
        self._bind_theme(theme, {}, fallback=DEFAULT_THEME)
        self._enable_theme_focus_frame()
        self.on("key_down", self._navigate)
        self.on("pointer_down", self._navigate)

    @property
    def package(self) -> ThemePackage:
        return self._package

    @property
    def keys(self) -> tuple[str, ...]:
        return self._keys

    @property
    def selected_theme(self) -> Theme:
        return self.package.themes[self.selected_key]

    @property
    def selected_key(self) -> str:
        return self._selected_key

    @selected_key.setter
    def selected_key(self, value: str) -> None:
        if value not in self._keys:
            raise ValueError("The selected key must be one of the available variants.")
        self._update(self.package, self.keys, value)

    def set_package(
        self, package: ThemePackage, *, selected_key: str | None = None,
        keys: Sequence[str] | None = None,
    ) -> None:
        """Replace the choices atomically. Pass selected_key to keep an edited key."""
        names, selected = _choices(package, keys, selected_key)
        self._update(package, names, selected)

    def _update(self, package: ThemePackage, names: tuple[str, ...], selected: str) -> None:
        previous = self.selected_key
        if self.package is package and names == self.keys and selected == previous:
            return
        with state_transaction():
            self._package, self._keys, self._selected_key = package, names, selected
            self.accessible_value_text = selected
            self.invalidate(reason="effect")
            if previous != selected:
                self.emit("changed", old_value=previous, value=selected)

    def accessibility_snapshot(self, *, focused: Component | None = None) -> AccessibilityNode:
        choices = tuple(AccessibilityNode(
            key=f"{self.key}:choice:{k}", role=AccessibilityRole.RADIO, name=k,
            description=None, enabled=self.enabled, focusable=False, focused=False,
            checked=k == self.selected_key, selected=k == self.selected_key,
        ) for k in self.keys)
        return AccessibilityNode(
            key=self.key, role=self.accessibility_role, name=self.accessible_name or self.name,
            description=self.accessible_description, enabled=self.enabled, focusable=self.focusable,
            focused=focused is self, value_text=self.selected_key, children=choices,
        )

    def _navigate(self, event: Event) -> None:
        native = event.data.get("event")
        if (event.default_prevented or event.source is not self or not self.enabled
                or not self.visible or len(self.keys) < 2 or not isinstance(native, PlatformEvent)):
            return
        if "window" in event.data:
            window = self.mounted_window
            if (window is None or event.data["window"] is not window
                    or not window.can_focus(self) or window.focused_component is not self):
                return
        index = self.keys.index(self.selected_key)
        if event.type == "pointer_down" and native.kind == PlatformEventKind.POINTER_DOWN:
            box = self.bounds
            if (native.button is not PointerButton.LEFT or native.x is None or native.y is None
                    or not box.x <= native.x < box.right or not box.y <= native.y < box.bottom):
                return
            index += -1 if native.x < box.x + box.width / 2 else 1
        elif event.type == "key_down" and native.kind == PlatformEventKind.KEY_DOWN:
            if native.ctrl or native.meta or native.alt:
                return
            code = native.editing_key_code
            if code in (0x25, 0x27):
                index += -1 if code == 0x25 else 1
            elif code in (0x24, 0x23):
                index = 0 if code == 0x24 else -1
            else:
                return
        else:
            return
        self.selected_key = self.keys[index % len(self.keys)]
        event.prevent_default()

    def on_unmount(self, window: Window) -> None:
        self._fit_key = None  # The shaper belongs to the window.
        super().on_unmount(window)

    def _fit(self, width: float, size: float, family: str) -> tuple[str, float]:
        window = self.mounted_window
        scale = window.scale if window else 1.0
        shaper = window._text_shaper if window else None
        key = (self.selected_key, width, size, family, scale, shaper)
        if key != self._fit_key:
            def measure(text: str) -> float:
                return math.ceil(measure_line_width(text, size, family, scale, shaper)) + 1

            caption = self.selected_key
            if measure(caption) > width:
                caption = shorten_middle(caption, width, measure)
            self._caption = caption, float(measure(caption))
            self._fit_key = key
        return self._caption

    def build_scene_node(self) -> SceneNode:
        theme = self.effective_theme or DEFAULT_THEME
        focused = self.enabled and self._theme_focus_frame_focused
        box = self.bounds
        unit = min(1.0, box.width / 112, box.height / 32)
        root = SceneNode(
            self.key, SceneNodeKind.RECTANGLE, box, clip_to_bounds=True, z_index=self.z_index,
            fill=theme.surface_color("focus" if focused else "border"),
            corner_radius=CornerRadius.uniform(min(box.width, box.height) / 2),
            opacity=self.opacity * (1.0 if self.enabled else .5), hit_testable=self.enabled,
        )
        if unit <= 0:
            return root
        cy = box.y + box.height / 2
        inset = (2 if focused else 1) * unit
        inside = Rect(box.x + inset, box.y + inset, box.width - 2 * inset, box.height - 2 * inset)
        root.add(SceneNode(
            f"{self.key}:face", SceneNodeKind.RECTANGLE, inside, hit_testable=False,
            fill=theme.surface_color("raised"),
            corner_radius=CornerRadius.uniform(min(inside.width, inside.height) / 2),
        ))

        def text(key: str, label: str, x: float, width: float, size: float) -> None:
            root.add(SceneNode(
                f"{self.key}:{key}", SceneNodeKind.TEXT,
                Rect(x, cy - size * .625, width, size * 1.25), text=label,
                font_size=size, font_family=theme.font_family, fill=theme.text_color("text"),
                hit_testable=False,
            ))

        margin = 12 * unit
        if len(self.keys) > 1:
            margin = 28 * unit
            text("prev", "‹", box.x + 11 * unit, 16 * unit, 20 * unit)
            text("next", "›", box.right - 19 * unit, 16 * unit, 20 * unit)
        left = box.x + margin
        budget = box.width - 2 * margin
        size = 14 * unit
        caption, width = self._fit(budget, size, theme.font_family)
        # Prefer a whole name over swatches when space is tight.
        if budget >= max(82 * unit, width + 39 * unit):
            selected = self.selected_theme
            style = selected.button_style
            gradient = style.gradient if style else None
            colors = ((gradient.color_at(0), gradient.color_at(.5), gradient.color_at(1))
                      if gradient else (selected.surface_color("accent"),))
            dots = (39 if gradient else 23) * unit
            left += (budget - dots - width) / 2
            for i, swatch in enumerate(colors):
                x = left + i * 8 * unit
                root.add(SceneNode(
                    f"{self.key}:swatch:{i}", SceneNodeKind.RECTANGLE,
                    Rect(x, cy - 7 * unit, 14 * unit, 14 * unit), fill=swatch,
                    corner_radius=CornerRadius.uniform(7 * unit), hit_testable=False,
                ))
            left += dots
        else:
            left += (budget - width) / 2
        if caption:
            text("label", caption, left, width, size)
        return root
