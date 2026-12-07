"""Timeline demo for retained professional SwirUI applications."""

import argparse

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    App,
    Panel,
    Timeline,
    TimelineItem,
    TimelineOrientation,
    Window,
    mount,
)
from swirui.core import state_transaction
from swirui.rendering import Rect


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theme", choices=("dark", "light"), default="dark")
    parser.add_argument("--accent", help="Accent color as an opaque hex RGB value.")
    parser.add_argument("--orientation", choices=tuple(TimelineOrientation), default="vertical")
    args = parser.parse_args()
    orientation = TimelineOrientation(args.orientation)
    horizontal = orientation is TimelineOrientation.HORIZONTAL
    theme = FUTURE_LIGHT if args.theme == "light" else FUTURE_DARK
    if args.accent:
        theme = theme.with_accent(args.accent)
    app = App("SwirUI Timeline")
    window = app.add_window(Window(title="SwirUI Professional Timeline", width=820, height=520))
    root = Panel(bounds=Rect(0, 0, window.width, window.height), theme=theme)
    timeline = Timeline(
        (
            TimelineItem("idea", "Idea", "09:00", "Define the user workflow."),
            TimelineItem("build", "Build", "10:30", "Implement the retained widget."),
            TimelineItem("verify", "Verify", "12:00", "Run Win32 + wgpu qualification."),
            TimelineItem("merge", "Merge", "14:00", "Integrate only after exact-head green."),
        ),
        bounds=Rect(0, 0, 0, 0),
        orientation=orientation,
        item_extent=134 if horizontal else 78,
        key="demo-timeline",
    )
    timeline.on(
        "selection_changed",
        lambda event: print("Selected:", event.data["item"].title),
    )
    timeline.on(
        "item_activated",
        lambda event: print("Activated:", event.data["item"].title),
    )

    def fit_timeline(*_args: object) -> None:
        width = min(620.0, max(0.0, window.width - 48.0))
        height = min(96.0 if horizontal else 330.0, max(0.0, window.height - 48.0))
        with state_transaction():
            root.bounds = Rect(0, 0, window.width, window.height)
            timeline.bounds = Rect(
                (window.width - width) / 2, (window.height - height) / 2, width, height
            )

    fit_timeline()
    window.on("resized", fit_timeline)
    root.add(timeline)
    mount(window, root)
    app.run()


if __name__ == "__main__":
    main()
