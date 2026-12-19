"""Interrupted pointer gestures must leave controls ready for the next activation."""

import pytest

from swirui import (
    AnimationController,
    App,
    Button,
    Component,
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

_HANDLE = NativeWindowHandle(1)


def _pointer(window, kind, *, x=40, button=PointerButton.LEFT):
    window._apply_platform_event(PlatformEvent(kind, _HANDLE, x=x, y=20, button=button))


@pytest.fixture(params=[(Button, "click"), (Switch, "changed")])
def panel(request):
    control_type, action = request.param
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window())
    control = control_type("Preview", bounds=Rect(10, 10, 200, 40))
    root = Component("panel").add(control)
    mount(window, root)
    animator = InteractionAnimator(AnimationController(app, window), control)
    actions = []
    control.on(action, actions.append)
    return window, root, control, animator, actions


@pytest.mark.parametrize("interrupt", ["move", "release", "exit", "capture", "stop"])
def test_interrupted_press_without_prior_hover_allows_fresh_space(panel, interrupt):
    window, root, control, animator, actions = panel
    _pointer(window, PlatformEventKind.POINTER_DOWN)
    assert control.pressed and animator.phase is InteractionPhase.PRESSED
    if interrupt == "move":
        _pointer(window, PlatformEventKind.POINTER_MOVE, x=300)
        assert not control.pressed
        _pointer(window, PlatformEventKind.POINTER_UP, x=300)
    elif interrupt == "release":
        _pointer(window, PlatformEventKind.POINTER_UP, x=300)
    elif interrupt == "exit":
        window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_EXIT, _HANDLE))
    elif interrupt == "capture":
        window.capture_pointer(root)
        _pointer(window, PlatformEventKind.POINTER_UP)
        assert window.pointer_capture_component is None
    else:
        root.on("pointer_up", lambda event: event.stop_propagation(), capture=True)
        _pointer(window, PlatformEventKind.POINTER_UP)

    assert not control.pressed and animator.phase is InteractionPhase.FOCUSED
    assert not actions and window.focused_component is control
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, _HANDLE, key_code=0x20))
    _pointer(window, PlatformEventKind.POINTER_UP, x=300)
    assert control.pressed and not actions
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_UP, _HANDLE, key_code=0x20))
    assert not control.pressed and len(actions) == 1


@pytest.mark.parametrize("cancel_on", ["pointer_down", "pointer_up"])
def test_parent_can_prevent_pointer_activation_without_swallowing_later_clicks(panel, cancel_on):
    window, root, control, animator, actions = panel
    unsubscribe = root.on(cancel_on, lambda event: event.prevent_default(), capture=True)
    _pointer(window, PlatformEventKind.POINTER_DOWN)
    assert control.pressed is (cancel_on == "pointer_up")
    _pointer(window, PlatformEventKind.POINTER_UP)
    assert not actions and not control.pressed and animator.phase is InteractionPhase.FOCUSED
    if isinstance(control, Switch):
        assert not control.checked

    unsubscribe()
    _pointer(window, PlatformEventKind.POINTER_DOWN)
    _pointer(window, PlatformEventKind.POINTER_UP, button=PointerButton.RIGHT)
    assert control.pressed and not actions
    _pointer(window, PlatformEventKind.POINTER_UP)
    assert not control.pressed and len(actions) == 1


def test_stopped_release_preserves_hover_and_unmount_disarms_mouse_only_control(panel):
    window, root, control, animator, actions = panel
    control.focusable = False
    _pointer(window, PlatformEventKind.POINTER_MOVE)
    _pointer(window, PlatformEventKind.POINTER_DOWN)
    assert control.pressed and window.focused_component is None
    unsubscribe = root.on("pointer_up", lambda event: event.stop_propagation(), capture=True)
    _pointer(window, PlatformEventKind.POINTER_UP)
    assert not control.pressed and animator.phase is InteractionPhase.HOVERED
    assert control.hovered and not actions

    unsubscribe()
    _pointer(window, PlatformEventKind.POINTER_DOWN)
    root.remove(control)
    root.add(control)
    _pointer(window, PlatformEventKind.POINTER_UP)
    assert not control.pressed and not actions


@pytest.mark.parametrize("flag", ["visible", "enabled"])
def test_mouse_only_press_expires_when_parent_is_unavailable(panel, flag):
    window, root, control, _, actions = panel
    control.focusable = False
    _pointer(window, PlatformEventKind.POINTER_DOWN)
    assert control.pressed and window.focused_component is None
    setattr(root, flag, False)
    setattr(root, flag, True)
    _pointer(window, PlatformEventKind.POINTER_UP)
    assert not control.pressed and not actions


@pytest.mark.parametrize("interrupt", ["capture", "unmount"])
def test_interrupted_key_release_disarms_only_the_matching_key(panel, interrupt):
    window, root, control, animator, actions = panel

    def key(kind, code):
        window._apply_platform_event(PlatformEvent(kind, _HANDLE, key_code=code))

    window.focus_component(control)
    _pointer(window, PlatformEventKind.POINTER_MOVE)
    key(PlatformEventKind.KEY_DOWN, 0x20)
    off = root.on("key_up", lambda event: event.stop_propagation(), capture=True)
    key(PlatformEventKind.KEY_UP, 0x0D)
    assert control.pressed and not actions
    if interrupt == "unmount":
        root.remove(control)
        root.add(control)
        off()
    key(PlatformEventKind.KEY_UP, 0x20)
    assert not control.pressed and not actions
    if interrupt == "capture":
        assert control.hovered and animator.phase is InteractionPhase.HOVERED
        off()
    window.focus_component(control)
    key(PlatformEventKind.KEY_DOWN, 0x20)
    key(PlatformEventKind.KEY_UP, 0x20)
    assert not control.pressed and len(actions) == 1
