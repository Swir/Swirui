"""Launch a retained cartesian chart with wheel zoom and point selection."""

from swirui import App, ChartPoint, ChartSeries, LineChart, Window, mount
from swirui.rendering import Rect


class ViewportLineChart(LineChart):
    def prepare_layout(self, viewport: Rect) -> None:
        margin = 24.0
        self._set_layout_bounds(
            Rect(
                viewport.x + margin,
                viewport.y + margin,
                max(0.0, viewport.width - 2 * margin),
                max(0.0, viewport.height - 2 * margin),
            )
        )


def build_demo(window: Window) -> LineChart:
    values = (12.0, 19.0, 14.0, 27.0, 31.0, 26.0, 36.0, 29.0, 42.0, 38.0)
    chart = ViewportLineChart(
        (
            ChartSeries(
                "downloads",
                "Downloads",
                tuple(
                    ChartPoint(index, f"P{index + 1}", value)
                    for index, value in enumerate(values)
                ),
            ),
        ),
        bounds=Rect(0.0, 0.0, 1.0, 1.0),
        key="interactive-demo",
        title="Interactive package activity",
    )

    chart.on(
        "selection_changed",
        lambda event: print("selection:", event.data.get("selection")),
    )
    chart.on(
        "zoom_changed",
        lambda event: print("viewport:", event.data.get("viewport")),
    )

    mount(window, chart)
    return chart


def main() -> None:
    app = App("SwirUI Interactive Charts")
    window = app.add_window(
        Window(title="Wheel zoom · click select · +/- zoom · 0 reset", width=840, height=460)
    )
    build_demo(window)
    app.start()
    app.run()


if __name__ == "__main__":
    main()
