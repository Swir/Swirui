"""Measure selecting recent events by key in a mounted timeline with a long history."""

from __future__ import annotations

from statistics import median
from time import perf_counter_ns

from swirui import Timeline, TimelineItem, Window, mount
from swirui.rendering import Rect


def main() -> None:
    items = tuple(TimelineItem(i, f"Event {i}", "12:00") for i in range(50_000))
    timeline = Timeline(items, bounds=Rect(24, 24, 440, 160))
    window = Window(width=488, height=208)
    mount(window, timeline)
    keys = (items[-2].key, items[-1].key) * 16
    samples = []
    for batch in range(10):
        start = perf_counter_ns()
        for key in keys:
            timeline.select_key(key)
        elapsed = perf_counter_ns() - start
        if batch:
            samples.append(elapsed / len(keys) / 1_000_000)
    assert timeline.selected_key == keys[-1]
    print(f"{len(items):,} events, median select_key: {median(samples):.3f} ms")


if __name__ == "__main__":
    main()
