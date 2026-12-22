import ctypes
import math
import sys
from dataclasses import replace

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    AnimationController,
    App,
    Button,
    Panel,
    SilkRibbon,
    SurfaceInteraction,
    SurfaceStyle,
    ThemeSurface,
    Window,
    mount,
)
from swirui.platforms import PlatformEvent, PlatformEventKind
from swirui.rendering import Color, LinearGradient, Rect, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_gradient_button_preserves_radius_focus_gap_and_disabled_face(monkeypatch):
    renderer = WgpuRenderer()
    app = App(renderer=renderer)
    monkeypatch.setattr(app.platform_backend, "show_window", lambda handle: None)
    window = app.add_window(Window(width=320, height=240))
    root = Panel(bounds=Rect(0, 0, 320, 240), background=Color(0, 0, 0))
    button = Button(
        "", bounds=Rect(32, 32, 240, 64), corner_radius=5, theme=FUTURE_DARK,
        fill_gradient=LinearGradient.two_color(Color(1, 0, 0), Color(0, 0, 1)),
    )
    root.add(button)
    mount(window, root)
    try:
        app.start()
        context = renderer._contexts[window.native_handle.value]
        scale = window.scale

        def frame():
            renderer.render(window, root)
            assert renderer.last_path_count == 0
            width, _, pixels = context.read_scene_rgba()

            def rgb(x, y):
                offset = 4 * (int(y * scale) * width + int(x * scale))
                return tuple(pixels[offset:offset + 3])

            return rgb

        window.focus_component(None)
        idle = frame()
        # The first pixel is clipped, but a five-DIP corner fills well before a pill.
        assert idle(32, 32)[0] < 60
        assert idle(35, 35)[0] > 220
        row = [idle(x, 64) for x in range(44, 261)]
        assert row[0][0] > 230 and row[-1][2] > 230
        assert len(set(row)) > 100
        for left, right in zip(row, row[1:], strict=False):
            assert 0 <= left[0] - right[0] <= 8
            assert 0 <= right[2] - left[2] <= 8

        window.focus_component(button)
        focused = frame()
        assert focused(48, 64)[0] > focused(48, 64)[2] + 80
        assert focused(256, 64)[2] > focused(256, 64)[0] + 80
        # Allow for antialiasing on both edges of the one-DIP canvas gap.
        ring = focused(152, 33)
        gap = focused(152, 34.5)
        face = focused(152, 38)
        assert ring[1] > gap[1] + 30
        assert gap[0] + gap[2] + 30 < face[0] + face[2]

        button.enabled = False
        disabled = frame()
        assert len({disabled(x, 64) for x in range(44, 261)}) == 1
        assert disabled(152, 64) != (0, 0, 0)
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
@pytest.mark.parametrize("solid", [True, False])
def test_gloss_reverses_only_the_button_bevel_on_press(monkeypatch, solid):
    renderer = WgpuRenderer()
    app = App(renderer=renderer)
    monkeypatch.setattr(app.platform_backend, "show_window", lambda handle: None)
    window = app.add_window(Window(width=320, height=240))
    gray = Color(.25, .25, .25)
    ramp = LinearGradient.two_color(gray, Color(.5, .3, .4))
    button = Button(
        "", bounds=Rect(32, 32, 240, 64), corner_radius=13, theme=FUTURE_DARK,
        background=gray, focused_background=gray if solid else None,
        fill_gradient=None if solid else ramp,
    )
    mount(window, button)
    try:
        app.start()
        window.focus_component(button)
        context = renderer._contexts[window.native_handle.value]

        def frame(strength):
            button.gloss = strength
            renderer.render(window, button)
            assert renderer.last_path_count == 0
            width, _, pixels = context.read_scene_rgba()

            def rgb(x, y):
                offset = 4 * (int(y * window.scale) * width + int(x * window.scale))
                return tuple(pixels[offset:offset + 3])

            return rgb

        for pressed in (False, True):
            if pressed:
                window._apply_platform_event(PlatformEvent(
                    PlatformEventKind.KEY_DOWN, window.native_handle, key_code=0x20,
                ))
                assert button.pressed
            flat, gloss = frame(0), frame(1)
            lit_y, shaded_y = (90, 37) if pressed else (37, 90)
            assert sum(gloss(95, lit_y)) > sum(flat(95, lit_y)) + 15
            assert sum(gloss(95, shaded_y)) < sum(flat(95, shaded_y)) - 15
            for x in (60, 95, 152, 239):
                for y in (33, 34, 56, 64, 72):
                    # Same focus ring, gap and label area in both frames.
                    assert gloss(x, y) == flat(x, y)
        button.enabled = False
        assert frame(0)(95, 37) == frame(1)(95, 37)
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_glass_blurs_a_thin_line_without_replicas_and_keeps_foreground_sharp(monkeypatch):
    renderer = WgpuRenderer()
    app = App(renderer=renderer)
    monkeypatch.setattr(app.platform_backend, "show_window", lambda handle: None)
    window = app.add_window(Window(width=321, height=241))
    root = Panel(bounds=Rect(0, 0, 321, 241), background=Color(0, 0, 0))
    white = Color(1, 1, 1)
    glass = ThemeSurface(
        bounds=Rect(40, 60, 240, 140),
        style=SurfaceStyle(kind="glass", blur_radius=24, elevation=0, tint_opacity=0,
                           border_width=0),
    )
    glass.add(Panel(bounds=Rect(207, 80, 2, 100), background=white))
    root.add(Panel(bounds=Rect(159, 0, 2, 240), background=white), glass)
    mount(window, root)
    try:
        app.start()
        context = renderer._contexts[window.native_handle.value]
        width, height, pixels = context.read_scene_rgba()
        scale = window.scale

        def red(x, y=120):
            return pixels[4 * (int(y * scale) * width + int(x * scale))]

        # A stretched five-tap kernel left black gaps and bright copies at ±10.
        for side in (-1, 1):
            profile = [red(160 + side * d) for d in range(16)]
            assert 0 < profile[15] < profile[10] < profile[0] < 190
            assert all(a + 1 >= b for a, b in zip(profile, profile[1:], strict=False))
        assert red(160, 30) > 190 and red(164, 30) == 0  # Outside the glass.
        assert red(208) > 190 and red(212) == 0  # Painted above the glass.

        # Switching levels must keep the compositor bound to the same full-size output.
        first = pixels
        generation = context.blur_generation
        for radius in (48, 4, 24):
            glass.style = replace(glass.style, blur_radius=radius)
            renderer.render(window, root)
            _, _, pixels = context.read_scene_rgba()
            assert context.blur_generation == generation
            assert context.blur_target_size == (width, height)
            if radius == 48:
                assert red(128) > 0 and red(192) > 0
            elif radius == 4:
                assert red(150) == 0 and red(170) == 0
        assert pixels == first
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_glass_blur_stays_continuous_across_resolution_changes(monkeypatch):
    renderer = WgpuRenderer()
    app = App(renderer=renderer)
    monkeypatch.setattr(app.platform_backend, "show_window", lambda handle: None)
    window = app.add_window(Window(width=321, height=241))
    root = Panel(bounds=Rect(0, 0, 321, 241), background=Color(0, 0, 0))
    glass = ThemeSurface(
        bounds=Rect(40, 40, 240, 160),
        style=SurfaceStyle(kind="glass", elevation=0, tint_opacity=0, border_width=0),
    )
    root.add(Panel(bounds=Rect(160, 0, 161, 241), background=Color(1, 1, 1)), glass)
    mount(window, root)
    try:
        app.start()
        context = renderer._contexts[window.native_handle.value]
        scale = window.scale

        def profile(physical_radius):
            glass.style = replace(glass.style, blur_radius=physical_radius / scale)
            renderer.render(window, root)
            width, _, pixels = context.read_scene_rgba()
            center = int(120 * scale) * width + int(160 * scale)
            return pixels[4 * (center - 64):4 * (center + 64):4]

        def peak_change(a, b):
            return max(abs(x - y) for x, y in zip(a, b, strict=True))

        # A hundredth of a physical pixel used to switch the entire blur kernel.
        for boundary in (12, 24, 48):
            before = profile(boundary - .005)
            after = profile(boundary + .005)
            assert peak_change(before, after) <= 2, boundary
            # Check the entire transition too. A stale frame or a switch at an
            # earlier radius could pass the boundary check alone.
            first = previous = profile(boundary * .75)
            for step in range(61, 81):
                current = profile(boundary * step / 80)
                assert peak_change(previous, current) <= 12, (boundary, step)
                previous = current
            assert peak_change(first, after) > 10, boundary
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_small_glass_preserves_blur_samples_outside_its_bounds(monkeypatch):
    renderer = WgpuRenderer()
    app = App(renderer=renderer)
    monkeypatch.setattr(app.platform_backend, "show_window", lambda handle: None)
    window = app.add_window(Window(width=321, height=241))
    root = Panel(bounds=Rect(0, 0, 321, 241), background=Color(0, 0, 0))
    small = Rect(113, 87, 95, 67)
    glass = ThemeSurface(
        bounds=small, theme=replace(FUTURE_DARK, control_radius=0),
        style=SurfaceStyle(kind="glass", elevation=0, tint_opacity=0, border_width=0),
    )
    # Each strip sits one logical pixel beyond an edge of the smaller glass.
    root.add(
        Panel(bounds=Rect(95, 90, 17, 60), background=Color(1, 0, 0)),
        Panel(bounds=Rect(209, 90, 17, 60), background=Color(0, 0, 1)),
        Panel(bounds=Rect(124, 69, 72, 17), background=Color(0, 1, 0)),
        Panel(bounds=Rect(124, 155, 72, 17), background=Color(1, 1, 0)),
        Panel(bounds=Rect(157, 117, 6, 6), background=Color(1, 1, 1)),
        glass,
    )
    mount(window, root)
    try:
        app.start()
        context = renderer._contexts[window.native_handle.value]
        scale = window.scale
        left = math.ceil((small.x + 3) * scale)
        right = math.floor((small.right - 3) * scale)
        rows = range(math.ceil((small.y + 3) * scale), math.floor((small.bottom - 3) * scale))

        def interior(bounds):
            glass.bounds = bounds
            renderer.render(window, root)
            width, _, pixels = context.read_scene_rgba()
            return [pixels[4 * (y * width + left):4 * (y * width + right)] for y in rows]

        for radius in (1.5, 10.5, 22, 42, 64):
            glass.style = replace(glass.style, blur_radius=radius)
            sample = interior(small)
            assert sample == interior(Rect(8, 8, 305, 225)), radius
            if radius >= 10.5:
                # Red from the left and blue from the right must reach this row.
                middle = sample[len(rows) // 2]
                assert middle[0] > 0 and middle[-2] > 0
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_satin_fold_is_continuous_across_dark_and_light_gpu_frames():
    renderer = WgpuRenderer()
    app = App(renderer=renderer)
    window = app.add_window(Window(width=640, height=320))
    root = Panel(bounds=Rect(0, 0, 640, 320), theme=FUTURE_DARK)
    ribbon = SilkRibbon(bounds=Rect(18.25, 22.5, 554.75, 240))
    root.add(ribbon)
    mount(window, root)
    try:
        app.start()
        app.process_events()
        context = renderer._contexts[window.native_handle.value]
        for theme, accent in ((FUTURE_DARK, "#28DEB0"), (FUTURE_LIGHT, "#E67434")):
            root.theme = theme.with_accent(accent)
            app.render_pending(app._frame_schedulers[window].stats.last_frame_time + 1)
            width, _, pixels = context.read_scene_rgba()
            top = round(ribbon.bounds.y * window.scale)
            bottom = round(ribbon.bounds.bottom * window.scale)
            for fraction in (.23, .51, .74):
                x = round((ribbon.bounds.x + fraction * ribbon.bounds.width) * window.scale)
                column = [tuple(pixels[(y * width + x) * 4:(y * width + x) * 4 + 3])
                          for y in range(top, bottom)]
                background = column[0]
                assert column[-1] == background
                painted = [y for y, rgb in enumerate(column) if rgb != background]
                assert len(painted) > 20
                assert painted[-1] - painted[0] + 1 == len(painted)
                colors = {column[y] for y in painted}
                assert len(colors) >= 10
                if theme is FUTURE_DARK:
                    assert any(g - r > 60 for r, g, _ in colors)
                else:
                    assert any(r - g > 40 for r, g, _ in colors)
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_silk_gpu_highlight_moves_within_the_front_face_and_preserves_the_back():
    renderer = WgpuRenderer()
    app = App(renderer=renderer)
    window = app.add_window(Window(width=640, height=320))
    root = Panel(bounds=Rect(0, 0, 640, 320), theme=FUTURE_DARK.with_accent("#0871BE"))
    bounds = Rect(24.25, 12.75, 590, 292)
    ribbon = SilkRibbon(bounds=bounds)
    root.add(ribbon)
    mount(window, root)
    try:
        app.start()
        app.process_events()
        context = renderer._contexts[window.native_handle.value]
        scale = window.scale
        x = round((bounds.x + .32 * bounds.width) * scale)
        u = ((x + .5) / scale - bounds.x) / bounds.width
        center = .51 + .25 * math.sin(math.tau * (u + .06)) - .11 * (u - .5)
        radius = .012 + .20 * math.sin(math.pi * u) ** .72
        top = (bounds.y + (center - radius) * bounds.height) * scale
        fold = (bounds.y + (center + radius * .89 * math.sin(math.tau * (u - .09)))
                * bounds.height) * scale
        front = range(math.ceil(top) + 2, math.floor(fold) - 2)
        backs = []
        for position in (.22, .74):
            ribbon.glint_position = position
            renderer.render(window, root)
            width, height, pixels = context.read_scene_rgba()
            assert (width, height) == window.pixel_size
            colors = [tuple(pixels[4 * (y * width + x):4 * (y * width + x) + 3])
                      for y in range(height)]
            assert len({colors[y] for y in front}) > 40
            peak = max(front, key=lambda y: colors[y][0])
            assert (peak + .5 - top) / (fold - top) == pytest.approx(position, abs=.045)
            backs.append(colors[math.ceil(fold) + 2:])
        assert backs[0] == backs[1]
        assert renderer.last_path_count == 0
        ribbon.opacity = .5
        renderer.render(window, root)
        _, _, dimmed = context.read_scene_rgba()
        red = dimmed[4 * (peak * width + x)]
        assert colors[0][0] < red < colors[peak][0]
    finally:
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_surface_feedback_presents_distinct_gpu_frames_in_both_themes(record_property):
    renderer = WgpuRenderer()
    app = App(renderer=renderer)
    window = app.add_window(Window(width=640, height=400))
    root = Panel(bounds=Rect(0, 0, 640, 400), theme=FUTURE_DARK)
    surface = ThemeSurface(bounds=Rect(80, 80, 420, 220),
                           style=SurfaceStyle(kind="glass", depth_layers=2))
    button = Button("Still interactive", bounds=Rect(120, 150, 240, 44))
    surface.add(button)
    root.add(surface)
    mount(window, root)
    driver = AnimationController(app, window)
    effect = SurfaceInteraction(driver, surface)
    try:
        app.start()
        app.process_events()
        context = renderer._contexts[window.native_handle.value]

        def frame():
            app.render_pending(app._frame_schedulers[window].stats.last_frame_time + 1)
            width, height, pixels = context.read_scene_rgba()
            assert width > 0 and len(pixels) == width * height * 4
            assert renderer._contexts[window.native_handle.value] is context
            return bytes(pixels)

        def move(x, y):
            window._apply_platform_event(PlatformEvent(
                PlatformEventKind.POINTER_MOVE, window.native_handle,
                x=x * window.scale, y=y * window.scale,
            ))

        for theme in (FUTURE_DARK, FUTURE_LIGHT):
            root.theme = theme
            move(600, 360)
            driver.tick(1)
            idle = frame()
            move(100, 100)
            driver.tick(theme.motion_duration / 3)
            intermediate = frame()
            driver.tick(1)
            active = frame()
            assert len({idle, intermediate, active}) == 3
            assert effect.progress == 1 and driver.active_count == 0
            assert window.scene.hit_test_xy(200, 170).key == button.key
        record_property("adapter", renderer.adapter_name)
        record_property("backend", renderer.graphics_backend)
        record_property("material_motion_frames", "idle/intermediate/hover in dark and light")
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 pointer and wgpu readback required")
def test_pointer_tilt_matches_authored_gpu_poses_and_keeps_the_front_fixed():
    app = App(renderer=WgpuRenderer())
    window = app.add_window(Window(width=640, height=400))
    root = Panel(bounds=Rect(0, 0, 640, 400), theme=FUTURE_DARK.with_accent("#80EAC2"))
    style = SurfaceStyle(kind="glass", depth_layers=5, depth_spacing=7, tilt_x=4, tilt_y=-6)
    bounds = Rect(90, 60, 400, 200)
    card = ThemeSurface(bounds=bounds, style=style)
    button = Button("Open workspace", bounds=Rect(135, 109, 190, 40))
    card.add(button)
    root.add(card)
    mount(window, root)
    driver = AnimationController(app, window)
    effect = SurfaceInteraction(driver, card, tilt_degrees=24)
    try:
        app.start()
        app.process_events()
        hwnd = window.native_handle.value
        context = app.renderer._contexts[hwnd]
        send = app.platform_backend._user32.SendMessageW
        send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        send.restype = ctypes.c_ssize_t
        window.focus_component(button)

        def sample(x, y):
            point = round(y * window.scale) << 16 | round(x * window.scale)
            send(hwnd, 0x0200, 0, point)
            # Dispatch the synchronous HWND event independently of physical desktop input.
            pending = app.platform_backend._events
            while pending:
                app._dispatch_platform_event(pending.popleft())
            driver.tick(1)
            app.render_pending(app._frame_schedulers[window].stats.last_frame_time + 1)
            width, _, pixels = context.read_scene_rgba()
            top, bottom = round(bounds.bottom * window.scale), round(330 * window.scale)
            return bytes(pixels[top * width * 4:bottom * width * 4])

        frames = []
        for x, y in ((190, 110), (390, 210)):
            effect.dispose()
            card.style = style
            effect = SurfaceInteraction(driver, card, tilt_degrees=24)
            live = sample(x, y)
            effect.dispose()
            # Compare against the same physical pixel after Win32 DPI rounding.
            dx = round(x * window.scale) / window.scale - (bounds.x + bounds.width / 2)
            dy = round(y * window.scale) / window.scale - (bounds.y + bounds.height / 2)
            card.style = replace(style, tilt_x=4 - 24 * dy / (bounds.height / 2),
                                 tilt_y=-6 + 24 * dx / (bounds.width / 2))
            effect = SurfaceInteraction(driver, card)
            reference = sample(x, y)
            assert live == reference
            frames.append(live)
        assert sum(abs(a - b) > 6 for a, b in zip(*frames, strict=True)) > 100
        assert window.focused_component is button
        assert window.scene.hit_test_xy(190, 130).key == button.key
        assert button.bounds == Rect(135, 109, 190, 40) and app.renderer._contexts[hwnd] is context
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()
