"""Verify transition examples dispose controllers when starting playback fails."""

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
        "effect_transition_demo.py",
        "page_transition_demo.py",
        "shared_element_transition_demo.py",
    ],
)
def test_transition_demo_cleans_up_on_play_failure(monkeypatch, demo):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    controllers = []
    animations = []
    original_play = AnimationController.play

    def create_controller(application, window):
        controller = AnimationController(application, window)
        controllers.append(controller)
        return controller

    def fail_play(controller, animation):
        animations.append(original_play(controller, animation))
        raise RuntimeError("play failed")

    monkeypatch.setattr(swirui, "App", lambda *args, **kwargs: app)
    monkeypatch.setattr(swirui, "AnimationController", create_controller)
    monkeypatch.setattr(AnimationController, "play", fail_play)
    try:
        with pytest.raises(RuntimeError, match="play failed"):
            runpy.run_path(str(EXAMPLES / demo), run_name="__main__")
        assert len(controllers) == len(animations) == 1
        assert controllers[0].disposed
        assert controllers[0].active_count == 0
        assert animations[0].status is AnimationStatus.CANCELLED
        assert not app._listeners.get("frame_rendered")
    finally:
        app.stop()
