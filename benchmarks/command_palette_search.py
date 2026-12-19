"""Measure query editing in a palette with a Workspace-style asset library."""

from statistics import median
from time import perf_counter

from swirui import CommandItem, CommandPalette
from swirui.rendering import Rect


def measure(asset_count: int) -> None:
    commands = (
        CommandItem("files", "Show project files"),
        *(CommandItem(i, f"Open asset {i:05d}", f"Ctrl+{i % 10}") for i in range(asset_count)),
    )
    queries = ("a", "as", "ass", "asse", "asset", "asset ", "asset 1", "asset 19", "asset 199",
               "asset 19", "ctrl+4", "show files", "missing", "")
    cold, edits = [], []
    for _ in range(9):
        palette = CommandPalette(commands, bounds=Rect(0, 0, 600, 368))
        start = perf_counter()
        palette.set_query("open")
        cold.append(perf_counter() - start)
        assert len(palette.filtered_items) == asset_count
        start = perf_counter()
        for query in queries:
            palette.set_query(query)
        edits.append(perf_counter() - start)
        assert palette.filtered_items == commands
        palette.set_query("files show")
        assert palette.active_item == commands[0] and len(palette.filtered_items) == 1

    print(f"{asset_count:,} assets: first query {median(cold) * 1_000:.3f} ms, "
          f"{len(queries)} edits {median(edits) * 1_000:.3f} ms (median of 9)")


if __name__ == "__main__":
    measure(50)
    measure(20_000)
