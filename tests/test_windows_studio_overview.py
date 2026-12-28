"""Use the actual Windows compositor, without a visible window or desktop input."""

import sys

import pytest

from swirui import AnimationController, App, Window, mount
from swirui.platforms import PlatformEvent, PlatformEventKind
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import WgpuRenderer
from swirui.studio_suite import StudioSuite


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu required")
def test_overview_animates_and_restores_the_same_surface_after_toggling_panels(monkeypatch):
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    renderer = WgpuRenderer()
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=1024, height=720))
    clock = AnimationController(app, window)
    studio = StudioSuite(animations=clock)
    studio.resize_to(1024, 720)
    mount(window, studio)
    dashboard = studio.dashboard
    try:
        with app:
            context = renderer._contexts[window.native_handle.value]

            def read():
                renderer.render(window, studio)
                assert context is renderer._contexts[window.native_handle.value]
                width, height, rgba = context.read_scene_rgba()
                assert (width, height) == window.pixel_size
                return bytes(rgba)

            def toggle():
                for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
                    window._apply_platform_event(
                        PlatformEvent(kind, window.native_handle, key_code=0x78)
                    )

            original = read()
            project = studio.preview.project
            project.value = "A retained draft"
            dashboard.turn.emit("click")
            clock.tick(.55)
            middle = read()
            clock.tick(1)
            turned = read()
            assert len({original, middle, turned}) == 3
            assert dashboard.loop.phase == pytest.approx(.62)
            window.focus_component(dashboard.material_buttons[0])
            expanded = read()
            toggle()
            assert not studio.workspace.center_only
            assert read() != expanded
            toggle()
            assert studio.workspace.center_only and project.value == "A retained draft"
            assert read() == expanded
            dashboard.appearance.swatches[3].emit("click")
            assert read() != expanded
            assert dashboard.appearance.current.text == "#FF7ADE"
    finally:
        clock.dispose()
