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
    picker = ColorPicker(
        bounds=root.bounds,
        value=Color.from_hex("#CA795DBF"),
        key="demo-color-picker",
    )
    picker.on(
        "color_changed",
        lambda event: print("Color:", event.data["hex_value"]),
    )
    root.add(title, picker)

    def resize(*_args: object) -> None:
        with state_transaction():
            root.bounds = Rect(0, 0, window.width, window.height)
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
