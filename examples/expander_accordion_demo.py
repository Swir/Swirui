"""Resize the window or switch sections to see the accordion reflow."""

from __future__ import annotations

from swirui import FUTURE_DARK, Accordion, App, Expander, Label, Panel, Window, mount
from swirui.rendering import Rect, Size


class FeatureGroups(Panel):
    """Place each description between its header and the next section."""

    def __init__(self) -> None:
        super().__init__(bounds=Rect(0, 0, 720, 460), theme=FUTURE_DARK)
        sections = (
            ("Visual Engine", "GPU effects, presentation and retained caches",
             "visual-engine", "graphics-content"),
            ("Input Runtime", "Focus routing, keyboard navigation and native input",
             "input-runtime", "runtime-content"),
            ("Native Packaging", "Maturin / PyO3 ABI3 native build pipeline",
             "native-packaging", "packaging-content"),
        )
        items = []
        for title, description, key, content_key in sections:
            caption = Label(description, key=content_key, bounds=Rect(0, 0, 0, 0))
            items.append(Expander(title, key=key, bounds=Rect(0, 0, 0, 44), content=caption))
        self.accordion = Accordion(
            *items,
            key="demo-accordion",
            require_one=True,
            accessible_name="SwirUI feature groups",
        )
        self.add(self.accordion)

    def prepare_layout(self, viewport: Rect) -> None:
        self._set_layout_bounds(viewport)
        width = max(0, min(620, viewport.width - 32))
        left = viewport.x + (viewport.width - width) / 2
        top = viewport.y + min(40, viewport.height / 12)
        for section in self.accordion.items:
            header = Rect(left, top, width, section.preferred_size.height)
            section._set_layout_bounds(header)
            top = header.bottom + 8
            caption = section.content
            if section.expanded and isinstance(caption, Label):
                caption_width = max(0, width - 24)
                height = caption.measure(Size(caption_width, viewport.height)).height
                caption._set_layout_bounds(Rect(left + 12, top, caption_width, height))
                top += height + 12


def main() -> None:
    app = App()
    window = app.add_window(Window(title="SwirUI feature groups", width=720, height=460))
    mount(window, FeatureGroups())
    app.run()


if __name__ == "__main__":
    main()
