"""Regression coverage for the repeat demo's frame-listener lifetime."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest

import swirui
from swirui import AnimationController, AnimationStatus, App
from swirui.platforms import NullPlatformBackend
from swirui.rendering import NullRenderer


@pytest.mark.parametrize("failure", [None, "play", "run"])
def test_repeat_demo_disposes_controller(monkeypatch, failure):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    controllers = []
    animations = []

    def create_controller(application, window):
        controller = AnimationController(application, window)
        controllers.append(controller)
        return controller

    original_play = AnimationController.play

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

    demo = Path(__file__).resolve().parents[1] / "examples" / "animation_repeat_demo.py"
    try:
        if failure is None:
            runpy.run_path(str(demo), run_name="__main__")
        else:
            with pytest.raises(RuntimeError, match=f"{failure} failed"):
                runpy.run_path(str(demo), run_name="__main__")

        assert len(controllers) == len(animations) == 1
        assert controllers[0].disposed
        assert controllers[0].active_count == 0
        assert animations[0].status is AnimationStatus.CANCELLED
        assert not app._listeners.get("frame_rendered")
    finally:
        app.stop()
