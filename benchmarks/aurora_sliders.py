"""Measure CPU scene work for Aurora tint edits, without decoding art or using a GPU."""

import runpy
from contextlib import ExitStack
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import Mock, patch

from swirui import AnimationController, App, SurfaceInteraction
from swirui.platforms import NullPlatformBackend

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "aurora_theme_editor.py"
VALUES = (*range(50, 101), *range(99, 50, -1))


def main():
    app = App(platform_backend=NullPlatformBackend())
    with ExitStack() as resources:
        resources.callback(app.stop)
        with patch("swirui.media.decode_image", return_value=Mock(width=900, height=800)):
            editor = runpy.run_path(str(EXAMPLE))["Aurora"](app, app.renderer)
        clock = AnimationController(app, editor.window)
        resources.callback(clock.dispose)
        interaction = SurfaceInteraction(clock, editor.card, tilt_degrees=12)
        resources.callback(interaction.dispose)
        app.start()
        counts = []
        editor.window.on("scene_changed", lambda _: counts.append(editor.tint.value))
        samples = []
        for run in range(6):
            counts.clear()
            start = perf_counter()
            for value in VALUES:
                editor.tint.value = value
            elapsed = perf_counter() - start
            if run:
                samples.append(elapsed * 1000 / len(VALUES))
            assert tuple(counts) == VALUES
            assert editor.card.theme.surface_style.tint_opacity == VALUES[-1] / 100
        print(f"{len(counts)} scenes for {len(VALUES)} edits, median {median(samples):.3f} ms/edit")


if __name__ == "__main__":
    main()
