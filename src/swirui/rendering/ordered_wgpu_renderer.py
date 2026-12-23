"""Preserve retained painter order across native primitive batch types."""

from __future__ import annotations

from dataclasses import dataclass
from math import prod
from struct import pack
from typing import Any, cast

from swirui.core import Component
from swirui.window import Window

from .affine_text_wgpu_renderer import WgpuRenderer as _AffineTextRenderer
from .backdrop_wgpu_renderer import BackdropRegion
from .geometry import Rect
from .gradients import GradientStop, LinearGradient, _GradientFace, _supports_stop_palette
from .scene import (
    Scene,
    SceneNode,
    SceneNodeKind,
    _ColorTile,
    _ColorWheelTile,
    _EffectBand,
    _RingWedge,
    _SilkBand,
    _SilkLoopBand,
)
from .wgpu_renderer import (
    ClipRect,
    ColorFieldInstance,
    FilledRectangle,
    ImageInstance,
    MaterialInstance,
    RectangleInstance,
    RingHeader,
    RingInstance,
    ShapeVertex,
    SilkInstance,
    TextInstance,
    TrackHeader,
    TrackInstance,
)

OrderedPayload = tuple[
    list[list[RectangleInstance]],
    list[list[TextInstance]],
    list[list[ImageInstance]],
    list[list[ShapeVertex]],
    list[BackdropRegion | None],
]
_RANK = {
    SceneNodeKind.GROUP: 0,
    SceneNodeKind.RECTANGLE: 0,
    SceneNodeKind.PATH: 1,
    SceneNodeKind.IMAGE: 2,
    SceneNodeKind.TEXT: 3,
}


def _clear_of_text(bounds: Rect, scale: float, texts: list[TextInstance]) -> bool:
    """Only move a rectangle ahead of labels it cannot cover on the GPU."""
    # Keep the work bounded even for a text editor with thousands of lines.
    if len(texts) > 32:
        return False
    x, y = bounds.x * scale, bounds.y * scale
    w, h = bounds.width * scale, bounds.height * scale
    # Glyphon rounds the text clip to whole pixels. Reserve two physical pixels
    # for rounding and f32 vertex arithmetic, and decline extreme coordinates.
    limit = 2**20
    if not (-limit <= x <= limit and -limit <= y <= limit and w <= limit and h <= limit):
        return False
    left, top, right, bottom = x - 2, y - 2, x + w + 2, y + h + 2
    for text in texts:
        base = text[0] if len(text) == 2 else text
        tx, ty, tw, th = base[1:5]
        if not (-limit <= tx <= limit and -limit <= ty <= limit and tw <= limit and th <= limit):
            return False
        if tx <= right and ty <= bottom and tx + tw >= left and ty + th >= top:
            return False
    return True


def _has_f32_area(edges: ClipRect) -> bool:
    # Adjacent clip edges can collapse to the same native coordinate during animation.
    left, top, right, bottom = edges
    return pack("f", left) != pack("f", right) and pack("f", top) != pack("f", bottom)


def _stop_payload(stops: tuple[GradientStop, ...], opacity: float) -> tuple[float, ...]:
    """Tracks and continuous rings share padded offsets and straight RGBA."""
    return tuple(
        channel for stop in stops
        for channel in (stop.offset, 0., 0., 0., stop.color.r, stop.color.g,
                        stop.color.b, stop.color.a * opacity)
    )


@dataclass(slots=True)
class _OrderedEntry:
    scene: Scene
    generation: int
    scale: float
    aliases: tuple[tuple[str, str], ...]
    payload: OrderedPayload | None
    token: int


