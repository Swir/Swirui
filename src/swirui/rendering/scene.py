"""Scene graph primitives prepared for renderer backends."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, fields
from enum import StrEnum
from typing import TYPE_CHECKING

from .affine import Affine2D
from .geometry import Color, CornerRadius, Path2D, Point, Rect

if TYPE_CHECKING:
    from .gradients import GradientStop

_MAX_BACKDROP_BLUR_RADIUS = 64.0
_IDENTITY_TRANSFORM = Affine2D()
_SQUARE_CORNERS = CornerRadius()
ClipRegion = tuple[Affine2D, Rect]
AffineCompositedNode = tuple["SceneNode", float, tuple[ClipRegion, ...], Affine2D]


def _compose_transform(local: Affine2D, parent: Affine2D) -> Affine2D:
    """Compose retained transforms without allocating on the identity hot path."""

    if local.is_identity:
        return parent
    if parent.is_identity:
        return local
    return local.then(parent)


class SceneNodeKind(StrEnum):
    GROUP = "group"
    RECTANGLE = "rectangle"
    PATH = "path"
    TEXT = "text"
    IMAGE = "image"
    BACKDROP_BLUR = "backdrop_blur"


@dataclass(slots=True)
class SceneNode:
    """A render-backend friendly node in the prepared scene graph.

    ``transform`` maps authored logical-DIP coordinates into visual coordinates.
    Hit testing composes ancestor and descendant affine transforms before mapping
    the pointer back into each node's authored coordinates. Raster composition
    intentionally rejects transformed nodes until every primitive, shaped text
    and clipping path share one verified renderer contract; this prevents partial
    rotation support from silently diverging from input.
    """

    key: str
    kind: SceneNodeKind
    bounds: Rect
    opacity: float = 1.0
    z_index: int = 0
    fill: Color | None = None
    corner_radius: CornerRadius = _SQUARE_CORNERS
    path: Path2D | None = None
    text: str | None = None
    font_size: float = 16.0
    font_family: str = "Segoe UI"
    resource_id: str | None = None
    children: list[SceneNode] = field(default_factory=list)
    clip_to_bounds: bool = False
    hit_testable: bool = True
    blur_radius: float = 0.0
    transform: Affine2D = _IDENTITY_TRANSFORM
    text_spans: tuple[tuple[int, int, Color], ...] = ()
    # Interactive subparts can share a component while keeping distinct scene keys.
    pointer_target_key: str | None = None

    def __post_init__(self) -> None:
        if not 0.0 <= self.opacity <= 1.0:
            raise ValueError("opacity must be between 0.0 and 1.0.")
        if self.kind is SceneNodeKind.PATH:
            if self.path is None:
                raise ValueError("Path scene nodes require Path2D geometry.")
            if self.fill is None:
                raise ValueError("Path scene nodes require a fill color.")
        if self.kind is SceneNodeKind.TEXT:
            if self.text is None:
                raise ValueError("Text scene nodes require text content.")
            if self.font_size <= 0:
                raise ValueError("Text scene nodes require a positive font_size.")
            if not self.font_family:
                raise ValueError("Text scene nodes require a font_family.")
        if self.text_spans:
            if self.kind is not SceneNodeKind.TEXT or self.text is None:
                raise ValueError("Text color spans require a text node.")
            if len(self.text_spans) > 4096:
                raise ValueError("Text supports at most 4096 color spans.")
            previous = 0
            for start, end, _color in self.text_spans:
                if start < previous or start >= end or end > len(self.text):
                    raise ValueError("Text spans must be ordered, disjoint ranges within the text.")
                previous = end
        if self.kind is SceneNodeKind.IMAGE and self.resource_id is None:
            raise ValueError("Image scene nodes require a resource_id.")
        if self.kind is SceneNodeKind.BACKDROP_BLUR:
            if not math.isfinite(self.blur_radius):
                raise ValueError("Backdrop blur radius must be finite.")
            if not 0.0 < self.blur_radius <= _MAX_BACKDROP_BLUR_RADIUS:
                raise ValueError(
                    f"Backdrop blur radius must be in the range (0, {_MAX_BACKDROP_BLUR_RADIUS}]."
                )
            if self.bounds.width <= 0.0 or self.bounds.height <= 0.0:
                raise ValueError("Backdrop blur bounds must have positive dimensions.")

    @property
    def visual_bounds(self) -> Rect:
        """Return the axis-aligned visual bounds after this node's own transform."""

        if self.transform.is_identity:
            return self.bounds
        return self.transform.transform_rect_bounds(self.bounds)

    def add(self, *children: SceneNode) -> SceneNode:
        for child in children:
            if child is self or child.contains(self):
                raise ValueError("Adding this node would create a scene-graph cycle.")
            if child not in self.children:
                self.children.append(child)
        return self

    def walk(self) -> Iterator[SceneNode]:
        yield self
        for child in sorted(self.children, key=lambda item: item.z_index):
            yield from child.walk()

    def _retained_children(self) -> list[SceneNode]:
        """Children relevant to identity, hit testing and transform discovery."""
        return self.children

    def walk_with_opacity(
        self,
        inherited_opacity: float = 1.0,
    ) -> Iterator[tuple[SceneNode, float]]:
        """Yield painter-ordered nodes with opacity inherited from all ancestors."""

        for node, opacity, _clip in self.walk_composited(inherited_opacity, None):
            yield node, opacity

    def walk_composited(
        self,
        inherited_opacity: float = 1.0,
        inherited_clip: Rect | None = None,
    ) -> Iterator[tuple[SceneNode, float, Rect | None]]:
        """Yield painter-ordered nodes with cumulative opacity and rectangular clip.

        ``clip_to_bounds`` intersects this node's bounds with the inherited clip
        and applies the result to the node and its full subtree. Empty clipped
        subtrees are discarded before renderer resource preparation. A ``None``
        clip means no ancestor has requested clipping.

        Affine transforms are deliberately blocked from raster composition here
        until the native renderer can apply one transform coherently to rounded
        rectangles, paths, images, shaped text and rotated clipping. Hit testing
        can evolve first without ever displaying geometry at a different position
        from the pointer target.
        """

        yield from self._walk_composited(inherited_opacity, inherited_clip, ())

    def _walk_composited(
        self,
        inherited_opacity: float,
        inherited_clip: Rect | None,
        compact: tuple[type[SceneNode], ...],
    ) -> Iterator[tuple[SceneNode, float, Rect | None]]:
        if not self.transform.is_identity:
            raise RuntimeError(
                "Affine SceneNode raster transforms require the native transform compositor."
            )

        effective_opacity = inherited_opacity * self.opacity
        if effective_opacity <= 0.0:
            return

        effective_clip = inherited_clip
        if self.clip_to_bounds:
            effective_clip = (
                self.bounds
                if inherited_clip is None
                else inherited_clip.intersection(self.bounds)
            )
            if effective_clip is None:
                return

        yield self, effective_opacity, effective_clip
        children = (
            self._retained_children()
            if isinstance(self, _PaintGroup) and self._material in compact
            else self.children
        )
        if children:
            for child in sorted(children, key=lambda item: item.z_index):
                if type(child).walk_composited is SceneNode.walk_composited:
                    yield from child._walk_composited(effective_opacity, effective_clip, compact)
                else:
                    yield from child.walk_composited(effective_opacity, effective_clip)

    def walk_composited_affine(
        self,
        inherited_opacity: float = 1.0,
        inherited_clips: tuple[ClipRegion, ...] = (),
        parent_transform: Affine2D = _IDENTITY_TRANSFORM,
    ) -> Iterator[AffineCompositedNode]:
        """Yield retained nodes with composed affine transforms and exact clip regions.

        Unlike :meth:`walk_composited`, this traversal does not flatten clipping to
        one axis-aligned rectangle and does not reject affine transforms. Instead,
        every clip keeps the world transform that maps its authored bounds into
        visual coordinates. Native renderers can therefore decide which transformed
        primitive/clip combinations they genuinely support while sharing one
        deterministic opacity, hierarchy and painter-order calculation.

        This method is the compositor-facing bridge for incremental native affine
        rendering. It does not itself make a transformed scene renderable; backend
        submission must still reject unsupported primitive or clip combinations.
        """

        effective_opacity = inherited_opacity * self.opacity
        if effective_opacity <= 0.0:
            return

        world_transform = _compose_transform(self.transform, parent_transform)
        effective_clips = inherited_clips
        if self.clip_to_bounds:
            effective_clips = (*inherited_clips, (world_transform, self.bounds))

        yield self, effective_opacity, effective_clips, world_transform
        for child in sorted(self.children, key=lambda item: item.z_index):
            yield from child.walk_composited_affine(
                effective_opacity,
                effective_clips,
                world_transform,
            )

    def contains(self, target: SceneNode) -> bool:
        # Membership and cycle checks need identity, independent of paint order.
        if self is target:
            return True
        children = self._retained_children()
        if not children:
            return False
        pending = children.copy()
        expanded: set[int] = set()
        while pending:
            node = pending.pop()
            if node is target:
                return True
            children = node._retained_children()
            if children and id(node) not in expanded:
                expanded.add(id(node))
                pending.extend(children)
        return False

    def hit_test(self, point: Point) -> SceneNode | None:
        """Return the visually topmost node under ``point``.

        Children with larger ``z_index`` values win. Equal z-index values use
        later insertion as the topmost visual, matching painter-style ordering.
        Transparent groups participate in the ancestry path but are not direct
        visual hit targets unless they have a fill. Decorative nodes can opt out
        of direct hit testing with ``hit_testable=False`` while their descendants
        remain independently eligible.

        Affine transforms are composed from the current node through its ancestors
        before hit testing. This keeps descendants aligned with transformed parent
        containers and preserves exact transformed clipping rather than reducing a
        rotated clip to its axis-aligned visual bounds.
        """

        path = self.hit_path(point)
        return path[-1] if path else None

    def hit_path(self, point: Point) -> tuple[SceneNode, ...]:
        """Return the ancestry path from this node to the topmost visual hit."""

        return self._hit_path(point, _IDENTITY_TRANSFORM, ())

    def _hit_path(
        self,
        point: Point,
        parent_transform: Affine2D,
        inherited_clips: tuple[ClipRegion, ...],
    ) -> tuple[SceneNode, ...]:
        if self.opacity <= 0.0:
            return ()
        if not self._point_within_clips(point, inherited_clips):
            return ()

        world_transform = _compose_transform(self.transform, parent_transform)
        authored_point = self._authored_point(point, world_transform)
        effective_clips = inherited_clips
        if self.clip_to_bounds:
            if not self.bounds.contains(authored_point):
                return ()
            effective_clips = (*inherited_clips, (world_transform, self.bounds))

        candidates: list[tuple[int, SceneNode]] = []
        point_x = authored_point.x
        point_y = authored_point.y
        for index, child in enumerate(self._retained_children()):
            # Decorative bands need no bounds checks or sorting. A decorative
            # parent can still contain an interactive descendant.
            if child.opacity <= 0.0 or (not child.hit_testable and not child._retained_children()):
                continue
            if child.transform.is_identity:
                bounds = child.bounds
                inside = (
                    bounds.x <= point_x <= bounds.x + bounds.width
                    and bounds.y <= point_y <= bounds.y + bounds.height
                )
                if inside or (not child.clip_to_bounds and child._retained_children()):
                    candidates.append((index, child))
            elif child._subtree_may_hit(point, world_transform):
                candidates.append((index, child))
        ordered_children = sorted(
            candidates,
            key=lambda item: (item[1].z_index, item[0]),
            reverse=True,
        )
        for _, child in ordered_children:
            child_path = child._hit_path(point, world_transform, effective_clips)
            if child_path:
                return (self, *child_path)

        if self.hit_testable:
            if not self.bounds.contains(authored_point):
                return ()
            if self.kind in (SceneNodeKind.GROUP, SceneNodeKind.BACKDROP_BLUR):
                if self.fill is not None:
                    return (self,)
            elif self.kind is SceneNodeKind.PATH:
                path = self.path
                if path is not None:
                    local = Point(
                        authored_point.x - self.bounds.x,
                        authored_point.y - self.bounds.y,
                    )
                    if path.contains(local):
                        return (self,)
            else:
                return (self,)
        return ()

    def _subtree_may_hit(
        self,
        point: Point,
        parent_transform: Affine2D = _IDENTITY_TRANSFORM,
    ) -> bool:
        """Reject a subtree only when it is impossible for it to hit ``point``.

        The caller has already verified every inherited clip for this pointer, so
        the broad phase only evaluates this subtree's composed visual bounds. The
        identity path stays allocation-free because it covers ordinary retained UI.
        """

        if self.opacity <= 0.0:
            return False
        if parent_transform.is_identity and self.transform.is_identity:
            contains_point = self.bounds.contains(point)
        else:
            world_transform = _compose_transform(self.transform, parent_transform)
            contains_point = self._transformed_bounds_contains(point, world_transform)
        if contains_point:
            return True
        if self.clip_to_bounds:
            return False
        return bool(self._retained_children())

    def _contains_visual_point(
        self,
        point: Point,
        world_transform: Affine2D = _IDENTITY_TRANSFORM,
    ) -> bool:
        if not self.hit_testable:
            return False
        authored = self._authored_point(point, world_transform)
        if not self.bounds.contains(authored):
            return False
        if self.kind in (SceneNodeKind.GROUP, SceneNodeKind.BACKDROP_BLUR):
            return self.fill is not None
        if self.kind is SceneNodeKind.PATH:
            path = self.path
            if path is None:
                return False
            local = Point(authored.x - self.bounds.x, authored.y - self.bounds.y)
            return path.contains(local)
        return True

    def _transformed_bounds_contains(
        self,
        point: Point,
        world_transform: Affine2D = _IDENTITY_TRANSFORM,
    ) -> bool:
        return self.bounds.contains(self._authored_point(point, world_transform))

    @staticmethod
    def _point_within_clips(point: Point, clips: tuple[ClipRegion, ...]) -> bool:
        for transform, bounds in clips:
            authored = (
                point
                if transform.is_identity
                else transform.inverse_transform_point(point)
            )
            if not bounds.contains(authored):
                return False
        return True

    @staticmethod
    def _authored_point(point: Point, world_transform: Affine2D) -> Point:
        if world_transform.is_identity:
            return point
        return world_transform.inverse_transform_point(point)


