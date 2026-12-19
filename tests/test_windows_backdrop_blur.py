import sys
import time

import pytest

from swirui import FUTURE_DARK, FUTURE_LIGHT, App, SurfaceStyle, Window
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import (
    Acrylic,
    Color,
    CornerRadius,
    FrostedGlass,
    Rect,
    Scene,
    SceneNode,
    SceneNodeKind,
    WgpuRenderer,
)


def _isolated_backend() -> Win32PlatformBackend:
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.BackdropBlurSmoke.{id(backend):x}"
    return backend


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
@pytest.mark.parametrize("material", [FrostedGlass, Acrylic])
def test_material_rim_does_not_recolor_translucent_interior(material, record_property):
    renderer = WgpuRenderer()
    app = App(platform_backend=_isolated_backend(), renderer=renderer)
    window = app.add_window(Window(width=360, height=260))
    bounds = Rect(60, 50, 240, 140)
    canvas = Rect(0, 0, 360, 260)
    try:
        app.start()
        app.process_events()
        context = renderer._contexts[window.native_handle.value]
        samples = []
        for alpha in (0.0, 1.0, 0.0):
            root = SceneNode("root", SceneNodeKind.GROUP, canvas, fill=Color(0, 0, 0))
            root.add(material(
                border_width=8.25, border_color=Color(1, 0, 0, alpha),
                tint=Color(0, 0, 1, 0.35), corner_radius=CornerRadius(0, 24, 32, 4),
            ).to_scene_node("surface", bounds))
            window.set_scene(Scene(360, 260, root))
            renderer.render(window, window.root)
            width, _, pixels = context.read_scene_rgba()

            def rgb(x, y, width=width, pixels=pixels):
                offset = 4 * (round(y * window.scale) * width + round(x * window.scale))
                return bytes(pixels[offset:offset + 3])

            samples.append((rgb(64, 110), rgb(180, 120), rgb(61, 51), rgb(298, 51)))
        off, on, restored = samples
        record_property("adapter", renderer.adapter_name)
        record_property("backend", renderer.graphics_backend)
        assert off == restored
        assert on[0][0] > off[0][0] + 160
        assert on[1] == off[1] and on[1][2] > 30
        assert on[2][0] > off[2][0] + 100 and on[3] == off[3]
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
@pytest.mark.parametrize("kind", ["glass", "acrylic"])
def test_material_reflection_moves_with_tilt_and_respects_rounded_corners(kind):
    renderer = WgpuRenderer()
    app = App(platform_backend=_isolated_backend(), renderer=renderer)
    window = app.add_window(Window(width=360, height=260))
    bounds = Rect(60, 50, 240, 140)
    try:
        app.start()
        app.process_events()
        context = renderer._contexts[window.native_handle.value]

        def sample(strength, tilt, theme=FUTURE_DARK):
            style = SurfaceStyle(
                kind=kind, elevation=0, tilt_x=0, tilt_y=tilt, reflection=strength,
                border_opacity=1, border_width=6, tint_opacity=0.85, grain_samples=0,
            )
            root = SceneNode(
                "root", SceneNodeKind.GROUP, Rect(0, 0, 360, 260), fill=Color(0, 0, 0)
            )
            root.add(style.to_scene_node("lit", bounds, theme))
            window.set_scene(Scene(360, 260, root))
            renderer.render(window, window.root)
            width, _, pixels = context.read_scene_rgba()

            def brightness(x, y):
                offset = 4 * (round(y * window.scale) * width + round(x * window.scale))
                return sum(pixels[offset:offset + 3])

            return (
                brightness(110, 120), brightness(224, 120), brightness(131, 53),
                brightness(61, 51), brightness(307, 129),
            )

        off = sample(0, -25)
        left = sample(1, -25)
        right = sample(1, 25)
        assert off == sample(0, 25)
        assert left[0] > right[0] + 15
        assert right[1] > left[1] + 15
        assert left[2] > off[2] + 15
        assert off[3:] == left[3:] == right[3:]
        day_left = sample(1, -25, FUTURE_LIGHT)
        day_right = sample(1, 25, FUTURE_LIGHT)
        assert day_left[0] > day_right[0] + 15
        assert day_right[1] > day_left[1] + 15
    finally:
        app.stop()


