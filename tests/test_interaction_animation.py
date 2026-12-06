from __future__ import annotations

import math

import pytest

from swirui import (
    AnimationController,
    App,
    Button,
    Expander,
    InteractionAnimationSpec,
    InteractionAnimator,
    InteractionPhase,
    Switch,
    Window,
    mount,
)
from swirui.platforms import (
    NativeWindowHandle,
    NullPlatformBackend,
    PlatformEvent,
    PlatformEventKind,
    PointerButton,
)
from swirui.rendering import NullRenderer, Rect


def _runtime() -> tuple[AnimationController, Button, InteractionAnimator]:
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(title="Interaction animation"))
    button = Button("Animate me", bounds=Rect(0.0, 0.0, 180.0, 48.0))
    animator = InteractionAnimator(AnimationController(app, window), button)
    return animator.controller, button, animator


def test_interaction_animator_resolves_hover_press_and_focus_priority() -> None:
    controller, button, animator = _runtime()

    button.emit("focus_gained")
    controller.tick(0.10)
    assert animator.phase is InteractionPhase.FOCUSED
    assert button.opacity == pytest.approx(0.92)

    button.emit("pointer_enter")
    controller.tick(0.10)
    assert animator.phase is InteractionPhase.HOVERED
    assert button.opacity == pytest.approx(0.96)

    button.emit("pointer_down")
    controller.tick(0.10)
    assert animator.phase is InteractionPhase.PRESSED
    assert button.opacity == pytest.approx(0.82)

    button.emit("pointer_up")
    controller.tick(0.16)
    assert animator.phase is InteractionPhase.HOVERED
    assert button.opacity == pytest.approx(0.96)

    button.emit("pointer_leave")
    controller.tick(0.16)
    assert animator.phase is InteractionPhase.FOCUSED
    assert button.opacity == pytest.approx(0.92)

    button.emit("focus_lost")
    controller.tick(0.16)
    assert animator.phase is InteractionPhase.IDLE
    assert button.opacity == pytest.approx(1.0)


@pytest.mark.parametrize("secondary", [PointerButton.RIGHT, PointerButton.MIDDLE])
def test_secondary_mouse_button_preserves_hover_and_primary_press(secondary: PointerButton) -> None:
    controller, button, animator = _runtime()
    window = controller.window
    mount(window, button)
    clicks = []
    button.on("click", clicks.append)

    def send(kind: PlatformEventKind, which: PointerButton | None = None) -> None:
        window._apply_platform_event(
            PlatformEvent(kind, NativeWindowHandle(1), x=50, y=20, button=which)
        )

    def secondary_click(phase: InteractionPhase, opacity: float) -> None:
        for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
            send(kind, secondary)
            controller.tick(0.2)
            assert animator.phase is phase
            assert button.pressed == (phase is InteractionPhase.PRESSED)
            assert button.opacity == pytest.approx(opacity)
            assert not clicks

    send(PlatformEventKind.POINTER_MOVE)
    secondary_click(InteractionPhase.HOVERED, animator.spec.hover_opacity)
    send(PlatformEventKind.POINTER_DOWN, PointerButton.LEFT)
    secondary_click(InteractionPhase.PRESSED, animator.spec.pressed_opacity)
    send(PlatformEventKind.POINTER_UP, PointerButton.LEFT)
    assert len(clicks) == 1 and animator.phase is InteractionPhase.HOVERED