class _PaintGroup(SceneNode):
    """Keep a compact representation of decorative paint until a consumer needs paths.

    The stored children include every interactive or transformed node. Only inert
    bands may be elided. Public access materializes a normal, per-scene list once,
    after which all traversals use that same list, including any edits to it.
    """

    __slots__ = ("_factory", "_material", "_nodes")
    _factory: Callable[[], list[SceneNode]] | None
    _material: type[SceneNode] | None
    _nodes: list[SceneNode]

    def defer_paint(
        self, material: type[SceneNode], factory: Callable[[], list[SceneNode]],
    ) -> None:
        self._material = material
        self._factory = factory

    def _retained_children(self) -> list[SceneNode]:
        return self._nodes

    @property
    def children(self) -> list[SceneNode]:
        if self._factory is not None:
            self.children = self._factory()
        return self._nodes

    @children.setter
    def children(self, nodes: list[SceneNode]) -> None:
        self._nodes = nodes
        self._factory = None
        self._material = None

    def __getstate__(self) -> tuple[None, dict[str, object]]:
        # Persist ordinary scene data, including the complete list of children.
        # A deferred factory may close over local functions or mutable nodes.
        return None, {f.name: getattr(self, f.name) for f in fields(SceneNode)}

    def __eq__(self, other: object) -> bool:
        # SceneNode.add checks for duplicates. Comparing distinct paint groups
        # must not force either group to generate its fallback list.
        if self is other:
            return True
        if not isinstance(other, _PaintGroup) or self.key != other.key:
            return False
        return super().__eq__(other)

    def _map_paint(self, transform: Callable[[SceneNode], None]) -> None:
        """Apply a visual transform now and replay it on newly created bands."""
        factory = self._factory
        for child in self._nodes:
            transform(child)
        if factory is None:
            return
        # Color picker factories reuse the labels and handles above. Only their
        # tiles are new. Keep even a scrolled or scaled wheel in compact form.
        tiles_only = self._material in (_ColorTile, _ColorWheelTile)

        def mapped() -> list[SceneNode]:
            nodes = factory()
            for item in nodes:
                if not tiles_only or isinstance(item, _ColorTile):
                    transform(item)
            return nodes

        self._factory = mapped


