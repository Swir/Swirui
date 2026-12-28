"""Keyboard-only navigation and focus restoration in the installed Studio shell."""

import pytest

from swirui import App, Window, mount
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind
from swirui.rendering import NullRenderer
from swirui.studio_suite import StudioSuite


@pytest.fixture
def shell():
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=1024, height=720))
    studio = StudioSuite()
    studio.resize_to(window.width, window.height)
    mount(window, studio)
    with app:
        studio.activate("preview")
        yield window, studio


def _press(window, code, *, ctrl=False):
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        window._apply_platform_event(
            PlatformEvent(kind, window.native_handle, key_code=code, ctrl=ctrl)
        )


@pytest.mark.parametrize("exit_key", ["escape", "toggle", "theme", "backdrop"])
def test_commands_preserve_an_interrupted_selection(shell, exit_key):
    window, studio = shell
    field = studio.preview.project
    window.focus_component(field)
    field.value = "Draft project"
    field.select(8, 1)
    _press(window, 0x4B, ctrl=True)
    assert window.focused_component is studio.palette and studio.command_dialog.is_open
    _press(window, 0x35, ctrl=True)
    assert studio.workspace.active_center_key == "preview"
    if exit_key == "theme":
        studio.palette.activate_key("theme")
        assert studio.light
    elif exit_key == "backdrop":
        studio.command_dialog.dismiss(reason="backdrop")
    elif exit_key == "toggle":
        _press(window, 0x4B, ctrl=True)
    else:
        _press(window, 0x1B)
    assert not studio.command_dialog.is_open and window.focused_component is field
    assert field.selected_text == "raft pr" and field.caret_index == 1


def test_commands_enter_new_pane_and_skip_unavailable_origin(shell):
    window, studio = shell
    window.focus_component(studio.command_button)
    studio.open_commands()
    studio.palette.activate_key("code")
    assert window.focused_component is studio.editor
    studio.activate("settings")
    window.focus_component(studio.settings.apply_accent_button)
    studio.open_commands()
    studio.settings.apply_accent_button.enabled = False
    _press(window, 0x1B)
    assert window.focused_component is studio.settings.accent_input


def test_pane_shortcuts_restore_visible_focus_and_update_selection(shell):
    window, studio = shell
    window.focus_component(studio.preview.project)
    for number, target in (
        (5, studio.settings.accent_input),
        (3, studio.editor),
        (4, studio.assets),
        (1, studio.dashboard.material_buttons[0]),
        (2, studio.preview.project),
    ):
        _press(window, ord(str(number)), ctrl=True)
        assert window.can_focus(target) and window.focused_component is target
        assert studio.hierarchy.selected_node.key == studio.workspace.active_center_key


def test_dock_and_tree_selection_update_navigation_without_stealing_focus(shell):
    window, studio = shell
    workspace = studio.workspace
    window.focus_component(workspace)
    _press(window, 0x27)  # Right from Preview to Code.
    assert window.focused_component is workspace and workspace.active_center_key == "code"
    assert studio.active.text == "CODE" and studio.code_button.variant.value == "primary"
    tree = studio.hierarchy
    assert tree.selected_node.key == "code"
    window.focus_component(tree)
    _press(window, 0x28)  # Down to Assets.
    assert window.focused_component is tree and workspace.active_center_key == "assets"
    assert studio.assets_button.variant.value == "primary"
    _press(window, 0x0D)
    assert window.focused_component is studio.assets
    window.focus_component(tree)
    _press(window, 0x23)  # End to Console.
    assert workspace.active_key == "console" and workspace.active_center_key == "assets"
    assert studio.assets_button.variant.value == "primary"
    _press(window, 0x0D)
    assert window.focused_component is studio.terminal
    tree.collapse("root")
    studio.activate("code")
    assert "root" not in tree.expanded_keys and studio.active.text == "CODE"
