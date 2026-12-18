"""Retained professional tab container for SwirUI."""

from __future__ import annotations

import math
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from swirui.core import (
    AccessibilityNode,
    AccessibilityRole,
    Component,
    Event,
    build_accessibility_tree,
    state_transaction,
)
from swirui.platforms import PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering.geometry import Color, CornerRadius, Rect
from swirui.rendering.scene import SceneNode, SceneNodeKind
from swirui.theme import Theme

from .base import Widget
from .measurement import measure_line_width

if TYPE_CHECKING:
    from swirui.window import Window

_VK_HOME = 0x24
_VK_END = 0x23
_VK_PAGE_UP = 0x21
_VK_PAGE_DOWN = 0x22
_VK_LEFT = 0x25
_VK_RIGHT = 0x27

_DEFAULT_BACKGROUND = Color.from_hex("#07111C")
_DEFAULT_TAB_BACKGROUND = Color.from_hex("#081723")
_DEFAULT_ACTIVE_TAB_BACKGROUND = Color.from_hex("#0B3550")
_DEFAULT_FOREGROUND = Color.from_hex("#DDF5FF")
_DEFAULT_MUTED = Color.from_hex("#8DA8B8")
_DEFAULT_ACCENT = Color.from_hex("#23C9FF")
_LABEL_INSET = 10.0


@dataclass(frozen=True, slots=True)
class TabItem:
    """Immutable tab descriptor with stable application identity and retained content."""

    key: Hashable
    label: str
    content: Component
    disabled: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.key, Hashable):
            raise TypeError("TabItem.key must be hashable.")
        if not self.label.strip():
            raise ValueError("TabItem.label must not be empty.")
        if not isinstance(self.content, Component):
            raise TypeError("TabItem.content must be a Component.")


