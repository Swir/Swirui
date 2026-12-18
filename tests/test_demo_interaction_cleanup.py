"""Interaction examples release frame controllers even when setup or cleanup fails."""

import runpy
from pathlib import Path

import pytest

import swirui
from swirui import AnimationController, App
from swirui.platforms import NullPlatformBackend
from swirui.rendering import NullRenderer

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.parametrize(
    ("demo", "helper_name"),
    [
        ("interaction_animation_demo.py", "InteractionAnimator"),
        ("magnetic_interaction_demo.py", "MagneticInteraction"),
    ],
)
@pytest.mark.parametrize("failure", ["setup", "run", "cleanup", None])
def test_interaction_demo_releases_controller(monkeypatch, demo, helper_name, failure):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    controllers = []
    helpers = []
    helper_type = getattr(swirui, helper_name)
    original_dispose = helper_type.dispose

    def create_controller(application, window):
        controller = AnimationController(application, window)
        controllers.append(controller)
        return controller

    def create_helper(*args, **kwargs):
        if failure == "setup":
            raise RuntimeError("setup failed")
        helper = helper_type(*args, **kwargs)
        helpers.append(helper)
        return helper

    def run():
        if failure == "run":
            raise RuntimeError("run failed")
        return 0

    def dispose(helper):
        original_dispose(helper)
        if failure == "cleanup":
            raise RuntimeError("cleanup failed")

    monkeypatch.setattr(swirui, "App", lambda *args, **kwargs: app)
    monkeypatch.setattr(swirui, "AnimationController", create_controller)
    monkeypatch.setattr(swirui, helper_name, create_helper)
    monkeypatch.setattr(app, "run", run)
    monkeypatch.setattr(helper_type, "dispose", dispose)
    try:
        if failure is None:
            runpy.run_path(str(EXAMPLES / demo), run_name="__main__")
        else:
            with pytest.raises(RuntimeError, match=f"{failure} failed"):
                runpy.run_path(str(EXAMPLES / demo), run_name="__main__")
        assert len(controllers) == 1
        assert controllers[0].disposed
        assert controllers[0].active_count == 0
        assert not app._listeners.get("frame_rendered")
        assert len(helpers) == (0 if failure == "setup" else 1)
        assert all(helper.disposed for helper in helpers)
    finally:
        app.stop()
