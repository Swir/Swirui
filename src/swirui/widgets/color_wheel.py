"""A continuous HSV hue and saturation wheel, plus brightness and opacity."""

from __future__ import annotations

import colorsys
import math
from collections.abc import Iterator
from functools import lru_cache
from typing import Literal

from swirui.core import Event, state_transaction
from swirui.rendering.geometry import Color, CornerRadius, Path2D, Point, Rect
from swirui.rendering.scene import SceneNode, SceneNodeKind, _ColorWheelTile
from swirui.theme import Theme

from .color_picker import (
    _HUE_OFFSETS,
    _VK_DOWN,
    _VK_LEFT,
    _VK_NEXT,
    _VK_PRIOR,
    _VK_RIGHT,
    _VK_UP,
    ColorChannel,
    _append_tiles,
    _defer_tiles,
    _Harmony,
    _linear_color,
    _TileFields,
)
from .color_plane import _ColorField

_RINGS, _SECTORS = 12, 72


def _polar(hue: float, saturation: float) -> Point:
    angle = hue * math.tau
    return Point(math.sin(angle) * saturation, -math.cos(angle) * saturation)


@lru_cache(maxsize=_RINGS * _SECTORS * 2)
def _wedge(size: float, ring: int, sector: int) -> Path2D:
    """Older renderers draw wedges. The native field only needs the first one."""
    def point(i: int, j: int) -> Point:
        v = _polar((j % _SECTORS) / _SECTORS, i / _RINGS)
        return Point((1 + v.x) * size / 2, (1 + v.y) * size / 2)

    points: tuple[Point, ...] = (
        point(ring, sector), point(ring + 1, sector), point(ring + 1, sector + 1),
    )
    if ring:
        points += (point(ring, sector + 1),)
    return Path2D(points)


