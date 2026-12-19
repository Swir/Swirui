"""Exercise the shader demo with the real scheduler and a headless renderer."""

import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import App, Window
from swirui.platforms import NullPlatformBackend
from swirui.rendering import NullRenderer


@pytest.fixture
def demo(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "examples/gpu_custom_shader_demo.py"
    spec = importlib.util.spec_from_file_location("shader_demo", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    renderer = NullRenderer()
    update = Mock()
    monkeypatch.setattr(renderer, "set_custom_shader", update, raising=False)
    app = App(platform_backend=NullPlatformBackend(), renderer=renderer)
    monkeypatch.setattr(module, "WgpuRenderer", lambda **kwargs: renderer)
    monkeypatch.setattr(module, "App", lambda *args, **kwargs: app)
    return module, app, renderer, update


def test_demo_advances_only_on_target_frames(demo, monkeypatch):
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
        assert update.call_args.args[0].parameters[1] == pytest.approx(5.0)
        window.close()
        app.emit("frame_rendered", window=window, frame_time=initial + 2)
        assert update.call_count == 2

    monkeypatch.setattr(app, "run", run)
    module.main()
    assert renderer.frames_rendered == 2
    assert not app.running
    assert not renderer.initialized


def test_demo_releases_listener_after_render_failure(demo):
    module, app, renderer, update = demo
    update.side_effect = RuntimeError("shader update failed")
    with pytest.raises(RuntimeError, match="shader update failed"):
        module.main()
    assert not app.running
    assert not renderer.initialized
    assert "frame_rendered" not in app._listeners
