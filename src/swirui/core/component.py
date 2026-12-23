"""Component tree primitives for SwirUI."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING
from uuid import uuid4

from .accessibility import AccessibilityRole
from .events import EventEmitter

if TYPE_CHECKING:
    from swirui.platforms import PlatformEvent
    from swirui.theme import Theme
    from swirui.window import Window


class Component(EventEmitter):
    """Base object for every visual and logical UI component.

    Components participate in an explicit retained lifecycle while mounted by a
    :class:`~swirui.widgets.runtime.WidgetRuntime`. Lifecycle hooks are safe to
    override in subclasses; event emission remains available for composition.
    """

    def __init__(
        self,
        name: str | None = None,
        *,
        key: str | None = None,
        focusable: bool = False,
        accessibility_role: AccessibilityRole = AccessibilityRole.GENERIC,
        accessible_name: str | None = None,
        accessible_description: str | None = None,
        accessible_checked: bool | None = None,
        accessible_value: float | None = None,
        accessible_min_value: float | None = None,
        accessible_max_value: float | None = None,
        accessible_value_text: str | None = None,
        theme: Theme | None = None,
    ) -> None:
        super().__init__()
        self.name = name or self.__class__.__name__
        self.key = key or uuid4().hex
        self.parent: Component | None = None
        self.children: list[Component] = []
        self._enabled = True
        self._visible = True
        self._focusable = bool(focusable)
        self._mounted_window: Window | None = None
        self.accessibility_role = accessibility_role
        self.accessible_name = accessible_name
        self.accessible_description = accessible_description
        self.accessible_checked = accessible_checked
        self.accessible_value = accessible_value
        self.accessible_min_value = accessible_min_value
        self.accessible_max_value = accessible_max_value
        self.accessible_value_text = accessible_value_text
        self._local_theme: Theme | None = None
        self._resolved_theme: Theme | None = None
        self._theme_fallback: Theme | None = None
        if theme is not None:
            self.theme = theme

    @property
    def theme(self) -> Theme | None:
        """Local theme override. None inherits the nearest ancestor's theme."""
        return self._local_theme

    @theme.setter
    def theme(self, value: Theme | None) -> None:
        from swirui.theme import Theme

        if value is not None and not isinstance(value, Theme):
            raise TypeError("theme must be a Theme or None.")
        if value == self._local_theme:
            return
        self._local_theme = value
        self._refresh_theme_tree()

    @property
    def effective_theme(self) -> Theme | None:
        """Resolved local/inherited theme, or the control's standalone fallback."""
        return self._resolved_theme

    def on_theme_changed(self, previous: Theme | None, current: Theme | None) -> None:
        """Update visual styling without replacing content or interaction state."""
        del previous, current

    def _refresh_theme_tree(self) -> None:
        from .state import state_transaction

        changes: list[tuple[Component, Theme | None, Theme | None]] = []

        def refresh(node: Component) -> None:
            inherited = node.parent.effective_theme if node.parent is not None else None
            resolved = node._local_theme or inherited or node._theme_fallback
            previous = node._resolved_theme
            if resolved != previous:
                node._resolved_theme = resolved
                node.on_theme_changed(previous, resolved)
                changes.append((node, previous, resolved))
            for child in node.children:
                refresh(child)

        # Resolve the whole subtree before notifying observers. The retained
        # runtime schedules a single scene update for the resulting transaction.
        with state_transaction():
            refresh(self)
            for node, previous, current in changes:
                node.emit("theme_changed", previous=previous, theme=current)
                node.invalidate(reason="theme")

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        normalized = bool(value)
        if normalized == self._enabled:
            return
        self._enabled = normalized
        self._invalidate_availability("enabled", normalized)

    @property
    def visible(self) -> bool:
        return self._visible

    @visible.setter
    def visible(self, value: bool) -> None:
        normalized = bool(value)
        if normalized == self._visible:
            return
        self._visible = normalized
        self._invalidate_availability("visible", normalized)

    def _invalidate_availability(self, reason: str, available: bool) -> None:
        window = self._mounted_window
        if not available and window is not None and (
            window.focused_component is not None
            or window.pointer_capture_component is not None
            or window._pointer_press is not None
        ):
            # Capture and a pending click can each belong to a non-focusable control.
            # Disarm gestures in this branch without moving logical focus.
            focused = window.focused_component
            captured = window.pointer_capture_component
            pressed = window._pointer_press
            path = window._component_path_for_component(focused)
            cancel_press = any(node is self for node in path)
            cancel_pointer = pressed is not None and pressed is not focused and any(
                node is self for node in window._component_path_for_component(pressed)
            )
            if captured is focused:
                release_capture = cancel_press
            else:
                release_capture = captured is not None and any(
                    node is self for node in window._component_path_for_component(captured)
                )
            if cancel_press or release_capture or cancel_pointer:
                from .state import state_transaction

                with state_transaction():
                    if cancel_pointer:
                        window._cancel_pointer_press()
                    if release_capture:
                        window.release_pointer_capture(captured)
                    if cancel_press:
                        for node in reversed(path):
                            node.emit("_cancel_press", window=window)
                    self.invalidate(reason=reason)
                return
        self.invalidate(reason=reason)

    @property
    def focusable(self) -> bool:
        return self._focusable

    @focusable.setter
    def focusable(self, value: bool) -> None:
        normalized = bool(value)
        if normalized == self._focusable:
            return
        self._focusable = normalized
        self.invalidate(reason="focusable")

    @property
    def mounted(self) -> bool:
        """Whether this component currently belongs to a mounted retained tree."""

        return self._mounted_window is not None

    @property
    def mounted_window(self) -> Window | None:
        """Return the Window hosting this component, or ``None`` when detached."""

        return self._mounted_window

    def on_mount(self, window: Window) -> None:
        """Lifecycle hook called once after the component becomes mounted."""

        del window

    def _keyboard_tab_stop(self) -> tuple[object, bool]:
        """Return the traversal slot and whether this component is its preferred entry."""
        return id(self), False

    def _step_keyboard_focus(self, *, reverse: bool, entering: bool) -> bool:
        """Choose an internal Tab stop. Return true when focus moved within this component."""
        return False

    def _keyboard_focus_indicator_key(self) -> str | None:
        """Optional direct scene child to reveal when the control exceeds a scroll viewport."""
        return None

    def _map_descendant_pointer_event(self, event: PlatformEvent) -> PlatformEvent:
        """Map pointer coordinates into the coordinate space used by descendants.

        Ordinary containers retain their parent's coordinate space. Containers
        which translate compiled children override this to keep input aligned.
        The container's own handlers still receive its parent's coordinates.
        """
        return event

    def _map_child_pointer_event(self, child: Component, event: PlatformEvent) -> PlatformEvent:
        """Map input across one parent-child edge along the routed path."""
        return self._map_descendant_pointer_event(event)

    def on_update(self, *, reason: str, source: Component) -> None:
        """Lifecycle hook called for invalidation affecting this mounted component.

        ``source`` identifies the deepest component that initiated the retained
        invalidation while ``reason`` preserves the framework mutation category.
        Ancestors receive the same source as invalidation bubbles through the tree.
        """

        del reason, source

    def on_unmount(self, window: Window) -> None:
        """Lifecycle hook called after descendants detach from the hosting window."""

        del window

    def add(self, *children: Component) -> Component:
        from .state import state_transaction

        with state_transaction():
            for child in children:
                self._attach_child(child)
        return self

    def _attach_child(self, child: Component) -> None:
        if child is self:
            raise ValueError("A component cannot be its own child.")
        if child._contains_component(self):
            raise ValueError("Adding this child would create a component cycle.")
        if child.parent is self:
            return
        if (
            child.parent is None
            and child.mounted_window is not None
            and child.mounted_window is not self._mounted_window
        ):
            raise ValueError("A mounted root cannot be attached to a different component tree.")
        old_parent = child.parent
        if old_parent is not None:
            old_parent.remove(child)
        child.parent = self
        self.children.append(child)
        try:
            child._refresh_theme_tree()
            if self._mounted_window is not None:
                child._mount(self._mounted_window)
        except BaseException:
            self.children.remove(child)
            child.parent = None
            child._refresh_theme_tree()
            raise
        child.emit("parent_changed", old_parent=old_parent, new_parent=self)
        self.emit("child_added", child=child)
        self.invalidate(reason="child_added", source=child)

    def remove(self, child: Component) -> Component:
        if child not in self.children:
            raise ValueError("Component is not a child of this parent.")
        if self._mounted_window is not None:
            child._unmount()
        self.children.remove(child)
        child.parent = None
        child._refresh_theme_tree()
        child.emit("parent_changed", old_parent=self, new_parent=None)
        self.emit("child_removed", child=child)
        self.invalidate(reason="child_removed", source=child)
        return child

    def clear(self) -> None:
        for child in tuple(self.children):
            self.remove(child)

    def invalidate(self, *, reason: str = "changed", source: Component | None = None) -> None:
        """Mark this retained component subtree as changed."""

        origin = self if source is None else source
        if self._mounted_window is not None:
            self.on_update(reason=reason, source=origin)
        self.emit("invalidated", component=origin, reason=reason)
        if self.parent is not None:
            self.parent.invalidate(reason=reason, source=origin)

    def set_enabled(self, enabled: bool) -> Component:
        self.enabled = enabled
        return self

    def set_visible(self, visible: bool) -> Component:
        self.visible = visible
        return self

    def set_focusable(self, focusable: bool) -> Component:
        self.focusable = focusable
        return self

    def walk(self, *, include_self: bool = True) -> Iterator[Component]:
        if include_self:
            yield self
        for child in self.children:
            yield child
            yield from child.walk(include_self=False)

    def find(self, key: str) -> Component | None:
        return next((component for component in self.walk() if component.key == key), None)

    def _contains_component(self, target: Component) -> bool:
        return any(component is target for component in self.walk())

    def _mount(self, window: Window) -> None:
        """Mount this subtree into ``window`` with deterministic parent-first hooks."""

        if self._mounted_window is window:
            return
        if self._mounted_window is not None:
            raise ValueError("Component is already mounted in another window.")

        self._mounted_window = window
        mounted_children: list[Component] = []
        try:
            self.on_mount(window)
            self.emit("mounted", window=window)
            for child in self.children:
                child._mount(window)
                mounted_children.append(child)
        except BaseException:
            for child in reversed(mounted_children):
                child._unmount()
            self._mounted_window = None
            raise

    def _unmount(self) -> None:
        """Unmount this subtree with deterministic child-first hooks."""

        window = self._mounted_window
        if window is None:
            return
        for child in reversed(self.children):
            child._unmount()
        self._mounted_window = None
        self.on_unmount(window)
        self.emit("unmounted", window=window)

    def __iter__(self) -> Iterator[Component]:
        return iter(self.children)

    def __len__(self) -> int:
        return len(self.children)

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name!r}, key={self.key!r})"
