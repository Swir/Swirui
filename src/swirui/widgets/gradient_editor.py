"""A retained, keyboard-accessible editor for a multi-stop button gradient."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import replace

from swirui.core import AccessibilityRole, Event, state_transaction
from swirui.rendering.geometry import Color, CornerRadius, Point, Rect
from swirui.rendering.scene import SceneNode, SceneNodeKind
from swirui.theme import ButtonStyle, Theme

from .base import _gradient_track_fill
from .slider import (
    _VK_DOWN,
    _VK_END,
    _VK_HOME,
    _VK_LEFT,
    _VK_RIGHT,
    _VK_UP,
    _slider_theme_styles,
    _SliderBase,
)

_DARK = Color(.012, .016, .028)
_WHITE = Color(1, 1, 1)


def _validate(value: ButtonStyle, index: int) -> None:
    if not isinstance(value, ButtonStyle):
        raise TypeError("GradientEditor requires a ButtonStyle.")
    if not value.colors:
        raise ValueError("GradientEditor requires at least two gradient colors.")
    if type(index) is not int or not 0 <= index < len(value.colors):
        raise ValueError("selected_index must refer to a gradient stop.")


class GradientEditor(_SliderBase):
    """Edit 2–32 sRGB stops on a horizontal rail, regardless of the preview angle.

    Drag a color or use Up/Down to select it and Left/Right to adjust it.
    Insert or Enter samples the largest gap. Delete or Backspace keeps at least two stops.
    Listen for changed to receive a new immutable ButtonStyle, and
    selection_changed to follow the active index without changing the style.
    """

    thumb_size = 36.0
    track_height = 18.0

    def __init__(
        self, value: ButtonStyle, *, bounds: Rect, selected_index: int = 0,
        key: str | None = None, theme: Theme | None = None,
        opacity: float = 1.0, z_index: int = 0,
        accessible_name: str | None = None, accessible_description: str | None = None,
    ) -> None:
        _validate(value, selected_index)
        self._value = value
        self._selected_index = selected_index
        self._minimum, self._maximum = 0.0, 1.0
        self._drag_even = False
        self._hovered = self._dragging = self._focused = False
        super().__init__(
            bounds=bounds, key=key, opacity=opacity, z_index=z_index, focusable=True,
            accessibility_role=AccessibilityRole.SLIDER,
            accessible_name=accessible_name or "Gradient stops",
            accessible_description=accessible_description,
        )
        self._bind_theme(theme, _slider_theme_styles())
        self._sync_accessibility()
        self._bind_drag()
        self.on("key_down", self._on_key_down)

    @property
    def value(self) -> ButtonStyle:
        return self._value

    @value.setter
    def value(self, value: ButtonStyle) -> None:
        _validate(value, 0)
        self._publish(value, min(self._selected_index, len(value.colors) - 1))

    @property
    def selected_index(self) -> int:
        return self._selected_index

    @selected_index.setter
    def selected_index(self, index: int) -> None:
        _validate(self._value, index)
        self._publish(self._value, index)

    @property
    def selected_color(self) -> str:
        return self._value.colors[self._selected_index]

    @selected_color.setter
    def selected_color(self, color: str) -> None:
        colors = list(self._value.colors)
        colors[self._selected_index] = color
        self.value = replace(self._value, colors=tuple(colors))

    @property
    def _offsets(self) -> tuple[float, ...]:
        if self._value.offsets is not None:
            return self._value.offsets
        count = len(self._value.colors)
        return tuple(i / (count - 1) for i in range(count))

    @property
    def selected_offset(self) -> float:
        return self._offsets[self._selected_index]

    @selected_offset.setter
    def selected_offset(self, offset: float) -> None:
        if type(offset) not in (float, int) or not 0 <= offset <= 1:
            raise ValueError("Offset must be a number between 0 and 1.")
        if offset != self.selected_offset:
            offsets = list(self._offsets)
            offsets[self._selected_index] = offset
            self.value = replace(self._value, offsets=tuple(offsets))

    def insert_stop(self, offset: float | None = None, color: str | None = None) -> bool:
        """Select a new stop, sampling the existing ramp unless a color is supplied."""
        offsets = list(self._offsets)
        if len(offsets) >= 32:
            return False
        if offset is None:
            start, end = max(zip([0., *offsets], [*offsets, 1.], strict=True),
                             key=lambda gap: gap[1] - gap[0])
            offset = (start + end) * .5
        if type(offset) not in (float, int) or not 0 <= offset <= 1:
            raise ValueError("Offset must be a number between 0 and 1.")
        index = bisect_left(offsets, offset)
        if index < len(offsets) and offsets[index] == offset:
            return False
        if color is None:
            gradient = self._value.gradient
            assert gradient is not None
            color = gradient.color_at(offset).to_srgb_hex()
        colors = list(self._value.colors)
        colors.insert(index, color)
        offsets.insert(index, offset)
        self._publish(replace(self._value, colors=tuple(colors), offsets=tuple(offsets)), index)
        return True

    def remove_stop(self) -> bool:
        """Remove the current stop and select its successor, or the new last stop."""
        i = self._selected_index
        colors, offsets = self._value.colors, self._offsets
        if len(colors) <= 2:
            return False
        value = replace(self._value, colors=colors[:i] + colors[i+1:],
                        offsets=offsets[:i] + offsets[i+1:])
        self._publish(value, min(i, len(value.colors) - 1))
        return True

    def _sync_accessibility(self) -> None:
        index, offsets = self._selected_index, self._offsets
        self.accessible_min_value = 0.0
        self.accessible_max_value = 1.0
        self.accessible_value = offsets[index]
        self.accessible_value_text = (
            f"{index + 1}/{len(offsets)} · {self.selected_color} · {offsets[index]:.1%}"
        )

    def _publish(self, value: ButtonStyle, index: int) -> None:
        old, previous = self._value, self._selected_index
        if old == value and previous == index:
            return
        with state_transaction():
            self._value, self._selected_index = value, index
            self._sync_accessibility()
            self.invalidate(reason="fill_gradient" if value != old else "effect")
            if old != value:
                self.emit("changed", old_value=old, value=value)
            if previous != index and self._selected_index == index:
                self.emit("selection_changed", old_index=previous, index=index)

    def _on_pointer_down(self, event: Event) -> None:
        with state_transaction():
            super()._on_pointer_down(event)

    def _select_drag_thumb(self, value: float) -> float:
        offsets = self._offsets
        self._drag_even = self._value.offsets is None
        self.selected_index = min(range(len(offsets)),
                                  key=lambda i: (abs(value - offsets[i]), i != self.selected_index))
        return self.selected_offset

    def _move_to(self, value: float) -> None:
        # Never force fine-grained imported stops onto the interactive grid.
        i, offsets = self._selected_index, self._offsets
        here = offsets[i]
        low = min(here, offsets[i - 1] + .001) if i else 0.
        high = max(here, offsets[i + 1] - .001) if i + 1 < len(offsets) else 1.
        self.selected_offset = max(low, min(value, high))

    def _update_drag(self, value: float, event: Event) -> None:
        if value == self.selected_offset:
            return
        if self._drag_anchor and value == self._drag_anchor[1]:
            # A round trip to the original grip restores even sub-pixel spacing.
            i, positions = self._selected_index, self._offsets
            if ((not i or positions[i - 1] < value)
                    and (i == len(positions) - 1 or value < positions[i + 1])):
                even = tuple(k / (len(positions) - 1) for k in range(len(positions)))
                if self._drag_even and (*positions[:i], value, *positions[i + 1:]) == even:
                    self.value = replace(self._value, offsets=None)
                else:
                    self.selected_offset = value
                return
        self._move_to(round(value, 3))

    def _on_key_down(self, event: Event) -> None:
        native = self._keyboard_event(event)
        if native is None:
            return
        key = native.editing_key_code
        last = len(self._value.colors) - 1
        if key in (_VK_LEFT, _VK_RIGHT):
            step = .001 if native.shift else .01
            self._move_to(self.selected_offset + (step if key == _VK_RIGHT else -step))
        elif key in (_VK_HOME, _VK_END, _VK_UP, _VK_DOWN):
            self.selected_index = {
                _VK_HOME: 0, _VK_END: last, _VK_UP: max(0, self.selected_index - 1),
                _VK_DOWN: min(last, self.selected_index + 1),
            }[key]
        elif key in (0x2D, 0x0D):
            self.insert_stop()
        elif key in (0x2E, 0x08):
            self.remove_stop()
        else:
            return
        self._finish_keyboard_adjustment(event)

    def _keyboard_focus_indicator_key(self) -> str:
        return f"{self.key}:focus"

    def _tip_row(self) -> float:
        row = super()._tip_row()
        return row if self.bounds.height >= row + self.thumb_size else 0.

    def build_scene_node(self) -> SceneNode:
        root = SceneNode(self.key, SceneNodeKind.RECTANGLE, self.bounds,
                         opacity=self.opacity * (1 if self.enabled else .5),
                         z_index=self.z_index, fill=Color(0, 0, 0, 0), hit_testable=self.enabled)
        left, right, cy = self._track_geometry()
        height = min(self.track_height, self.bounds.height)
        gradient = self._value.gradient
        assert gradient is not None
        if right > left and height > 0:
            rail = Rect(left, cy - height / 2, right - left, height)
            horizontal = replace(gradient, start=Point(0, .5), end=Point(1, .5))
            root.add(_gradient_track_fill(horizontal, f"{self.key}:rail", rail, rail,
                                          CornerRadius.uniform(height / 2)))
        for i, stop in enumerate(gradient.stops):
            bounds = self._thumb_bounds(stop.offset)
            selected = i == self._selected_index
            if bounds.width <= 0:
                continue
            size = bounds.width if selected else bounds.width * .69
            cx = bounds.x + bounds.width / 2
            # Use the actual local spacing, not the number of stops. A close
            # pair should not shrink the other swatches or change hit targets.
            gap = min(
                stop.offset - gradient.stops[i - 1].offset if i else 1.,
                gradient.stops[i + 1].offset - stop.offset if i + 1 < len(gradient.stops) else 1.,
            ) * (right - left)
            if not selected and gap < size:
                # Let the rail show the color. Two concentric dots keep the
                # marker discernible on both light and dark parts of a ramp.
                diameter = min(size, max(3., min(7., gap * .52)))
                for layer, (scale, fill) in enumerate(((1., _WHITE), (.62, _DARK))):
                    radius = diameter * scale / 2
                    root.add(SceneNode(
                        f"{self.key}:{i}:{layer}", SceneNodeKind.RECTANGLE,
                        Rect(cx - radius, cy - radius, 2 * radius, 2 * radius),
                        fill=fill, opacity=.78, corner_radius=CornerRadius.uniform(radius),
                        hit_testable=False, z_index=2 + layer,
                    ))
                continue
            if selected and (self._focused or self._dragging or self._hovered):
                self._add_value_tip(root, self.key, stop.offset, cx)
            width = min(size, max(12., gap * 1.35)) if selected else size
            # Two contrasting outlines keep each swatch visible even at matching colors.
            for layer, (scale, fill) in enumerate((
                (1., self._focus if selected and self._focused else _DARK),
                (.86, _WHITE), (.68, _DARK), (.61, stop.color),
            )):
                radius = width * scale / 2
                rise = radius + (size - width) / 2
                key = f"{self.key}:{i}:{layer}"
                if selected and layer == 0:
                    key = self._keyboard_focus_indicator_key()
                root.add(SceneNode(
                    key, SceneNodeKind.RECTANGLE,
                    Rect(cx - radius, cy - rise, 2 * radius, 2 * rise),
                    fill=fill, corner_radius=CornerRadius.uniform(radius),
                    hit_testable=False, z_index=(6 if selected else 2) + layer,
                ))
        return root
