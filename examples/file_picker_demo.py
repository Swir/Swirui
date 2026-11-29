"""Interactive retained FilePicker and FolderPicker demo."""

from pathlib import Path

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    App,
    Button,
    ButtonVariant,
    FileFilter,
    FilePicker,
    FolderPicker,
    Label,
    Panel,
    Window,
    mount,
    state_transaction,
)
from swirui.rendering import Rect


def main() -> None:
    app = App("SwirUI File Pickers")
    window = app.add_window(
        Window(title="SwirUI File Pickers", width=960, height=460, min_width=660, min_height=340)
    )
    unit = Rect(0, 0, 1, 1)
    root = Panel(bounds=unit, key="file-picker-demo", theme=FUTURE_DARK)
    file_heading = Label("Open a file", bounds=unit, font_size=23)
    folder_heading = Label("Choose a folder", bounds=unit, font_size=23)
    appearance = Button("Light theme", bounds=unit, text_align="center",
                        variant=ButtonVariant.SECONDARY)
    files = FilePicker(
        bounds=unit,
        directory=Path.cwd(),
        filters=(
            FileFilter("Python", ("*.py",)),
            FileFilter("Documents", ("*.md", "*.txt", "*.json")),
        ),
        key="demo-files",
    )
    folders = FolderPicker(
        bounds=unit,
        directory=Path.cwd(),
        key="demo-folders",
    )
    files.on("selection_confirmed", lambda event: print("File:", event.data["path"]))
    folders.on("selection_confirmed", lambda event: print("Folder:", event.data["path"]))
    def switch_appearance() -> None:
        with state_transaction():
            root.theme = FUTURE_LIGHT if root.theme == FUTURE_DARK else FUTURE_DARK
            appearance.text = "Dark theme" if root.theme == FUTURE_LIGHT else "Light theme"

    def resize() -> None:
        width, height = window.width, window.height
        column = (width - 60) / 2
        right = 40 + column
        with state_transaction():
            root.bounds = Rect(0, 0, width, height)
            file_heading.bounds = Rect(20, 18, column, 34)
            folder_heading.bounds = Rect(right, 18, column - 122, 34)
            appearance.bounds = Rect(width - 134, 14, 114, 36)
            files.bounds = Rect(20, 64, column, height - 84)
            folders.bounds = Rect(right, 64, column, height - 84)

    appearance.on("click", lambda _: switch_appearance())
    window.on("resized", lambda _: resize())
    root.add(file_heading, files, folder_heading, folders, appearance)
    resize()
    mount(window, root)
    try:
        app.run()
    finally:
        app.stop()


if __name__ == "__main__":
    main()