@pytest.mark.parametrize("key", [0x20, 0x0D], ids=["space", "enter"])
def test_keyboard_activation_animates_the_button_once_and_preserves_focus(key: int) -> None:
    controller, button, animator = _runtime()
    window = controller.window
    mount(window, button)
    window.focus_component(button)
    clicks = []
    button.on("click", clicks.append)

    def send(kind: PlatformEventKind, *, ctrl: bool = False) -> None:
        window._apply_platform_event(
            PlatformEvent(kind, NativeWindowHandle(1), key_code=key, ctrl=ctrl)
        )

    send(PlatformEventKind.KEY_DOWN, ctrl=True)
    send(PlatformEventKind.KEY_UP, ctrl=True)
    assert not button.pressed and animator.phase is InteractionPhase.FOCUSED
    send(PlatformEventKind.KEY_DOWN)
    assert button.pressed and animator.phase is InteractionPhase.PRESSED
    controller.tick(animator.spec.duration / 2)
    send(PlatformEventKind.KEY_DOWN)
    controller.tick(animator.spec.duration / 2)
    assert button.opacity == pytest.approx(animator.spec.pressed_opacity)
    assert not clicks
    send(PlatformEventKind.KEY_UP)
    controller.tick(animator.spec.release_duration)
    assert len(clicks) == 1 and not button.pressed
    assert window.focused_component is button and animator.phase is InteractionPhase.FOCUSED
    assert button.opacity == pytest.approx(animator.spec.focus_opacity)

    send(PlatformEventKind.KEY_DOWN)
    window.focus_component(None)
    send(PlatformEventKind.KEY_UP)
    assert animator.phase is InteractionPhase.IDLE and len(clicks) == 1


def test_keyboard_press_on_a_switch_in_an_expander_animates_only_the_switch() -> None:
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window())
    toggle = Switch("Show previews", bounds=Rect(0, 50, 180, 40))
    header = Expander("Options", bounds=Rect(0, 0, 180, 40), content=toggle, expanded=True)
    mount(window, header)
    controller = AnimationController(app, window)
    header_animation = InteractionAnimator(controller, header)
    switch_animation = InteractionAnimator(controller, toggle)
    window.focus_component(toggle)
    handle = NativeWindowHandle(1)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x20))
    assert switch_animation.phase is InteractionPhase.PRESSED
    assert header_animation.phase is InteractionPhase.IDLE
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_UP, handle, key_code=0x20))
    assert toggle.checked and header.expanded and switch_animation.phase is InteractionPhase.FOCUSED


@pytest.mark.parametrize("control_type", [Button, Switch, Expander])
@pytest.mark.parametrize("modifier", ["ctrl", "alt", "meta"])
def test_modified_release_cancels_only_its_own_keyboard_press(control_type, modifier):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window())
    control = control_type("Preview", bounds=Rect(0, 0, 160, 40))
    mount(window, control)
    animator = InteractionAnimator(AnimationController(app, window), control)
    window.focus_component(control)
    activations = []
    control.on("changed" if isinstance(control, Switch) else "click", activations.append)
    releases = []
    control.on("key_up", releases.append)
    handle = NativeWindowHandle(1)

    def key(kind, code, modified=False):
        window._apply_platform_event(
            PlatformEvent(kind, handle, key_code=code, **{modifier: modified})
        )

    key(PlatformEventKind.KEY_DOWN, 0x20)
    key(PlatformEventKind.KEY_UP, 0x0D)
    key(PlatformEventKind.KEY_UP, 0x0D, modified=True)
    assert control.pressed
    key(PlatformEventKind.KEY_UP, 0x20, modified=True)
    assert not control.pressed and animator.phase is InteractionPhase.FOCUSED
    assert not releases[-1].default_prevented
    assert window.focused_component is control and not activations
    key(PlatformEventKind.KEY_DOWN, 0x0D)
    key(PlatformEventKind.KEY_UP, 0x0D)
    assert len(activations) == 1

    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_DOWN, handle, x=20, y=20, button=PointerButton.LEFT
    ))
    key(PlatformEventKind.KEY_DOWN, 0x20, modified=True)
    key(PlatformEventKind.KEY_UP, 0x20, modified=True)
    assert control.pressed and animator.phase is InteractionPhase.PRESSED
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_UP, handle, x=20, y=20, button=PointerButton.LEFT
    ))
    assert len(activations) == 2


