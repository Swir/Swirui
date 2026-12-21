"""A round trip to a slider tick must also restore the unticked source values."""

import runpy
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import FUTURE_DARK, FUTURE_LIGHT, App, SurfaceStyle, ThemePackage
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import NullRenderer

EXAMPLE = Path(__file__).parents[1] / "examples" / "aurora_theme_editor.py"


@pytest.fixture
def open_editor():
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    cls = runpy.run_path(str(EXAMPLE))["Aurora"]

    def open_package(dark, light):
        def theme(base, tint):
            style = SurfaceStyle(kind="glass", tint_opacity=tint, border_width=0.375)
            return replace(base, surface_style=style)

        themes = {"dark": theme(FUTURE_DARK, dark), "light": theme(FUTURE_LIGHT, light)}
        source = ThemePackage.loads(ThemePackage("Mgła", themes, "dark").dumps())
        editor = cls(app, app.renderer, source, artwork=Mock(width=900, height=800))
        app.start()
        return editor

    try:
        yield open_package
    finally:
        app.stop()


def pointer(editor, slider, kind, value):
    window = editor.window
    bounds = slider.bounds
    ratio = (value - slider.minimum) / (slider.maximum - slider.minimum)
    x = bounds.x + slider.thumb_size / 2 + ratio * (bounds.width - slider.thumb_size)
    window._apply_platform_event(
        PlatformEvent(
            kind,
            window.native_handle,
            x=x * window.scale,
            y=(bounds.y + bounds.height / 2) * window.scale,
            button=PointerButton.LEFT,
        )
    )
    assert slider.value == value


@pytest.mark.parametrize(
    "dark,light,separate",
    [
        (0.827, 0.61, True),  # Imported value between ticks.
        (0.83, 0.61, False),  # The inactive variant has a different starting value.
        (0.29, 0.29, False),  # 0.29 * 100 is just below 29 in binary floating point.
    ],
)
def test_returning_to_start_restores_both_variants_precision_and_redo(
    open_editor, dark, light, separate
):
    editor = open_editor(dark, light)
    editor.separate.checked = separate
    editor.motion.toggle()
    future = editor.package()
    editor.undo_button.emit("click")
    _, label, slider, _ = editor.sliders[2]
    start, text = slider.value, label.text
    pointer(editor, slider, PlatformEventKind.POINTER_DOWN, start)
    pointer(editor, slider, PlatformEventKind.POINTER_MOVE, start - 10)
    assert editor.package() != editor.source
    scenes = []
    editor.window.on(
        "scene_changed",
        lambda _: scenes.append((editor.card.theme, label.text, slider.accessible_value_text)),
    )
    pointer(editor, slider, PlatformEventKind.POINTER_UP, start)
    assert scenes == [(editor.source.default, text, text)]
    assert ThemePackage.loads(editor.package().dumps()) == editor.source
    assert not editor.undo_button.enabled and editor.redo_button.enabled
    editor.redo_button.emit("click")
    assert editor.package() == future


@pytest.mark.parametrize("finish", ["release", "cancel"])
def test_continued_drag_commits_only_last_tick_then_keyboard_starts_a_new_edit(open_editor, finish):
    editor = open_editor(0.827, 0.61)
    editor.lighting_button.emit("click")
    _, label, slider, _ = editor.light_rows["border_width"]
    start, text = slider.value, label.text
    pointer(editor, slider, PlatformEventKind.POINTER_DOWN, start)
    pointer(editor, slider, PlatformEventKind.POINTER_MOVE, 3)
    pointer(editor, slider, PlatformEventKind.POINTER_MOVE, start)
    assert label.text == slider.accessible_value_text == text
    assert editor.package() == editor.source
    pointer(editor, slider, PlatformEventKind.POINTER_MOVE, 1.25)
    if finish == "cancel":
        editor.window.release_pointer_capture()
    else:
        pointer(editor, slider, PlatformEventKind.POINTER_UP, 1.25)
    after = editor.package()
    assert after.default.surface_style.border_width == 1.25
    assert after.themes["light"] == editor.source.themes["light"]
    editor.window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, editor.window.native_handle, key_code=0x27)
    )
    assert editor.package().default.surface_style.border_width == 1.5
    editor.undo_button.emit("click")
    assert editor.package() == after
    editor.undo_button.emit("click")
    assert editor.package() == editor.source and not editor.undo_button.enabled


@pytest.mark.parametrize("edited", [False, True])
def test_switching_variant_finishes_drag_without_editing_new_variant(open_editor, edited):
    editor = open_editor(0.827, 0.61)
    slider = editor.tint
    window = editor.window
    initial = editor.package()
    # Keep a redo entry to catch a spurious history record for a no-op drag.
    editor.motion.toggle()
    editor.undo_button.emit("click")
    assert editor.redo_button.enabled
    pointer(editor, slider, PlatformEventKind.POINTER_DOWN, slider.value)
    if edited:
        pointer(editor, slider, PlatformEventKind.POINTER_MOVE, 70)
    dark = editor.package().themes["dark"]
    editor.light.checked = True
    assert window.pointer_capture_component is None
    assert editor.drag_start is None
    assert slider.value == 61
    # A late move/up from the old gesture must not touch the newly loaded value.
    bounds = slider.bounds
    for kind in (PlatformEventKind.POINTER_MOVE, PlatformEventKind.POINTER_UP):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=bounds.right * window.scale,
            y=(bounds.y + bounds.height / 2) * window.scale, button=PointerButton.LEFT,
        ))
    assert editor.package().themes == {**initial.themes, "dark": dark}
    assert editor.undo_button.enabled is edited
    assert editor.redo_button.enabled is not edited
    # The next gesture edits just the light design, with its own undo entry.
    pointer(editor, slider, PlatformEventKind.POINTER_DOWN, 61)
    pointer(editor, slider, PlatformEventKind.POINTER_UP, 55)
    assert editor.package().default.surface_style.tint_opacity == 0.55
    assert editor.package().themes["dark"] == dark
    editor.undo_button.emit("click")
    assert editor.light.checked and slider.value == 61
    if edited:
        editor.undo_button.emit("click")
        assert editor.package() == initial


@pytest.mark.parametrize("light", [False, True])
def test_reset_during_drag_preserves_separate_undo_steps(open_editor, light):
    editor = open_editor(0.827, 0.61)
    initial = editor.package()
    editor.light.checked = light
    slider = editor.tint
    window = editor.window
    before = editor.package()
    pointer(editor, slider, PlatformEventKind.POINTER_DOWN, slider.value)
    pointer(editor, slider, PlatformEventKind.POINTER_MOVE, 70)
    dragged = editor.package()
    assert window.pointer_capture_component is slider
    editor.reset.emit("click")
    assert window.pointer_capture_component is None and editor.drag_start is None
    assert editor.package() == initial
    bounds = slider.bounds
    for kind in (PlatformEventKind.POINTER_MOVE, PlatformEventKind.POINTER_UP):
        window._apply_platform_event(
            PlatformEvent(
                kind, window.native_handle, x=bounds.right * window.scale,
                y=(bounds.y + bounds.height / 2) * window.scale, button=PointerButton.LEFT,
            )
        )
    assert editor.package() == initial
    editor.undo_button.emit("click")
    assert editor.package() == dragged
    editor.undo_button.emit("click")
    assert editor.package() == before
    editor.redo_button.emit("click")
    assert editor.package() == dragged
    editor.redo_button.emit("click")
    assert editor.package() == initial
