import runpy
from pathlib import Path
from unittest.mock import patch

from swirui import Accordion, App
from swirui.platforms import NullPlatformBackend


def test_demo_reflows_every_section_when_the_window_resizes() -> None:
    script = Path(__file__).parents[1] / "examples" / "expander_accordion_demo.py"
    app = App(platform_backend=NullPlatformBackend())
    try:
        with patch("swirui.App", return_value=app):
            runpy.run_path(str(script), run_name="__main__")
        window, = app.windows
        accordion = next(c for c in window.root.walk() if isinstance(c, Accordion))
        for width, height in ((720, 460), (320, 240), (480, 320), (720, 460)):
            window.resize(width, height)
            for opened in accordion.items:
                opened.expand()
                previous_bottom = 0.0
                for section in accordion.items:
                    bounds = section.bounds
                    assert 0 <= bounds.x < bounds.right <= width
                    assert previous_bottom < bounds.y < bounds.bottom <= height
                    previous_bottom = bounds.bottom
                    if section is opened:
                        caption = opened.content.bounds
                        assert bounds.x <= caption.x < caption.right <= bounds.right
                        assert previous_bottom < caption.y < caption.bottom <= height
                        if width == 320:
                            assert caption.height >= 2 * opened.content.font_size
                        previous_bottom = caption.bottom
    finally:
        app.stop()
