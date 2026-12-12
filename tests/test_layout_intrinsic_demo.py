"""Exercise the intrinsic-sizing example's command-line measurement entry point."""

import runpy
from pathlib import Path

from swirui.rendering import Size


def test_intrinsic_sizing_demo_reports_logical_measurement(capsys):
    script = Path(__file__).resolve().parents[1] / "examples/layout_intrinsic_sizing_demo.py"
    demo = runpy.run_path(str(script), run_name="__main__")
    window, root, runtime = demo["window"], demo["root"], demo["runtime"]
    expected = root.measure(Size(window.width, window.height))
    assert runtime.generation >= 1
    assert window.scene is not None
    assert capsys.readouterr().out.splitlines() == [
        f"Scene generation: {runtime.generation}",
        f"Measured root: {expected}",
    ]
