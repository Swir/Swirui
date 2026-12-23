"""Retained runtime extension that routes native scroll input through components."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from swirui.core import Component, Event
from swirui.platforms import PlatformEvent, PlatformEventKind
from swirui.rendering import Affine2D, Rect, SceneNode

from .runtime import WidgetRuntime as _WidgetRuntime
from .scroll_events import scroll_residual
from .scrolling import ScrollView

if TYPE_CHECKING:
    from swirui.window import Window


def _scene_ancestry(node: SceneNode, key: str) -> list[SceneNode] | None:
    """Find the rendered target and its ancestors, innermost first."""
    if node.key == key:
        return [node]
    # Deferred bands are decoration. Searching for a focus target must not
    # tessellate every gradient in the rows above it on each key press.
    for child in node._retained_children():
        path = _scene_ancestry(child, key)
        if path:
            path.append(node)
            return path
    return None


def _nearest_delta(start_gap: float, end_gap: float) -> float:
    # No motion if the control fits or already covers the viewport.
    if start_gap > 0 and end_gap > 0:
        return min(start_gap, end_gap)
    if start_gap < 0 and end_gap < 0:
        return max(start_gap, end_gap)
    return 0.0


def _indicator_bounds(node: SceneNode, key: str | None) -> Rect | None:
    if key is not None:
        for child in node._retained_children():
            if child.key == key:
                return child.transform.transform_rect_bounds(child.bounds)
    return None


def _reveal_in_view(
    view: ScrollView, frame: Rect, box: Rect, indicator: Rect | None
) -> tuple[Rect, Rect | None]:
    # Compiled bounds include visual scale, while offsets use layout DIPs.
    sx = view.bounds.width / frame.width
    sy = view.bounds.height / frame.height
    old_x, old_y = view.scroll_x, view.scroll_y
    horizontal = indicator if indicator is not None and box.width > frame.width else box
    vertical = indicator if indicator is not None and box.height > frame.height else box
    moved = view.scroll_by(
        dx=sx * _nearest_delta(horizontal.x - frame.x, horizontal.right - frame.right),
        dy=sy * _nearest_delta(vertical.y - frame.y, vertical.bottom - frame.bottom),
    )
    if moved:
        dx, dy = (view.scroll_x - old_x) / sx, (view.scroll_y - old_y) / sy
        box = replace(box, x=box.x - dx, y=box.y - dy)
        if indicator is not None:
            indicator = replace(indicator, x=indicator.x - dx, y=indicator.y - dy)
    return box, indicator


class WidgetRuntime(_WidgetRuntime):
    """Widget runtime with hit-tested capture/target/bubble scroll routing."""

    def __init__(self, window: Window) -> None:
        super().__init__(window)
        self._scroll_router_bound = False

    def mount(self, root: Component) -> WidgetRuntime:
        super().mount(root)
        if self.root is root and not self._scroll_router_bound:
            self._unsubscribers.append(
                self.window.on(PlatformEventKind.POINTER_SCROLL.value, self._on_pointer_scroll)
            )
            self._unsubscribers.append(
                self.window.on("scroll_into_view_requested", self._reveal_keyboard_focus)
            )
            self._scroll_router_bound = True
        return self

    def _detach(self) -> None:
        super()._detach()
        self._scroll_router_bound = False

    def _reveal_keyboard_focus(self, event: Event) -> None:
        target = event.data["component"]
        scene = self.window.scene
        if scene is None or not isinstance(target, Component):
            return
        views = {}
        parent = target.parent
        while parent is not None:
            if isinstance(parent, ScrollView):
                views[parent.key] = parent
            parent = parent.parent
        if not views:
            return
        path = _scene_ancestry(scene.root, target.key)
        if not path:
            return
        box = path[0].bounds
        indicator = _indicator_bounds(path[0], target._keyboard_focus_indicator_key())
        transform = Affine2D()
        for node in path:
            frame = node.bounds
            view = views.get(node.key)
            # Only project to an axis-aligned box at a scroll or clip boundary.
            # Projecting after every rotation inflates the box even when
            # consecutive ancestor transforms cancel each other out.
            if (view is not None or node.clip_to_bounds) and not transform.is_identity:
                box = transform.transform_rect_bounds(box)
                if indicator is not None:
                    indicator = transform.transform_rect_bounds(indicator)
                transform = Affine2D()
            if view is not None:
                if min(frame.width, frame.height, view.bounds.width, view.bounds.height) <= 0:
                    return
                box, indicator = _reveal_in_view(view, frame, box, indicator)
                if self.window.focused_component is not target:
                    return
            if node.clip_to_bounds:
                visible = box.intersection(frame)
                if visible is None:
                    return
                box = visible
                if indicator is not None:
                    indicator = indicator.intersection(frame)
            if not node.transform.is_identity:
                transform = transform.then(node.transform)

    def _on_pointer_scroll(self, event: Event) -> None:
        platform_event = event.data.get("event")
        if (
            not isinstance(platform_event, PlatformEvent)
            or platform_event.kind is not PlatformEventKind.POINTER_SCROLL
            or platform_event.x is None
            or platform_event.y is None
        ):
            return

        scene = self.window.scene
        if scene is None:
            return
        logical_event = self.window._logical_pointer_event(platform_event)
        assert logical_event.x is not None
        assert logical_event.y is not None
        scene_path = scene.hit_path_xy(logical_event.x, logical_event.y)
        scene_target = scene_path[-1] if scene_path else None
        component_path = self.window._component_path_for_scene_target(scene_target)
        if not component_path:
            return

        routed = self.window._route_component_pointer_event(
            PlatformEventKind.POINTER_SCROLL.value,
            logical_event,
            scene_target,
            scene_path,
            component_path,
        )
        if routed is None:
            return

        event.data["target"] = scene_target
        event.data["path"] = scene_path
        event.data["component_target"] = component_path[-1]
        event.data["component_path"] = component_path
        event.data["routed_event"] = routed

        if routed.default_prevented:
            event.prevent_default()
            residual = scroll_residual(routed)
            if residual is not None:
                event.data.setdefault("original_event", platform_event)
                event.data["event"] = replace(
                    platform_event,
                    delta_x=residual[0],
                    delta_y=residual[1],
                )
        if routed.propagation_stopped:
            event.stop_propagation()


def mount(window: Window, root: Component) -> WidgetRuntime:
    """Mount ``root`` with retained pointer-scroll routing enabled."""

    return WidgetRuntime(window).mount(root)
