"""Window-local theme overrides preserve the underlying appearance policy."""

from dataclasses import replace

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    AnimationController,
    AnimationStatus,
    App,
    ColorScheme,
    Panel,
    ThemeController,
    Tween,
    Window,
    mount,
)
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind
from swirui.rendering import NullRenderer, Rect

TIDE = replace(FUTURE_DARK.with_accent("#4EF5DA"), control_radius=22, motion_duration=1)
IRIS = replace(FUTURE_DARK.with_accent("#FF9DD4"), control_radius=28, motion_duration=1)


@pytest.fixture
def animated():
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window())
    root = Panel(bounds=Rect(0, 0, 600, 300))
    mount(window, root)
    clock = AnimationController(app, window)
    policy = ThemeController(window, animations=clock, override_theme=TIDE)
    try:
        with app:
            assert root.theme is TIDE and clock.active_count == 0
            yield app, window, root, clock, policy
        assert policy.closed
    finally:
        policy.close()
        clock.dispose()


def notify(app, window):
    app._dispatch_platform_event(PlatformEvent(
        PlatformEventKind.SYSTEM_APPEARANCE_CHANGED, window.native_handle,
    ))


def test_override_keeps_tracking_mode_fallback_and_latest_pair(animated, monkeypatch):
    app, window, root, clock, policy = animated
    dark = replace(FUTURE_DARK, control_radius=7)
    light = replace(FUTURE_LIGHT, control_radius=19)
    policy.set_themes(dark=dark, light=light)
    policy.fallback = "light"
    assert policy.effective_scheme is ColorScheme.LIGHT
    policy.mode = "dark"
    assert policy.effective_scheme is ColorScheme.DARK
    assert policy.override_theme is policy.effective_theme is root.theme is TIDE
    policy.mode = "system"
    monkeypatch.setattr(app.platform_backend, "get_system_color_scheme",
                        lambda: ColorScheme.DARK, raising=False)
    notify(app, window)
    assert policy.system_scheme is policy.effective_scheme is ColorScheme.DARK
    assert root.theme is TIDE and clock.active_count == 0
    policy.override_theme = None
    assert policy.override_theme is None and policy.effective_theme is dark
    clock.tick(1)
    assert root.theme is dark
    policy.mode = "light"
    clock.tick(1)
    assert root.theme is light


def test_equivalent_override_and_unchanged_notifications_keep_the_animation_clock(animated):
    app, window, root, clock, policy = animated
    changes, scenes = [], []
    policy.on("changed", changes.append)
    window.on("scene_changed", scenes.append)
    policy.override_theme = replace(TIDE)
    assert not changes and not scenes and not clock.active_count
    policy.override_theme = IRIS
    assert len(changes) == 1 and changes[0].data["theme"] is IRIS
    clock.tick(.5)
    midpoint = root.theme
    scenes.clear()
    policy.override_theme = replace(IRIS)
    notify(app, window)
    assert len(changes) == 1 and not scenes and root.theme is midpoint
    assert clock.active_count == 1 and policy.transitioning
    clock.tick(.5)
    assert root.theme == IRIS and not policy.transitioning and not clock.active_count


def test_pinning_the_current_theme_takes_effect_on_the_next_scheme_change(animated):
    _, _, root, clock, policy = animated
    policy.override_theme = None
    clock.tick(1)
    assert root.theme is FUTURE_DARK
    policy.override_theme = FUTURE_DARK
    policy.mode = "light"
    assert policy.effective_scheme is ColorScheme.LIGHT
    assert root.theme is FUTURE_DARK and not clock.active_count
    policy.override_theme = None
    clock.tick(1)
    assert root.theme is FUTURE_LIGHT


def test_rapid_retarget_uses_the_displayed_frame_and_releases_superseded_tweens(animated):
    _, _, root, clock, policy = animated
    policy.override_theme = IRIS
    clock.tick(.5)
    midpoint = root.theme
    assert midpoint.control_radius == 25
    policy.override_theme = None
    policy.override_theme = TIDE
    assert root.theme is midpoint and clock.active_count == 1
    clock.tick(.5)
    assert root.theme.control_radius == 23.5
    clock.tick(.5)
    assert root.theme is TIDE and not clock.active_count


def test_either_reduced_motion_endpoint_snaps_even_during_an_interruption(animated):
    _, _, root, clock, policy = animated
    policy.override_theme = IRIS
    clock.tick(.25)
    quiet = replace(FUTURE_LIGHT, reduced_motion=True)
    policy.override_theme = quiet
    assert root.theme is quiet and not policy.transitioning and not clock.active_count
    policy.override_theme = None
    assert root.theme is FUTURE_DARK and not clock.active_count
    clock.tick(2)
    assert root.theme is FUTURE_DARK


def test_hidden_window_settles_then_applies_changes_without_frames(animated):
    _, window, root, clock, policy = animated
    policy.override_theme = IRIS
    clock.tick(.25)
    window.hide()
    assert root.theme is IRIS and not clock.active_count
    policy.override_theme = TIDE
    assert root.theme is TIDE and not clock.active_count
    window.show()
    assert root.theme is TIDE and not policy.transitioning


def test_invalid_override_never_attaches_or_changes_the_target(animated):
    window = Window()
    with pytest.raises(TypeError):
        ThemeController(window, override_theme="tide")
    assert window._theme_controller is None
    _, _, root, clock, policy = animated
    policy.override_theme = IRIS
    clock.tick(.5)
    with pytest.raises(TypeError):
        policy.override_theme = False
    assert policy.override_theme is IRIS and clock.active_count == 1
    clock.tick(.5)
    assert root.theme is IRIS


def test_close_removes_only_the_override_animation_and_rejects_new_targets(animated):
    app, window, root, clock, policy = animated
    other = clock.play(Tween(0, 1, 2, lambda _: None))
    policy.override_theme = IRIS
    clock.tick(.25)
    displayed = root.theme
    policy.close()
    policy.close()
    assert window._theme_controller is None and not policy.transitioning
    assert other.status is AnimationStatus.RUNNING and clock.active_count == 1
    with pytest.raises(RuntimeError, match="closed"):
        policy.override_theme = None
    notify(app, window)
    clock.tick(2)
    assert root.theme is displayed and not clock.active_count
