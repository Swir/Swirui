"""Retained Timeline widget for professional SwirUI applications."""

from __future__ import annotations

import math
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from swirui.core import AccessibilityNode, AccessibilityRole, Component, Event
from swirui.platforms import PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering.geometry import Color, CornerRadius, Rect
from swirui.rendering.scene import SceneNode, SceneNodeKind
from swirui.theme import Theme

from .base import Widget
from .measurement import measure_line_width
from .scroll_events import routed_scroll_deltas, update_scroll_residual

_VK_RETURN = 0x0D
_VK_SPACE = 0x20
_VK_PAGE_UP = 0x21
_VK_PAGE_DOWN = 0x22
_VK_END = 0x23
_VK_HOME = 0x24
_VK_LEFT = 0x25
_VK_UP = 0x26
_VK_RIGHT = 0x27
_VK_DOWN = 0x28

_BACKGROUND = Color.from_hex("#06101A")
_ITEM_BACKGROUND = Color.from_hex("#081723")
_SELECTED_BACKGROUND = Color.from_hex("#0B3550")
_FOREGROUND = Color.from_hex("#DDF5FF")
_MUTED = Color.from_hex("#8DA8B8")
_AXIS = Color.from_hex("#164D6B")
_ACCENT = Color.from_hex("#23C9FF")
_DISABLED = Color.from_hex("#456273")


class TimelineOrientation(StrEnum):
    """Layout direction used by retained Timeline."""

    VERTICAL = "vertical"
    HORIZONTAL = "horizontal"


@dataclass(frozen=True, slots=True)
class TimelineItem:
    """Immutable timeline entry with stable identity and display metadata."""

    key: Hashable
    title: str
    timestamp: str
    description: str | None = None
    disabled: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.key, Hashable):
            raise TypeError("TimelineItem.key must be hashable.")
        title = self.title.strip()
        timestamp = self.timestamp.strip()
        if not title:
            raise ValueError("TimelineItem.title must not be empty.")
        if not timestamp:
            raise ValueError("TimelineItem.timestamp must not be empty.")
        object.__setattr__(self, "title", title)
        object.__setattr__(self, "timestamp", timestamp)
        if self.description is not None:
            description = self.description.strip()
            if not description:
                raise ValueError("TimelineItem.description must not be empty when provided.")
            object.__setattr__(self, "description", description)