class ColorWheel(_ColorField):
    """Choose hue clockwise from red at twelve, and saturation from center to rim.

    Brightness and optional opacity have separate tracks below the disc. Give
    the panel about 320 × 400 logical pixels. Hold Shift for precise dragging.
    Left/Right change hue, Up/Down saturation, Page Up/Down brightness and
    Shift+Page Up/Down opacity. Values and color_changed use encoded sRGB.
    """

    _RADIUS = 11.
    _wheel_start: tuple[float, float]

    def __init__(
        self, *, bounds: Rect, value: Color | None = None, show_alpha: bool = True,
        drag_preview: bool = False, harmony: _Harmony | None = None,
        key: str | None = None, font_family: str | None = None,
        theme: Theme | None = None, opacity: float = 1.0, z_index: int = 0,
        accessible_name: str = "Color wheel", accessible_description: str | None = None,
    ) -> None:
        self._drag_preview = drag_preview
        super().__init__(
            bounds=bounds, value=value, show_alpha=show_alpha, key=key, font_family=font_family,
            theme=theme, opacity=opacity, z_index=z_index, accessible_name=accessible_name,
            accessible_description=accessible_description,
        )
        self.harmony = harmony

    @property
    def harmony(self) -> _Harmony | None:
        """Show linked hue markers. Set None to hide them."""
        return self._harmony

    @harmony.setter
    def harmony(self, value: _Harmony | None) -> None:
        if value is not None and value not in _HUE_OFFSETS:
            raise ValueError(f"Unknown color harmony {value!r}.")
        if value != self._harmony:
            self._harmony = value
            self.invalidate(reason="effect")

    def wheel_bounds(self) -> Rect:
        """The square around the color disc in authored logical coordinates."""
        pitch, _ = self._stack_metrics()
        b = self.bounds
        height = b.height - pitch * (2 if self.show_alpha else 1)
        size = max(0., min(b.width, height) - 2 * self._PADDING)
        return Rect(b.x + (b.width - size) / 2, b.y + (height - size) / 2, size, size)

    def plane_bounds(self) -> Rect:
        return self.wheel_bounds()

    def track_bounds(self, channel: ColorChannel) -> Rect:
        if channel not in self.channels:
            raise ValueError(f"Channel {channel!r} is not available.")
        if channel in ("hue", "saturation"):
            return self.wheel_bounds()
        pitch, height = self._stack_metrics()
        b = self.bounds
        bottom = b.bottom - self._PADDING
        if channel == "value" and self.show_alpha:
            bottom -= pitch
        return Rect(b.x + self._PADDING, bottom - height,
                    max(0., b.width - 2 * self._PADDING), height)

    def _handle(self, plane: Rect) -> Point:
        p = _polar(self._hue, self._saturation)
        radius = plane.width / 2
        return Point(plane.x + (1 + p.x) * radius, plane.y + (1 + p.y) * radius)

    def _thumb_outline(self, channel: ColorChannel, track: Rect) -> Rect:
        if track.height < 12 or not self.enabled:
            return super()._thumb_outline(channel, track)
        radius = min(self._RADIUS, track.height * .75)
        x = track.x + track.width * self.channel_value(channel)
        return Rect(x - radius, track.y + track.height / 2 - radius, radius * 2, radius * 2)

    def _append_track_handle(self, root: SceneNode, channel: ColorChannel, track: Rect) -> None:
        if track.height < 12 or not self.enabled:
            super()._append_track_handle(root, channel, track)
            return
        box = self._thumb_outline(channel, track)
        point = Point(box.x + box.width / 2, box.y + box.height / 2)
        self._append_marker(root, f"thumb:{channel}", point, box.width / 2, self.value)

    def _append_harmony(self, root: SceneNode, disc: Rect) -> None:
        if self._harmony is None:
            return
        radius = disc.width / 2
        handle = self._handle(disc)
        markers: list[Point] = []
        for degrees in _HUE_OFFSETS[self._harmony]:
            p = _polar(self._hue + degrees / 360, self._saturation)
            center = Point(disc.x + (1 + p.x) * radius, disc.y + (1 + p.y) * radius)
            # Near gray, preserve one clear grab target instead of piling up rings.
            if math.hypot(center.x - handle.x, center.y - handle.y) < self._RADIUS + 8:
                return
            if any(math.hypot(center.x - m.x, center.y - m.y) < 15 for m in markers):
                return
            markers.append(center)
        colors = self.harmony_colors()[1:]
        for i, (point, color) in enumerate(zip(markers, colors, strict=True)):
            self._append_marker(root, f"harmony:{i}", point, 6.5, color)

    def _append_dial(self, root: SceneNode, disc: Rect) -> None:
        """Mark the primary and secondary hues around the edge of larger wheels."""
        if disc.width < 148:
            return
        radius = disc.width / 2
        for i in range(12):
            hue = i / 12
            v = _polar(hue, radius + 8)
            x = disc.x + radius + v.x
            y = disc.y + radius + v.y
            size = 2.25 if i % 2 == 0 else 1.25
            rgb = colorsys.hsv_to_rgb(hue, .55, 1.)
            root.children.append(SceneNode(
                f"{self.key}:tick:{i}", SceneNodeKind.RECTANGLE,
                Rect(x - size, y - size, 2 * size, 2 * size),
                fill=_linear_color(Color(*rgb, .85 if i % 2 == 0 else .48)),
                corner_radius=CornerRadius.uniform(size), z_index=1, hit_testable=False,
            ))

    def _channel_hit(
        self, x: float, y: float,
    ) -> tuple[ColorChannel, Literal["caption", "thumb", "track"]] | None:
        disc = self.wheel_bounds()
        radius = disc.width / 2
        if radius <= 0:
            return None
        handle = self._handle(disc)
        if math.hypot(x - handle.x, y - handle.y) <= self._RADIUS:
            return "hue", "thumb"
        if math.hypot(x - disc.x - radius, y - disc.y - radius) <= radius:
            return "hue", "track"
        for channel in self.channels[2:]:
            track = self.track_bounds(channel)
            if self._thumb_outline(channel, track).contains(Point(x, y)):
                return channel, "thumb"
            if (track.x <= x <= track.right
                    and track.y - self._THUMB_OVERHANG <= y <= track.bottom + self._THUMB_OVERHANG):
                return channel, "track"
        return None

    def _grab_thumb(self, channel: ColorChannel, track: Rect, position: Point) -> None:
        if channel != "hue":
            super()._grab_thumb(channel, track, position)
            return
        handle = self._handle(track)
        self._wheel_start = self._hue, self._saturation
        self._thumb_grab = position.x - handle.x, position.y - handle.y

    def _drag_to(
        self, channel: ColorChannel, track: Rect, x: float, y: float | None, event: Event,
    ) -> None:
        if channel != "hue":
            super()._drag_to(channel, track, x, y, event)
            return
        if y is None:
            return
        radius = track.width / 2
        if self._thumb_grab is not None:
            # Accumulate the displacement in the disc, not in degrees. Crossing
            # twelve o'clock or passing through the center has no angle jump.
            start = _polar(*self._wheel_start)
            dx = x - (track.x + (1 + start.x) * radius) - self._thumb_grab[0]
            dy = y - (track.y + (1 + start.y) * radius) - self._thumb_grab[1]
            if not dx and not dy and self._wheel_start == (self._hue, self._saturation):
                return
            u = start.x + self._drag_delta(dx, radius)
            v = start.y + self._drag_delta(dy, radius)
        else:
            u, v = (x - track.x - radius) / radius, (y - track.y - radius) / radius
        distance = math.hypot(u, v)
        # Achromatic colors retain the last direction for the next saturation edit.
        hue = self._hue if distance < 1e-12 else math.atan2(u, -v) / math.tau % 1.
        saturation = 0. if distance < 1e-12 else min(1., distance)
        if (hue, saturation) != (self._hue, self._saturation):
            old = self.value
            self._hue, self._saturation = hue, saturation
            self._publish_change(old, input_event=event, channel_changed=True)

    def _adjust_key(self, key_code: int | None, shift: bool, event: Event) -> bool:
        channel: ColorChannel
        if key_code in (_VK_LEFT, _VK_RIGHT):
            channel = "hue"
        elif key_code in (_VK_UP, _VK_DOWN):
            channel = "saturation"
        elif key_code in (_VK_PRIOR, _VK_NEXT) and (not shift or self.show_alpha):
            channel = "alpha" if shift else "value"
        else:
            return False
        step = 1 if key_code in (_VK_RIGHT, _VK_UP, _VK_PRIOR) else -1
        with state_transaction():
            self.activate_channel(channel)
            if channel == "hue":
                # Keep a full keyboard revolution at 0° despite float conversion.
                degrees = round(self._hue * 360 + step, 12)
                value = (degrees % 360) / 360
            else:
                value = self.channel_value(channel) + step / 100
            self.set_channel_value(channel, value, input_event=event)
        return True

    def _preview_channels(self) -> str:
        if self._drag_channel == "hue":
            return f"H {self._hue * 360:.0f}°  S {self._saturation * 100:.0f}%"
        return super()._preview_channels()

    def build_scene_node(self) -> SceneNode:
        root = self._panel()
        disc = self.wheel_bounds()
        if disc.width < .01:
            return root
        self._plane_focus(root)
        fields: _TileFields | None = {} if self.enabled else None
        if self.enabled:
            hsv = Color(self._hue, self._saturation, self._value)
            key = self.key

            def tiles(compact: bool) -> Iterator[SceneNode]:
                for i in range(1 if compact else _RINGS * _SECTORS):
                    ring, sector = divmod(i, _SECTORS)
                    rgb = colorsys.hsv_to_rgb((sector + .5) / _SECTORS,
                                               (ring + .5) / _RINGS, hsv.b)
                    yield _ColorWheelTile(
                        f"{key}:wheel:{ring}:{sector}", SceneNodeKind.PATH, disc,
                        fill=_linear_color(Color(*rgb)), path=_wedge(disc.width, ring, sector),
                        color_field=(hsv, Color(0, 0, 0, 0), 6, 1, 1) if not i else None,
                        z_index=2, hit_testable=False,
                    )

            self._append_dial(root, disc)
            _append_tiles(root, fields, tiles)
            self._append_harmony(root, disc)
            self._append_handle(root, disc)
        else:
            root.add(SceneNode(
                f"{self.key}:wheel", SceneNodeKind.RECTANGLE, disc, fill=self._disabled_surface,
                corner_radius=CornerRadius.uniform(disc.width / 2), hit_testable=False,
            ))
        for channel in self.channels[2:]:
            self._append_track(root, channel, self.track_bounds(channel), fields)
        self._append_preview(root, disc)
        _defer_tiles(root, fields, _ColorWheelTile)
        return root
