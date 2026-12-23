import sys
import time
from math import erf, prod, sqrt

import pytest

from swirui import App, Window
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import (
    AdaptiveLighting,
    Bloom,
    Color,
    CornerRadius,
    DropShadow,
    Glow,
    Noise,
    Parallax,
    Point,
    Rect,
    Reflection,
    Scene,
    SceneNode,
    SceneNodeKind,
    WgpuRenderer,
)


def _isolated_backend(monkeypatch: pytest.MonkeyPatch) -> Win32PlatformBackend:
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.EffectSmoke.{id(backend):x}"
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    return backend


def _dynamic_effect_scene(light_direction_degrees: float) -> Scene:
    card_bounds = Rect(110.0, 95.0, 500.0, 245.0)
    root = SceneNode(
        key="root",
        kind=SceneNodeKind.GROUP,
        bounds=Rect(0.0, 0.0, 720.0, 440.0),
    )
    radius = CornerRadius.uniform(28.0)
    pointer = (
        Point(650.0, 70.0)
        if light_direction_degrees > 200.0
        else Point(70.0, 370.0)
    )
    reflection_position = 0.34 if light_direction_degrees > 200.0 else 0.66
    root.add(
        AdaptiveLighting(
            elevation=20.0,
            light_direction_degrees=light_direction_degrees,
            light_altitude_degrees=48.0,
            shadow_color=Color(0.02, 0.12, 0.28, 0.38),
            highlight_color=Color(0.48, 0.84, 1.0, 0.18),
            shadow_softness=1.5,
            highlight_softness=0.65,
            highlight_offset_ratio=0.30,
            spread=2.0,
            steps=10,
        ).to_scene_node("card-lighting", card_bounds, corner_radius=radius),
        Glow(
            color=Color(0.0, 0.58, 1.0, 0.26),
            blur_radius=18.0,
            spread=1.0,
            steps=6,
        ).to_scene_node("card-glow", card_bounds, corner_radius=radius),
        Bloom(
            color=Color(0.0, 0.68, 1.0, 0.42),
            blur_radius=28.0,
            spread=2.0,
            intensity=0.72,
            steps=8,
        ).to_scene_node("card-bloom", card_bounds, corner_radius=radius),
        SceneNode(
            key="card",
            kind=SceneNodeKind.RECTANGLE,
            bounds=card_bounds,
            fill=Color.from_hex("#101A35"),
            corner_radius=radius,
        ),
        Reflection(
            color=Color(0.72, 0.9, 1.0, 0.22),
            angle_degrees=24.0,
            position=reflection_position,
            width=0.16,
            steps=8,
        ).to_scene_node("card-reflection", card_bounds, z_index=1),
        Noise(
            samples=32,
            size=1.25,
            color=Color(0.82, 0.92, 1.0, 0.08),
            seed=2026,
        ).to_scene_node("card-noise", card_bounds, z_index=1),
        SceneNode(
            key="title",
            kind=SceneNodeKind.TEXT,
            bounds=Rect(155.0, 175.0, 410.0, 72.0),
            text="SwirUI Dynamic GPU Effects",
            fill=Color.from_hex("#FFFFFF"),
            font_size=32.0,
            z_index=2,
        ),
        Parallax(
            max_rotation_x_degrees=8.0,
            max_rotation_y_degrees=12.0,
            perspective=820.0,
            depth=12.0,
        ).to_scene_node(
            "perspective-accent",
            Rect(250.0, 285.0, 220.0, 28.0),
            pointer=pointer,
            viewport=Rect(0.0, 0.0, 720.0, 440.0),
            fill=Color(0.15, 0.72, 1.0, 0.68),
            z_index=3,
            hit_testable=False,
        ),
    )
    return Scene(720.0, 440.0, root)


