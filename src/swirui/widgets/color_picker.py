"""Retained professional color picker for SwirUI."""

from __future__ import annotations

import colorsys
import math
from collections.abc import Callable, Iterator
from functools import lru_cache
from string import hexdigits
from typing import Literal

from swirui.clipboard import ClipboardError
from swirui.core import AccessibilityNode, AccessibilityRole, Component, Event, state_transaction
from swirui.platforms import PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering.geometry import (
    Color,
    CornerRadius,
    Path2D,
    Point,
    Rect,
    linear_contrast_ratio,
    mix_linear_colors,
)
from swirui.rendering.scene import SceneNode, SceneNodeKind, _ColorTile, _PaintGroup
from swirui.theme import Theme

from .base import Widget
from .input import _command_edit_shortcut, _editing_key_code, _keyboard_backend

ColorChannel = Literal["hue", "saturation", "value", "alpha"]
_Harmony = Literal["analogous", "triadic", "split-complementary", "complementary", "square"]
_HUE_OFFSETS = {
    "analogous": (-30, 30),
    "triadic": (-120, 120),
    "split-complementary": (-150, 150),
    "complementary": (180,),
    "square": (90, 180, 270),
}

_VK_RETURN = 0x0D
_VK_SPACE = 0x20
_VK_PRIOR = 0x21
_VK_NEXT = 0x22
_VK_END = 0x23
_VK_HOME = 0x24
_VK_LEFT = 0x25
_VK_UP = 0x26
_VK_RIGHT = 0x27
_VK_DOWN = 0x28
_VK_C = 0x43
_VK_V = 0x56
# Win32 virtual keys and X11 keysyms. Cocoa supplies Shift on pointer events.
_SHIFT_KEYS = frozenset({0x10, 0xA0, 0xA1, 0xFFE1, 0xFFE2})

_BACKGROUND = Color.from_hex("#06101A")
_SURFACE = Color.from_hex("#0A1824")
_BORDER = Color.from_hex("#164D6B")
_FOREGROUND = Color.from_hex("#E9F8FF")
_MUTED = Color.from_hex("#8DA8B8")
_ACCENT = Color.from_hex("#62E5FF")
_DISABLED = Color.from_hex("#456273")
_CHANNELS: tuple[ColorChannel, ...] = ("hue", "saturation", "value", "alpha")
_LABELS: dict[ColorChannel, str] = {
    "hue": "Hue",
    "saturation": "Saturation",
    "value": "Value",
    "alpha": "Alpha",
}


def _platform_event(event: Event, kind: PlatformEventKind) -> PlatformEvent | None:
    candidate = event.data.get("event")
    if isinstance(candidate, PlatformEvent) and candidate.kind is kind:
        return candidate
    return None


