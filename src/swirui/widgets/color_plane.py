"""Edit saturation and brightness together, with separate hue and opacity tracks."""

from __future__ import annotations

import colorsys
from abc import abstractmethod
from collections.abc import Iterator
from functools import lru_cache
from typing import Literal

from swirui.core import Event, state_transaction
from swirui.rendering.geometry import Color, CornerRadius, Point, Rect, linear_contrast_ratio
from swirui.rendering.scene import SceneNode, SceneNodeKind, _ColorTile
from swirui.theme import Theme

from .color_picker import (
    _VK_DOWN,
    _VK_LEFT,
    _VK_NEXT,
    _VK_PRIOR,
    _VK_RIGHT,
    _VK_UP,
    ColorChannel,
    ColorPicker,
    _append_tiles,
    _clamp_unit,
    _defer_tiles,
    _linear_color,
    _text,
    _tile_path,
    _TileFields,
)

_COLUMNS, _ROWS = 24, 16


def _plane_color(hue: float, column: int, row: int) -> Color:
    return _linear_color(Color(*colorsys.hsv_to_rgb(
        hue, (column + .5) / _COLUMNS, 1 - (row + .5) / _ROWS,
    )))


@lru_cache(maxsize=8)
def _plane_colors(hue: float) -> tuple[Color, ...]:
    # Older renderers and affine scenes sample the same HSV function at tile centers.
    return tuple(
        _plane_color(hue, column, row)
        for row in range(_ROWS) for column in range(_COLUMNS)
    )


