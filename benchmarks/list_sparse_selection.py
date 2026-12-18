"""Time sparse and dense selection in the Workspace asset list."""

from __future__ import annotations

from pathlib import Path
from runpy import run_path
from statistics import median
from timeit import repeat

from swirui import ListItem, ListView, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton


def measure(view: ListView, *, pairs: int) -> None:
    size = len(view.items)
    middle = size // 2
    view.select_indices((0, size - 1), ensure_visible=False)

    def toggle_pair() -> None:
        view.select_index(middle, toggle=True, ensure_visible=False)
        view.select_index(middle, toggle=True, ensure_visible=False)

    toggle_pair()
    sparse = median(repeat(toggle_pair, number=pairs, repeat=7)) / (pairs * 2)
    assert view.selected_indices == (0, size - 1)

    def select_all_and_clear() -> None:
        view.select_all()
        view.clear_selection()

    dense = median(repeat(select_all_and_clear, number=3, repeat=7)) / 3
    print(f"{size:,} rows: {sparse * 1000:.4f} ms per sparse toggle, "
          f"{dense * 1000:.3f} ms to select all and clear")


def measure_routed_clicks(view: ListView, window: Window) -> None:
    last = len(view.items) - 1
    middle = len(view.items) // 2
    view.select_indices((0, last), ensure_visible=False)
    view.scroll_to_index(middle)
    window.focus_component(view)
    row = next(node.bounds for node in view.build_scene_node().walk()
               if node.key == f"{view.key}:row:{middle}")
    handle = NativeWindowHandle(1)
    events = tuple(
        PlatformEvent(kind, handle, x=row.x + 80, y=row.y + row.height / 2,
                      button=PointerButton.LEFT, ctrl=True)
        for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP)
    )

    def click() -> None:
        for event in events:
            window._apply_platform_event(event)

    click()
    with_middle = view.selected_indices
    click()
    assert with_middle == (0, middle, last)
    assert view.selected_indices == (0, last)
    elapsed = median(repeat(click, number=30, repeat=7)) / 30
    print(f"Mounted Workspace: {elapsed * 1000:.4f} ms per routed Ctrl+click")


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    workspace = run_path(str(root / "examples/workspace_gallery.py"))["Workspace"]()
    view = workspace.assets
    window = Window(width=1280, height=840)
    runtime = mount(window, workspace)
    try:
        workspace.sidebar.select_key("assets")
        measure_routed_clicks(view, window)
    finally:
        runtime.unmount()
    measure(view, pairs=50)
    view.set_items(tuple(ListItem(i, f"Asset {i}") for i in range(100_000)))
    measure(view, pairs=10)


if __name__ == "__main__":
    main()
