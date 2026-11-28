"""Resize a native settings form to see selection rows fit their captions."""

from swirui import (
    FUTURE_DARK,
    App,
    Checkbox,
    Column,
    CrossAxisAlignment,
    Label,
    Panel,
    SilkRibbon,
    SurfaceStyle,
    Switch,
    ThemeSurface,
    Window,
    mount,
    state_transaction,
)
from swirui.rendering import Rect


def main() -> int:
    app = App("SwirUI export preferences")
    window = app.add_window(Window(title="Export preferences", width=592, height=380,
                                   min_width=320, min_height=380))
    root = Panel(bounds=Rect(0, 0, 592, 380), theme=FUTURE_DARK.with_accent("#F5BA90"))
    ribbon = SilkRibbon(bounds=Rect(0, 0, 180, 90))
    title = Label("Export preferences", bounds=Rect(24, 20, 270, 42), font_size=27)
    card = ThemeSurface(bounds=root.bounds, style=SurfaceStyle(kind="glass", tint_opacity=.92))
    form = Column(key="options", bounds=root.bounds, spacing=12,
                  cross_alignment=CrossAxisAlignment.STRETCH)
    row = Rect(0, 0, 0, 30)
    form.add(
        Label("Image metadata", bounds=Rect(0, 0, 0, 26), font_size=19),
        Checkbox("Embed the document’s color profile in exported images",
                 key="profile", bounds=row, auto_height=True, checked=True),
        Checkbox("Include copyright and contact information in the image metadata",
                 key="copyright", bounds=row, auto_height=True),
        Label("After export", bounds=Rect(0, 0, 0, 26), font_size=19),
        Switch("Open the destination folder when the export finishes",
               key="folder", bounds=row, auto_height=True, checked=True),
    )
    card.add(form)
    root.add(ribbon, title, card)

    def resize(*_args: object) -> None:
        w, h = window.width, window.height
        ribbon_width = min(172, max(0, w - 260))
        with state_transaction():
            root.bounds = Rect(0, 0, w, h)
            ribbon.bounds = Rect(w - ribbon_width + 8, -12, ribbon_width, 110)
            card.bounds = Rect(16, 76, w - 32, h - 92)
            form.bounds = Rect(36, 94, w - 72, h - 128)

    resize()
    window.on("resized", resize)
    mount(window, root)
    try:
        return app.run()
    finally:
        app.stop()


if __name__ == "__main__":
    raise SystemExit(main())