@pytest.mark.skipif(sys.platform != "win32", reason="Native GPU effect smoke requires Windows")
def test_dynamic_retained_effects_reach_real_persistent_wgpu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    renderer = WgpuRenderer()
    app = App(
        "SwirUI Dynamic Effects Integration",
        platform_backend=_isolated_backend(monkeypatch),
        renderer=renderer,
    )
    window = Window(title="SwirUI GPU Effects Smoke", width=720, height=440)
    window.set_scene(_dynamic_effect_scene(270.0))
    app.add_window(window)

    try:
        app.start()
        assert renderer.frames_rendered == 1
        # Card, 32 grain samples, two lighting lobes, one glow and two bloom lobes.
        expected = 38 if getattr(renderer._native, "supports_soft_effects", False) else 67
        assert renderer.last_rectangle_count == expected
        assert renderer.last_text_count == 1
        assert renderer.last_image_count == 0
        assert renderer.last_path_count > 2
        assert renderer.persistent_context_count == 1
        assert renderer.adapter_name
        assert renderer.graphics_backend

        native_handle = window.native_handle
        assert native_handle is not None
        handle = native_handle.value
        first_context = renderer._contexts[handle]

        window.set_scene(_dynamic_effect_scene(180.0))
        app.invalidate(window)
        assert app.render_pending(time.monotonic() + 1.0) == 1

        assert renderer.frames_rendered == 2
        assert renderer.last_rectangle_count == expected
        assert renderer.last_path_count > 2
        assert renderer.persistent_context_count == 1
        assert renderer._contexts[handle] is first_context
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Native shadow pixels require Windows")
def test_soft_shadow_fades_smoothly_with_inherited_clip_and_opacity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bounds = Rect(0, 0, 340, 240)
    root = SceneNode("black", SceneNodeKind.RECTANGLE, bounds, fill=Color(0, 0, 0))
    clip = SceneNode(
        "clip", SceneNodeKind.GROUP, Rect(80, 10, 240, 218), opacity=.75, clip_to_bounds=True
    )
    shadow = DropShadow(
        color=Color(1, 1, 1), offset=Point(18, 6), blur_radius=60, steps=8,
    ).to_scene_node(
        "shadow", Rect(88, 76, 116, 84), opacity=.8, corner_radius=CornerRadius(0, 42, 0, 0)
    )
    root.add(clip.add(shadow))
    # Retained fallback layers still define the source-over opacity of the core.
    alphas = [node.fill.a for node in shadow.walk() if node.fill is not None]
    assert len(alphas) == 8
    alpha = 1.0 - prod(1 - clip.opacity * shadow.opacity * a for a in alphas)

    def srgb(linear: float) -> int:
        return int(Color(linear, linear, linear).to_srgb_hex()[1:3], 16)

    renderer = WgpuRenderer()
    app = App(platform_backend=_isolated_backend(monkeypatch), renderer=renderer)
    window = app.add_window(Window(width=340, height=240))
    window.set_scene(Scene(340, 240, root))
    try:
        app.start()
        assert window.native_handle is not None
        context = renderer._contexts[window.native_handle.value]
        width, _, pixels = context.read_scene_rgba()

        def intensity(x: int, y: int = 124) -> int:
            return int(pixels[4 * (int(y * window.scale) * width + int(x * window.scale))])

        # After the offset the core spans x=106..222 and y=82..166.
        assert intensity(164) == pytest.approx(srgb(alpha), abs=2)
        assert intensity(220) == pytest.approx(srgb(alpha), abs=2)
        assert intensity(106, 82) > intensity(221, 82) + 15
        assert intensity(78) == 0 < intensity(82)
        ramp = [intensity(x) for x in range(222, 284)]
        assert ramp == sorted(ramp, reverse=True) and ramp[-1] == 0
        assert len(set(ramp)) >= 40
        # Check the integrated Gaussian independently at the actual DPI-scaled pixel centers.
        for x in (237, 252, 267):
            center = (int(x * window.scale) + .5) / window.scale
            weight = 1 - erf(sqrt(2.5) * (center - 222) / 60) / erf(sqrt(2.5))
            assert intensity(x) == pytest.approx(srgb(1 - (1 - alpha) ** weight), abs=2)
        assert renderer.last_rectangle_count == 2
    finally:
        app.stop()
