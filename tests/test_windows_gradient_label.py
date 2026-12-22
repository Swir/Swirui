"""Read rendered glyphs on a two-tone button, with no desktop interaction."""

import sys

import pytest

from swirui import App, Button, Window
from swirui.platforms.windows import Win32PlatformBackend
from swirui.rendering import Color, LinearGradient, Rect, Scene, WgpuRenderer


@pytest.mark.skipif(sys.platform != "win32", reason="Actual Windows GPU required")
def test_label_matches_explicit_ink_on_the_visible_part_of_the_face(monkeypatch):
    renderer = WgpuRenderer()
    backend = Win32PlatformBackend()
    monkeypatch.setattr(backend, "show_window", lambda handle: None)
    app = App(platform_backend=backend, renderer=renderer)
    window = app.add_window(Window(width=400, height=140, min_width=100, min_height=100))
    gradient = LinearGradient.from_srgb_hex(
        "#895CFF", "#341061", "#341061", "#FEFFB0", offsets=(0, .3, .7, 1),
    )

    def scene(align, foreground):
        button = Button("Go", bounds=Rect(20, 30, 360, 80), text_align=align, gloss=.8,
                        font_size=20, foreground=foreground, fill_gradient=gradient)
        return Scene(400, 140, button.build_scene_node())

    window.set_scene(scene("center", None))
    try:
        app.start()
        context = renderer._contexts[window.native_handle.value]

        def draw(align, foreground):
            window.set_scene(scene(align, foreground))
            renderer.render(window, None)
            return bytes(context.read_scene_rgba()[2])

        for align in ("center", "right"):
            auto = draw(align, None)
            light = draw(align, Color(1, 1, 1))
            dark = draw(align, Color(0, 0, 0))
            assert light != dark
            assert auto == (light if align == "center" else dark)
    finally:
        app.stop()