class Tabs(Widget):
    """Focusable retained tabs with stable-key selection and managed page visibility.

    Only the selected page participates in rendering, hit testing and accessibility.
    Widget page content is arranged into the content region below the tab strip while
    preserving its authored preferred size for later reuse outside the container.
    Headers stay equal when captions fit and share spare width on narrower strips.
    """

    def __init__(
        self,
        tabs: Sequence[TabItem],
        *,
        bounds: Rect,
        key: str | None = None,
        theme: Theme | None = None,
        selected_key: Hashable | None = None,
        header_height: float = 42.0,
        corner_radius: float | None = None,
        font_size: float = 14.0,
        font_family: str | None = None,
        background: Color | None = None,
        tab_background: Color | None = None,
        active_tab_background: Color | None = None,
        foreground: Color | None = None,
        muted_foreground: Color | None = None,
        accent: Color | None = None,
        opacity: float = 1.0,
        z_index: int = 0,
        accessible_name: str = "Tabs",
        accessible_description: str | None = None,
    ) -> None:
        self._tabs = self._validate_tabs(tabs)
        self._header_height = self._validate_positive(header_height, "header_height")
        self._corner_radius = self._validate_non_negative(
            8.0 if corner_radius is None else corner_radius, "corner_radius"
        )
        self._font_size = self._validate_positive(font_size, "font_size")
        self._font_family = "Segoe UI" if font_family is None else str(font_family).strip()
        if not self._font_family:
            raise ValueError("font_family must not be empty.")
        self._background = background or _DEFAULT_BACKGROUND
        self._tab_background = tab_background or _DEFAULT_TAB_BACKGROUND
        self._active_tab_background = active_tab_background or _DEFAULT_ACTIVE_TAB_BACKGROUND
        self._foreground = foreground or _DEFAULT_FOREGROUND
        self._muted_foreground = muted_foreground or _DEFAULT_MUTED
        self._accent = accent or _DEFAULT_ACCENT
        self._selected_index = self._initial_selection(selected_key)
        self._measurement_key: tuple[object, ...] | None = None
        self._caption_widths: tuple[float, ...] = ()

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
                "_background": ("surface", "surface", _DEFAULT_BACKGROUND),
                "_foreground": ("text", "text", _DEFAULT_FOREGROUND),
                "_tab_background": ("surface", "surface", _DEFAULT_TAB_BACKGROUND),
                "_active_tab_background": ("surface", "selection", _DEFAULT_ACTIVE_TAB_BACKGROUND),
                "_muted_foreground": ("text", "disabled_text", _DEFAULT_MUTED),
                "_accent": ("surface", "accent", _DEFAULT_ACCENT),
                "_font_family": ("token", "font_family", "Segoe UI"),
                "_corner_radius": ("token", "control_radius", 8.0),
            },
            {
                "_background": background,
                "_foreground": foreground,
                "_tab_background": tab_background,
                "_active_tab_background": active_tab_background,
                "_muted_foreground": muted_foreground,
                "_accent": accent,
                "_font_family": self._font_family if font_family is not None else None,
                "_corner_radius": corner_radius,
            },
        )
        self._enable_theme_focus_frame()
        self.on("pointer_down", self._on_pointer_down)
        self.on("key_down", self._on_key_down)
        self._attach_contents()
        self._sync_accessibility_value()

    @property
    def tabs(self) -> tuple[TabItem, ...]:
        return self._tabs

    @property
    def selected_index(self) -> int | None:
        return self._selected_index

    @property
    def selected_tab(self) -> TabItem | None:
        if self._selected_index is None:
            return None
        return self._tabs[self._selected_index]

    @property
    def selected_key(self) -> Hashable | None:
        selected = self.selected_tab
        return None if selected is None else selected.key

    @property
    def header_height(self) -> float:
        return min(self._header_height, self.bounds.height)

    @property
    def content_bounds(self) -> Rect:
        header = self.header_height
        return Rect(
            self.bounds.x,
            self.bounds.y + header,
            self.bounds.width,
            max(0.0, self.bounds.height - header),
        )

    def set_tabs(self, tabs: Sequence[TabItem]) -> Tabs:
        """Update the strip, retaining reused pages and selecting by stable key."""

        normalized = self._validate_tabs(tabs)
        if normalized == self._tabs:
            return self
        selected_index = self._selection_after_update(normalized)
        previous = self.selected_tab
        pages = [tab.content for tab in normalized]
        page_ids = {id(page) for page in pages}
        incoming = [page for page in pages if page.parent is not self]
        with state_transaction():
            self._attach_new_pages(incoming)
            for child in tuple(self.children):
                if id(child) not in page_ids:
                    super().remove(child)
            self.children[:] = pages
            self._tabs = normalized
            self._measurement_key = None
            self._selected_index = selected_index
            self._sync_content_visibility()
            self._sync_accessibility_value()
            self._release_inactive_page_input(previous)
            self.invalidate(reason="tabs")
        return self

    def select_index(self, index: int) -> Tabs:
        normalized = self._normalize_index(index)
        if self._tabs[normalized].disabled or normalized == self._selected_index:
            return self
        previous = self.selected_tab
        self._selected_index = normalized
        self._sync_content_visibility()
        self._sync_accessibility_value()
        self._release_inactive_page_input(previous)
        selected = self._tabs[normalized]
        self.invalidate(reason="selection")
        self.emit(
            "selection_changed",
            index=normalized,
            key=selected.key,
            tab=selected,
            previous=previous,
        )
        return self

    def select_key(self, key: Hashable) -> Tabs:
        index = self._index_for_key(key)
        if index is None:
            raise KeyError(f"Unknown tab key: {key!r}")
        return self.select_index(index)

    def prepare_layout(self, viewport: Rect) -> None:
        """Arrange the selected widget page into the content region."""

        _ = viewport
        selected = self.selected_tab
        if selected is not None and isinstance(selected.content, Widget):
            selected.content._set_layout_bounds(self.content_bounds)

    def on_unmount(self, window: Window) -> None:
        self._measurement_key = None
        super().on_unmount(window)

    def _header_rects(self) -> list[Rect]:
        window = self.mounted_window
        scale = window.scale if window else 1.0
        shaper = window._text_shaper if window else None
        key = (self._font_size, self._font_family, scale, shaper)
        if key != self._measurement_key:
            self._caption_widths = tuple(
                math.ceil(measure_line_width(tab.label, self._font_size, self._font_family,
                                             scale, shaper)) + 2 * _LABEL_INSET + 1
                for tab in self._tabs
            )
            self._measurement_key = key

        equal = self.bounds.width / len(self._tabs)
        # Short tabs can lend space down to their caption or a 44-DIP hit target.
        deltas = [max(44.0, width) - equal for width in self._caption_widths]
        spare = sum(-delta for delta in deltas if delta < 0)
        needed = sum(delta for delta in deltas if delta > 0)
        transfer = min(spare, needed)
        give = transfer / spare if spare else 0.0
        take = transfer / needed if needed else 0.0
        rects = []
        left = self.bounds.x
        for index, delta in enumerate(deltas):
            width = equal + delta * (give if delta < 0 else take)
            right = self.bounds.right if index == len(deltas) - 1 else left + width
            rects.append(Rect(left, self.bounds.y, max(0.0, right - left), self.header_height))
            left = right
        return rects

    def build_scene_node(self) -> SceneNode:
        root = SceneNode(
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
        if self._selected_index is None:
            self._add_theme_focus_frame(root)
        if not self._tabs or self.bounds.width <= 0.0 or self.header_height <= 0.0:
            return root

        for index, tab_bounds in enumerate(self._header_rects()):
            tab = self._tabs[index]
            active = index == self._selected_index
            if active:
                self._add_theme_focus_frame(root, bounds=tab_bounds)
            tab_node = SceneNode(
                key=f"{self.key}:tab:{index}",
                kind=SceneNodeKind.RECTANGLE,
                bounds=tab_bounds,
                fill=self._active_tab_background if active else self._tab_background,
                z_index=1,
                hit_testable=False,
            )
            text_height = min(tab_bounds.height, self._font_size * 1.35)
            tab_node.add(
                SceneNode(
                    key=f"{self.key}:tab:{index}:label",
                    kind=SceneNodeKind.TEXT,
                    bounds=Rect(
                        tab_bounds.x + _LABEL_INSET,
                        tab_bounds.y + max(0.0, (tab_bounds.height - text_height) * 0.5),
                        max(0.0, tab_bounds.width - 2 * _LABEL_INSET),
                        text_height,
                    ),
                    fill=(
                        self._muted_foreground
                        if tab.disabled or not self.enabled
                        else self._foreground
                    ),
                    text=tab.label,
                    font_size=self._font_size,
                    font_family=self._font_family,
                    z_index=2,
                    hit_testable=False,
                )
            )
            if active:
                tab_node.add(
                    SceneNode(
                        key=f"{self.key}:tab:{index}:accent",
                        kind=SceneNodeKind.RECTANGLE,
                        bounds=Rect(
                            tab_bounds.x,
                            tab_bounds.bottom - 2.0,
                            tab_bounds.width,
                            2.0,
                        ),
                        fill=self._accent,
                        z_index=3,
                        hit_testable=False,
                    )
                )
            root.add(tab_node)
        return root

    def accessibility_snapshot(
        self,
        *,
        focused: Component | None = None,
    ) -> AccessibilityNode:
        children: list[AccessibilityNode] = []
        for index, tab in enumerate(self._tabs):
            active = index == self._selected_index
            children.append(
                AccessibilityNode(
                    key=f"{self.key}:a11y:tab:{index}",
                    role=AccessibilityRole.BUTTON,
                    name=tab.label,
                    description=None,
                    enabled=self.enabled and not tab.disabled,
                    focusable=False,
                    focused=False,
                    selected=active,
                    active=active,
                )
            )
        selected = self.selected_tab
        if selected is not None:
            content = build_accessibility_tree(selected.content, focused=focused)
            if content is not None:
                children.append(content)
        return AccessibilityNode(
            key=self.key,
            role=AccessibilityRole.GROUP,
            name=self.accessible_name or self.name,
            description=self.accessible_description,
            enabled=self.enabled,
            focusable=self.focusable,
            focused=focused is self,
            value_text=self.accessible_value_text,
            children=tuple(children),
        )

    def _attach_contents(self) -> None:
        if self._tabs:
            super().add(*(tab.content for tab in self._tabs))
        self._sync_content_visibility()

    def _attach_new_pages(self, pages: list[Component]) -> None:
        # A later page can fail to mount after an earlier one has changed parent.
        origins = [(page.parent.children.index(page), page.parent, page)
                   for page in pages if page.parent is not None]
        try:
            super().add(*pages)
        except BaseException:
            for page in reversed(pages):
                if page.parent is self:
                    super().remove(page)
            for index, parent, page in sorted(origins, key=lambda origin: origin[0]):
                if page.parent is None:
                    parent.add(page)
                    parent.children.remove(page)
                    parent.children.insert(index, page)
            raise

    def _sync_content_visibility(self) -> None:
        for index, tab in enumerate(self._tabs):
            tab.content.visible = index == self._selected_index

    def _release_inactive_page_input(self, previous: TabItem | None) -> None:
        window = self.mounted_window
        current = self.selected_tab
        if window is None or previous is None or (
            current is not None and current.content is previous.content
        ):
            return
        captured = window.pointer_capture_component
        if captured is not None and previous.content._contains_component(captured):
            window.release_pointer_capture(captured)
        focused = window.focused_component
        if (focused is not None and not window._component_is_focus_candidate(focused)
                and previous.content._contains_component(focused)):
            target = self if window._component_is_focus_candidate(self) else None
            window.focus_component(target, preserve_selection=True)

    def _sync_accessibility_value(self) -> None:
        selected = self.selected_tab
        index = self._selected_index
        if selected is None or index is None:
            self.accessible_value_text = f"No tab selected of {len(self._tabs)}"
        else:
            self.accessible_value_text = (
                f"{selected.label} selected, {index + 1} of {len(self._tabs)}"
            )

    def _on_pointer_down(self, event: Event) -> None:
        platform_event = self._platform_event(event, PlatformEventKind.POINTER_DOWN)
        if (
            not self.enabled
            or platform_event is None
            or platform_event.button is not PointerButton.LEFT
            or platform_event.x is None
            or platform_event.y is None
            or not self._point_in_header(platform_event.x, platform_event.y)
            or not self._tabs
        ):
            return
        for index, bounds in enumerate(self._header_rects()):
            if platform_event.x < bounds.right:
                self.select_index(index)
                event.prevent_default()
                return

    def _on_key_down(self, event: Event) -> None:
        if event.default_prevented:
            return
        platform_event = self._platform_event(event, PlatformEventKind.KEY_DOWN)
        if not self.enabled or platform_event is None or not self._tabs:
            return
        if platform_event.alt or platform_event.meta:
            return
        key = platform_event.editing_key_code
        if platform_event.ctrl:
            if platform_event.shift or key not in (_VK_PAGE_UP, _VK_PAGE_DOWN):
                return
            key = _VK_LEFT if key == _VK_PAGE_UP else _VK_RIGHT
        elif event.source is not self:
            # Arrows and Home/End inside a page belong to its focused control.
            return
        target = self._navigation_target(key)
        if target is None:
            return
        if target != self._selected_index and event.source is not self and self.mounted_window:
            self.mounted_window.focus_component(self, preserve_selection=True)
        self.select_index(target)
        event.prevent_default()

    def _navigation_target(self, key_code: int | None) -> int | None:
        if key_code == _VK_HOME:
            return self._first_enabled_index()
        if key_code == _VK_END:
            return self._last_enabled_index()
        if key_code not in {_VK_LEFT, _VK_RIGHT}:
            return None
        if self._selected_index is None:
            return self._first_enabled_index()
        step = -1 if key_code == _VK_LEFT else 1
        index = self._selected_index
        for _ in range(len(self._tabs)):
            index = (index + step) % len(self._tabs)
            if not self._tabs[index].disabled:
                return index
        return self._selected_index

    def _selection_after_update(self, tabs: tuple[TabItem, ...]) -> int | None:
        enabled = {tab.key: index for index, tab in enumerate(tabs) if not tab.disabled}
        current = self._selected_index
        if current is not None:
            # Follow the old reading order even if the app also reorders surviving tabs.
            for tab in self._tabs[current:]:
                if tab.key in enabled:
                    return enabled[tab.key]
            for tab in reversed(self._tabs[:current]):
                if tab.key in enabled:
                    return enabled[tab.key]
        return next(iter(enabled.values()), None)

    def _initial_selection(self, selected_key: Hashable | None) -> int | None:
        if selected_key is None:
            return self._first_enabled_index()
        index = self._index_for_key(selected_key)
        if index is None:
            raise KeyError(f"Unknown selected tab key: {selected_key!r}")
        if self._tabs[index].disabled:
            raise ValueError("selected_key cannot refer to a disabled tab.")
        return index

    def _first_enabled_index(self) -> int | None:
        return next((index for index, tab in enumerate(self._tabs) if not tab.disabled), None)

    def _last_enabled_index(self) -> int | None:
        return next(
            (
                index
                for index in range(len(self._tabs) - 1, -1, -1)
                if not self._tabs[index].disabled
            ),
            None,
        )

    def _index_for_key(self, key: Hashable | None) -> int | None:
        if key is None:
            return None
        return next((index for index, tab in enumerate(self._tabs) if tab.key == key), None)

    def _normalize_index(self, index: int) -> int:
        normalized = int(index)
        if not 0 <= normalized < len(self._tabs):
            raise IndexError("Tabs index is out of range.")
        return normalized

    def _point_in_header(self, x: float, y: float) -> bool:
        return (
            self.bounds.x <= x < self.bounds.right
            and self.bounds.y <= y < self.bounds.y + self.header_height
        )

    @staticmethod
    def _platform_event(event: Event, kind: PlatformEventKind) -> PlatformEvent | None:
        platform_event = event.data.get("event")
        if isinstance(platform_event, PlatformEvent) and platform_event.kind is kind:
            return platform_event
        return None

    @staticmethod
    def _validate_tabs(tabs: Sequence[TabItem]) -> tuple[TabItem, ...]:
        normalized = tuple(tabs)
        seen_keys: set[Hashable] = set()
        seen_content: set[int] = set()
        for tab in normalized:
            if tab.key in seen_keys:
                raise ValueError(f"Tabs keys must be unique; duplicate {tab.key!r}.")
            content_id = id(tab.content)
            if content_id in seen_content:
                raise ValueError("Each tab must own a distinct content component.")
            seen_keys.add(tab.key)
            seen_content.add(content_id)
        return normalized

    @staticmethod
    def _validate_positive(value: float, name: str) -> float:
        normalized = float(value)
        if not math.isfinite(normalized) or normalized <= 0.0:
            raise ValueError(f"{name} must be finite and positive.")
        return normalized

    @staticmethod
    def _validate_non_negative(value: float, name: str) -> float:
        normalized = float(value)
        if not math.isfinite(normalized) or normalized < 0.0:
            raise ValueError(f"{name} must be finite and non-negative.")
        return normalized
