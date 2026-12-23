"""Component-to-SceneGraph bridge for retained SwirUI widgets."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Protocol, runtime_checkable

from swirui.core import Component, Event
from swirui.core.state import schedule_reactive_update
from swirui.rendering.affine import Affine2D
from swirui.rendering.geometry import CornerRadius, Path2D, Point, Rect
from swirui.rendering.materials import _MaterialLayer
from swirui.rendering.scene import Scene, SceneNode, SceneNodeKind, _PaintGroup
from swirui.window import Window

from .base import Widget


@runtime_checkable
class SceneRenderable(Protocol):
    """Structural contract implemented by visual retained components."""

    def build_scene_node(self) -> SceneNode: ...


@runtime_checkable
class SceneLayoutPreparer(Protocol):
    """Optional pre-compilation hook for retained layout containers."""

    def prepare_layout(self, viewport: Rect) -> None: ...


@runtime_checkable
class SceneChildPreparer(Protocol):
    """Optional hook for containers that transform compiled child scene nodes."""

    def prepare_scene_children(
        self,
        children: tuple[SceneNode, ...],
    ) -> tuple[SceneNode, ...]: ...


def compile_component_scene(
    root: Component | None,
    *,
    width: float,
    height: float,
    generation: int = 0,
) -> Scene | None:
    """Compile a visible component tree into a renderer-ready SceneGraph.

    Logical container components become transparent scene groups only when they
    contain visual descendants. Layout preparation runs before descendant
    compilation, allowing retained containers to arrange child Widget bounds
    without rebuilding the tree a second time. Disabled ancestors make their
    full visual subtree non-hit-testable without hiding it.

    Widget layout preparers are revision/viewport cached. A paint-only retained
    invalidation still recompiles the scene, but unchanged layout containers do
    not repeat measurement and arrangement until geometry-relevant state or the
    logical viewport actually changes.

    Visual-only widget scale is applied around the compiled root node's center,
    followed by visual-only translation and then retained affine rotation around
    the resulting visual center. These operations transform the complete retained
    subtree after layout so painting, clipping and hit testing agree while authored
    measurement and arrangement remain unchanged.
    """

    viewport = Rect(0.0, 0.0, float(width), float(height))
    if root is None or not root.visible:
        return None
    scene_root = _compile_component(root, viewport=viewport, ancestors_enabled=True)
    if scene_root is None:
        return None
    return Scene(float(width), float(height), scene_root, generation=generation)


def _compile_component(
    component: Component,
    *,
    viewport: Rect,
    ancestors_enabled: bool,
) -> SceneNode | None:
    if not component.visible:
        return None

    effective_enabled = ancestors_enabled and component.enabled
    # Resolve each optional hook once. Protocol checks repeatedly inspect
    # attributes on every node, including leaves without any layout hooks.
    prepare_layout = getattr(component, "prepare_layout", None)
    if callable(prepare_layout) and (
        not isinstance(component, Widget) or component._layout_preparation_needed(viewport)
    ):
        prepare_layout(viewport)
        if isinstance(component, Widget):
            component._mark_layout_prepared(viewport)

    build = getattr(component, "build_scene_node", None)
    visual_node: SceneNode | None = build() if callable(build) else None
    descendant_viewport = visual_node.bounds if visual_node is not None else viewport

    child_nodes = tuple(
        node
        for child in component.children
        if (
            node := _compile_component(
                child,
                viewport=_child_viewport(child, descendant_viewport),
                ancestors_enabled=effective_enabled,
            )
        )
        is not None
    )

    if visual_node is not None:
        if not effective_enabled:
            for part in visual_node.walk():
                part.hit_testable = False
        prepare_children = getattr(component, "prepare_scene_children", None)
        if callable(prepare_children):
            child_nodes = prepare_children(child_nodes)
        visual_node.add(*child_nodes)
        if isinstance(component, Widget):
            scale = component.visual_scale
            if scale != 1.0:
                center_x = visual_node.bounds.x + visual_node.bounds.width * 0.5
                center_y = visual_node.bounds.y + visual_node.bounds.height * 0.5
                _scale_scene_subtree(visual_node, scale, center_x, center_y)
            offset = component.visual_offset
            if offset.x != 0.0 or offset.y != 0.0:
                _translate_scene_subtree(visual_node, offset.x, offset.y)
            rotation = component.visual_rotation
            if rotation != 0.0:
                center = Point(
                    visual_node.bounds.x + visual_node.bounds.width * 0.5,
                    visual_node.bounds.y + visual_node.bounds.height * 0.5,
                )
                visual_node.transform = visual_node.transform.then(
                    Affine2D.rotation(rotation, origin=center)
                )
        return visual_node

    if not child_nodes:
        return None
    node = SceneNode(
        key=component.key,
        kind=SceneNodeKind.GROUP,
        bounds=viewport,
        hit_testable=False,
    )
    node.add(*child_nodes)
    return node


def _scale_scene_subtree(node: SceneNode, scale: float, origin_x: float, origin_y: float) -> None:
    """Uniformly scale ``node`` and descendants around one logical-DIP origin."""

    if scale == 0.0:
        node.opacity = 0.0
        return

    bounds = node.bounds
    node.bounds = Rect(
        origin_x + (bounds.x - origin_x) * scale,
        origin_y + (bounds.y - origin_y) * scale,
        bounds.width * scale,
        bounds.height * scale,
    )
    if not node.transform.is_identity:
        _rebase_scene_transform(
            node, scale=scale, dx=origin_x * (1.0 - scale), dy=origin_y * (1.0 - scale)
        )
    radius = node.corner_radius
    node.corner_radius = CornerRadius(
        radius.top_left * scale,
        radius.top_right * scale,
        radius.bottom_right * scale,
        radius.bottom_left * scale,
    )
    node.font_size *= scale
    if isinstance(node, _MaterialLayer):
        # Keep the native outline aligned with the separately scaled tint.
        node.inset *= scale
    if node.blur_radius > 0.0:
        node.blur_radius *= scale
    if node.path is not None:
        scaled_points = tuple(
            Point(point.x * scale, point.y * scale) for point in node.path.points
        )
        node.path = Path2D(scaled_points)
    if isinstance(node, _PaintGroup):
        node._map_paint(lambda part: _scale_scene_subtree(part, scale, origin_x, origin_y))
    else:
        for child in node.children:
            _scale_scene_subtree(child, scale, origin_x, origin_y)


def _translate_scene_subtree(node: SceneNode, dx: float, dy: float) -> None:
    """Translate ``node`` and descendants in logical DIPs without touching layout state."""

    bounds = node.bounds
    node.bounds = Rect(bounds.x + dx, bounds.y + dy, bounds.width, bounds.height)
    if not node.transform.is_identity:
        _rebase_scene_transform(node, scale=1.0, dx=dx, dy=dy)
    if isinstance(node, _PaintGroup):
        node._map_paint(lambda part: _translate_scene_subtree(part, dx, dy))
    else:
        for child in node.children:
            _translate_scene_subtree(child, dx, dy)


def _rebase_scene_transform(node: SceneNode, *, scale: float, dx: float, dy: float) -> None:
    """Keep an existing affine transform in the rebased geometry coordinate space."""

    transform = node.transform
    # For B(p) = scale * p + offset, the new transform is B T B^-1.
    # The linear part is unchanged under uniform scaling and translation.
    node.transform = replace(
        transform,
        tx=scale * transform.tx + dx - transform.m11 * dx - transform.m12 * dy,
        ty=scale * transform.ty + dy - transform.m21 * dx - transform.m22 * dy,
    )


def _child_viewport(child: Component, fallback: Rect) -> Rect:
    """Prefer an already-arranged child bounds rectangle for nested layouts."""

    bounds = getattr(child, "bounds", None)
    return bounds if isinstance(bounds, Rect) else fallback


class WidgetRuntime:
    """Mount a retained widget tree into one framework Window.

    The runtime listens once to root-level invalidation. Widget mutations rebuild
    the backend-neutral SceneGraph synchronously outside reactive transactions.
    During ``state_transaction()`` flushes, repeated invalidations for the same
    runtime are coalesced and exactly one rebuild runs after state notifications
    and computed dependencies settle. ``Window.set_scene`` then uses the
    application's existing scene invalidation/frame-scheduler path.

    Mounting also owns the retained component lifecycle. Parent-first ``on_mount``
    hooks run before the initial scene build; child-first ``on_unmount`` hooks run
    when the runtime is detached, the root is replaced, or the hosting Window closes.
    Components inserted into or removed from a mounted subtree inherit that lifecycle
    automatically through :class:`~swirui.core.Component`.
    """

    def __init__(self, window: Window) -> None:
        self.window = window
        self.root: Component | None = None
        self.generation = 0
        self._unsubscribers: list[Callable[[], None]] = []

    @property
    def mounted(self) -> bool:
        return self.root is not None

    def mount(self, root: Component) -> WidgetRuntime:
        if self.root is root and self.window.root is root:
            return self
        if root.mounted:
            raise ValueError("Component tree is already mounted by another runtime.")

        self._detach()
        self.root = root
        self.window.set_root(root)
        try:
            root._mount(self.window)
            self._unsubscribers = [
                root.on("invalidated", self._on_root_invalidated),
                self.window.on("resized", self._on_window_resized),
                self.window.on("root_changed", self._on_window_root_changed),
                self.window.on("closed", self._on_window_closed),
            ]
            self.rebuild()
        except BaseException:
            self._detach()
            if self.window.root is root:
                self.window.set_root(None)
            self.window.set_scene(None)
            raise
        return self

    def rebuild(self) -> Scene | None:
        root = self.root
        if root is None:
            return None
        self.generation += 1
        scene = compile_component_scene(
            root,
            width=float(self.window.width),
            height=float(self.window.height),
            generation=self.generation,
        )
        self.window.set_scene(scene, retain_hover=True)
        return scene

    def unmount(self) -> None:
        root = self.root
        self._detach()
        if root is not None and self.window.root is root:
            self.window.set_root(None)
        self.window.set_scene(None)

    def _detach(self) -> None:
        root = self.root
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()
        self.root = None
        if root is not None and root.mounted_window is self.window:
            root._unmount()

    def _rebuild_scheduled(self) -> None:
        self.rebuild()

    def _on_root_invalidated(self, _event: Event) -> None:
        schedule_reactive_update(self, self._rebuild_scheduled)

    def _on_window_resized(self, _event: Event) -> None:
        self.rebuild()

    def _on_window_root_changed(self, event: Event) -> None:
        if event.data.get("root") is not self.root:
            self._detach()
            self.window.set_scene(None)

    def _on_window_closed(self, _event: Event) -> None:
        self._detach()


def mount(window: Window, root: Component) -> WidgetRuntime:
    """Convenience helper that mounts ``root`` and returns its retained runtime."""

    return WidgetRuntime(window).mount(root)
