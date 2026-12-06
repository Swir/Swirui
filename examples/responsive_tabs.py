"""A resizable palette notebook with live accent editing and retained tab pages."""

from swirui import (
    FUTURE_DARK,
    App,
    ColorPicker,
    Column,
    CrossAxisAlignment,
    Input,
    Insets,
    Label,
    Panel,
    SilkRibbon,
    TabItem,
    Tabs,
    TextArea,
    Window,
    mount,
    state_transaction,
)
from swirui.rendering import Color, Rect, WgpuRenderer


def build_demo() -> tuple[Window, Tabs]:
    window = Window(title="Palette notebook", width=520, height=370, min_width=320, min_height=350)
    unit = Rect(0, 0, 1, 1)
    accent = "#7EDAC0"
    root = Panel(bounds=unit, theme=FUTURE_DARK.with_accent(accent))
    title = Label("Palette notebook", bounds=unit, font_size=26)
    ribbon = SilkRibbon(bounds=unit)
    brand = Column(bounds=unit, spacing=8, padding=Insets.all(16),
                   cross_alignment=CrossAxisAlignment.STRETCH)
    brand.add(Label("Brand name", bounds=Rect(0, 0, 1, 24)),
              Input(value="Northline", bounds=Rect(0, 0, 1, 38), accessible_name="Brand name"))
    picker = ColorPicker(bounds=unit, show_alpha=False, value=Color.from_hex(accent))

    def update_accent(_event: object) -> None:
        root.theme = FUTURE_DARK.with_accent(picker.hex_value)

    picker.on("color_changed", update_accent)
    notes = Column(bounds=unit, spacing=8, padding=Insets.all(16),
                   cross_alignment=CrossAxisAlignment.STRETCH)
    notes.add(Label("Palette notes", bounds=Rect(0, 0, 1, 24)),
              TextArea(placeholder="Where will you use this accent?", bounds=Rect(0, 0, 1, 110),
                       accessible_name="Palette notes"),
              Label("Switch tabs with Ctrl+Page Up or Ctrl+Page Down.",
                    bounds=Rect(0, 0, 1, 32), font_size=12))
    tabs = Tabs((TabItem("brand", "Brand", brand),
                 TabItem("accent", "Accent color adjustments", picker),
                 TabItem("notes", "Notes", notes)),
                bounds=unit, selected_key="accent", key="notebook-tabs")
    root.add(ribbon, title, tabs)

    def resize(*_args: object) -> None:
        w, h = window.width, window.height
        with state_transaction():
            root.bounds = Rect(0, 0, w, h)
            title.bounds = Rect(20, 14, w - 40, 38)
            ribbon.bounds = Rect(w - 126, -14, 150, 84)
            tabs.bounds = Rect(16, 66, w - 32, h - 82)

    resize()
    window.on("resized", resize)
    mount(window, root)
    return window, tabs


def main() -> int:
    app = App("Palette notebook", renderer=WgpuRenderer())
    window, _ = build_demo()
    app.add_window(window)
    try:
        return app.run()
    finally:
        app.stop()


if __name__ == "__main__":
    raise SystemExit(main())
