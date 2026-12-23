"""Regression coverage for transform demos' frame-listener lifetime."""

import runpy
from pathlib import Path

import pytest

import swirui
from swirui import AnimationController, AnimationStatus, App
from swirui.platforms import NullPlatformBackend
from swirui.rendering import NullRenderer

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.parametrize(
    "demo",
    [
        "transform_animation_demo.py",
        "advanced_transform_animation_demo.py",
        "rotate_transition_demo.py",
    ],
)
@pytest.mark.parametrize("failure", [None, "play", "run"])
def test_transform_demo_disposes_controller(monkeypatch, demo, failure):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    controllers = []
    animations = []
    original_play = AnimationController.play

    def create_controller(application, window):
        controller = AnimationController(application, window)
        controllers.append(controller)
        return controller

    def play(controller, animation):
        animations.append(original_play(controller, animation))
        if failure == "play":
            raise RuntimeError("play failed")
        return animation

    def fail_run():
        raise RuntimeError("run failed")

    monkeypatch.setattr(swirui, "App", lambda _name: app)
    monkeypatch.setattr(swirui, "AnimationController", create_controller)
    monkeypatch.setattr(AnimationController, "play", play)
    if failure == "run":
        monkeypatch.setattr(app, "run", fail_run)

    try:
        if failure is None:
            runpy.run_path(str(EXAMPLES / demo), run_name="__main__")
        else:
            with pytest.raises(RuntimeError, match=f"{failure} failed"):
                runpy.run_path(str(EXAMPLES / demo), run_name="__main__")

        assert len(controllers) == len(animations) == 1
        assert controllers[0].disposed
        assert controllers[0].active_count == 0
        assert animations[0].status is AnimationStatus.CANCELLED
        assert not app._listeners.get("frame_rendered")
    finally:
        app.stop()
