import runpy
from pathlib import Path

from swirui import App, Window
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind
from swirui.rendering import NullRenderer

build_demo = runpy.run_path(
    str(Path(__file__).parents[1] / "examples" / "interactive_charts_demo.py")
)["build_demo"]


def test_demo_chart_fills_resized_window_and_preserves_interaction_state() -> None:
    backend = NullPlatformBackend()
    app = App("Chart resize", platform_backend=backend, renderer=NullRenderer())
    window = app.add_window(Window(width=840, height=460))
    chart = build_demo(window)

    try:
        app.start()
        handle = window.native_handle
        assert handle is not None
        viewport = chart.zoom(1.25, anchor_x=0.4, anchor_y=0.6)
        selection = chart.select_by_key("downloads", 4)
        initial_plot = chart.plot_bounds

        for width, height in ((320, 240), (1280, 760), (840, 460)):
            backend.post_event(
                PlatformEvent(PlatformEventKind.RESIZE, handle, width=width, height=height)
            )
            app.process_events()

            plot = chart.plot_bounds
            assert plot.width == initial_plot.width + width - 840
            assert plot.height == initial_plot.height + height - 460
            assert 0 <= plot.x < plot.right <= width
            assert 0 <= plot.y < plot.bottom <= height
            assert chart.selection == selection
            assert chart.viewport == viewport
            assert window.scene is not None
            assert any(
                node.key == "interactive-demo:selection:marker"
                for node in window.scene.walk()
            )
    finally:
        app.stop()
