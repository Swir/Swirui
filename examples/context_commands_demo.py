"""ContextMenu and CommandPalette demo for the retained SwirUI command layer."""

from swirui import App, Button, CommandItem, CommandPalette, Component, ContextMenu, Window, mount
from swirui.core import Event
from swirui.rendering import Rect


def main() -> None:
    commands = (
        CommandItem("open", "Open workspace", "Ctrl+O"),
        CommandItem("save", "Save document", "Ctrl+S"),
        CommandItem("grid", "Toggle Grid", "Ctrl+G"),
        CommandItem("export", "Export image", "Ctrl+E"),
    )

    app = App("SwirUI Context Commands")
    palette_window = app.add_window(
        Window(title="SwirUI Command Palette", width=760, height=420)
    )
    context_window = app.add_window(
        Window(title="SwirUI Context Menu", width=560, height=320)
    )

    palette = CommandPalette(
        commands,
        bounds=Rect(120.0, 70.0, 500.0, 260.0),
        key="demo-palette",
        dismiss_on_invoke=False,
    )
    menu = ContextMenu(
        commands,
        bounds=Rect(80.0, 64.0, 280.0, 76.0),
        key="demo-context",
        dismiss_on_invoke=False,
    )

    palette.on("command_invoked", lambda event: print("Palette:", event.data["key"]))
    menu.on("command_invoked", lambda event: print("Context menu:", event.data["key"]))

    palette_button = Button(
        "Open command palette", bounds=Rect(120, 18, 220, 38), key="show-palette"
    )
    menu_button = Button("Open context menu", bounds=Rect(80, 14, 200, 38), key="show-menu")

    def show_palette(_event: Event) -> None:
        palette.visible = True
        palette_window.focus_component(palette)

    def show_menu(_event: Event) -> None:
        menu.open_at(menu.bounds.x, menu.bounds.y)
        context_window.focus_component(menu)

    def focus_palette_button(_event: Event) -> None:
        palette_window.focus_component(palette_button, preserve_selection=True)

    palette_button.on("click", show_palette)
    menu_button.on("click", show_menu)
    palette.on("dismissed", focus_palette_button)
    menu.on("dismissed", lambda _: context_window.focus_component(menu_button))
    mount(palette_window, Component().add(palette_button, palette))
    mount(context_window, Component().add(menu_button, menu))
    palette_window.focus_component(palette)
    context_window.focus_component(menu)
    app.run()


if __name__ == "__main__":
    main()
