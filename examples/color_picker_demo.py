"""Resize the ink inspector and edit hue, saturation, brightness and opacity."""

from swirui import FUTURE_DARK, App, ColorPicker, Label, Panel, Window, mount, state_transaction
from swirui.rendering import Color, Rect, WgpuRenderer


def main() -> None:
    app = App("SwirUI Color Picker", renderer=WgpuRenderer())
    window = app.add_window(Window(title="Ink inspector", width=520, height=352,
                                   min_width=340, min_height=240))
    root = Panel(bounds=Rect(0, 0, 520, 352), key="color-picker-demo",
                 theme=FUTURE_DARK.with_accent("#E4A888"))
    title = Label("Ink color", bounds=Rect(24, 12, 240, 38), font_size=26)
    shortcuts = Label("Ctrl+C  Copy    Ctrl+V  Paste", bounds=Rect(0, 0, 160, 24),
                      font_size=12, color=FUTURE_DARK.text_color("muted"))
    picker = ColorPicker(
        bounds=root.bounds,
        value=Color.from_hex("#CA795DBF"),
        key="demo-color-picker",
    )
    picker.on(
        "color_changed",
        lambda event: print("Color:", event.data["hex_value"]),
    )
    root.add(title, shortcuts, picker)

    def resize(*_args: object) -> None:
        with state_transaction():
            root.bounds = Rect(0, 0, window.width, window.height)
            shortcuts.bounds = Rect(window.width - 178, 22, 162, 24)
            picker.bounds = Rect(16, 54, window.width - 32, window.height - 70)

    resize()
    window.on("resized", resize)
    mount(window, root)
    try:
        app.run()
    finally:
        app.stop()


if __name__ == "__main__":
    main()
