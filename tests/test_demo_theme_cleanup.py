"""Appearance examples release controllers even when setup or cleanup fails."""

import runpy
from pathlib import Path

import pytest

import swirui
from swirui import AnimationController, App, ThemeController
from swirui.platforms import NullPlatformBackend
from swirui.rendering import NullRenderer

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.parametrize("demo", ["theme_gallery.py", "appearance_gallery.py"])
@pytest.mark.parametrize("failure", ["setup", "focus", "run", "cleanup", None])
def test_theme_demo_releases_controllers(monkeypatch, demo, failure):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    animations = []
    themes = []
    original_close = ThemeController.close
    original_focus = swirui.Window.focus_component

    def create_animation(application, window):
        driver = AnimationController(application, window)
        animations.append(driver)
        return driver

    def create_theme(*args, **kwargs):
        if failure == "setup":
            raise RuntimeError("setup failed")
        theme = ThemeController(*args, **kwargs)
        themes.append(theme)
        return theme

    def focus(window, component):
        if failure == "focus":
            raise RuntimeError("focus failed")
        return original_focus(window, component)

    def run():
        if failure == "run":
            raise RuntimeError("run failed")
        return 7

    def close(theme):
        was_closed = theme.closed
        original_close(theme)
        if failure == "cleanup" and not was_closed:
            raise RuntimeError("cleanup failed")

    monkeypatch.setattr(swirui, "App", lambda *args, **kwargs: app)
    monkeypatch.setattr(swirui, "AnimationController", create_animation)
    monkeypatch.setattr(swirui, "ThemeController", create_theme)
    monkeypatch.setattr(swirui.Window, "focus_component", focus)
    monkeypatch.setattr(app, "run", run)
    monkeypatch.setattr(ThemeController, "close", close)
    try:
        if failure is None:
            with pytest.raises(SystemExit) as exit_info:
                runpy.run_path(str(EXAMPLES / demo), run_name="__main__")
            assert exit_info.value.code == 7
        else:
            with pytest.raises(RuntimeError, match=f"{failure} failed"):
                runpy.run_path(str(EXAMPLES / demo), run_name="__main__")
        assert len(animations) == 1
        assert animations[0].disposed
        assert animations[0].active_count == 0
        assert not app._listeners.get("frame_rendered")
        assert len(themes) == (0 if failure == "setup" else 1)
        assert all(theme.closed for theme in themes)
        assert all(window._theme_controller is None for window in app.windows)
    finally:
        app.stop()