@pytest.mark.parametrize("control_type", [Button, Switch, Expander])
@pytest.mark.parametrize("gesture", ["leave", "click"])
def test_pointer_gesture_during_keyboard_press(control_type, gesture):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window())
    control = control_type("Preview", bounds=Rect(10, 10, 160, 40))
    mount(window, control)
    clock = AnimationController(app, window)
    animator = InteractionAnimator(clock, control)
    activations = []
    control.on("changed" if isinstance(control, Switch) else "click", activations.append)
    handle = NativeWindowHandle(1)
    window.focus_component(control)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_MOVE, handle, x=30, y=20))
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x20))
    clock.tick(animator.spec.duration / 2)
    if gesture == "leave":
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.POINTER_MOVE, handle, x=2, y=2)
        )
        assert not control.hovered
    else:
        for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
            window._apply_platform_event(
                PlatformEvent(kind, handle, x=30, y=20, button=PointerButton.LEFT)
            )
    assert control.pressed and animator.phase is InteractionPhase.PRESSED and not activations
    clock.tick(animator.spec.duration / 2)
    assert control.opacity == pytest.approx(animator.spec.pressed_opacity)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_UP, handle, key_code=0x20))
    assert len(activations) == 1 and not control.pressed
    assert activations[0].data["input_event"].type == "key_up"
    expected = InteractionPhase.FOCUSED if gesture == "leave" else InteractionPhase.HOVERED
    assert animator.phase is expected
    assert window.focused_component is control


def test_interaction_animator_retargets_from_current_presented_sample() -> None:
    controller, button, animator = _runtime()

    button.emit("pointer_enter")
    controller.tick(0.05)
    hovered_midpoint = button.opacity
    assert 0.96 < hovered_midpoint < 1.0

    button.emit("pointer_down")
    assert button.opacity == pytest.approx(hovered_midpoint)
    controller.tick(0.05)

    assert animator.phase is InteractionPhase.PRESSED
    assert 0.82 < button.opacity < hovered_midpoint
    controller.tick(0.05)
    assert button.opacity == pytest.approx(0.82)


def test_disabling_widget_clears_transient_state_and_restores_idle_target() -> None:
    controller, button, animator = _runtime()

    button.emit("pointer_enter")
    button.emit("pointer_down")
    controller.tick(0.10)
    assert button.opacity == pytest.approx(0.82)

    button.enabled = False
    assert animator.phase is InteractionPhase.IDLE
    controller.tick(0.16)
    assert button.opacity == pytest.approx(1.0)


def test_dispose_detaches_listeners_cancels_animation_and_restores_idle() -> None:
    controller, button, animator = _runtime()

    button.emit("pointer_enter")
    controller.tick(0.04)
    assert animator.active is True

    animator.dispose()
    assert animator.disposed is True
    assert animator.active is False
    assert animator.phase is InteractionPhase.IDLE
    assert button.opacity == pytest.approx(1.0)

    button.emit("pointer_down")
    controller.tick(1.0)
    assert button.opacity == pytest.approx(1.0)


def test_interaction_animation_spec_validates_opacity_and_time() -> None:
    with pytest.raises(ValueError, match="hover_opacity"):
        InteractionAnimationSpec(hover_opacity=1.1)
    with pytest.raises(ValueError, match="pressed_opacity"):
        InteractionAnimationSpec(pressed_opacity=math.nan)
    with pytest.raises(ValueError, match="duration"):
        InteractionAnimationSpec(duration=-0.01)


def test_zero_duration_interactions_complete_synchronously() -> None:
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window())
    button = Button("Instant", bounds=Rect(0.0, 0.0, 120.0, 40.0))
    controller = AnimationController(app, window)
    animator = InteractionAnimator(
        controller,
        button,
        spec=InteractionAnimationSpec(duration=0.0, release_duration=0.0),
    )

    button.emit("pointer_enter")
    assert button.opacity == pytest.approx(0.96)
    assert controller.active_count == 0

    button.emit("pointer_down")
    assert button.opacity == pytest.approx(0.82)
    assert controller.active_count == 0

    button.emit("pointer_leave")
    assert button.opacity == pytest.approx(1.0)
    assert controller.active_count == 0
    assert animator.phase is InteractionPhase.IDLE
