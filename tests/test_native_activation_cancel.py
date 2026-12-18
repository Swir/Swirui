"""Losing native input must end the gesture without changing logical focus."""

import pytest

from swirui import (
    AnimationController,
    App,
    Button,
    DataGrid,
    DataGridColumn,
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
_BOUNDS = Rect(0, 0, 220, 100)


def _focus(window: Window, focused: bool) -> None:
    window._apply_platform_event(PlatformEvent(PlatformEventKind.FOCUS, _HANDLE, focused=focused))


def _key(window: Window, kind: PlatformEventKind, code: int) -> None:
    window._apply_platform_event(PlatformEvent(kind, _HANDLE, key_code=code))


@pytest.mark.parametrize("control_type,action", [(Button, "click"), (Switch, "changed")])
@pytest.mark.parametrize("interrupt", ["blur", "hide"])
def test_interrupted_space_cannot_activate_after_return(control_type, action, interrupt):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window())
    control = control_type("Preview", bounds=_BOUNDS)
    mount(window, control)
    animator = InteractionAnimator(AnimationController(app, window), control)
    actions = []
    control.on(action, actions.append)
    window.show()
    _focus(window, True)
    window.focus_component(control)
    _key(window, PlatformEventKind.KEY_DOWN, 0x20)
    _focus(window, True)
    assert control.pressed and animator.phase is InteractionPhase.PRESSED

    if interrupt == "blur":
        _focus(window, False)
        _focus(window, False)
        _focus(window, True)
    else:
        window.hide()
        window.show()
    assert window.focused_component is control
    assert not control.pressed and animator.phase is InteractionPhase.FOCUSED
    _key(window, PlatformEventKind.KEY_UP, 0x20)
    assert not actions

    for count, code in enumerate((0x0D, 0x20), 1):
        _key(window, PlatformEventKind.KEY_DOWN, code)
        _key(window, PlatformEventKind.KEY_UP, code)
        assert len(actions) == count


@pytest.mark.parametrize("interrupt", ["blur", "hide"])
def test_pointer_without_prior_hover_does_not_leave_the_button_animator_pressed(interrupt):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window())
    button = Button("Preview", bounds=_BOUNDS)
    mount(window, button)
    animator = InteractionAnimator(AnimationController(app, window), button)
    clicks = []
    button.on("click", clicks.append)
    window.show()
    _focus(window, True)
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_DOWN, _HANDLE, x=50, y=30, button=PointerButton.LEFT,
    ))
    assert button.pressed and animator.phase is InteractionPhase.PRESSED
    if interrupt == "blur":
        _focus(window, False)
        _focus(window, True)
    else:
        window.hide()
        window.show()
    assert animator.phase is InteractionPhase.FOCUSED and not button.pressed
    window._apply_platform_event(PlatformEvent(
        PlatformEventKind.POINTER_UP, _HANDLE, x=50, y=30, button=PointerButton.LEFT,
    ))
    assert not clicks


def test_native_blur_and_hide_preserve_the_current_grid_draft():
    window = Window()
    grid = DataGrid(
        [DataGridColumn("name", "Name")], [{"name": "Saved"}],
        editable_columns=("name",), bounds=_BOUNDS,
    )
    mount(window, grid)
    window.show()
    _focus(window, True)
    window.focus_component(grid)
    grid.begin_edit(0, "name")
    grid.set_edit_text("In progress")
    _focus(window, False)
    window.hide()
    window.show()
    _focus(window, True)
    assert window.focused_component is grid
    assert grid.editing_cell == (0, "name", "In progress")
    assert grid.rows[0]["name"] == "Saved"