@dataclass(slots=True)
class _SilkBand(SceneNode):
    """Portable path. Only the first band carries the two theme colors and light position."""

    silk: tuple[Color, Color, float] | None = None


@dataclass(slots=True)
class _SilkLoopBand(SceneNode):
    """The compact face and the first portable patch share colors, phase and twist."""

    silk_loop: tuple[Color, Color, float, float] | None = None


@dataclass(slots=True)
class _ColorTile(SceneNode):
    """Portable path. The top-left tile carries the colors, field kind and grid size."""

    color_field: tuple[Color, Color, int, int, int] | None = None


class _ColorWheelTile(_ColorTile):
    """Wheel wedges require a newer native material than rectangular fields."""

    __slots__ = ()


@dataclass(slots=True)
class _EffectBand(SceneNode):
    """Fallback rectangle. The outer layer carries color, relative blur and layer alphas."""

    soft_effect: tuple[Color, float, tuple[float, ...]] | None = None


@dataclass(slots=True)
class _RingWedge(SceneNode):
    """A fallback path. The first wedge carries the ring and all share its palette."""

    # Track, fill, thickness as a fraction of radius, progress and facet count.
    # Relative thickness survives visual scaling of the entire subtree.
    ring: tuple[Color, Color, float, float, int] | None = None
    sweep: tuple[Color, ...] = ()
    # Only the first wedge needs the optional, unsampled color scale.
    sweep_stops: tuple[GradientStop, ...] = ()


