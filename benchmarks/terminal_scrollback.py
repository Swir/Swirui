"""Terminal scrollback virtualization benchmark and regression guard."""

from __future__ import annotations

from statistics import median
from time import perf_counter

from swirui import Terminal
from swirui.rendering.geometry import Rect
from swirui.rendering.scene import SceneNodeKind

LINES = 5_000
FRAMES = 250


def measure_output_writes(terminal: Terminal) -> None:
    long_line = "0123456789abcdef" * 4096
    build_log = "".join(
        f"[{index:04d}] \x1b[32mcompleted\x1b[0m dashboard/controls/toolbar/status_indicator.py\r\n"
        for index in range(1000)
    )
    for name, payload in (("64 KiB line", long_line), ("1,000 ANSI lines", build_log)):
        samples = []
        for _ in range(10):
            terminal.clear_buffer()
            start = perf_counter()
            terminal.write(payload)
            samples.append(1000 * (perf_counter() - start))
        print(f"Terminal.write, {name}: {median(samples[1:]):.3f} ms (median of 9)")


def main() -> None:
    terminal = Terminal(
        bounds=Rect(0.0, 0.0, 960.0, 420.0),
        max_lines=LINES,
        font_size=13.0,
    )
    measure_output_writes(terminal)
    terminal.clear_buffer()
    for index in range(LINES):
        terminal.writeln(f"[{index:05d}] retained terminal benchmark payload")

    start = perf_counter()
    max_text_nodes = 0
    for _ in range(FRAMES):
        scene = terminal.build_scene_node()
        text_nodes = sum(1 for node in scene.walk() if node.kind is SceneNodeKind.TEXT)
        max_text_nodes = max(max_text_nodes, text_nodes)
    elapsed = perf_counter() - start

    # Rendering work must track viewport rows, never the entire scrollback.
    if max_text_nodes > 32:
        raise RuntimeError(
            f"Terminal virtualization regression: {max_text_nodes} text nodes for one frame."
        )

    print(
        f"Terminal scrollback: {LINES} lines, {FRAMES} scene builds, "
        f"{elapsed * 1000.0 / FRAMES:.3f} ms/frame, max_text_nodes={max_text_nodes}"
    )


if __name__ == "__main__":
    main()
