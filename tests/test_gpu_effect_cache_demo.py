"""Regression coverage for the retained effect cache example lifecycle."""

import importlib.util
import re
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from swirui import App, Window
from swirui.platforms import NullPlatformBackend
from swirui.rendering import NullRenderer


@pytest.fixture
def demo() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "examples" / "gpu_effect_cache_demo.py"
    spec = importlib.util.spec_from_file_location("effect_cache_demo", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_headless_demo_exits_and_cleans_up(demo, monkeypatch, capsys):
    backend = NullPlatformBackend()
    renderer = NullRenderer()
    app = App(platform_backend=backend, renderer=renderer)
    monkeypatch.setattr(demo, "App", lambda *args, **kwargs: app)

    demo.main()

    assert renderer.frames_rendered == 1
    assert app.windows[0].closed
    assert not app.running and not backend.initialized and not renderer.initialized
    assert "misses=1" in capsys.readouterr().out


def test_demo_reuses_cache_and_requests_only_its_own_frames(demo, monkeypatch, capsys):
    renderer = NullRenderer()
    app = App(platform_backend=NullPlatformBackend(), renderer=renderer)
    monkeypatch.setattr(demo, "App", lambda *args, **kwargs: app)
    phases = []
    original = demo.build_scene

    def build_scene(cache, phase):
        phases.append(phase)
        return original(cache, phase)

    monkeypatch.setattr(demo, "build_scene", build_scene)
    clock = iter([10.0, 10.1, 10.2, 10.3])
    # Replace only the demo's clock, not the actual scheduler's clock.
    monkeypatch.setattr(demo, "time", SimpleNamespace(monotonic=lambda: next(clock)))

    def run():
        app.start()
        window = app.windows[0]
        app.emit("frame_rendered", window=Window())
        assert app.render_pending(now=1e10) == 1
        assert app.render_pending(now=1e10 + 1) == 1
        window.close()
        app.emit("frame_rendered", window=window)
        return 0

    monkeypatch.setattr(app, "run", run)
    demo.main()

    assert renderer.frames_rendered == 3
    assert phases == pytest.approx([0.0, 0.2, 0.4, 0.6])
    assert re.search(r"hits=3 misses=1", capsys.readouterr().out)
    assert not app.running


def test_demo_stops_if_run_raises(demo, monkeypatch):
    backend = NullPlatformBackend()
    renderer = NullRenderer()
    app = App(platform_backend=backend, renderer=renderer)
    monkeypatch.setattr(demo, "App", lambda *args, **kwargs: app)

    def run():
        app.start()
        raise RuntimeError("render failure")

    monkeypatch.setattr(app, "run", run)
    with pytest.raises(RuntimeError, match="render failure"):
        demo.main()
    assert app.windows[0].closed
    assert not app.running and not backend.initialized and not renderer.initialized