class _ColorField(ColorPicker):
    """Common capture preview, keyboard focus and handle for two-axis HSV fields."""

    _RADIUS = 9.0
    _drag_preview: bool
    _drag_start: Color | None = None

    @abstractmethod
    def plane_bounds(self) -> Rect:
        """The two-axis editing area before visual transforms."""

    @abstractmethod
    def _handle(self, plane: Rect) -> Point:
        """Return the center of the selection marker."""

    @property
    def drag_preview(self) -> bool:
        """Show the original and current swatches with a HEX readout during a drag."""
        return self._drag_preview

    @drag_preview.setter
    def drag_preview(self, value: bool) -> None:
        if value != self._drag_preview:
            self._drag_preview = value
            self.invalidate(reason="drag_preview")

    def _stack_metrics(self) -> tuple[float, float]:
        # At least half the available height belongs to the two-axis control.
        # Allow room for the handle and the thumb overhang between adjacent rows.
        height = max(0., self.bounds.height - 2 * self._PADDING)
        pitch = min(self._TRACK_HEIGHT + 18, height / (4 if self.show_alpha else 2))
        return pitch, pitch / 2

    def _append_handle(self, root: SceneNode, plane: Rect) -> None:
        self._append_marker(root, "handle", self._handle(plane), self._RADIUS, self.value)

    def _append_marker(
        self, root: SceneNode, key: str, center: Point, size: float, color: Color,
    ) -> None:
        for name, radius, ink in (
            ("outline", size, Color(0, 0, 0, .9)),
            ("ring", size - 1.5, Color(1, 1, 1)),
            ("color", size - min(4., size / 2), _linear_color(color).with_alpha(1)),
        ):
            root.children.append(SceneNode(
                key=f"{self.key}:{key}:{name}", kind=SceneNodeKind.RECTANGLE,
                bounds=Rect(center.x - radius, center.y - radius, 2 * radius, 2 * radius),
                fill=ink, corner_radius=CornerRadius.uniform(radius), z_index=4, hit_testable=False,
            ))

    def _drag_changed(self) -> None:
        if self._drag_channel is None:
            self._drag_start = None
        elif self._drag_start is None:
            self._drag_start = _linear_color(self.value)
        if self.drag_preview:
            self.invalidate(reason="drag_preview")

    def _drag_moved(self, previous: Point, *, channels_changed: bool) -> None:
        # Channel changes already invalidate the scene, even for gray or black.
        # With the handle fixed, only a pointer collision can move the readout.
        if self.drag_preview and not channels_changed:
            plane = self.plane_bounds()
            if self._preview_bounds(plane, previous) != self._preview_bounds(plane):
                self.invalidate(reason="drag_preview")

    def _preview_bounds(self, plane: Rect, pointer: Point | None = None) -> Rect | None:
        """Prefer the area above the handle. Protect the pointer during fine drags too."""
        center = self._handle(plane)
        pointer = pointer or self._drag_position or center
        # Use the padding around the spectrum without crossing into the strips.
        left, top = plane.x - 7, plane.y - 7
        right, bottom = plane.right + 7, plane.bottom + 7
        height = 54 if bottom - top >= 148 else 38
        width = min(right - left, 156 if height == 54 else 128)
        if width < 122:
            return None
        if height > bottom - top:
            return None
        gap = 19
        x = max(left, min(center.x - width / 2, right - width))
        y = max(top, min(center.y - height / 2, bottom - height))
        # Move sideways in shallow panels. The last four positions also cover
        # a captured pointer that has moved away from the actual selection.
        for px, py in (
            (x, max(top, center.y - gap - height)), (x, min(bottom - height, center.y + gap)),
            (center.x + gap, y), (center.x - gap - width, y),
            (left, top), (right - width, top), (left, bottom - height),
            (right - width, bottom - height),
        ):
            if px < left or px + width > right or py < top or py + height > bottom:
                continue
            if (px - 13 <= center.x <= px + width + 13
                    and py - 13 <= center.y <= py + height + 13):
                continue
            if (px - 12 <= pointer.x <= px + width + 12
                    and py - 12 <= pointer.y <= py + height + 12):
                continue
            return Rect(px, py, width, height)
        return None

    def _append_preview(self, root: SceneNode, plane: Rect) -> None:
        start = self._drag_start
        if not self.enabled or not self.drag_preview or start is None or self._drag_channel is None:
            return
        box = self._preview_bounds(plane)
        if box is None:
            return

        prefix = f"{self.key}:drag-preview"
        paper = self._surface.with_alpha(1)
        ink = self._foreground.with_alpha(1)
        if linear_contrast_ratio(ink, paper) < 4.5:
            ink = max((Color(0, 0, 0), Color(1, 1, 1)),
                      key=lambda color: linear_contrast_ratio(color, paper))
        compact = box.height < 50 or box.width < 144
        radius = min(self._corner_radius + 3, box.height / 3)

        def rect(key: str, bounds: Rect, color: Color, corners: CornerRadius) -> None:
            root.children.append(SceneNode(
                f"{prefix}:{key}", SceneNodeKind.RECTANGLE, bounds, fill=color,
                corner_radius=corners, z_index=6, hit_testable=False,
            ))

        x, y, w, h = box.x, box.y, box.width, box.height
        rect("shadow", Rect(x - 2, y + 1, w + 4, h + 3),
             Color(0, 0, 0, .28), CornerRadius.uniform(radius + 2))
        edge = self._accent_surface if self._drag_fine else ink.with_alpha(.42)
        rect("edge", Rect(x - 1, y - 1, w + 2, h + 2), edge, CornerRadius.uniform(radius + 1))
        rect("surface", box, paper, CornerRadius.uniform(radius))

        # Narrow starting swatch, wide current swatch. Paint both over the
        # same checkerboard so opacity changes are visible on any background.
        size = 24. if compact else 34.
        sx, sy = x + (7 if compact else 10), y + (h - size) / 2
        sw = round(size * 1.25)
        corner = min(size / 4, radius)
        rect("rim", Rect(sx - 1, sy - 1, sw + 2, size + 2), ink.with_alpha(.4),
             CornerRadius.uniform(corner + 1))
        current = _linear_color(self.value)
        if start.a < 1 or current.a < 1:
            rect("base", Rect(sx, sy, sw, size), Color(.75, .75, .75), CornerRadius.uniform(corner))
            for row in range(3):
                for col in range(1 - row % 2, 5, 2):
                    tile = Rect(sx + col * sw / 5, sy + row * size / 3, sw / 5, size / 3)
                    rect(f"tile:{row}:{col}", tile, Color(.25, .25, .25), CornerRadius())
        split = round(sw * .36)
        rect("start", Rect(sx, sy, split, size), start, CornerRadius(corner, 0, 0, corner))
        rect("current", Rect(sx + split, sy, sw - split, size), current,
             CornerRadius(0, corner, corner, 0))

        tx = sx + sw + (7 if compact else 10)
        text_width = box.right - tx - 4
        font = 13. if compact else 15.
        line = Rect(tx, y + (h - 20) / 2 if compact else y + 6, text_width, 20)
        root.children.append(_text(
            f"{prefix}:hex", line, self.hex_value, font, ink, self._font_family, z_index=7,
        ))
        if not compact:
            values = self._preview_channels()
            root.children.append(_text(
                f"{prefix}:channels", Rect(tx, y + 28, text_width, 18), values,
                12., ink.with_alpha(.86), self._font_family, z_index=7,
            ))

    def _preview_channels(self) -> str:
        if self._drag_channel == "alpha":
            return f"α {self._alpha * 100:.1f}%"
        if self._drag_channel == "value":
            return f"V {self._value * 100:.1f}%"
        return f"H {self._hue * 360:.1f}°"

    def _plane_focus(self, root: SceneNode) -> None:
        """Follow the panel's curved corners without covering the field or its handles."""
        theme = self._theme
        if theme is None:
            self._append_focus(root)
            return
        if not self.enabled or not self._theme_focus_frame_focused:
            return
        if self._background.a < 1 or self._corner_radius <= 0:
            self._add_theme_focus_frame(root)
            return
        # The scene clip is rectangular. Use a rounded outer face with an
        # opaque inset instead of extending the four edges across the corners.
        b = self.bounds
        root.fill = theme.surface_color("focus")
        root.children.append(SceneNode(
            f"{self.key}:inset", SceneNodeKind.RECTANGLE,
            Rect(b.x + 3, b.y + 3, b.width - 6, b.height - 6), fill=self._background,
            corner_radius=CornerRadius.uniform(max(0., self._corner_radius - 3)),
            hit_testable=False,
        ))


