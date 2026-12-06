import sys
from pathlib import Path
from runpy import run_path

import pytest


@pytest.fixture
def native_range_demo(monkeypatch):
    """Run the shipped slider demo with native input and a null renderer."""
    from swirui import App
    from swirui.rendering import NullRenderer

    example = Path(__file__).parents[1] / "examples" / "range_progress_demo.py"
    monkeypatch.setattr(sys, "argv", [str(example)])
    monkeypatch.setattr(App, "run", lambda self: 0)
    demo = run_path(str(example))
    app = demo["app"]
    app.renderer = NullRenderer()
    with app:
        app.process_events()
        demo["window"].focus_component(demo["volume"])
        yield demo
