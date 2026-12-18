"""Exercise the example's frame lifecycle without claiming native GPU coverage."""

import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import App, Window
from swirui.platforms import NullPlatformBackend
from swirui.rendering import ColorFilter, NullRenderer


@pytest.fixture
def demo(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "examples/gpu_color_filters_demo.py"
    spec = importlib.util.spec_from_file_location("color_filter_demo", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    renderer = NullRenderer()
    update = Mock()
    monkeypatch.setattr(renderer, "set_color_filter", update, raising=False)
    app = App(platform_backend=NullPlatformBackend(), renderer=renderer)
    monkeypatch.setattr(module, "WgpuRenderer", lambda **kwargs: renderer)
    monkeypatch.setattr(module, "App", lambda *args, **kwargs: app)
    return module, app, renderer, update


def test_filter_updates_follow_rendered_frames(demo, monkeypatch):
    module, app, renderer, update = demo

    def run():
        app.start()
        window = app.windows[0]
        scheduler = app._frame_schedulers[window]
        initial = scheduler.stats.last_frame_time
        assert initial is not None
        assert update.call_count == 1
        assert app.render_pending(initial + scheduler.frame_interval / 2) == 0
        app.emit("frame_rendered", window=Window(), frame_time=initial + 0.5)
        assert update.call_count == 1
        assert app.render_pending(initial + 1) == 1
        assert update.call_count == 2
        expected = ColorFilter.hue_rotate(32.0).then(
            ColorFilter.saturation(0.85 + 0.35 * (0.5 + 0.5 * module.math.sin(1.4)))
        )
        assert update.call_args.args[0].matrix == pytest.approx(expected.matrix)
        window.close()
        app.emit("frame_rendered", window=window, frame_time=initial + 2)
        assert update.call_count == 2

    monkeypatch.setattr(app, "run", run)
    module.main()
    assert renderer.frames_rendered == 2
    assert not app.running
    assert not renderer.initialized
    assert "frame_rendered" not in app._listeners


def test_demo_cleans_up_after_filter_update_error(demo):
    module, app, renderer, update = demo
    update.side_effect = RuntimeError("filter update failed")
    with pytest.raises(RuntimeError, match="filter update failed"):
        module.main()
    assert not app.running
    assert not renderer.initialized
    assert "frame_rendered" not in app._listeners