@dataclass(slots=True)
class Scene:
    """Prepared scene submitted to a renderer for a single window."""

    width: float
    height: float
    root: SceneNode
    generation: int = 0

    def __post_init__(self) -> None:
        if self.width < 0 or self.height < 0:
            raise ValueError("Scene dimensions cannot be negative.")

    @property
    def has_affine_transforms(self) -> bool:
        """Return whether any retained node carries a non-identity affine transform."""

        # Ordering is irrelevant here. Do not expand decorative fallback paths.
        pending = [self.root]
        while pending:
            node = pending.pop()
            if not node.transform.is_identity:
                return True
            pending.extend(node._retained_children())
        return False

    def touch(self) -> None:
        self.generation += 1

    def walk(self) -> Iterator[SceneNode]:
        yield from self.root.walk()

    def walk_with_opacity(self) -> Iterator[tuple[SceneNode, float]]:
        """Yield painter-ordered nodes with cumulative scene opacity."""

        yield from self.root.walk_with_opacity()

    def walk_composited(self) -> Iterator[tuple[SceneNode, float, Rect | None]]:
        """Yield painter-ordered nodes with cumulative opacity and clip bounds."""

        yield from self.root.walk_composited()

    def _walk_for_renderer(
        self, compact: tuple[type[SceneNode], ...],
    ) -> Iterator[tuple[SceneNode, float, Rect | None]]:
        if (type(self).walk_composited is not Scene.walk_composited
                or type(self.root).walk_composited is not SceneNode.walk_composited):
            return self.walk_composited()
        return self.root._walk_composited(1.0, None, compact)

    def walk_composited_affine(self) -> Iterator[AffineCompositedNode]:
        """Yield painter-ordered nodes with world transforms and exact clip regions."""

        yield from self.root.walk_composited_affine()

    def hit_test(self, point: Point) -> SceneNode | None:
        return self.root.hit_test(point)

    def hit_path(self, point: Point) -> tuple[SceneNode, ...]:
        return self.root.hit_path(point)

    def hit_test_xy(self, x: float, y: float) -> SceneNode | None:
        """Coordinate helper used by native pointer-event routing."""

        return self.hit_test(Point(x, y))

    def hit_path_xy(self, x: float, y: float) -> tuple[SceneNode, ...]:
        """Coordinate helper that avoids renderer imports in platform/window code."""

        return self.hit_path(Point(x, y))
