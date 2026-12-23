"""A compact, single-choice switch for short labels."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace
from typing import TYPE_CHECKING

from swirui.animation import AnimationController, _SettlingTween, ease_in_out_cubic
from swirui.core import AccessibilityNode, AccessibilityRole, Component, Event, state_transaction
from swirui.platforms import PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering.geometry import Color, CornerRadius, Rect, linear_contrast_ratio
from swirui.rendering.scene import SceneNode, SceneNodeKind
from swirui.theme import DEFAULT_THEME, Theme

from .base import Widget
from .measurement import measure_line_width, shorten_middle

if TYPE_CHECKING:
    from swirui.window import Window

_VK_LEFT, _VK_RIGHT, _VK_HOME, _VK_END = 0x25, 0x27, 0x24, 0x23


def _normalize_labels(labels: Sequence[str]) -> tuple[str, ...]:
    if (isinstance(labels, str) or not isinstance(labels, Sequence)
            or any(not isinstance(label, str) for label in labels)):
        raise TypeError("Expected a sequence of text labels.")
    normalized = tuple(label.strip() for label in labels)
    if len(normalized) < 2 or any(not s or len(s.splitlines()) != 1 for s in normalized):
        raise ValueError("Provide at least two nonempty single-line labels.")
    return normalized


def _pill(key: str, bounds: Rect, fill: Color, inset: float = 0.0) -> SceneNode:
    box = Rect(bounds.x + inset, bounds.y + inset,
               bounds.width - 2 * inset, bounds.height - 2 * inset)
    return SceneNode(key, SceneNodeKind.RECTANGLE, box, fill=fill, hit_testable=False,
                     corner_radius=CornerRadius.uniform(min(box.width, box.height) / 2))


class SegmentedControl(Widget):
    """Choose one label with a click, Left/Right, Home or End.

    Changes commit immediately. The changed event carries index, old_index,
    value and old_value (the labels), including for programmatic selections.
    Pass the window's animation controller to slide the selection pill.
    """

    def __init__(
        self, labels: Sequence[str], *, bounds: Rect, selected_index: int = 0,
        animations: AnimationController | None = None, theme: Theme | None = None,
        key: str | None = None, opacity: float = 1.0, z_index: int = 0,
        accessible_name: str = "Options", accessible_description: str | None = None,
    ) -> None:
        self._labels = _normalize_labels(labels)
        self._validate_index(selected_index)
        self._selected_index = selected_index
        self._animations = animations
        self._slide: _SettlingTween | None = None
        self._position = float(selected_index)
        self._fit_key: tuple[object, ...] | None = None
        self._captions: tuple[tuple[str, float], ...] = ()
        super().__init__(
            bounds=bounds, key=key, focusable=True, opacity=opacity, z_index=z_index,
            clip_to_bounds=True, accessibility_role=AccessibilityRole.GROUP,
            accessible_name=accessible_name, accessible_description=accessible_description,
        )
        self.accessible_value_text = self._labels[selected_index]
        self._bind_theme(theme, {}, fallback=DEFAULT_THEME)
        self._enable_theme_focus_frame()
        self.on("pointer_down", self._pointer_down)
        self.on("key_down", self._key_down)
        self.on("invalidated", self._on_invalidated)

    def _validate_index(self, index: int) -> None:
        if type(index) is not int or not 0 <= index < len(self._labels):
            raise ValueError("Index must refer to an existing segment.")

    @property
    def labels(self) -> tuple[str, ...]:
        """Replace captions in place, preserving the selection without emitting changed."""
        return self._labels

    @labels.setter
    def labels(self, value: Sequence[str]) -> None:
        labels = _normalize_labels(value)
        if len(labels) != len(self._labels):
            raise ValueError("Provide one label for each existing segment.")
        if labels != self._labels:
            self._labels = labels
            self._fit_key = None
            self.accessible_value_text = labels[self._selected_index]
            self.invalidate(reason="text")

    @property
    def selected_index(self) -> int:
        return self._selected_index

    @selected_index.setter
    def selected_index(self, index: int) -> None:
        self._validate_index(index)
        previous = self._selected_index
        if previous == index:
            return
        with state_transaction():
            self._selected_index = index
            self.accessible_value_text = self._labels[index]
            self._move_thumb(float(index))
            self.invalidate(reason="effect")
            self.emit("changed", index=index, old_index=previous,
                      value=self._labels[index], old_value=self._labels[previous])

    def segment_bounds(self, index: int) -> Rect:
        """Return the full logical hit area, including the edge around the pill."""
        self._validate_index(index)
        width = self.bounds.width / len(self._labels)
        return Rect(self.bounds.x + index * width, self.bounds.y, width, self.bounds.height)

    def accessibility_snapshot(self, *, focused: Component | None = None) -> AccessibilityNode:
        choices = tuple(
            AccessibilityNode(
                key=f"{self.key}:choice:{i}", role=AccessibilityRole.RADIO, name=label,
                description=None, enabled=self.enabled, focusable=False, focused=False,
                checked=i == self.selected_index, selected=i == self.selected_index,
            ) for i, label in enumerate(self._labels)
        )
        return AccessibilityNode(
            key=self.key, role=self.accessibility_role, name=self.accessible_name or self.name,
            description=self.accessible_description, enabled=self.enabled, focusable=self.focusable,
            focused=focused is self, value_text=self.accessible_value_text, children=choices,
        )

    def _input(self, event: Event, kind: PlatformEventKind) -> PlatformEvent | None:
        native = event.data.get("event")
        if (event.default_prevented or event.source is not self
                or not self.enabled or not self.visible
                or not isinstance(native, PlatformEvent) or native.kind != kind):
            return None
        if "window" in event.data:
            window = self.mounted_window
            if (window is None or window is not event.data["window"] or not window.can_focus(self)
                    or window.focused_component is not self):
                return None
        return native

    def _pointer_down(self, event: Event) -> None:
        native = self._input(event, PlatformEventKind.POINTER_DOWN)
        if native is None or native.button is not PointerButton.LEFT:
            return
        native = self._inverse_visual_event(native)
        if (native.x is None or native.y is None
                or not self.bounds.x <= native.x < self.bounds.right
                or not self.bounds.y <= native.y < self.bounds.bottom):
            return
        # Compare the same boundaries used for painting, even on fractional layouts.
        for index in reversed(range(len(self._labels))):
            if native.x >= self.segment_bounds(index).x:
                self.selected_index = index
                break
        event.prevent_default()

    def _key_down(self, event: Event) -> None:
        native = self._input(event, PlatformEventKind.KEY_DOWN)
        if native is None or native.ctrl or native.alt or native.meta:
            return
        count = len(self._labels)
        key = native.editing_key_code
        if key in (_VK_LEFT, _VK_RIGHT):
            self.selected_index = (self.selected_index + (1 if key == _VK_RIGHT else -1)) % count
        elif key in (_VK_HOME, _VK_END):
            self.selected_index = 0 if key == _VK_HOME else count - 1
        else:
            return
        event.prevent_default()

    def _move_thumb(self, end: float) -> None:
        clock = self._animations
        theme = self.effective_theme or DEFAULT_THEME
        start = self._position
        self._cancel_slide()
        if (clock is not None and not clock.disposed and self.mounted_window is clock.window
                and self.enabled and self.visible and start != end
                and not theme.reduced_motion and theme.motion_duration):
            duration = theme.motion_duration * min(1.0, abs(end - start))
            self._slide = _SettlingTween(start, end, duration, self._set_position,
                                         easing=ease_in_out_cubic)
            clock.play(self._slide)
        else:
            self._position = end

    def _set_position(self, position: float) -> None:
        if self._position != position:
            self._position = position
            self.invalidate(reason="switch_position")

    def _cancel_slide(self) -> None:
        if self._slide is not None and self._animations is not None:
            slide, self._slide = self._slide, None
            self._animations.cancel(slide)

    def _on_invalidated(self, event: Event) -> None:
        if (event.data.get("reason") in ("enabled", "visible")
                and not (self.enabled and self.visible)):
            self._cancel_slide()

    def on_theme_changed(self, previous: Theme | None, current: Theme | None) -> None:
        super().on_theme_changed(previous, current)
        if current and (current.reduced_motion or not current.motion_duration):
            self._cancel_slide()

    def on_unmount(self, window: Window) -> None:
        self._cancel_slide()
        self._fit_key = None
        super().on_unmount(window)

    def _fit(self, budget: float, size: float, family: str) -> tuple[tuple[str, float], ...]:
        window = self.mounted_window
        scale = window.scale if window else 1.0
        shaper = window._text_shaper if window else None
        key = (budget, size, family, scale, shaper)
        if self._fit_key != key:
            def measure(label: str) -> float:
                return math.ceil(measure_line_width(label, size, family, scale, shaper)) + 1

            captions = []
            for label in self._labels:
                width = measure(label)
                if width > budget:
                    label = shorten_middle(label, budget, measure)
                    width = measure(label)
                captions.append((label, width))
            self._captions = tuple(captions)
            self._fit_key = key
        return self._captions

    def build_scene_node(self) -> SceneNode:
        theme = self.effective_theme or DEFAULT_THEME
        focused = self.enabled and self._theme_focus_frame_focused
        root = _pill(self.key, self.bounds, theme.surface_color("focus" if focused else "border"))
        root.opacity = self.opacity * (1.0 if self.enabled else .5)
        root.z_index = self.z_index
        root.clip_to_bounds = True
        root.hit_testable = self.enabled
        segment = self.segment_bounds(0)
        unit = min(1.0, segment.height / 12, segment.width / 12)
        if unit <= 0:
            return root
        root.add(_pill(f"{self.key}:track", self.bounds, theme.surface_color("raised"),
                       (2 if focused else 1) * unit))
        box = replace(segment, x=segment.x + segment.width * self._position)
        accent = theme.surface_color("accent")
        thumb = _pill(f"{self.key}:thumb", box, accent, 4 * unit)
        root.add(thumb)
        if thumb.bounds.width <= 8 or thumb.bounds.height <= 3:
            return root
        ink = theme.text_color("on_accent")
        if linear_contrast_ratio(theme.surface_color("on_accent"), accent) < 4.5:
            ink = max((Color(0, 0, 0), Color(1, 1, 1)),
                      key=lambda color: linear_contrast_ratio(color, accent))
        size = min(13.0, thumb.bounds.height * .6)
        captions = self._fit(thumb.bounds.width - 8, size, theme.font_family)
        for i, (label, width) in enumerate(captions):
            if not label:
                continue
            area = self.segment_bounds(i)
            height = size * 1.25
            bounds = Rect(area.x + (area.width - width) / 2,
                          area.y + (area.height - height) / 2, width, height)
            inside = thumb.bounds.x <= bounds.x and bounds.right <= thumb.bounds.right
            text = SceneNode(f"{self.key}:label:{i}", SceneNodeKind.TEXT, bounds, text=label,
                             font_size=size, font_family=theme.font_family, hit_testable=False,
                             fill=ink if inside else theme.text_color("text"))
            root.add(text)
            # A moving edge may bisect a glyph. Keep the contrasting ink over the pill.
            if not inside and thumb.bounds.intersection(bounds):
                clip = SceneNode(f"{text.key}:clip", SceneNodeKind.GROUP, thumb.bounds,
                                 hit_testable=False, clip_to_bounds=True)
                root.add(clip.add(replace(text, key=f"{text.key}:active", fill=ink)))
        return root
