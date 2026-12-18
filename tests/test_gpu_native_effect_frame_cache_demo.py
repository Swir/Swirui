"""Test the demo's runtime contract with an isolated, simulated backend."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

import pytest


@pytest.fixture
def demo():
    window = SimpleNamespace(closed=False, set_scene=Mock())
    renderer = SimpleNamespace(
        native_effect_cache_hits=7, native_effect_cache_misses=2, backdrop_payload_cache_hits=4
    )
    handlers = {}
    app = Mock(spec_set=["add_window", "start", "stop", "run", "on", "invalidate"])
    app.on.side_effect = lambda name, handler: handlers.update({name: handler})
    swirui = ModuleType("swirui")
    swirui.App = Mock(return_value=app)
    swirui.AppConfig = Mock()
    swirui.Window = Mock(return_value=window)
    core = ModuleType("swirui.core")
    core.Event = object
    rendering = ModuleType("swirui.rendering")
    for name in (
        "Color",
        "CornerRadius",
        "FrostedGlass",
        "Rect",
        "Scene",
        "SceneNode",
        "SceneNodeKind",
    ):
        setattr(rendering, name, Mock())
    rendering.WgpuRenderer = Mock(return_value=renderer)
    path = Path(__file__).resolve().parents[1] / "examples/gpu_native_effect_frame_cache_demo.py"
    spec = importlib.util.spec_from_file_location("native_cache_demo", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with patch.dict(
        sys.modules, {"swirui": swirui, "swirui.core": core, "swirui.rendering": rendering}
    ):
        spec.loader.exec_module(module)
    module.build_scene = Mock(return_value=object())
    module.time = SimpleNamespace(monotonic=Mock(return_value=10.0))
    return module, app, window, handlers


def test_run_and_cleanup(demo):
    module, app, window, _ = demo
    module.main()
    app.run.assert_called_once_with()
    app.stop.assert_called_once_with()
    window.set_scene.assert_called_once_with(module.build_scene.return_value)


def test_only_target_frames_reinvalidate_and_report_without_rebuilding(demo, capsys):
    module, app, window, handlers = demo
    module.time.monotonic.side_effect = [10.0, 10.5, 11.0, 11.2, 12.0]

    def run():
        frame = handlers["frame_rendered"]
        frame(SimpleNamespace(data={"window": object()}))
        for _ in range(4):
            frame(SimpleNamespace(data={"window": window}))
        window.closed = True
        frame(SimpleNamespace(data={"window": window}))

    app.run.side_effect = run
    module.main()
    assert app.invalidate.call_count == 4
    assert all(call.args == (window,) for call in app.invalidate.call_args_list)
    module.build_scene.assert_called_once_with()
    window.set_scene.assert_called_once()
    assert capsys.readouterr().out.splitlines() == [
        "native-effect-cache hits=7 misses=2 prepared_hits=4",
        "native-effect-cache hits=7 misses=2 prepared_hits=4",
    ]


def test_run_failure_cleanup(demo):
    module, app, _, _ = demo
    app.run.side_effect = app.start.side_effect = RuntimeError("startup failed")
    with pytest.raises(RuntimeError, match="startup failed"):
        module.main()
    app.stop.assert_called_once_with()
