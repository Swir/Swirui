"""Keep Studio's keyboard focus and pane selectors in sync."""

from __future__ import annotations

from collections.abc import Hashable
from typing import TYPE_CHECKING

from .core import Component, Event
from .platforms import PlatformEvent

if TYPE_CHECKING:
    from .studio_suite import StudioSuite


class StudioFocus:
    """Coordinate the command palette, pane shortcuts and hierarchy of one Studio."""

    def __init__(self, studio: StudioSuite) -> None:
        self.studio = studio
        self._center = studio.workspace.active_center_key
        self._return_to: Component | None = None
        self._return_pane: Hashable | None = None

    def open_commands(self) -> None:
        studio = self.studio
        window = studio.mounted_window
        if not studio.command_dialog.is_open:
            self._return_to = window.focused_component if window else None
            self._return_pane = studio.workspace.active_center_key
            studio.palette.clear_query()
            studio.palette.visible = True
            studio.command_dialog.show()
        if window and window.can_focus(studio.palette):
            window.focus_component(studio.palette, preserve_selection=True, preserve_edit=True)

    def restore(self) -> None:
        """Resume the interrupted edit, or enter the pane chosen in the palette."""
        studio = self.studio
        window = studio.mounted_window
        target, pane = self._return_to, self._return_pane
        self._return_to = self._return_pane = None
        if not window:
            return
        if pane == studio.workspace.active_center_key and window.can_focus(target):
            window.focus_component(target)
        else:
            self._enter_pane()

    def connect_hierarchy(self) -> None:
        tree = self.studio.hierarchy
        tree.on("selection_changed", self._select_pane)
        tree.on("key_down", self._enter_selection)
        self._sync_tree()

    def _select_pane(self, _event: Event) -> None:
        studio = self.studio
        node = studio.hierarchy.selected_node
        if not node or studio.workspace.active_key == node.key:
            return
        for pane in studio.workspace.panes:
            if pane.key == node.key:
                if pane.dock == "center":
                    studio.activate(str(node.key))
                else:
                    studio.workspace.activate_pane(node.key)
                return

    def _enter_selection(self, event: Event) -> None:
        native = event.data.get("event")
        if (event.default_prevented or not isinstance(native, PlatformEvent)
                or native.key_code != 0x0D or native.ctrl or native.alt or native.meta):
            return
        node = self.studio.hierarchy.selected_node
        if node and node.key == self.studio.workspace.active_key:
            self._enter_pane()
            event.prevent_default()

    def _sync_tree(self) -> None:
        tree = self.studio.hierarchy
        active = self.studio.workspace.active_key
        for index, item in enumerate(tree.items):
            if item.key == active:
                # Do not scroll or expand a branch before its first layout.
                tree.select_index(index, ensure_visible=tree.visible and tree.bounds.height > 0)
                return

    def pane_changed(self) -> None:
        studio = self.studio
        studio._sync_navigation()
        self._sync_tree()
        previous, self._center = self._center, studio.workspace.active_center_key
        window = studio.mounted_window
        if not window or studio.command_dialog.is_open:
            return
        focused = window.focused_component
        active = studio.workspace.active_pane
        # A center-only dock can already have transferred focus to its first
        # tab stop, such as Copy theme. Prefer the project's editable field.
        if not window.can_focus(focused) or (
            previous != self._center and active is not None and focused is not None
            and active.content._contains_component(focused)
        ):
            self._enter_pane()

    def _enter_pane(self) -> None:
        studio = self.studio
        window = studio.mounted_window
        if not window:
            return
        workspace = studio.workspace
        active = workspace.active_pane
        if active and active.dock != "center" and window.can_focus(active.content):
            window.focus_component(active.content)
            return
        targets = {
            "dashboard": studio.dashboard.material_buttons[0],
            "preview": studio.preview.project,
            "code": studio.editor,
            "assets": studio.assets,
            "settings": studio.settings.accent_input,
        }
        target = targets.get(str(workspace.active_center_key))
        for control in (target, studio.command_button):
            if window.can_focus(control):
                window.focus_component(control, preserve_selection=True)
                return
