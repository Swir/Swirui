import ctypes
import sys
import time
from collections.abc import Callable
from typing import Any

import pytest

from swirui import AnimationController, App, Button, InteractionAnimator, Window, mount
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Rect, WgpuRenderer
from win32_pointer import (
    cursor_position,
    expose_test_window,
    pack_point,
    place_cursor_in_client,
    pointer_api,
)


def _isolated_backend() -> Win32PlatformBackend:
    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.InteractionAnimation.{id(backend):x}"
    return backend


def _drain_native_events(app: App, *, max_rounds: int = 32) -> None:
    """Drain setup-time Win32 messages before injecting deterministic input.

    ``ShowWindow`` can leave a real cursor ``WM_MOUSEMOVE`` queued behind a
    synchronous ``SendMessageW`` injection. If both are consumed in one poll,
    that stale move can immediately undo the synthetic hover and make the smoke
    test depend on the hosted runner's cursor position. Draining first preserves
    the real Win32 routing path while removing that unrelated startup ordering.
    """

    for _ in range(max_rounds):
        if app.process_events() == 0:
            return
    pytest.fail("Win32 startup event queue did not settle before interaction injection.")


def _pump_until(app: App, predicate: Callable[[], bool], *, timeout: float = 1.0) -> None:
    """Pump native events until the expected routed state is observable."""

    deadline = time.monotonic() + timeout
    while not predicate():
        app.process_events()
        if time.monotonic() >= deadline:
            pytest.fail("Timed out waiting for routed Win32 interaction state.")
        time.sleep(0.005)


def _render_after_invalidation(
    app: App,
    renderer: WgpuRenderer,
    previous_frames: int,
    *,
    timeout: float = 1.0,
) -> None:
    """Require at least one new presented frame without assuming exact frame counts."""

    deadline = time.monotonic() + timeout
    while renderer.frames_rendered <= previous_frames:
        app.process_events()
        app.render_pending(time.monotonic() + 1.0)
        if time.monotonic() >= deadline:
            pytest.fail("Timed out waiting for the invalidated Win32 GPU frame.")
        time.sleep(0.005)


