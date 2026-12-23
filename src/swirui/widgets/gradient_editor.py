"""A retained, keyboard-accessible editor for a multi-stop button gradient."""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import replace

from swirui.core import AccessibilityRole, Event, state_transaction
from swirui.platforms import PlatformEvent, PlatformEventKind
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
_CHECKER = Color.from_srgb_hex("#919BB2")
_SWATCH_MIN_HEIGHT = 56.
_SWATCH_MIN_WIDTH = 8.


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
    With show_swatches, the lower row selects colors without moving their stops.
    Insert or Enter samples the largest gap. Delete or Backspace keeps at least two stops.
    Listen for changed to receive a new immutable ButtonStyle, and
    selection_changed to follow the active index without changing the style.
    """

    thumb_size = 36.0
    track_height = 18.0

    def __init__(
        self, value: ButtonStyle, *, bounds: Rect, selected_index: int = 0,
        show_swatches: bool = False, key: str | None = None, theme: Theme | None = None,
        opacity: float = 1.0, z_index: int = 0,
        accessible_name: str | None = None, accessible_description: str | None = None,
    ) -> None:
        _validate(value, selected_index)
        if not isinstance(show_swatches, bool):
            raise TypeError("show_swatches must be a bool.")
        self._show_swatches = show_swatches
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
    def show_swatches(self) -> bool:
        """Show equal-width color targets when the editor has room for a second row."""
        return self._show_swatches

    @show_swatches.setter
    def show_swatches(self, value: bool) -> None:
        if not isinstance(value, bool):
            raise TypeError("show_swatches must be a bool.")
        if self._show_swatches != value:
            self._show_swatches = value
            self.invalidate(reason="effect")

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

    def _press_at(self, event: Event, x: float, y: float | None) -> None:
        index = self._swatch_at(x, y)
        if index is not None:
            # A press can arrive at a new position without an intervening move.
            point = event.data.get("window_event", event.data.get("event"))
            if self._hovered and isinstance(point, PlatformEvent):
                clear_preview = (index == self.selected_index
                                 and self._preview_index(self._local_hover_event()) != index)
                self._hover_event = point
                if clear_preview:
                    self.invalidate(reason="effect")
            self.selected_index = index
            return
        super()._press_at(event, x, y)

    def _nearest_stop(self, value: float) -> int:
        offsets = self._offsets
        return min(
            range(len(offsets)), key=lambda i: (abs(value - offsets[i]), i != self.selected_index)
        )

    def _select_drag_thumb(self, value: float) -> float:
        self._drag_even = self._value.offsets is None
        self.selected_index = self._nearest_stop(value)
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
        selections = {
            _VK_HOME: 0, _VK_END: last, _VK_UP: max(0, self.selected_index - 1),
            _VK_DOWN: min(last, self.selected_index + 1),
        }
        if key is None or (key not in selections and key not in (
            _VK_LEFT, _VK_RIGHT, 0x2D, 0x0D, 0x2E, 0x08,
        )):
            return
        if self._dragging:
            # Commit the gesture first. Its anchor belongs to the old stop and
            # late pointer events must not overwrite a keyboard edit.
            value, index = self._value, self._selected_index
            self._drag_anchor = None
            window = self.mounted_window
            if window is None:
                self._on_capture_lost(event)
            else:
                window.release_pointer_capture(self)
            # A capture-lost observer can redirect focus or load a new ramp.
            if (self._dragging or self._keyboard_event(event) is None
                    or self._value != value or self._selected_index != index
                    or (window is not None and window.pointer_capture_component is not None)):
                event.prevent_default()
                return
        with state_transaction():
            # Even a clamped key can change the preview under a stationary pointer.
            if (self._hovered and not self._tip_from_keys
                    and (self._has_swatches() or self._tip_row())
                    and self._preview_index(self._local_hover_event()) != self.selected_index):
                self.invalidate(reason="effect")
            self._tip_from_keys = True
            if key in (_VK_LEFT, _VK_RIGHT):
                step = .001 if native.shift else .01
                self._move_to(self.selected_offset + (step if key == _VK_RIGHT else -step))
            elif key in selections:
                self.selected_index = selections[key]
            elif key in (0x2D, 0x0D):
                self.insert_stop()
            else:
                self.remove_stop()
        self._finish_keyboard_adjustment(event)

    def _keyboard_focus_indicator_key(self) -> str:
        return f"{self.key}:focus"

    def _tip_row(self) -> float:
        row = super()._tip_row()
        minimum = _SWATCH_MIN_HEIGHT if self._has_swatches() else self.thumb_size
        return row if self.bounds.height >= row + minimum else 0.

    def _has_swatches(self) -> bool:
        return (self.show_swatches and self.bounds.height >= _SWATCH_MIN_HEIGHT
                and self.bounds.width >= _SWATCH_MIN_WIDTH * len(self.value.colors))

    def _swatch_height(self) -> float:
        if not self._has_swatches():
            return 0.
        return min(34., self.bounds.height - self._tip_row() - self.thumb_size)

    def _track_geometry(self) -> tuple[float, float, float]:
        left, right, cy = super()._track_geometry()
        return left, right, cy - self._swatch_height() / 2

    def swatch_bounds(self, index: int) -> Rect | None:
        """Return the stop's selection target, or None when the lower row is hidden."""
        _validate(self.value, index)
        height = self._swatch_height()
        if not height:
            return None
        box = self.bounds
        unit = box.width / len(self.value.colors)
        left = box.x + index * unit
        right = box.right if index + 1 == len(self.value.colors) else box.x + (index + 1) * unit
        return Rect(left, box.bottom - height, right - left, height)

    def _swatch_at(self, x: float, y: float | None) -> int | None:
        height = self._swatch_height()
        if not height or y is None or y < self.bounds.bottom - height:
            return None
        count = len(self.value.colors)
        return max(0, min(count - 1, int((x - self.bounds.x) / self.bounds.width * count)))

    def _preview_index(self, pointer: PlatformEvent | None) -> int:
        if pointer is None or pointer.x is None:
            return self.selected_index
        index = self._swatch_at(pointer.x, pointer.y)
        if index is not None:
            return index
        return self._nearest_stop(self._value_at(pointer.x))

    def _on_pointer_move(self, event: Event) -> None:
        native = self._platform_event(event, PlatformEventKind.POINTER_MOVE)
        point = event.data.get("window_event", event.data.get("event"))
        if (self._hovered and not self._dragging and event.source is self
                and (self._has_swatches() or self._tip_row())
                and native is not None and isinstance(point, PlatformEvent)):
            last = self._hover_event
            if last is None or (last.x, last.y) != (point.x, point.y):
                previous = self.selected_index if self._tip_from_keys else self._preview_index(
                    self._local_hover_event()
                )
                self._hover_event = point
                self._tip_from_keys = False
                if previous != self._preview_index(native):
                    self.invalidate(reason="effect")
        super()._on_pointer_move(event)

    def _add_swatch(self, root: SceneNode, index: int, color: Color, preview: int) -> None:
        box = self.swatch_bounds(index)
        if box is None:
            return
        key = f"{self.key}:swatch:{index}"
        unit = min(1., box.width / 18, box.height / 22)
        pad = 1.5 * unit
        x, y = box.x + pad, box.y + 4
        w, h = box.width - 2 * pad, box.height - 5
        radius = min(w / 3, h / 3, 7.)

        def layer(suffix: str, inset: float, fill: Color) -> None:
            root.children.append(SceneNode(
                key + suffix, SceneNodeKind.RECTANGLE,
                Rect(x + inset, y + inset, w - 2 * inset, h - 2 * inset),
                fill=fill, corner_radius=CornerRadius.uniform(max(0., radius - inset)),
                hit_testable=False,
            ))

        selected = index == self.selected_index
        if selected or preview == index:
            layer(":rim", 0, self._focus if selected and self._focused else _WHITE)
            layer(":gap", 2 * unit if selected else unit, _DARK)
        inset = (4 if selected else 2 if preview == index else 0) * unit
        if color.a < 1:
            # The checker stays inside the rounded paint even at minimum width.
            layer(":base", inset, _WHITE)
            dx, dy = (w - 2 * inset) / 3, (h - 2 * inset) / 3
            for col, row in ((0, 1), (1, 0), (1, 2), (2, 1)):
                root.children.append(SceneNode(
                    f"{key}:tile:{col}:{row}", SceneNodeKind.RECTANGLE,
                    Rect(x + inset + col * dx, y + inset + row * dy, dx, dy),
                    fill=_CHECKER, hit_testable=False,
                ))
        layer("", inset, color)

    def build_scene_node(self) -> SceneNode:
        root = SceneNode(self.key, SceneNodeKind.RECTANGLE, self.bounds,
                         opacity=self.opacity * (1 if self.enabled else .5),
                         z_index=self.z_index, fill=Color(0, 0, 0, 0), hit_testable=self.enabled)
        left, right, cy = self._track_geometry()
        height = min(self.track_height, self.bounds.height)
        gradient = self._value.gradient
        assert gradient is not None
        preview = self.selected_index
        if (self._hovered and not self._tip_from_keys and not self._dragging
                and (self._has_swatches() or self._tip_row())):
            preview = self._preview_index(self._local_hover_event())
        if right > left and height > 0:
            rail = Rect(left, cy - height / 2, right - left, height)
            horizontal = replace(gradient, start=Point(0, .5), end=Point(1, .5))
            root.add(_gradient_track_fill(horizontal, f"{self.key}:rail", rail, rail,
                                          CornerRadius.uniform(height / 2)))
        # Each layer below is a fresh leaf with a unique key. Append directly
        # to avoid searching the growing list for duplicates on every frame.
        swatches = self._has_swatches()
        thumb = min(self.thumb_size, self.bounds.height, self.bounds.width)
        for i, stop in enumerate(gradient.stops):
            if swatches:
                self._add_swatch(root, i, stop.color, preview)
            selected = i == self._selected_index
            if thumb <= 0:
                continue
            size = thumb if selected else thumb * .69
            cx = left + (right - left) * stop.offset
            if i == preview and (self._focused or self._dragging or self._hovered):
                self._add_value_tip(root, self.key, stop.offset, cx)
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
                    root.children.append(SceneNode(
                        f"{self.key}:{i}:{layer}", SceneNodeKind.RECTANGLE,
                        Rect(cx - radius, cy - radius, 2 * radius, 2 * radius),
                        fill=fill, opacity=.78, corner_radius=CornerRadius.uniform(radius),
                        hit_testable=False, z_index=2 + layer,
                    ))
                continue
            width = min(size, max(12., gap)) if selected else size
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
                root.children.append(SceneNode(
                    key, SceneNodeKind.RECTANGLE,
                    Rect(cx - radius, cy - rise, 2 * radius, 2 * rise),
                    fill=fill, corner_radius=CornerRadius.uniform(radius),
                    hit_testable=False, z_index=(6 if selected else 2) + layer,
                ))
        return root