class Timeline(Widget):
    """Focusable retained timeline with stable-key selection and activation."""

    _background: Color
    _item_background: Color
    _selected_background: Color
    _foreground: Color
    _muted: Color
    _axis: Color
    _accent: Color
    _disabled_text: Color
    _disabled_marker: Color
    _frame_radius: float
    _item_radius: float

    def __init__(
        self,
        items: Sequence[TimelineItem],
        *,
        bounds: Rect,
        key: str | None = None,
        theme: Theme | None = None,
        selected_key: Hashable | None = None,
        orientation: TimelineOrientation = TimelineOrientation.VERTICAL,
        item_extent: float = 78.0,
        marker_size: float = 12.0,
        line_thickness: float = 2.0,
        font_family: str | None = None,
        opacity: float = 1.0,
        z_index: int = 0,
        accessible_name: str = "Timeline",
        accessible_description: str | None = None,
    ) -> None:
        self._items = tuple(items)
        self._indices_by_key = self._index_items(self._items)
        if not isinstance(orientation, TimelineOrientation):
            raise TypeError("orientation must be TimelineOrientation.")
        self._orientation = orientation
        self._item_extent = self._positive(item_extent, "item_extent")
        self._marker_size = self._positive(marker_size, "marker_size")
        self._line_thickness = self._positive(line_thickness, "line_thickness")
        family = "Segoe UI" if font_family is None else str(font_family).strip()
        if not family:
            raise ValueError("font_family must not be empty.")
        self._font_family = family
        self._selected_index = self._initial_selection(selected_key)
        self._offset = 0.0
        self._follow_selection = True

        super().__init__(
            bounds=bounds,
            key=key,
            opacity=opacity,
            z_index=z_index,
            clip_to_bounds=True,
            focusable=True,
            accessibility_role=AccessibilityRole.LIST,
            accessible_name=accessible_name,
            accessible_description=accessible_description,
        )
        self._bind_theme(
            theme,
            {
                "_background": ("surface", "surface", _BACKGROUND),
                "_item_background": ("surface", "raised", _ITEM_BACKGROUND),
                "_selected_background": ("surface", "selection", _SELECTED_BACKGROUND),
                "_foreground": ("text", "text", _FOREGROUND),
                "_muted": ("text", "muted", _MUTED),
                "_axis": ("surface", "border", _AXIS),
                "_accent": ("surface", "accent", _ACCENT),
                "_disabled_text": ("text", "disabled_text", _DISABLED),
                "_disabled_marker": ("surface", "disabled_text", _DISABLED),
                "_font_family": ("token", "font_family", "Segoe UI"),
                "_frame_radius": ("token", "control_radius", 8.0),
                "_item_radius": ("token", "control_radius", 6.0),
            },
            {"_font_family": family if font_family is not None else None},
        )
        self._enable_theme_focus_frame()
        self.on("pointer_down", self._on_pointer_down)
        self.on("pointer_scroll", self._on_pointer_scroll)
        self.on("key_down", self._on_key_down)
        self._sync_accessibility_value()

    @property
    def items(self) -> tuple[TimelineItem, ...]:
        return self._items

    @property
    def orientation(self) -> TimelineOrientation:
        return self._orientation

    @property
    def item_extent(self) -> float:
        return self._item_extent

    @property
    def selected_index(self) -> int | None:
        return self._selected_index

    @property
    def selected_item(self) -> TimelineItem | None:
        if self._selected_index is None:
            return None
        return self._items[self._selected_index]

    @property
    def selected_key(self) -> Hashable | None:
        item = self.selected_item
        return None if item is None else item.key

    def set_items(self, items: Sequence[TimelineItem]) -> Timeline:
        """Replace entries, retaining the selection and manually browsed position by key."""

        normalized = tuple(items)
        if normalized is self._items:
            return self
        new_indices = self._index_items(normalized)
        if normalized == self._items:
            return self
        selected = self.selected_item
        browsed_offset = self._browsed_offset_after_refresh(new_indices)
        self._items = normalized
        self._indices_by_key = new_indices
        self._selected_index = new_indices.get(selected.key) if selected is not None else None
        if self._selected_index is None or self._items[self._selected_index].disabled:
            self._selected_index = self._first_enabled_index()
            self._follow_selection = browsed_offset is None
        if browsed_offset is not None:
            self._offset = self._clamp_offset(browsed_offset)
        self._sync_accessibility_value()
        self.invalidate(reason="items")
        self.emit("items_changed", count=len(self._items))
        return self

    def _browsed_offset_after_refresh(self, new_indices: dict[Hashable, int]) -> float | None:
        if self._follow_selection or not new_indices or self._view_extent <= 0:
            return None
        offset = self._clamp_offset(self._offset)
        end = offset + self._view_extent
        first = int(offset // self._item_extent)
        for old_index in range(first, len(self._items)):
            if old_index * self._item_extent >= end:
                break
            new_index = new_indices.get(self._items[old_index].key)
            if new_index is not None:
                return offset + (new_index - old_index) * self._item_extent
        return None

    def select_index(self, index: int) -> Timeline:
        normalized = self._normalize_index(index)
        item = self._items[normalized]
        if item.disabled:
            return self
        if normalized == self._selected_index:
            self._resume_selection_follow()
            return self
        previous = self.selected_item
        self._selected_index = normalized
        self._follow_selection = True
        self._sync_accessibility_value()
        self.invalidate(reason="selection")
        self.emit(
            "selection_changed",
            index=normalized,
            key=item.key,
            item=item,
            previous=previous,
        )
        return self

    def select_key(self, key: Hashable) -> Timeline:
        index = self._indices_by_key.get(key)
        if index is None:
            raise KeyError(f"Unknown timeline key: {key!r}")
        return self.select_index(index)

    def activate_selected(self) -> Timeline:
        item = self.selected_item
        index = self._selected_index
        if item is None or index is None or item.disabled:
            return self
        self._resume_selection_follow()
        self.emit("item_activated", index=index, key=item.key, item=item)
        return self

    def item_bounds(self, index: int) -> Rect:
        """Return the item's displayed bounds, including the timeline's scroll offset."""
        return self._cell_bounds(self._normalize_index(index), self._visible_offset())

    def _resume_selection_follow(self) -> None:
        if not self._follow_selection:
            old_offset = self._offset
            self._follow_selection = True
            if self._visible_offset() != old_offset:
                self.invalidate(reason="timeline_scroll")

    @property
    def _view_extent(self) -> float:
        return (self.bounds.height if self._orientation is TimelineOrientation.VERTICAL
                else self.bounds.width)

    def _clamp_offset(self, offset: float) -> float:
        return max(0.0, min(offset, len(self._items) * self._item_extent - self._view_extent))

    def _visible_offset(self) -> float:
        self._offset = self._clamp_offset(self._offset)
        extent = self._view_extent
        if self._follow_selection and self._selected_index is not None and extent > 0.0:
            start = self._selected_index * self._item_extent
            # Reveal the leading edge when even one whole item cannot fit.
            minimum = start - max(0.0, extent - self._item_extent)
            self._offset = min(start, max(minimum, self._offset))
        return self._offset

    def _cell_bounds(self, index: int, offset: float) -> Rect:
        position = index * self._item_extent - offset
        if self._orientation is TimelineOrientation.VERTICAL:
            return Rect(
                self.bounds.x,
                self.bounds.y + position,
                self.bounds.width,
                self._item_extent,
            )
        return Rect(
            self.bounds.x + position,
            self.bounds.y,
            self._item_extent,
            self.bounds.height,
        )

    def build_scene_node(self) -> SceneNode:
        root = SceneNode(
            key=self.key,
            kind=SceneNodeKind.RECTANGLE,
            bounds=self.bounds,
            opacity=self.opacity,
            z_index=self.z_index,
            fill=self._background,
            corner_radius=CornerRadius.uniform(self._frame_radius),
            clip_to_bounds=True,
            hit_testable=self.enabled,
        )
        self._add_theme_focus_frame(root)
        if not self._items or self.bounds.width <= 0.0 or self.bounds.height <= 0.0:
            return root

        offset = self._visible_offset()
        self._add_axis(root, offset)
        first = int(offset // self._item_extent)
        for index in range(first, len(self._items)):
            cell = self._cell_bounds(index, offset)
            if self._orientation is TimelineOrientation.VERTICAL:
                if cell.y >= self.bounds.bottom:
                    break
            elif cell.x >= self.bounds.right:
                break
            root.add(*self._build_item(index, self._items[index], cell))
        return root

    def accessibility_snapshot(
        self,
        *,
        focused: Component | None = None,
    ) -> AccessibilityNode:
        children = tuple(
            AccessibilityNode(
                key=f"{self.key}:a11y:item:{index}",
                role=AccessibilityRole.LIST_ITEM,
                name=item.title,
                description=self._semantic_description(item),
                enabled=self.enabled and not item.disabled,
                focusable=False,
                focused=False,
                selected=index == self._selected_index,
                active=index == self._selected_index,
                row_index=index,
                row_count=len(self._items),
                value_text=item.timestamp,
            )
            for index, item in enumerate(self._items)
        )
        return AccessibilityNode(
            key=self.key,
            role=AccessibilityRole.LIST,
            name=self.accessible_name or self.name,
            description=self.accessible_description,
            enabled=self.enabled,
            focusable=self.focusable,
            focused=focused is self,
            value_text=self.accessible_value_text,
            row_count=len(self._items),
            children=children,
        )

    def _add_axis(self, root: SceneNode, offset: float) -> None:
        start = max(0.0, self._item_extent * 0.5 - offset)
        end = min(self._view_extent, (len(self._items) - 0.5) * self._item_extent - offset)
        if end <= start:
            return
        if self._orientation is TimelineOrientation.VERTICAL:
            bounds = Rect(
                self.bounds.x + 28.0 - self._line_thickness * 0.5,
                self.bounds.y + start, self._line_thickness, end - start,
            )
        else:
            bounds = Rect(
                self.bounds.x + start, self.bounds.y + 30.0 - self._line_thickness * 0.5,
                end - start, self._line_thickness,
            )
        root.add(SceneNode(
            key=f"{self.key}:axis", kind=SceneNodeKind.RECTANGLE, bounds=bounds,
            fill=self._axis, z_index=1, hit_testable=False,
        ))

    def _build_item(
        self, index: int, item: TimelineItem, cell: Rect
    ) -> tuple[SceneNode, SceneNode]:
        selected = index == self._selected_index
        disabled = item.disabled or (self._theme is not None and not self.enabled)
        title_color = self._disabled_text if disabled else self._foreground
        detail_color = self._disabled_text if disabled else self._muted
        if selected and self._theme is not None:
            detail_color = title_color
        marker_color = self._accent if selected else self._axis
        if disabled:
            marker_color = self._disabled_marker
        background = SceneNode(
            key=f"{self.key}:item:{index}",
            kind=SceneNodeKind.RECTANGLE,
            bounds=cell,
            fill=self._selected_background if selected else self._item_background,
            corner_radius=CornerRadius.uniform(self._item_radius),
            hit_testable=False,
        )
        node = SceneNode(
            key=f"{self.key}:item:{index}:content",
            kind=SceneNodeKind.GROUP,
            bounds=cell,
            z_index=2,
            clip_to_bounds=self._orientation is TimelineOrientation.VERTICAL,
            hit_testable=False,
        )
        if self._orientation is TimelineOrientation.VERTICAL:
            marker_x = cell.x + 28.0 - self._marker_size * 0.5
            marker_y = cell.y + self._item_extent * 0.5 - self._marker_size * 0.5
            node.add(self._marker_node(index, marker_x, marker_y, marker_color))
            self._add_vertical_labels(node, index, item, title_color, detail_color)
            return background, node

        center_x = cell.x + self._item_extent * 0.5
        marker_x = center_x - self._marker_size * 0.5
        marker_y = self.bounds.y + 30.0 - self._marker_size * 0.5
        text_width = max(0.0, cell.width - 12.0)
        node.add(self._marker_node(index, marker_x, marker_y, marker_color))
        node.add(
            self._text_node(
                f"{self.key}:item:{index}:time",
                Rect(cell.x + 6.0, cell.y + 6.0, text_width, 15.0),
                item.timestamp,
                10.0,
                detail_color,
                4,
            )
        )
        node.add(
            self._text_node(
                f"{self.key}:item:{index}:title",
                Rect(cell.x + 6.0, cell.y + 44.0, text_width, 20.0),
                item.title,
                12.0,
                title_color,
                4,
            )
        )
        return background, node

    def _add_vertical_labels(
        self, node: SceneNode, index: int, item: TimelineItem, title_color: Color,
        detail_color: Color,
    ) -> None:
        cell = node.bounds
        x = cell.x + 52.0
        width = cell.right - x - 12.0
        if width <= 0:
            return
        key = f"{self.key}:item:{index}"
        title_height, time_height, detail_height, gap = 20.0, 16.0, 17.0, 3.0
        two_lines = time_height + gap + title_height
        three_lines = two_lines + gap + detail_height
        description = item.description if cell.height >= three_lines else None
        time_box = None
        if cell.height >= two_lines:
            block_height = three_lines if description is not None else two_lines
            y = cell.y + min(8.0, (cell.height - block_height) / 2)
            time_box = Rect(x, y, width, time_height)
            title_box = Rect(x, time_box.bottom + gap, width, title_height)
        else:
            height = min(cell.height, title_height)
            title_width = width
            if cell.height >= time_height:
                window = self.mounted_window
                stamp_width = math.ceil(measure_line_width(
                    item.timestamp, 11.0, self._font_family, window.scale if window else 1.0,
                    window._text_shaper if window else None,
                )) + 1
                # Keep at least half the text area available for the event name.
                if stamp_width <= (width - 8.0) / 2:
                    title_width = width - stamp_width - 8.0
                    time_box = Rect(
                        x + width - stamp_width, cell.y + (cell.height - time_height) / 2,
                        stamp_width, time_height,
                    )
            title_box = Rect(x, cell.y + (cell.height - height) / 2, title_width, height)
        if time_box is not None:
            node.add(self._text_node(f"{key}:time", time_box, item.timestamp,
                                     11.0, detail_color, 4))
        node.add(self._text_node(f"{key}:title", title_box, item.title, 14.0, title_color, 4))
        if description is not None:
            detail_box = Rect(x, title_box.bottom + gap, width, detail_height)
            node.add(self._text_node(f"{key}:description", detail_box, description,
                                     11.0, detail_color, 4))

    def _marker_node(
        self,
        index: int,
        x: float,
        y: float,
        color: Color,
    ) -> SceneNode:
        return SceneNode(
            key=f"{self.key}:item:{index}:marker",
            kind=SceneNodeKind.RECTANGLE,
            bounds=Rect(x, y, self._marker_size, self._marker_size),
            fill=color,
            corner_radius=CornerRadius.uniform(self._marker_size * 0.5),
            z_index=5,
            hit_testable=False,
        )

    def _text_node(
        self,
        key: str,
        bounds: Rect,
        text: str,
        font_size: float,
        color: Color,
        z_index: int,
    ) -> SceneNode:
        return SceneNode(
            key=key,
            kind=SceneNodeKind.TEXT,
            bounds=bounds,
            fill=color,
            text=text,
            font_size=font_size,
            font_family=self._font_family,
            z_index=z_index,
            hit_testable=False,
        )

    def _sync_accessibility_value(self) -> None:
        item = self.selected_item
        index = self._selected_index
        if item is None or index is None:
            self.accessible_value_text = f"No timeline item selected of {len(self._items)}"
            return
        self.accessible_value_text = (
            f"{item.title}, {item.timestamp}, item {index + 1} of {len(self._items)}"
        )

    def _on_pointer_scroll(self, event: Event) -> None:
        if not self.enabled or not self.visible:
            return
        deltas = routed_scroll_deltas(event)
        if deltas is None:
            return
        dx, dy = deltas
        vertical = self._orientation is TimelineOrientation.VERTICAL
        before = self._visible_offset()
        offset = self._clamp_offset(before + (dy if vertical else dx))
        consumed = offset - before
        if consumed:
            self._follow_selection = False
            self._offset = offset
            self.invalidate(reason="timeline_scroll")
        update_scroll_residual(
            event, delta_x=dx if vertical else dx - consumed,
            delta_y=dy - consumed if vertical else dy, consumed=bool(consumed),
        )

    def _on_pointer_down(self, event: Event) -> None:
        platform_event = self._platform_event(event, PlatformEventKind.POINTER_DOWN)
        if (
            not self.enabled
            or platform_event is None
            or platform_event.button is not PointerButton.LEFT
            or platform_event.x is None
            or platform_event.y is None
            or not (
                self.bounds.x <= platform_event.x < self.bounds.right
                and self.bounds.y <= platform_event.y < self.bounds.bottom
            )
        ):
            return
        if self._orientation is TimelineOrientation.VERTICAL:
            position = platform_event.y - self.bounds.y
        else:
            position = platform_event.x - self.bounds.x
        index = int((position + self._visible_offset()) // self._item_extent)
        if 0 <= index < len(self._items) and not self._items[index].disabled:
            self.select_index(index)
            event.prevent_default()

    def _on_key_down(self, event: Event) -> None:
        platform_event = self._platform_event(event, PlatformEventKind.KEY_DOWN)
        if not self.enabled or platform_event is None or not self._items:
            return
        if platform_event.alt or platform_event.ctrl or platform_event.meta:
            return
        key_code = platform_event.key_code
        if key_code in {_VK_RETURN, _VK_SPACE}:
            self.activate_selected()
            event.prevent_default()
            return
        target = self._navigation_target(key_code)
        if target is None:
            return
        self.select_index(target)
        event.prevent_default()

    def _navigation_target(self, key_code: int | None) -> int | None:
        if key_code == _VK_HOME:
            return self._first_enabled_index()
        if key_code == _VK_END:
            return self._last_enabled_index()
        if key_code in (_VK_PAGE_UP, _VK_PAGE_DOWN):
            if self._selected_index is None:
                return None
            direction = 1 if key_code == _VK_PAGE_DOWN else -1
            page = max(1, int(self._view_extent // self._item_extent))
            last = len(self._items) - 1
            target = min(last, max(0, self._selected_index + direction * page))
            while 0 <= target <= last:
                if not self._items[target].disabled:
                    return target
                target += direction
            return self._last_enabled_index() if direction > 0 else self._first_enabled_index()
        if self._orientation is TimelineOrientation.VERTICAL:
            if key_code not in {_VK_UP, _VK_DOWN}:
                return None
            step = -1 if key_code == _VK_UP else 1
        else:
            if key_code not in {_VK_LEFT, _VK_RIGHT}:
                return None
            step = -1 if key_code == _VK_LEFT else 1

        if self._selected_index is None:
            return self._first_enabled_index()
        index = self._selected_index
        for _ in range(len(self._items)):
            index = (index + step) % len(self._items)
            if not self._items[index].disabled:
                return index
        return self._selected_index

    def _initial_selection(self, selected_key: Hashable | None) -> int | None:
        if selected_key is None:
            return self._first_enabled_index()
        index = self._indices_by_key.get(selected_key)
        if index is None:
            raise KeyError(f"Unknown selected timeline key: {selected_key!r}")
        if self._items[index].disabled:
            raise ValueError("selected_key cannot refer to a disabled timeline item.")
        return index

    def _first_enabled_index(self) -> int | None:
        return next((index for index, item in enumerate(self._items) if not item.disabled), None)

    def _last_enabled_index(self) -> int | None:
        return next(
            (
                index
                for index in range(len(self._items) - 1, -1, -1)
                if not self._items[index].disabled
            ),
            None,
        )

    def _normalize_index(self, index: int) -> int:
        normalized = int(index)
        if not 0 <= normalized < len(self._items):
            raise IndexError("Timeline index is out of range.")
        return normalized

    @staticmethod
    def _semantic_description(item: TimelineItem) -> str:
        if item.description is None:
            return item.timestamp
        return f"{item.timestamp}. {item.description}"

    @staticmethod
    def _platform_event(event: Event, kind: PlatformEventKind) -> PlatformEvent | None:
        platform_event = event.data.get("event")
        if isinstance(platform_event, PlatformEvent) and platform_event.kind is kind:
            return platform_event
        return None

    @staticmethod
    def _index_items(items: tuple[TimelineItem, ...]) -> dict[Hashable, int]:
        indices: dict[Hashable, int] = {}
        for index, item in enumerate(items):
            if not isinstance(item, TimelineItem):
                raise TypeError("Timeline items must be TimelineItem values.")
            if item.key in indices:
                raise ValueError(f"Duplicate timeline key: {item.key!r}")
            indices[item.key] = index
        return indices

    @staticmethod
    def _positive(value: float, name: str) -> float:
        normalized = float(value)
        if not math.isfinite(normalized) or normalized <= 0.0:
            raise ValueError(f"{name} must be finite and positive.")
        return normalized
