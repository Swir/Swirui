"""Edit saturation and brightness together, with separate hue and opacity tracks."""

from __future__ import annotations

import colorsys
from collections.abc import Iterator
from functools import lru_cache
from typing import Literal

from swirui.core import Event, state_transaction
from swirui.rendering.geometry import Color, CornerRadius, Point, Rect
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


class ColorPlane(ColorPicker):
    """A two-dimensional HSV(A) picker. Give it about 360 × 150 logical pixels.

    Horizontal motion sets saturation, upward motion increases brightness.
    Arrow keys move the handle by one percent. Page Up/Down change hue by
    one degree, or opacity by one percent with Shift when alpha is enabled.
    Value, HEX and color_changed follow ColorPicker's encoded sRGB convention.
    Set stacked=True to place full-width tracks below the plane. This layout
    leaves the preview and HEX display to the surrounding editor.
    """

    _vertical_grab: tuple[float, float]
    _RADIUS = 9.0

    def __init__(
        self, *, bounds: Rect, value: Color | None = None, show_alpha: bool = True,
        stacked: bool = False, key: str | None = None, font_family: str | None = None,
        theme: Theme | None = None, opacity: float = 1.0, z_index: int = 0,
        accessible_name: str = "Color picker", accessible_description: str | None = None,
    ) -> None:
        self._stacked = stacked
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

    def _stack_metrics(self) -> tuple[float, float]:
        # At least half the available height belongs to the two-axis control.
        # Allow room for the handle and the thumb overhang between adjacent rows.
        height = max(0., self.bounds.height - 2 * self._PADDING)
        pitch = min(self._TRACK_HEIGHT + 18, height / (4 if self.show_alpha else 2))
        return pitch, pitch / 2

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

    def _grab_thumb(self, channel: ColorChannel, x: float, y: float) -> None:
        super()._grab_thumb(channel, x, y)
        if channel == "saturation":
            self._vertical_grab = self._value, y - self._handle(self.plane_bounds()).y

    def _drag_to(self, channel: ColorChannel, x: float, y: float | None, event: Event) -> None:
        if channel != "saturation":
            super()._drag_to(channel, x, y, event)
            return
        plane = self.plane_bounds()
        if y is None or plane.width <= 0 or plane.height <= 0:
            return
        saturation = self._value_from_x(channel, x)
        if self._thumb_grab is None:
            value = _clamp_unit((plane.bottom - y) / plane.height)
        else:
            start, offset = self._vertical_grab
            start_y = plane.y + (1 - start) * plane.height + offset
            value = _clamp_unit(start + (start_y - y) / plane.height)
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
        center = self._handle(plane)
        for name, radius, ink in (
            ("outline", self._RADIUS, Color(0, 0, 0, .9)),
            ("ring", self._RADIUS - 1.5, Color(1, 1, 1)),
            ("color", self._RADIUS - 4, _linear_color(self.value).with_alpha(1)),
        ):
            root.children.append(SceneNode(
                key=f"{self.key}:handle:{name}", kind=SceneNodeKind.RECTANGLE,
                bounds=Rect(center.x - radius, center.y - radius, 2 * radius, 2 * radius),
                fill=ink, corner_radius=CornerRadius.uniform(radius), z_index=4, hit_testable=False,
            ))

    def build_scene_node(self) -> SceneNode:
        root = self._panel()
        fields: _TileFields | None = {} if self.enabled else None
        self._append_focus(root)
        plane = self.plane_bounds()
        if plane.width <= 0 or plane.height <= 0:
            return root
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
        self._add_theme_focus_frame(root)
        _defer_tiles(root, fields)
        return root