def _scene(accent_x: float, *, acrylic: bool = False) -> Scene:
    root = SceneNode("root", SceneNodeKind.GROUP, Rect(0.0, 0.0, 760.0, 460.0))
    root.add(
        SceneNode(
            "background",
            SceneNodeKind.RECTANGLE,
            Rect(0.0, 0.0, 760.0, 460.0),
            fill=Color.from_hex("#071225"),
            z_index=0,
        ),
        SceneNode(
            "accent-behind-glass",
            SceneNodeKind.RECTANGLE,
            Rect(accent_x, 90.0, 250.0, 250.0),
            fill=Color.from_hex("#007DFF"),
            corner_radius=CornerRadius.uniform(54.0),
            z_index=1,
        ),
    )
    if acrylic:
        glass = Acrylic(
            blur_radius=28.0,
            grain_samples=12,
            grain_seed=77,
            corner_radius=CornerRadius.uniform(30.0),
        ).to_scene_node("glass", Rect(155.0, 105.0, 450.0, 245.0), z_index=2)
    else:
        glass = FrostedGlass(
            blur_radius=22.0,
            corner_radius=CornerRadius.uniform(30.0),
        ).to_scene_node("glass", Rect(155.0, 105.0, 450.0, 245.0), z_index=2)
    glass.add(
        SceneNode(
            "glass-title",
            SceneNodeKind.TEXT,
            Rect(205.0, 185.0, 350.0, 58.0),
            text="SwirUI Glass Materials",
            fill=Color.from_hex("#FFFFFF"),
            font_size=30.0,
            z_index=10,
        )
    )
    root.add(
        glass,
        SceneNode(
            "foreground",
            SceneNodeKind.RECTANGLE,
            Rect(610.0, 330.0, 78.0, 78.0),
            fill=Color.from_hex("#21D4FD"),
            corner_radius=CornerRadius.uniform(20.0),
            z_index=3,
        ),
    )
    return Scene(760.0, 460.0, root)


@pytest.mark.skipif(sys.platform != "win32", reason="Native backdrop blur smoke requires Windows")
def test_backdrop_blur_uses_persistent_wgpu_context_and_blur_targets() -> None:
    renderer = WgpuRenderer()
    app = App(
        "SwirUI Backdrop Blur Integration",
        platform_backend=_isolated_backend(),
        renderer=renderer,
    )
    window = Window(title="SwirUI Backdrop Blur Smoke", width=760, height=460)
    retained_scene = _scene(95.0)
    window.set_scene(retained_scene)
    app.add_window(window)

    try:
        app.start()
        assert renderer.frames_rendered == 1
        assert renderer.last_rectangle_count == 5
        assert renderer.last_text_count == 1
        assert renderer.last_image_count == 0
        assert renderer.last_path_count == 0
        assert renderer.last_backdrop_count == 1
        assert renderer.persistent_context_count == 1
        assert renderer.adapter_name
        assert renderer.graphics_backend

        native_handle = window.native_handle
        assert native_handle is not None
        handle = native_handle.value
        context = renderer._contexts[handle]
        assert context.backdrop_pipeline_ready is True
        assert context.blur_target_size == window.pixel_size
        assert context.effect_cache_ready is True
        assert context.effect_cache_hits == 0
        assert context.effect_cache_misses == 1
        first_blur_generation = context.blur_generation
        assert first_blur_generation is not None

        # Advance one synthetic monotonic timeline instead of repeatedly deriving
        # nearly identical future timestamps from the wall clock. This keeps the
        # high-refresh scheduler deterministic even when CI executes consecutive
        # invalidations faster than one native frame interval.
        frame_time = time.monotonic() + 1.0

        app.invalidate(window)
        assert app.render_pending(frame_time) == 1
        frame_time += 1.0
        assert renderer.frames_rendered == 2
        assert renderer._contexts[handle] is context
        assert context.effect_cache_ready is True
        assert context.effect_cache_hits == 1
        assert context.effect_cache_misses == 1
        assert renderer.native_effect_cache_hits == 1
        assert renderer.native_effect_cache_misses == 1
        assert context.blur_generation == first_blur_generation

        retained_scene.touch()
        app.invalidate(window)
        assert app.render_pending(frame_time) == 1
        frame_time += 1.0
        assert renderer.frames_rendered == 3
        assert context.effect_cache_hits == 1
        assert context.effect_cache_misses == 2
        assert context.blur_generation == first_blur_generation

        window.set_scene(_scene(265.0, acrylic=True))
        app.invalidate(window)
        assert app.render_pending(frame_time) == 1

        assert renderer.frames_rendered == 4
        assert renderer.last_rectangle_count == 18
        assert renderer.last_text_count == 1
        assert renderer.last_backdrop_count == 1
        assert renderer._contexts[handle] is context
        assert context.backdrop_pipeline_ready is True
        assert context.effect_cache_hits == 1
        assert context.effect_cache_misses == 3
        assert context.blur_generation == first_blur_generation
    finally:
        app.stop()