def _clamp_unit(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _linear_color(color: Color) -> Color:
    """ColorPicker values and HEX are encoded sRGB; native shapes are linear."""
    def channel(value: float) -> float:
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
    return Color(channel(color.r), channel(color.g), channel(color.b), color.a)


@lru_cache(maxsize=32)
def _tile_path(width: float, height: float) -> Path2D:
    return Path2D((Point(0, 0), Point(width, 0), Point(width, height), Point(0, height)))


_TileFactory = Callable[[bool], Iterator[SceneNode]]
_TileFields = dict[int, _TileFactory]


def _append_tiles(root: SceneNode, fields: _TileFields | None, make: _TileFactory) -> None:
    # A single tile describes an entire analytical field to the native renderer.
    if fields is not None:
        fields[len(root.children)] = make
    root.children.extend(make(fields is not None))


def _defer_tiles(
    root: _PaintGroup, fields: _TileFields | None, material: type[_ColorTile] = _ColorTile,
) -> None:
    if not fields:
        return
    # Snapshot insertion order, including captions, handles and the focus frame.
    children = tuple(root.children)

    def make_children() -> list[SceneNode]:
        result: list[SceneNode] = []
        for index, child in enumerate(children):
            if index in fields:
                result.extend(fields[index](False))
            else:
                result.append(child)
        return result

    root.defer_paint(material, make_children)


def _gradient_color(channel: ColorChannel, ratio: float, hsv: Color) -> Color:
    hue, saturation, value = hsv.r, hsv.g, hsv.b
    if channel == "hue":
        return Color(*colorsys.hsv_to_rgb(ratio, 1.0, 1.0))
    if channel == "saturation":
        return Color(*colorsys.hsv_to_rgb(hue, ratio, value))
    if channel == "value":
        return Color(*colorsys.hsv_to_rgb(hue, saturation, ratio))
    return Color(*colorsys.hsv_to_rgb(hue, saturation, value), ratio)


def _hex_channel(value: float) -> int:
    return max(0, min(255, round(_clamp_unit(value) * 255.0)))


def _text(
    key: str,
    bounds: Rect,
    value: str,
    size: float,
    color: Color,
    family: str,
    *,
    z_index: int = 5,
) -> SceneNode:
    return SceneNode(
        key=key,
        kind=SceneNodeKind.TEXT,
        bounds=bounds,
        fill=color,
        text=value,
        font_size=size,
        font_family=family,
        z_index=z_index,
        hit_testable=False,
    )


class ColorPicker(Widget):
    """Focusable HSV(A) color picker with retained gradient tracks.

    Values, HSV channels and HEX use encoded sRGB; swatches and tracks convert
    to linear RGB for native rendering while preserving alpha.
    Gray retains the chosen hue. Black also retains the chosen saturation.
    Short panels arrange channels in two columns when each track has room.
    Click a channel caption or numeric readout to select it for keyboard adjustments.
    Hold Shift while dragging for one tenth of the normal movement. A click
    on a track still sets the channel directly, even with Shift held.
    Copy and paste the displayed RGB or RGBA hex code using Ctrl+C and Ctrl+V
    on Windows and X11, or Command+C and Command+V on macOS.
    Python remains the public API while every visual compiles into ordinary
    retained ``SceneNode`` primitives, so the existing Rust/wgpu pipeline owns
    native GPU submission without a separate widget renderer.
    """

    _PADDING = 14.0
    _PREVIEW_HEIGHT = 44.0
    _LABEL_HEIGHT = 16.0
    _TRACK_HEIGHT = 18.0
    _CHANNEL_GAP = 12.0
    _COLUMN_GAP = 16.0
    _MIN_COLUMN_WIDTH = 128.0
    _THUMB_OVERHANG = 4.0
    _GRADIENT_SEGMENTS = 128
    _background: Color
    _surface: Color
    _border: Color
    _foreground: Color
    _muted: Color
    _accent: Color
    _accent_surface: Color
    _disabled_text: Color
    _disabled_surface: Color
    _corner_radius: float
    _harmony: _Harmony | None = None

    def __init__(
        self,
        *,
        bounds: Rect,
        value: Color | None = None,
        show_alpha: bool = True,
        key: str | None = None,
        font_family: str | None = None,
        theme: Theme | None = None,
        opacity: float = 1.0,
        z_index: int = 0,
        accessible_name: str = "Color picker",
        accessible_description: str | None = None,
    ) -> None:
        initial = value or Color.from_hex("#0088FFFF")
        if not isinstance(initial, Color):
            raise TypeError("value must be a swirui.rendering.Color.")
        family = "Segoe UI" if font_family is None else str(font_family).strip()
        if not family:
            raise ValueError("font_family must not be empty.")
        hue, saturation, brightness = colorsys.rgb_to_hsv(initial.r, initial.g, initial.b)
        self._hue = float(hue)
        self._saturation = float(saturation)
        self._value = float(brightness)
        self._alpha = float(initial.a if show_alpha else 1.0)
        self._show_alpha = bool(show_alpha)
        self._font_family = family
        self._active_channel: ColorChannel = "hue"
        self._channel_labels = _LABELS
        self._channel_description = "Color channel"
        self._drag_channel: ColorChannel | None = None
        self._drag_position: Point | None = None
        self._drag_track: Rect | None = None
        self._drag_fine = False
        self._thumb_grab: tuple[float, float] | None = None
        self._focused = False
        super().__init__(
            bounds=bounds,
            key=key,
            opacity=opacity,
            z_index=z_index,
            clip_to_bounds=True,
            focusable=True,
            accessibility_role=AccessibilityRole.GROUP,
            accessible_name=accessible_name,
            accessible_description=accessible_description,
        )
        self._bind_theme(
            theme,
            {
                "_background": ("surface", "surface", _BACKGROUND),
                "_surface": ("surface", "raised", _SURFACE),
                "_border": ("surface", "border", _BORDER),
                "_foreground": ("text", "text", _FOREGROUND),
                "_muted": ("text", "muted", _MUTED),
                "_accent": ("text", "accent", _ACCENT),
                "_accent_surface": ("surface", "accent", _ACCENT),
                "_disabled_text": ("text", "disabled_text", _DISABLED),
                "_disabled_surface": ("surface", "disabled", _DISABLED),
                "_corner_radius": ("token", "control_radius", 10.0),
                "_font_family": ("token", "font_family", "Segoe UI"),
            },
            {"_font_family": family if font_family is not None else None},
        )
        self._enable_theme_focus_frame()
        self._sync_accessibility()
        self.on("pointer_down", self._on_pointer_down)
        self.on("pointer_move", self._on_pointer_move)
        self.on("pointer_up", self._on_pointer_up)
        self.on("key_down", self._on_drag_modifier)
        self.on("key_up", self._on_drag_modifier)
        self.on("key_down", self._on_key_down)
        self.on("focus_gained", self._on_focus_gained)
        self.on("focus_lost", self._on_focus_lost)
        self.on("pointer_capture_lost", self._on_capture_lost)

    @property
    def value(self) -> Color:
        red, green, blue = colorsys.hsv_to_rgb(self._hue, self._saturation, self._value)
        return Color(float(red), float(green), float(blue), self._alpha)

    @value.setter
    def value(self, value: Color) -> None:
        self.set_color(value)

    @property
    def show_alpha(self) -> bool:
        return self._show_alpha

    @property
    def active_channel(self) -> ColorChannel:
        return self._active_channel

    @property
    def hex_value(self) -> str:
        color = self.value
        rgb = f"#{_hex_channel(color.r):02X}{_hex_channel(color.g):02X}{_hex_channel(color.b):02X}"
        if not self._show_alpha:
            return rgb
        return f"{rgb}{_hex_channel(color.a):02X}"

    def harmony_colors(self, scheme: _Harmony | None = None) -> tuple[Color, ...]:
        """Return the current color and related sRGB swatches without changing selection.

        With no argument use the wheel's active harmony, or a triad by default.
        Rotate HSV hue by ±30° for analogous, ±120° for triadic, ±150° for
        split-complementary, 180° for complementary or quarter turns for square.
        Saturation, brightness and opacity stay fixed, including at gray and black.
        """
        if scheme is None:
            scheme = self._harmony or "triadic"
        if scheme not in _HUE_OFFSETS:
            raise ValueError(f"Unknown color harmony {scheme!r}.")
        return (self.value,) + tuple(
            Color(*colorsys.hsv_to_rgb((self._hue + degrees / 360) % 1.,
                                       self._saturation, self._value), self._alpha)
            for degrees in _HUE_OFFSETS[scheme]
        )

    def set_hex(self, value: str) -> ColorPicker:
        return self.set_color(Color.from_hex(value))

    def set_color(self, value: Color, *, input_event: Event | None = None) -> ColorPicker:
        if not isinstance(value, Color):
            raise TypeError("value must be a swirui.rendering.Color.")
        old = self.value
        alpha = value.a if self._show_alpha else 1.0
        if (old.r, old.g, old.b) != (value.r, value.g, value.b):
            hue, saturation, brightness = colorsys.rgb_to_hsv(value.r, value.g, value.b)
            # Gray has no defined hue. Black has no defined saturation either.
            if saturation > 0:
                self._hue = float(hue)
            if brightness > 0:
                self._saturation = float(saturation)
            self._value = float(brightness)
        elif alpha == self._alpha:
            return self
        self._alpha = alpha
        self._publish_change(old, input_event=input_event)
        return self

    def set_channel_labels(
        self, *, hue: str = "Hue", saturation: str = "Saturation",
        value: str = "Value", alpha: str = "Alpha", description: str = "Color channel",
    ) -> ColorPicker:
        """Set captions and accessible slider names for this picker without changing its color."""
        labels: dict[ColorChannel, str] = {
            "hue": hue, "saturation": saturation, "value": value, "alpha": alpha,
        }
        if any(not isinstance(text, str) or not text.strip()
               for text in (*labels.values(), description)):
            raise ValueError("Channel labels and description must be nonempty strings.")
        if labels != self._channel_labels or description != self._channel_description:
            self._channel_labels = labels
            self._channel_description = description
            self.invalidate(reason="text")
        return self

    def activate_channel(self, channel: ColorChannel) -> ColorPicker:
        if channel not in self.channels:
            raise ValueError(f"Channel {channel!r} is not available.")
        if channel != self._active_channel:
            self._active_channel = channel
            self.invalidate(reason="active_channel")
        return self

    def set_channel_value(
        self,
        channel: ColorChannel,
        value: float,
        *,
        input_event: Event | None = None,
    ) -> ColorPicker:
        if channel not in self.channels:
            raise ValueError(f"Channel {channel!r} is not available.")
        normalized = _clamp_unit(value)
        if normalized == self.channel_value(channel):
            return self
        old = self.value
        if channel == "hue":
            self._hue = normalized
        elif channel == "saturation":
            self._saturation = normalized
        elif channel == "value":
            self._value = normalized
        else:
            self._alpha = normalized
        self._publish_change(old, input_event=input_event, channel_changed=True)
        return self

    def adjust_active(self, steps: int = 1, *, coarse: bool = False) -> ColorPicker:
        step = (10.0 if coarse else 1.0) / (360.0 if self._active_channel == "hue" else 100.0)
        return self.set_channel_value(
            self._active_channel,
            self.channel_value(self._active_channel) + float(steps) * step,
        )

    @property
    def channels(self) -> tuple[ColorChannel, ...]:
        return _CHANNELS if self._show_alpha else _CHANNELS[:-1]

    def channel_value(self, channel: ColorChannel) -> float:
        if channel not in self.channels:
            raise ValueError(f"Channel {channel!r} is not available.")
        if channel == "hue":
            return self._hue
        if channel == "saturation":
            return self._saturation
        if channel == "value":
            return self._value
        return self._alpha

    def _channel_layout(self) -> tuple[int, float]:
        count = len(self.channels)
        pitch = self._CHANNEL_GAP + self._LABEL_HEIGHT + self._TRACK_HEIGHT
        available = self.bounds.height - self._PADDING - self._THUMB_OVERHANG
        inner_width = self.bounds.width - 2 * self._PADDING
        if (available >= self._PREVIEW_HEIGHT + count * pitch
                or inner_width < 2 * self._MIN_COLUMN_WIDTH + self._COLUMN_GAP):
            return 1, self._PREVIEW_HEIGHT
        rows = (count + 1) // 2
        return 2, max(28.0, min(self._PREVIEW_HEIGHT, available - rows * pitch))

    def track_bounds(self, channel: ColorChannel) -> Rect:
        if channel not in self.channels:
            raise ValueError(f"Channel {channel!r} is not available.")
        columns, preview_height = self._channel_layout()
        row, column = divmod(self.channels.index(channel), columns)
        inner = self.bounds.width - 2 * self._PADDING
        width = max(0.0, (inner - (columns - 1) * self._COLUMN_GAP) / columns)
        track_top = (
            self.bounds.y
            + self._PADDING
            + preview_height
            + self._CHANNEL_GAP
            + row * (self._LABEL_HEIGHT + self._TRACK_HEIGHT + self._CHANNEL_GAP)
            + self._LABEL_HEIGHT
        )
        return Rect(
            self.bounds.x + self._PADDING + column * (width + self._COLUMN_GAP),
            track_top,
            width,
            self._TRACK_HEIGHT,
        )

    def _panel(self) -> _PaintGroup:
        return _PaintGroup(
            key=self.key,
            kind=SceneNodeKind.RECTANGLE,
            bounds=self.bounds,
            opacity=self.opacity,
            z_index=self.z_index,
            fill=self._background,
            corner_radius=CornerRadius.uniform(self._corner_radius),
            clip_to_bounds=True,
            hit_testable=self.enabled,
        )

    def build_scene_node(self) -> SceneNode:
        root = self._panel()
        fields: _TileFields | None = {} if self.enabled else None
        _, preview_height = self._channel_layout()
        preview = Rect(
            self.bounds.x + self._PADDING,
            self.bounds.y + self._PADDING,
            min(112.0, max(0.0, self.bounds.width * 0.28)),
            preview_height,
        )
        self._append_checkerboard(root, preview, "preview", fields)
        root.children.extend((
            SceneNode(
                key=f"{self.key}:preview",
                kind=SceneNodeKind.RECTANGLE,
                bounds=preview,
                fill=_linear_color(self.value) if self.enabled else self._disabled_surface,
                corner_radius=CornerRadius.uniform(0.0),
                z_index=2,
                hit_testable=False,
            ),
            _text(
                f"{self.key}:hex",
                Rect(
                    preview.right + 14.0,
                    preview.y + (preview.height - 28.0) / 2,
                    max(0.0, self.bounds.right - preview.right - self._PADDING - 14.0),
                    28.0,
                ),
                self.hex_value,
                18.0,
                self._foreground if self.enabled else self._disabled_text,
                self._font_family,
            ),
        ))
        self._append_focus(root)
        for channel in self.channels:
            self._append_channel(root, channel, fields)
        self._add_theme_focus_frame(root)
        _defer_tiles(root, fields)
        return root

    def _append_focus(self, root: SceneNode) -> None:
        if self._focused and self.enabled and self._theme is None:
            root.children.append(
                SceneNode(
                    key=f"{self.key}:focus",
                    kind=SceneNodeKind.RECTANGLE,
                    bounds=Rect(
                        self.bounds.x + 2.0,
                        self.bounds.y + 2.0,
                        max(0.0, self.bounds.width - 4.0),
                        max(0.0, self.bounds.height - 4.0),
                    ),
                    fill=self._accent_surface.with_alpha(0.05),
                    corner_radius=CornerRadius.uniform(9.0),
                    z_index=1,
                    hit_testable=False,
                )
            )

    def accessibility_snapshot(
        self,
        *,
        focused: Component | None = None,
    ) -> AccessibilityNode:
        children = tuple(
            AccessibilityNode(
                key=f"{self.key}:a11y:{channel}",
                role=AccessibilityRole.SLIDER,
                name=self._channel_labels[channel],
                description=self._channel_description,
                enabled=self.enabled,
                focusable=False,
                focused=False,
                value=self._accessibility_value(channel),
                min_value=0.0,
                max_value=360.0 if channel == "hue" else 100.0,
                value_text=self._channel_text(channel),
                selected=channel == self._active_channel,
                active=channel == self._active_channel,
            )
            for channel in self.channels
        )
        return AccessibilityNode(
            key=self.key,
            role=AccessibilityRole.GROUP,
            name=self.accessible_name or self.name,
            description=self.accessible_description,
            enabled=self.enabled,
            focusable=self.focusable,
            focused=focused is self,
            value_text=self.hex_value,
            column_count=len(children),
            children=children,
        )

    def _append_channel(
        self, root: SceneNode, channel: ColorChannel, fields: _TileFields | None,
    ) -> None:
        track = self.track_bounds(channel)
        label_y = track.y - self._LABEL_HEIGHT
        ink = self._muted if self.enabled else self._disabled_text
        if self.enabled and channel == self._active_channel:
            ink = self._active_label_color()
            root.children.append(SceneNode(
                key=f"{self.key}:channel-marker:{channel}",
                kind=SceneNodeKind.RECTANGLE,
                bounds=Rect(track.x - 8, label_y + 4, 3, 8),
                fill=_linear_color(ink),
                corner_radius=CornerRadius.uniform(1.5),
                z_index=5,
                hit_testable=False,
            ))
        root.children.extend((
            _text(
                f"{self.key}:label:{channel}",
                Rect(track.x, label_y, max(0.0, track.width - 70.0), self._LABEL_HEIGHT),
                self._channel_labels[channel],
                11.0,
                ink,
                self._font_family,
            ),
            _text(
                f"{self.key}:value:{channel}",
                Rect(track.right - 68.0, label_y, 68.0, self._LABEL_HEIGHT),
                self._channel_text(channel),
                11.0,
                self._foreground if self.enabled else self._disabled_text,
                self._font_family,
            ),
        ))
        self._append_track(root, channel, track, fields)

    def _append_track(
        self, root: SceneNode, channel: ColorChannel, track: Rect, fields: _TileFields | None,
    ) -> None:
        if track.width <= 0 or track.height <= 0:
            return
        if channel == "alpha":
            self._append_checkerboard(root, track, "alpha", fields)
        segments = min(self._GRADIENT_SEGMENTS, max(16, math.ceil(track.width / 2)))
        segment_width = track.width / segments
        key, enabled, disabled = self.key, self.enabled, self._disabled_surface
        hsv = Color(self._hue, self._saturation, self._value)

        def tiles(compact: bool) -> Iterator[SceneNode]:
            tile = _ColorTile if enabled else SceneNode
            for index in range(1 if compact else segments):
                x = track.x + index * segment_width
                width = segment_width if index < segments - 1 else track.right - x
                ratio = (index + 0.5) / segments
                node = tile(
                    key=f"{key}:track:{channel}:{index}",
                    kind=SceneNodeKind.PATH,
                    bounds=Rect(x, track.y, max(0.0, width), track.height),
                    path=_tile_path(width, track.height),
                    fill=(_linear_color(_gradient_color(channel, ratio, hsv))
                          if enabled else disabled),
                    z_index=2,
                    hit_testable=False,
                )
                if index == 0 and isinstance(node, _ColorTile):
                    node.color_field = (
                        hsv, Color(0, 0, 0, 0), _CHANNELS.index(channel) + 1, segments, 1,
                    )
                yield node

        _append_tiles(root, fields, tiles)
        self._append_track_handle(root, channel, track)

    def _append_track_handle(self, root: SceneNode, channel: ColorChannel, track: Rect) -> None:
        thumb = self._thumb_outline(channel, track)
        # A dark outline and white center remain visible over every hue/value,
        # independently of the application's light or dark appearance.
        root.children.append(SceneNode(
            key=f"{self.key}:thumb-outline:{channel}",
            kind=SceneNodeKind.RECTANGLE,
            bounds=thumb,
            fill=Color(0, 0, 0) if self.enabled else self._border,
            corner_radius=CornerRadius.uniform(2.5),
            z_index=3,
            hit_testable=False,
        ))
        root.children.append(
            SceneNode(
                key=f"{self.key}:thumb:{channel}",
                kind=SceneNodeKind.RECTANGLE,
                bounds=Rect(
                    thumb.x + 1.0,
                    track.y - 3.0,
                    3.0,
                    track.height + 6.0,
                ),
                fill=Color(1, 1, 1) if self.enabled else self._disabled_surface,
                corner_radius=CornerRadius.uniform(1.5),
                z_index=4,
                hit_testable=False,
            )
        )
        if channel == self._active_channel:
            root.children.append(
                SceneNode(
                    key=f"{self.key}:active:{channel}",
                    kind=SceneNodeKind.RECTANGLE,
                    bounds=Rect(
                        track.x - 2.0,
                        track.y - 2.0,
                        track.width + 4.0,
                        track.height + 4.0,
                    ),
                    fill=self._accent_surface.with_alpha(0.08),
                    corner_radius=CornerRadius.uniform(5.0),
                    z_index=1,
                    hit_testable=False,
                )
            )

    def _active_label_color(self) -> Color:
        if self._theme is None:
            return self._accent
        if self._background.a < 1:
            # The parent supplies the backdrop. Use the theme's regular caption color.
            return self._foreground
        for ink in (self._accent, self._foreground):
            surface_ink = _linear_color(ink)
            if ink.a < 1:
                surface_ink = mix_linear_colors(self._background, surface_ink.with_alpha(1), ink.a)
            if linear_contrast_ratio(surface_ink, self._background) >= 4.5:
                return ink
        return max(
            (Color(0, 0, 0), Color(1, 1, 1)),
            key=lambda neutral: linear_contrast_ratio(neutral, self._background),
        )

    def _append_checkerboard(
        self, root: SceneNode, bounds: Rect, name: str, fields: _TileFields | None,
    ) -> None:
        if bounds.width <= 0 or bounds.height <= 0:
            return
        columns = min(32, max(1, math.ceil(bounds.width / 8)))
        rows = min(8, max(1, math.ceil(bounds.height / 8)))
        width, height = bounds.width / columns, bounds.height / rows
        path = _tile_path(width, height)
        key, surface, border = self.key, self._surface, self._border

        def tiles(compact: bool) -> Iterator[SceneNode]:
            for index in range(1 if compact else rows * columns):
                row, column = divmod(index, columns)
                yield _ColorTile(
                    key=f"{key}:checker:{name}:{row}:{column}",
                    kind=SceneNodeKind.PATH,
                    bounds=Rect(bounds.x + column * width, bounds.y + row * height, width, height),
                    path=path,
                    fill=surface if (row + column) % 2 else border,
                    color_field=(border, surface, 5, columns, rows) if index == 0 else None,
                    z_index=1,
                    hit_testable=False,
                )

        _append_tiles(root, fields, tiles)

    def _channel_text(self, channel: ColorChannel) -> str:
        value = self.channel_value(channel)
        if channel == "hue":
            return f"{round(value * 360.0):d}°"
        return f"{round(value * 100.0):d}%"

    def _accessibility_value(self, channel: ColorChannel) -> float:
        scale = 360.0 if channel == "hue" else 100.0
        return self.channel_value(channel) * scale

    def _publish_change(self, old: Color, *, input_event: Event | None,
                        channel_changed: bool = False) -> None:
        new = self.value
        if new == old:
            if channel_changed:
                self.invalidate(reason="channel")
            return
        # A live preview and the picker should reach the scene in the same frame.
        with state_transaction():
            self._sync_accessibility()
            self.invalidate(reason="color")
            self.emit(
                "color_changed",
                old_value=old,
                value=new,
                hex_value=self.hex_value,
                input_event=input_event,
            )

    def _sync_accessibility(self) -> None:
        self.accessible_value_text = self.hex_value

    def _thumb_outline(self, channel: ColorChannel, track: Rect) -> Rect:
        center = track.x + track.width * self.channel_value(channel)
        left = max(track.x, min(track.right - 3.0, center - 1.5))
        pad = self._THUMB_OVERHANG
        return Rect(left - 1.0, track.y - pad, 5.0, track.height + 2 * pad)

    def _channel_hit(
        self, x: float, y: float,
    ) -> tuple[ColorChannel, Literal["caption", "thumb", "track"]] | None:
        columns, _ = self._channel_layout()
        pad = self._THUMB_OVERHANG
        for channel in self.channels:
            track = self.track_bounds(channel)
            if track.width > 0 and self._thumb_outline(channel, track).contains(Point(x, y)):
                return channel, "thumb"
            if track.x <= x <= track.right and track.y - self._LABEL_HEIGHT <= y < track.y:
                return channel, "caption"
            in_column = columns == 1 or track.x - pad <= x <= track.right + pad
            if in_column and track.y - pad <= y <= track.bottom + pad:
                return channel, "track"
        return None

    def _drag_delta(self, distance: float, extent: float) -> float:
        return distance / (10 * extent if self._drag_fine else extent)

    def _value_from_x(self, track: Rect, x: float) -> float:
        if self._thumb_grab is not None:
            start_value, offset = self._thumb_grab
            # Compare offsets in the same order as _grab_thumb so a stationary
            # fractional-DPI pointer gives exactly zero travel, even far outside.
            dx = x - (track.x + start_value * track.width) - offset
            return _clamp_unit(start_value + self._drag_delta(dx, track.width))
        return _clamp_unit((x - track.x) / track.width)

    def _on_pointer_down(self, event: Event) -> None:
        if event.source is not self or event.default_prevented:
            return
        platform = _platform_event(event, PlatformEventKind.POINTER_DOWN)
        if not self.enabled or platform is None or platform.button is not PointerButton.LEFT:
            return
        platform = self._inverse_visual_event(platform)
        if platform.x is None or platform.y is None:
            return
        hit = self._channel_hit(platform.x, platform.y)
        if hit is None:
            return
        channel, part = hit
        with state_transaction():
            self.activate_channel(channel)
            event.prevent_default()
            if part == "caption":
                return
            track = self.track_bounds(channel)
            if track.width <= 0 or track.height <= 0:
                return
            self._drag_channel = channel
            position = Point(platform.x, platform.y)
            self._drag_position = position
            self._drag_track = track
            self._drag_fine = platform.shift
            self._thumb_grab = None
            if part == "thumb":
                self._grab_thumb(channel, track, position)
            if self.mounted_window is not None:
                self.mounted_window.capture_pointer(self)
            self._drag_changed()
            if part == "track" and self._drag_channel is not None:
                self._drag_to(channel, track, platform.x, platform.y, event)
                if self._drag_fine:
                    # A track press selects an absolute color before slowing subsequent motion.
                    self._grab_thumb(channel, track, position)

    def _grab_thumb(self, channel: ColorChannel, track: Rect, position: Point) -> None:
        start = self.channel_value(channel)
        self._thumb_grab = (start, position.x - (track.x + start * track.width))

    def _drag_to(
        self, channel: ColorChannel, track: Rect, x: float, y: float | None, event: Event,
    ) -> None:
        self.set_channel_value(channel, self._value_from_x(track, x), input_event=event)

    def _drag_changed(self) -> None:
        """Allow a preview to react to a gesture even when the color stays the same."""

    def _drag_moved(self, previous: Point, *, channels_changed: bool) -> None:
        """Handle pointer motion separately from changes in drag state or speed."""
        self._drag_changed()

    def _set_drag_fine(self, fine: bool) -> bool:
        channel, previous, track = self._drag_channel, self._drag_position, self._drag_track
        if channel is None or previous is None or track is None or fine == self._drag_fine:
            return False
        # Use the previous sample's geometry. The next event may arrive after
        # a layout change, with a new track width, height or origin.
        self._grab_thumb(channel, track, previous)
        self._drag_fine = fine
        return True

    def _on_drag_modifier(self, event: Event) -> None:
        if self._drag_channel is None or event.source is not self or event.default_prevented:
            return
        platform = event.data.get("event")
        if (isinstance(platform, PlatformEvent) and platform.key_code in _SHIFT_KEYS
                and _keyboard_backend(self, event) != "cocoa"
                and self._set_drag_fine(platform.kind == PlatformEventKind.KEY_DOWN)):
            self._drag_changed()

    def _move_drag(self, platform: PlatformEvent, event: Event) -> None:
        channel, previous = self._drag_channel, self._drag_position
        if not self.enabled or channel is None or previous is None:
            return
        platform = self._inverse_visual_event(platform)
        if platform.x is None:
            return
        track = self.track_bounds(channel)
        if track.width <= 0 or track.height <= 0:
            return
        position = Point(platform.x, previous.y if platform.y is None else platform.y)
        changed = self._set_drag_fine(platform.shift)
        self._drag_position = position
        self._drag_track = track
        before = self._hue, self._saturation, self._value, self._alpha
        self._drag_to(channel, track, platform.x, platform.y, event)
        if self._drag_channel is not None:
            if changed:
                self._drag_changed()
            elif position != previous:
                after = self._hue, self._saturation, self._value, self._alpha
                self._drag_moved(previous, channels_changed=before != after)

    def _end_drag(self) -> None:
        if self._drag_channel is None:
            return
        self._drag_channel = None
        self._drag_position = None
        self._drag_track = None
        self._drag_fine = False
        self._thumb_grab = None
        self._drag_changed()

    def _on_pointer_move(self, event: Event) -> None:
        platform = _platform_event(event, PlatformEventKind.POINTER_MOVE)
        if platform is not None and self._drag_channel is not None:
            with state_transaction():
                self._move_drag(platform, event)

    def _on_pointer_up(self, event: Event) -> None:
        platform = _platform_event(event, PlatformEventKind.POINTER_UP)
        if platform is None or platform.button is not PointerButton.LEFT:
            return
        with state_transaction():
            self._move_drag(platform, event)
            self._end_drag()

    def _on_key_down(self, event: Event) -> None:
        if event.source is not self or event.default_prevented:
            return
        platform = _platform_event(event, PlatformEventKind.KEY_DOWN)
        if not self.enabled or platform is None or platform.alt:
            return
        backend = _keyboard_backend(self, event)
        if platform.meta:
            key_code = _command_edit_shortcut(backend, platform)
        else:
            key_code = _editing_key_code(backend, platform)
        if platform.meta or platform.ctrl:
            if not platform.shift and key_code in (_VK_C, _VK_V):
                event.prevent_default()
                self._clipboard_action(event, paste=key_code == _VK_V)
            return
        if self._adjust_key(key_code, platform.shift, event):
            event.prevent_default()
        elif key_code in {_VK_RETURN, _VK_SPACE}:
            self.emit("activated", value=self.value, hex_value=self.hex_value, input_event=event)
            event.prevent_default()
        elif key_code in (_VK_HOME, _VK_END):
            self.set_channel_value(self._active_channel, float(key_code == _VK_END),
                                   input_event=event)
            event.prevent_default()

    def _adjust_key(self, key_code: int | None, shift: bool, event: Event) -> bool:
        if key_code == _VK_UP:
            self._cycle_channel(-1)
        elif key_code == _VK_DOWN:
            self._cycle_channel(1)
        elif key_code == _VK_LEFT:
            self.adjust_active(-1)
        elif key_code == _VK_RIGHT:
            self.adjust_active(1)
        elif key_code == _VK_PRIOR:
            self.adjust_active(1, coarse=True)
        elif key_code == _VK_NEXT:
            self.adjust_active(-1, coarse=True)
        else:
            return False
        return True

    def _clipboard_action(self, event: Event, *, paste: bool) -> None:
        window = event.data.get("window") or self.mounted_window
        if window is None:
            return
        try:
            if not paste:
                window.set_clipboard_text(self.hex_value)
                return
            text = window.get_clipboard_text()
        except ClipboardError as exc:
            self.emit("clipboard_error", operation="paste" if paste else "copy",
                      error=exc, input_event=event)
            return
        if text:
            digits = text.strip().removeprefix("#")
            if len(digits) in (6, 8) and all(char in hexdigits for char in digits):
                self.set_color(Color.from_hex(digits), input_event=event)

    def _cycle_channel(self, amount: int) -> None:
        channels = self.channels
        index = channels.index(self._active_channel)
        self._active_channel = channels[(index + amount) % len(channels)]
        self.invalidate(reason="active_channel")

    def _on_focus_gained(self, _event: Event) -> None:
        if not self._focused:
            self._focused = True
            self.invalidate(reason="focus_gained")

    def _on_focus_lost(self, _event: Event) -> None:
        with state_transaction():
            changed = self._focused or self._drag_channel is not None
            self._focused = False
            self._end_drag()
            if self.mounted_window is not None:
                self.mounted_window.release_pointer_capture(self)
            if changed:
                self.invalidate(reason="focus_lost")

    def _on_capture_lost(self, _event: Event) -> None:
        self._end_drag()


__all__ = ["ColorChannel", "ColorPicker"]
