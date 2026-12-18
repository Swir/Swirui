"""Exercise the light studio and its editor handoff on the null backend."""

import importlib
import runpy
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import SurfaceInteraction, ThemePackage, Window
from swirui.platforms import NullPlatformBackend
from swirui.rendering import NullRenderer, Point

EXAMPLES = Path(__file__).parents[1] / "examples"


@pytest.fixture
def studio(monkeypatch):
    monkeypatch.syspath_prepend(str(EXAMPLES))
    # Both examples import the native decoder directly. Patch the cached editor too.
    editor = importlib.import_module("aurora_theme_editor")

    def artwork(_data, *, width, height):
        return Mock(width=width, height=height)

    monkeypatch.setattr(editor, "decode_image", artwork)
    monkeypatch.setattr("swirui.media.decode_image", artwork)
    cls = runpy.run_path(str(EXAMPLES / "aurora_light_studio.py"))["Studio"]
    app = cls(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    try:
        app.start()
        yield app
    finally:
        app.stop()


@pytest.mark.parametrize("size", [(650, 380), (1110, 706)])
def test_cards_fit_the_preview_and_keep_separate_edit_targets(studio, size):
    studio.window.resize(*size)
    preview = studio.preview.bounds
    assert studio.title.bounds.right < studio.same.bounds.x
    assert studio.same.bounds.right < studio.light.bounds.x
    assert studio.light.bounds.bottom < studio.cards[0].surface.bounds.y
    assert preview.bottom <= studio.note.bounds.y < studio.note.bounds.bottom <= size[1]
    assert len(studio.cards) == 3
    previous = preview.x
    for card in studio.cards:
        face = card.surface.bounds
        assert previous < face.x < face.right <= preview.right
        assert preview.y <= face.y < face.bottom <= preview.bottom
        previous = face.right
        for child in card.surface.children:
            b = child.bounds
            assert face.x <= b.x < b.right <= face.right
            assert face.y <= b.y < b.bottom <= face.bottom
        assert card.caption.bounds.right < card.level.bounds.x
        assert card.level.bounds.bottom <= card.slider.bounds.y
        assert card.slider.bounds.bottom < card.edit.bounds.y
        button = card.edit.bounds
        center = Point(button.x + button.width / 2, button.y + button.height / 2)
        assert studio.window.scene.hit_test(center).key == card.edit.key


def test_shared_palette_and_appearance_keep_each_cards_own_glow(studio):
    left, middle, right = studio.cards
    initial = [card.package() for card in studio.cards]
    assert len({p.default.palette.accent for p in initial}) == 3
    studio.same.checked = True
    studio.light.checked = True
    shared = [card.package() for card in studio.cards]
    assert len({p.default.palette for p in shared}) == 1
    assert len({p.default.surface_style.glow_radius for p in shared}) == 3
    for card, package in zip(studio.cards, shared, strict=True):
        assert package.default_theme == "light" and card.surface.theme == package.default
        assert card.art.resource_id == middle.name
    middle.slider.value = 57
    assert middle.level.text == "57%" and middle.surface.theme.surface_style.glow_opacity == 0.57
    assert all(t.surface_style.glow_opacity == 0.57 for t in middle.package().themes.values())
    assert left.package() == shared[0] and right.package() == shared[2]
    assert left.surface.theme == shared[0].default and right.surface.theme == shared[2].default
    studio.same.checked = False
    studio.light.checked = False
    assert left.package() == initial[0] and right.package() == initial[2]
    assert middle.surface.theme.surface_style.glow_opacity == 0.57
    assert all(card.art.resource_id == card.name for card in studio.cards)


def test_edit_button_transfers_both_variants_and_saves_an_independent_copy(
    studio, monkeypatch, tmp_path
):
    studio.light.checked = True
    card = studio.cards[0]
    card.slider.value = 47
    source = card.package()
    opened = []
    open_editor = studio.open_editor
    monkeypatch.setattr(studio, "open_editor", lambda package: opened.append(open_editor(package)))
    card.edit.emit("click")
    (editor,) = opened
    assert editor is not None and studio.windows == [studio.window, editor.window]
    assert editor.lighting.visible and editor.package() == source
    assert editor.card.theme == source.default and editor.light_rows["glow_opacity"][2].value == 47
    editor.light_rows["glow_opacity"][2].value = 61
    path = tmp_path / "Światło.json"
    monkeypatch.setattr(Window, "choose_save_file", Mock(return_value=path))
    editor.save.emit("click")
    saved = ThemePackage.load(path)
    assert saved == editor.package() and saved.default_theme == "light"
    assert saved.default.surface_style.glow_opacity == 0.61
    assert saved.themes["dark"] == source.themes["dark"]
    assert card.package() == source and card.surface.theme == source.default
    editor.window.close()
    assert studio.windows == [studio.window]


@pytest.mark.parametrize("failure", ["surface", "feedback"])
def test_editor_failure_releases_second_window_and_allows_retry(studio, monkeypatch, failure):
    source = studio.cards[2].package()
    handle = studio.window.native_handle
    surface = studio.renderer.surfaces[handle.value]
    with monkeypatch.context() as failing:
        if failure == "surface":
            create = studio.renderer.create_surface

            def fail_after_creation(window):
                create(window)
                raise RuntimeError("surface")

            failing.setattr(studio.renderer, "create_surface", fail_after_creation)
        else:
            failing.setattr(
                SurfaceInteraction, "_focus", Mock(side_effect=RuntimeError("feedback"))
            )
        assert studio.open_editor(source) is None
    assert studio.note.text != studio.tip
    assert studio.windows == [studio.window] and studio.cards[2].package() == source
    assert set(studio.platform_backend._windows) == {handle}
    assert studio.renderer.surfaces == {handle.value: surface} and surface.alive
    assert set(studio._frame_schedulers) == set(studio._window_unsubscribers) == {studio.window}
    assert not studio._listeners.get("frame_rendered")
    editor = studio.open_editor(source)
    assert editor is not None and editor.package() == source
    assert studio.note.text == studio.tip
    editor.window.close()
    assert studio.windows == [studio.window] and not studio._listeners.get("frame_rendered")


def test_editor_artwork_registration_failure_retries_before_opening_window(studio, monkeypatch):
    card = studio.cards[0]
    source = card.package()
    artwork = Mock(width=2400, height=1600)
    artwork.register_frame.side_effect = [RuntimeError("upload"), "aurora"]
    decode = Mock(return_value=artwork)
    monkeypatch.setitem(studio.open_editor.__func__.__globals__, "night_sky", decode)
    studio.window.focus_component(card.edit)

    assert studio.open_editor(source) is None
    assert studio.artwork is None
    assert studio.windows == [studio.window]
    assert studio.window.focused_component is card.edit
    assert card.package() == source
    assert studio.note.text != studio.tip

    editor = studio.open_editor(source)
    assert editor is not None and editor.package() == source
    assert editor.artwork is studio.artwork is artwork
    assert decode.call_count == artwork.register_frame.call_count == 2
    artwork.register_frame.assert_called_with(studio.renderer, "aurora")
    assert studio.note.text == studio.tip
    editor.window.close()

    editor = studio.open_editor(source)
    assert editor is not None and editor.artwork is artwork
    assert decode.call_count == artwork.register_frame.call_count == 2
    editor.window.close()
    assert studio.windows == [studio.window]