class ColorPlane(_ColorField):
    """A two-dimensional HSV(A) picker. Give it about 360 × 150 logical pixels.

    Horizontal motion sets saturation, upward motion increases brightness.
    Arrow keys move the handle by one percent. Page Up/Down change hue by
    one degree, or opacity by one percent with Shift when alpha is enabled.
    Value, HEX and color_changed follow ColorPicker's encoded sRGB convention.
    Set stacked=True to place full-width tracks below the plane. This layout
    leaves the preview and HEX display to the surrounding editor.
    Set drag_preview=True to compare the starting and current colors while
    dragging. Hold Shift during a drag for one tenth the usual speed.
    """

    _vertical_grab: tuple[float, float]

    def __init__(
        self, *, bounds: Rect, value: Color | None = None, show_alpha: bool = True,
        stacked: bool = False, drag_preview: bool = False,
        key: str | None = None, font_family: str | None = None,
        theme: Theme | None = None, opacity: float = 1.0, z_index: int = 0,
        accessible_name: str = "Color picker", accessible_description: str | None = None,
    ) -> None:
        self._stacked = stacked
        self._drag_preview = drag_preview
        super().__init__(
            bounds=bounds, value=value, show_alpha=show_alpha, key=key, font_family=font_family,
            theme=theme, opacity=opacity, z_index=z_index, accessible_name=accessible_name,
            accessible_description=accessible_description,
        )

    @property
    def stacked(self) -> bool:
        """Whether the hue and optional alpha strips sit below the plane."""
        return self._stacked

    @stacked.setter
    def stacked(self, value: bool) -> None:
        if value != self._stacked:
            self._stacked = value
            self.invalidate(reason="stacked")

    def plane_bounds(self) -> Rect:
        """Return the saturation/value area in logical window coordinates."""
        b, pad = self.bounds, self._PADDING
        if self.stacked:
            pitch, _ = self._stack_metrics()
            height = b.height - 2 * pad - pitch * (2 if self.show_alpha else 1)
            return Rect(b.x + pad, b.y + pad, max(0., b.width - 2 * pad), max(0., height))
        width = max(0., b.width - 2 * pad - self._COLUMN_GAP)
        side = min(width * .5, max(142., width * .38))
        return Rect(b.x + pad, b.y + pad, width - side, max(0., b.height - 2 * pad))

    def track_bounds(self, channel: ColorChannel) -> Rect:
        if channel not in self.channels:
            raise ValueError(f"Channel {channel!r} is not available.")
        plane = self.plane_bounds()
        if channel in ("saturation", "value"):
            return plane
        if self.stacked:
            pitch, height = self._stack_metrics()
            bottom = plane.bottom + pitch * (2 if channel == "alpha" else 1)
            return Rect(plane.x, bottom - height, plane.width, height)
        x = plane.right + self._COLUMN_GAP
        height = min(self._TRACK_HEIGHT, plane.height / 5)
        pitch = min(51., plane.height / 2)
        bottom = plane.bottom - (pitch if channel == "hue" and self.show_alpha else 0.)
        return Rect(x, bottom - height, max(0., self.bounds.right - self._PADDING - x), height)

    def _handle(self, plane: Rect) -> Point:
        return Point(plane.x + self._saturation * plane.width,
                     plane.y + (1 - self._value) * plane.height)

    def _channel_hit(
        self, x: float, y: float,
    ) -> tuple[ColorChannel, Literal["caption", "thumb", "track"]] | None:
        plane = self.plane_bounds()
        if plane.width <= 0 or plane.height <= 0:
            return None
        point = Point(x, y)
        center = self._handle(plane)
        if (x - center.x) ** 2 + (y - center.y) ** 2 <= self._RADIUS ** 2:
            return "saturation", "thumb"
        if plane.x <= x <= plane.right and plane.y <= y <= plane.bottom:
            return "saturation", "track"
        for channel in self.channels:
            if channel in ("saturation", "value"):
                continue
            track = self.track_bounds(channel)
            if self._thumb_outline(channel, track).contains(point):
                return channel, "thumb"
            if track.x <= x <= track.right:
                if track.y - self._THUMB_OVERHANG <= y <= track.bottom + self._THUMB_OVERHANG:
                    return channel, "track"
                if not self.stacked and track.y - 22 <= y < track.y:
                    return channel, "caption"
        return None

    def _grab_thumb(self, channel: ColorChannel, track: Rect, position: Point) -> None:
        super()._grab_thumb(channel, track, position)
        if channel == "saturation":
            self._vertical_grab = self._value, position.y - self._handle(track).y

    def _drag_to(
        self, channel: ColorChannel, track: Rect, x: float, y: float | None, event: Event,
    ) -> None:
        if channel != "saturation":
            super()._drag_to(channel, track, x, y, event)
            return
        if y is None:
            return
        saturation = self._value_from_x(track, x)
        if self._thumb_grab is None:
            value = _clamp_unit((track.bottom - y) / track.height)
        else:
            start, offset = self._vertical_grab
            dy = y - (track.y + (1 - start) * track.height) - offset
            value = _clamp_unit(start - self._drag_delta(dy, track.height))
        if saturation == self._saturation and value == self._value:
            return
        old = self.value
        self._saturation, self._value = saturation, value
        self._publish_change(old, input_event=event, channel_changed=True)

    def _adjust_key(self, key_code: int | None, shift: bool, event: Event) -> bool:
        channel: ColorChannel
        if key_code in (_VK_LEFT, _VK_RIGHT):
            channel = "saturation"
        elif key_code in (_VK_DOWN, _VK_UP):
            channel = "value"
        elif key_code in (_VK_PRIOR, _VK_NEXT) and (not shift or self.show_alpha):
            channel = "alpha" if shift else "hue"
        else:
            return False
        step = 1 if key_code in (_VK_RIGHT, _VK_UP, _VK_PRIOR) else -1
        with state_transaction():
            self.activate_channel(channel)
            delta = step / (360 if channel == "hue" else 100)
            self.set_channel_value(channel, self.channel_value(channel) + delta, input_event=event)
        return True

    def _append_plane(
        self, root: SceneNode, plane: Rect, fields: _TileFields | None,
    ) -> None:
        if not self.enabled:
            root.add(SceneNode(key=f"{self.key}:field", kind=SceneNodeKind.RECTANGLE,
                               bounds=plane, fill=self._disabled_surface, hit_testable=False))
            return
        width, height = plane.width / _COLUMNS, plane.height / _ROWS
        path = _tile_path(width, height)
        field = (Color(self._hue, self._saturation, self._value), Color(0, 0, 0, 0),
                 0, _COLUMNS, _ROWS)
        key, hue = self.key, self._hue

        def tiles(compact: bool) -> Iterator[SceneNode]:
            colors = (_plane_color(hue, 0, 0),) if compact else _plane_colors(hue)
            for index, color in enumerate(colors):
                row, column = divmod(index, _COLUMNS)
                yield _ColorTile(
                    key=f"{key}:field:{row}:{column}", kind=SceneNodeKind.PATH,
                    bounds=Rect(plane.x + column * width, plane.y + row * height, width, height),
                    path=path, fill=color, z_index=2, hit_testable=False,
                    color_field=field if index == 0 else None,
                )

        _append_tiles(root, fields, tiles)
        self._append_handle(root, plane)

    def _preview_channels(self) -> str:
        if self._drag_channel == "saturation":
            values = f"S {self._saturation * 100:.1f}  V {self._value * 100:.1f}"
            return values.replace("100.0", "100")
        return super()._preview_channels()

    def build_scene_node(self) -> SceneNode:
        root = self._panel()
        fields: _TileFields | None = {} if self.enabled else None
        plane = self.plane_bounds()
        if plane.width <= 0 or plane.height <= 0:
            return root
        self._plane_focus(root)
        hue = self.track_bounds("hue")
        ink = self._foreground if self.enabled else self._disabled_text
        if not self.stacked and hue.y - plane.y >= 48 and hue.width >= 130:
            swatch = Rect(hue.x, plane.y, hue.width - 114, min(34., hue.y - plane.y - 28))
            self._append_checkerboard(root, swatch, "preview", fields)
            root.children.append(SceneNode(
                key=f"{self.key}:preview", kind=SceneNodeKind.RECTANGLE, bounds=swatch,
                fill=_linear_color(self.value) if self.enabled else self._disabled_surface,
                z_index=2, hit_testable=False,
            ))
            root.children.append(_text(
                f"{self.key}:hex", Rect(swatch.right + 12, swatch.y, 102, 18),
                self.hex_value, 15., ink, self._font_family,
            ))
            if swatch.height >= 33:
                values = f"S {self._channel_text('saturation')}   V {self._channel_text('value')}"
                root.children.append(_text(
                    f"{self.key}:sv", Rect(swatch.right + 12, swatch.y + 18, 102, 16),
                    values, 12., ink, self._font_family,
                ))
        for channel in self.channels:
            if channel in ("saturation", "value"):
                continue
            track = self.track_bounds(channel)
            if not self.stacked and track.width >= 90 and plane.height >= 86:
                prefix = "H" if channel == "hue" else "α"
                text = f"{prefix}   {self._channel_text(channel)}"
                color = self._active_label_color() if (
                    self.enabled and channel == self.active_channel
                ) else ink
                root.children.append(_text(
                    f"{self.key}:value:{channel}", Rect(track.x, track.y - 23, track.width, 18),
                    text, 13., color, self._font_family,
                ))
            self._append_track(root, channel, track, fields)
        self._append_plane(root, plane, fields)
        self._append_preview(root, plane)
        _defer_tiles(root, fields)
        return root