class WgpuRenderer(_AffineTextRenderer):
    """Split batches only when their fixed primitive order would change the scene.

    The native batch paints rectangles, paths, images and text in that order.
    A later rectangle can batch with earlier labels if their pixels cannot overlap.
    None boundaries preserve the offscreen target without blurring it. Actual
    backdrop boundaries still composite glass. Unchanged frames reuse native output.

    Older native modules and affine scenes retain their established rendering path.
    """

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._ordered_cache: dict[int, _OrderedEntry] = {}

    def render(self, window: Window, root: Component | None) -> None:
        scene = window.scene
        if scene is None or scene.has_affine_transforms:
            super().render(window, root)
            return
        self._require_initialized()
        if window.native_handle is None:
            raise RuntimeError("Window is not bound to a native handle.")
        self._surface_for(window)
        handle = window.native_handle.value
        context = self._contexts.get(handle)
        draw = getattr(context, "draw_scene_ordered_cached", None)
        if draw is None:
            super().render(window, root)
            return
        entry = self._ordered_payload(window, scene)
        if entry.payload is None:
            super().render(window, root)
            return
        self._context_scales[handle] = window.scale
        self._configure_scene_blur(context, window.scale)
        background = self.background
        counts = draw(
            *entry.payload, entry.token, background.r, background.g, background.b, background.a
        )
        (
            self.last_rectangle_count,
            self.last_text_count,
            self.last_image_count,
            self.last_path_count,
            self.last_backdrop_count,
        ) = map(int, counts)
        self._capture_adapter_info(context)
        self.frames_rendered += 1

    def destroy_surface(self, window: Window) -> None:
        self._ordered_cache.pop(id(window), None)
        super().destroy_surface(window)

    def shutdown(self) -> None:
        self._ordered_cache.clear()
        super().shutdown()

    def _ordered_payload(self, window: Window, scene: Scene) -> _OrderedEntry:
        aliases = tuple(sorted(self._image_aliases.items()))
        cached = self._ordered_cache.get(id(window))
        if (
            cached is not None
            and cached.scene is scene
            and cached.generation == scene.generation
            and cached.scale == window.scale
            and cached.aliases == aliases
        ):
            return cached
        rectangles: list[list[RectangleInstance]] = [[]]
        texts: list[list[TextInstance]] = [[]]
        images: list[list[ImageInstance]] = [[]]
        paths: list[list[ShapeVertex]] = [[]]
        boundaries: list[BackdropRegion | None] = []
        previous_rank = -1
        needs_ordering = False
        native_rings = getattr(self._native, "supports_progress_rings", False)
        native_sweeps = getattr(self._native, "supports_gradient_progress_rings", False)
        continuous_sweeps = native_rings and native_sweeps and getattr(
            self._native, "supports_continuous_ring_sweeps", False,
        )
        native_tracks = getattr(self._native, "supports_gradient_tracks", False)
        native_gloss = native_tracks and getattr(self._native, "supports_button_gloss", False)
        native_silk = getattr(self._native, "supports_silk_ribbons", False)
        native_loops = getattr(self._native, "supports_silk_loop", False)
        native_fields = getattr(self._native, "supports_color_fields", False)
        native_wheel = native_fields and getattr(self._native, "supports_color_wheel", False)
        native_effects = getattr(self._native, "supports_soft_effects", False)
        compact: tuple[type[SceneNode], ...] = tuple(
            material for material, supported in (
                (_GradientFace, native_tracks), (_ColorTile, native_fields),
                (_ColorWheelTile, native_wheel), (_SilkLoopBand, native_loops),
                (_EffectBand, native_effects), (_RingWedge, continuous_sweeps),
            ) if supported
        )

        def split(boundary: BackdropRegion | None) -> None:
            boundaries.append(boundary)
            rectangles.append([])
            texts.append([])
            images.append([])
            paths.append([])

        viewport = Rect(0.0, 0.0, scene.width, scene.height)
        previous_clip: Rect | None = None
        clip: Rect | None = viewport
        for node, opacity, inherited_clip in scene._walk_for_renderer(compact):
            bounds = node.bounds
            effect = None
            if native_effects and isinstance(node, _EffectBand):
                effect = node.soft_effect
                if effect is None:
                    continue
            field = None
            # Older modules can still batch the ordinary fields and tracks
            # alongside a wheel's portable wedges in the very same picker.
            if native_fields and isinstance(node, _ColorTile) and (
                native_wheel or not isinstance(node, _ColorWheelTile)
            ):
                field = node.color_field
                if field is None:
                    continue
                # The first tile can be outside a scroll viewport while the field is visible.
                _, _, _, columns, rows = field
                bounds = Rect(bounds.x, bounds.y, bounds.width * columns, bounds.height * rows)
            ring = None
            gradient = None
            silk = None
            if native_silk and isinstance(node, _SilkBand):
                silk = node.silk
                if silk is None:
                    continue
            loop = None
            if native_loops and isinstance(node, _SilkLoopBand):
                loop = node.silk_loop
                if loop is None:
                    continue
            gloss = light = 0.0
            if native_tracks and isinstance(node, _GradientFace):
                if node.gradient is not None or node.kind is SceneNodeKind.PATH:
                    gradient = node.gradient
                    if gradient is None:
                        continue  # Only the first fallback band carries the complete face.
                elif native_gloss and node.fill is not None:
                    gradient = LinearGradient.two_color(node.fill, node.fill)
                # A positive Python value can round to zero in the native f32
                # header. Keep such faces on the original flat material tag.
                if native_gloss and node.gloss >= 2.0 ** -126:
                    gloss, light = node.gloss, node.light
            if (native_rings and isinstance(node, _RingWedge)
                    and (not node.sweep or native_sweeps)):
                ring = node.ring
                if ring is None:
                    continue
                sweep = node.sweep
                sweep_stops = node.sweep_stops
            if (node.kind in (SceneNodeKind.RECTANGLE, SceneNodeKind.GROUP)
                    and node.fill is None and gradient is None and loop is None):
                continue
            # Siblings normally share the same immutable clip. Resolve it once.
            if inherited_clip is not previous_clip:
                previous_clip = inherited_clip
                clip = viewport if inherited_clip is None else viewport.intersection(inherited_clip)
            if clip is None:
                continue
            if node.kind is SceneNodeKind.BACKDROP_BLUR:
                visible = bounds.intersection(clip)
                if visible is None:
                    continue
                split(self._backdrop_region(node, visible, window.scale))
                previous_rank = -1
                continue
            # Ordinary instances retain their original geometry. Only the shader
            # needs the clip, so avoid allocating a throwaway intersection per node.
            if (min(bounds.right, clip.right) <= max(bounds.x, clip.x)
                    or min(bounds.bottom, clip.bottom) <= max(bounds.y, clip.y)):
                continue
            analytic = (ring is not None or gradient is not None or silk is not None
                        or loop is not None or field is not None)
            rank = 0 if analytic else _RANK[node.kind]
            if rank < previous_rank:
                needs_ordering = True
                if (rank != 0 or paths[-1] or images[-1]
                        or not _clear_of_text(bounds, window.scale, texts[-1])):
                    split(None)
                    previous_rank = rank
                # Otherwise the labels are still painted last in this segment.
                # Check subsequent rectangles against all of them as well.
            else:
                previous_rank = rank
            if effect is not None:
                needs_ordering = True
                scale = window.scale
                edges = self._clip_tuple(clip, scale)
                size = min(bounds.width, bounds.height) * scale
                if size < 2.0 ** -126 or not _has_f32_area(edges):
                    continue
                color, ratio, alphas = effect
                # Each fallback layer inherits opacity before source-over blending.
                alpha = 1.0 - prod(1.0 - a * opacity for a in alphas)
                radius = node.corner_radius
                outer: FilledRectangle = (
                    bounds.x * scale, bounds.y * scale, bounds.width * scale, bounds.height * scale,
                    color.r, color.g, color.b, alpha,
                    radius.top_left * scale, radius.top_right * scale,
                    radius.bottom_right * scale, radius.bottom_left * scale, *edges,
                )
                blur = min(ratio, .5) * size
                # A subnormal blur can become a zero divisor in the shader.
                if blur < 2.0 ** -126:
                    rectangles[-1].append(outer)
                else:
                    rectangles[-1].append((*outer, blur, 0., 0., 1.75))
                continue
            if field is not None:
                needs_ordering = True
                scale = window.scale
                edges = self._clip_tuple(clip, scale)
                # Subnormal sizes can flush to zero in the shader's UV division.
                if (min(bounds.width, bounds.height) * scale < 2.0 ** -126
                        or not _has_f32_area(edges)):
                    continue
                primary, secondary, kind, columns, rows = field
                if kind == 5:
                    second = (secondary.r, secondary.g, secondary.b, secondary.a)
                else:
                    # Continuous HSV fields do not expose the fallback sampling grid.
                    second = (0., 0., 0., 0.)
                    columns = rows = 0
                record: ColorFieldInstance = (
                    bounds.x * scale, bounds.y * scale, bounds.width * scale, bounds.height * scale,
                    primary.r, primary.g, primary.b, primary.a, *second,
                    *edges, opacity, float(kind), float(columns), float(rows), 1.25,
                )
                rectangles[-1].append(record)
                continue
            if loop is not None:
                needs_ordering = True
                scale = window.scale
                edges = self._clip_tuple(clip, scale)
                # Keep the whole loop for UVs even when only one edge is visible.
                if (min(bounds.width, bounds.height) * scale < 2.0 ** -126
                        or not _has_f32_area(edges)):
                    continue
                primary, secondary, phase, twist = loop
                face: MaterialInstance = (
                    bounds.x * scale, bounds.y * scale, bounds.width * scale, bounds.height * scale,
                    primary.r, primary.g, primary.b, primary.a,
                    secondary.r, secondary.g, secondary.b, secondary.a,
                    *edges, opacity, phase, twist, 1.625,
                )
                rectangles[-1].append(face)
                continue
            if silk is not None:
                needs_ordering = True
                b, scale = node.bounds, window.scale
                accent, raised, position = silk
                ribbon: SilkInstance = (
                    b.x * scale, b.y * scale, b.width * scale, b.height * scale,
                    accent.r, accent.g, accent.b, accent.a,
                    raised.r, raised.g, raised.b, raised.a,
                    *self._clip_tuple(clip, scale), opacity, position,
                )
                rectangles[-1].append(ribbon)
                continue
            if gradient is not None:
                # Use the entire track for the color scale and only the inherited
                # clip for the selected interval, including both RangeSlider ends.
                needs_ordering = True
                b, scale = node.bounds, window.scale
                edges = self._clip_tuple(clip, scale)
                if not _has_f32_area(edges):
                    continue
                radius = node.corner_radius
                start, end = gradient.start, gradient.end
                track_header: TrackHeader = (
                    b.x * scale, b.y * scale, b.width * scale, b.height * scale,
                    start.x, start.y, end.x, end.y,
                    radius.top_left * scale, radius.top_right * scale,
                    radius.bottom_right * scale, radius.bottom_left * scale,
                    *edges, gloss, light, float(len(gradient.stops)), 3.0 if gloss else 2.0,
                )
                stops = _stop_payload(gradient.stops, opacity)
                rectangles[-1].append(cast(TrackInstance, track_header + stops))
                continue
            if ring is not None:
                # Keep this payload even for an isolated ring. Only the ordered
                # compositor substitutes the whole set of retained fallback paths.
                needs_ordering = True
                track, fill, thickness, progress, sides = ring
                b, scale = node.bounds, window.scale
                edges = self._clip_tuple(clip, scale)
                if not _has_f32_area(edges):
                    continue
                # Both formats cover a full turn, independent of progress.
                # The input tag distinguishes the stop list from a linear track.
                if continuous_sweeps and _supports_stop_palette(sweep_stops):
                    colors = (-2.0, *_stop_payload(sweep_stops, opacity))
                else:
                    colors = tuple(
                        channel for c in sweep for channel in (c.r, c.g, c.b, c.a * opacity)
                    ) if sweep else ()
                header: RingHeader = (
                    b.x * scale, b.y * scale, b.width * scale, b.height * scale,
                    track.r, track.g, track.b, track.a * opacity,
                    fill.r, fill.g, fill.b, fill.a * opacity,
                    *edges, thickness, progress, float(sides),
                )
                # Tuple concatenation loses the fixed prefix in the inferred type.
                rectangles[-1].append(cast(RingInstance, header + colors))
                continue
            self._append_visible_node(
                node,
                opacity,
                clip,
                window.scale,
                rectangles[-1],
                texts[-1],
                images[-1],
                paths[-1],
            )
        payload = (rectangles, texts, images, paths, boundaries) if needs_ordering else None
        entry = _OrderedEntry(
            scene,
            scene.generation,
            window.scale,
            aliases,
            payload,
            self._allocate_native_effect_token(),
        )
        self._ordered_cache[id(window)] = entry
        return entry