@pytest.mark.skipif(sys.platform != "win32", reason="interaction animation smoke requires Windows")
def test_real_win32_pointer_animates_retained_button_in_persistent_wgpu_context() -> None:
    renderer = WgpuRenderer()
    backend = _isolated_backend()
    app = App("SwirUI interaction animation smoke", platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(title="SwirUI interaction animation", width=520, height=260))
    button = Button(
        "Animate",
        key="animated-button",
        bounds=Rect(120.0, 86.0, 220.0, 52.0),
    )
    runtime = mount(window, button)
    controller = AnimationController(app, window)
    animator = InteractionAnimator(controller, button)
    user32: Any | None = None
    original_cursor: tuple[int, int] | None = None

    try:
        app.start()
        assert window.native_handle is not None
        assert renderer.frames_rendered >= 1
        assert renderer.persistent_context_count == 1
        initial_contexts = renderer.persistent_context_count
        hwnd = window.native_handle.value
        user32 = pointer_api()
        original_cursor = cursor_position(user32)
        x = max(1, round(180.0 * window.scale))
        y = max(1, round(110.0 * window.scale))

        moved_button_y = round(174 * window.scale)
        expose_test_window(user32, window, ((x, y), (x, -8), (x, moved_button_y)))
        _drain_native_events(app)
        assert window.scene is not None
        logical_x = window.physical_to_logical(float(x))
        logical_y = window.physical_to_logical(float(y))
        target = window.scene.hit_test_xy(logical_x, logical_y)
        assert target is not None
        assert target.key == "animated-button"

        place_cursor_in_client(user32, hwnd, x, y)
        user32.SendMessageW(ctypes.c_void_p(hwnd), 0x0200, 0, pack_point(x, y))
        _pump_until(app, lambda: animator.phase.value == "hovered")
        controller.tick(0.10)
        assert button.opacity == pytest.approx(0.96)
        previous_frames = renderer.frames_rendered
        _render_after_invalidation(app, renderer, previous_frames)
        assert renderer.persistent_context_count == initial_contexts
        assert window.scene is not None
        hovered = next(node for node in window.scene.walk() if node.key == "animated-button")
        assert hovered.opacity == pytest.approx(0.96)

        # A context click over the button should keep the existing hover appearance.
        user32.SendMessageW(hwnd, 0x0204, 0x0002, pack_point(x, y))  # WM_RBUTTONDOWN
        app.process_events()
        controller.tick(0.16)
        assert not button.pressed and button.opacity == pytest.approx(0.96)
        user32.SendMessageW(hwnd, 0x0205, 0, pack_point(x, y))  # WM_RBUTTONUP
        app.process_events()

        user32.SendMessageW(ctypes.c_void_p(hwnd), 0x0201, 0x0001, pack_point(x, y))
        _pump_until(app, lambda: animator.phase.value == "pressed")
        controller.tick(0.10)
        assert button.opacity == pytest.approx(0.82)
        previous_frames = renderer.frames_rendered
        _render_after_invalidation(app, renderer, previous_frames)
        assert renderer.persistent_context_count == initial_contexts
        assert window.scene is not None
        pressed = next(node for node in window.scene.walk() if node.key == "animated-button")
        assert pressed.opacity == pytest.approx(0.82)
        assert runtime.generation > 1

        # Click the wheel while continuing to hold the left mouse button.
        user32.SendMessageW(hwnd, 0x0207, 0x0011, pack_point(x, y))  # WM_MBUTTONDOWN
        user32.SendMessageW(hwnd, 0x0208, 0x0001, pack_point(x, y))  # WM_MBUTTONUP
        app.process_events()
        controller.tick(0.16)
        assert button.pressed and button.opacity == pytest.approx(0.82)

        user32.SendMessageW(ctypes.c_void_p(hwnd), 0x0202, 0, pack_point(x, y))
        _pump_until(app, lambda: animator.phase.value == "hovered")
        controller.tick(0.16)
        assert button.opacity == pytest.approx(0.96)
        previous_frames = renderer.frames_rendered
        _render_after_invalidation(app, renderer, previous_frames)
        assert renderer.persistent_context_count == initial_contexts
        # Cross straight to the title bar: Windows sends no final client mouse move.
        leaves = []
        button.on("pointer_leave", leaves.append)
        context = renderer._contexts[hwnd]

        def color():
            controller.tick(1)
            app.render_pending(app._frame_schedulers[window].stats.last_frame_time + 1)
            width, _, frame = context.read_scene_rgba()
            offset = 4 * (round(94 * window.scale) * width + round(160 * window.scale))
            return bytes(frame[offset:offset + 3])

        hovered_color = color()
        for count in (1, 2):
            place_cursor_in_client(user32, hwnd, x, -8)
            _pump_until(app, lambda count=count: len(leaves) == count)
            assert window.hovered_scene_node is None and not button.hovered
            assert window.focused_component is button and renderer._contexts[hwnd] is context
            assert color() != hovered_color
            place_cursor_in_client(user32, hwnd, x, y)
            _pump_until(app, lambda: button.hovered)
            assert color() == hovered_color
        assert len(leaves) == 2

        # Reflow the button while the physical cursor stays at the original position.
        button.bounds = Rect(120.0, 154.0, 220.0, 52.0)
        assert len(leaves) == 3 and not button.hovered
        assert window.hovered_scene_node is None and window.focused_component is button
        controller.tick(1.0)
        assert button.opacity == pytest.approx(animator.spec.focus_opacity)

        # The button still owns keyboard focus after moving away from the pointer.
        clicks = []
        button.on("click", clicks.append)
        place_cursor_in_client(user32, hwnd, x, moved_button_y)
        _pump_until(app, lambda: button.hovered)
        user32.SendMessageW(hwnd, 0x0100, 0x20, 1)  # WM_KEYDOWN, Space
        app.process_events()
        place_cursor_in_client(user32, hwnd, x, y)
        _pump_until(app, lambda: not button.hovered)
        controller.tick(1.0)
        assert button.pressed and button.opacity == pytest.approx(animator.spec.pressed_opacity)
        assert not clicks
        user32.SendMessageW(hwnd, 0x0101, 0x20, 0xC0000001)  # WM_KEYUP, Space
        app.process_events()
        controller.tick(1.0)
        assert button.opacity == pytest.approx(animator.spec.focus_opacity)
        assert window.focused_component is button and len(clicks) == 1
    finally:
        animator.dispose()
        controller.dispose()
        app.stop()
        if user32 is not None and original_cursor is not None:
            user32.SetCursorPos(*original_cursor)
