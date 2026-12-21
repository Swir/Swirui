"""Exercise the light studio and its editor handoff on the null backend."""

import importlib
import runpy
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import SurfaceInteraction, ThemePackage, Window, build_accessibility_tree
from swirui.platforms import (
    DisplayInfo,
    NullPlatformBackend,
    PlatformEvent,
    PlatformEventKind,
    PointerButton,
)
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


@pytest.mark.parametrize("size", [(600, 280), (600, 706), (1110, 284), (650, 380), (1110, 706)])
def test_cards_fit_the_preview_and_keep_separate_edit_targets(studio, size):
    studio.window.resize(*size)
    assert (studio.window.width, studio.window.height) == size
    preview = studio.preview.bounds
    assert studio.title.bounds.right < studio.same.bounds.x
    assert studio.same.bounds.right < studio.light.bounds.x
    assert studio.light.bounds.bottom < studio.cards[0].surface.bounds.y
    assert preview.bottom <= studio.note.bounds.y < studio.note.bounds.bottom <= size[1]
    for button in (studio.same, studio.light, studio.open_button):
        box = button.bounds
        center = Point(box.x + box.width / 2, box.y + box.height / 2)
        assert studio.window.scene.hit_test(center).key == button.key
    if size[1] < 380:
        assert studio.top_shade.visible and studio.bottom_shade.visible
        assert studio.top_shade.bounds.bottom <= studio.cards[0].surface.bounds.y
        assert studio.bottom_shade.bounds.y >= studio.cards[0].surface.bounds.bottom
    if size[1] == 706:
        assert not studio.top_shade.visible and not studio.bottom_shade.visible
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
        line = card.level.build_scene_node().children[0]
        assert line.bounds.right == pytest.approx(card.slider.bounds.right)
        assert card.level.bounds.bottom <= card.slider.bounds.y
        assert card.slider.bounds.bottom < card.edit.bounds.y
        button = card.edit.bounds
        center = Point(button.x + button.width / 2, button.y + button.height / 2)
        assert studio.window.scene.hit_test(center).key == card.edit.key


def test_light_studio_and_editor_fit_720p_at_double_scale(monkeypatch):
    monkeypatch.syspath_prepend(str(EXAMPLES))
    editor = importlib.import_module("aurora_theme_editor")
    decoder = Mock(return_value=Mock(width=900, height=800))
    monkeypatch.setattr(editor, "decode_image", decoder)
    monkeypatch.setattr("swirui.media.decode_image", decoder)
    backend = NullPlatformBackend()
    display = DisplayInfo("laptop", 1280, 720, primary=True, scale=2, work_height=680)
    monkeypatch.setattr(backend, "displays", lambda: (display,))
    monkeypatch.setattr(backend, "window_display", lambda _: display)
    monkeypatch.setattr(backend, "window_scale", lambda _: display.scale)
    cls = runpy.run_path(str(EXAMPLES / "aurora_light_studio.py"))["Studio"]
    studio = cls(platform_backend=backend, renderer=NullRenderer())
    try:
        studio.start()
        package = studio.cards[2].package()
        draft = studio.open_editor(package)
        for window, control in ((studio.window, studio.open_button), (draft.window, draft.reset)):
            assert window.pixel_size == (1216, 568)
            assert control.bounds.bottom * window.scale < display.effective_work_height
            assert control.bounds.right * window.scale < display.effective_work_width
        assert draft.package() == package
    finally:
        studio.stop()


@pytest.mark.parametrize("move_to_large_display", [False, True])
def test_studio_fits_primary_before_surface_creation_and_recovers_preferred_size(
    monkeypatch, move_to_large_display
):
    monkeypatch.syspath_prepend(str(EXAMPLES))
    editor = importlib.import_module("aurora_theme_editor")
    decoder = Mock(return_value=Mock(width=900, height=800))
    monkeypatch.setattr(editor, "decode_image", decoder)
    monkeypatch.setattr("swirui.media.decode_image", decoder)
    backend = NullPlatformBackend()
    primary = DisplayInfo("laptop", 1280, 720, primary=True, scale=2, work_height=680)
    large = DisplayInfo("desktop", 1920, 1080)
    target = large if move_to_large_display else primary
    monkeypatch.setattr(backend, "displays", lambda: (primary, large))
    monkeypatch.setattr(backend, "window_display", lambda _: target)
    monkeypatch.setattr(backend, "window_scale", lambda _: target.scale)
    renderer = NullRenderer()
    created = []
    create_surface = renderer.create_surface

    def record_creation(window):
        created.append(window.pixel_size)
        return create_surface(window)

    monkeypatch.setattr(renderer, "create_surface", record_creation)
    cls = runpy.run_path(str(EXAMPLES / "aurora_light_studio.py"))["Studio"]
    studio = cls(platform_backend=backend, renderer=renderer)
    try:
        window = studio.window
        window.resize(1000, 500)
        original = [card.package() for card in studio.cards]
        studio.start()
        assert created == [(608, 284) if move_to_large_display else (1216, 568)]
        expected = (1000, 500) if move_to_large_display else (608, 284)
        assert (window.width, window.height) == expected
        client = backend._windows[window.native_handle]
        surface = renderer.surfaces[window.native_handle.value]
        assert (client.width, client.height) == window.pixel_size == (surface.width, surface.height)
        assert studio.open_button.bounds.bottom <= window.height
        assert [card.package() for card in studio.cards] == original
        window.resize(600, 280)
        window.hide()
        window.show()
        assert (window.width, window.height) == (600, 280)
    finally:
        studio.stop()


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


def _open_sample(studio, monkeypatch, tmp_path, default="light"):
    themes = studio.cards[1].package().themes
    dark, light = themes["dark"], themes["light"]
    style = replace(light.surface_style, glow_radius=25.5, glow_opacity=0.217, tilt_y=-9.8)
    light = replace(light, surface_style=style, control_radius=8.5, font_family="Arial")
    source = ThemePackage(
        "Mój motyw",
        {"dark": dark, "light": light, "extra": replace(dark, surface_style=None)},
        default,
        version="2.3.1",
        author="Łukasz",
        description="Zachowaj wszystkie warianty",
    )
    path = tmp_path / "Źródło.json"
    source.save(path)
    monkeypatch.setattr(Window, "choose_open_file", Mock(return_value=path))
    studio.open_button.emit("click")
    assert studio.source == source and studio.light.checked == (default == "light")
    assert not studio.same.visible and studio.original.visible and not studio.original.checked
    return source


def test_narrow_studio_fits_the_edit_buttons_and_long_theme_name(studio, tmp_path, monkeypatch):
    source = replace(studio.cards[1].package(), name="Dłuższa nazwa projektu nad morzem")
    path = tmp_path / "long.json"
    source.save(path)
    monkeypatch.setattr(Window, "choose_open_file", Mock(return_value=path))
    studio.open_button.emit("click")
    full = studio.note.text
    for height in (706, 380):
        studio.window.resize(650, height)
        for card in studio.cards:
            assert card.edit.bounds.width >= 150
            assert card.edit.bounds.right <= card.surface.bounds.right
        assert studio.note.text == studio.tip and "…" in studio.tip
        assert len(studio.tip) <= 33 and studio.tip.endswith("ciemny")
        assert studio.note.bounds.right < studio.gallery_button.bounds.x
    studio.window.resize(1110, 706)
    assert studio.note.text == full
    studio.note.text = "Błąd odczytu"
    studio.window.resize(650, 706)
    assert studio.note.text == "Błąd odczytu" and studio.source == source


def test_imported_presets_only_replace_active_lighting_and_open_in_aurora(
    studio, monkeypatch, tmp_path
):
    source = _open_sample(studio, monkeypatch, tmp_path)
    for key in ("light", "dark"):
        studio.light.checked = key == "light"
        theme = source.themes[key]
        for card in studio.cards:
            values = card.values
            style = replace(
                theme.surface_style,
                glow_radius=values["glow_radius"],
                glow_opacity=values["glow_opacity"] / 100,
                border_width=values["border_width"],
                border_opacity=values["border_opacity"] / 100,
            )
            variant = replace(theme, surface_style=style)
            expected = replace(source, themes={**source.themes, key: variant}, default_theme=key)
            assert card.package() == expected and card.surface.theme == variant

    card = studio.cards[2]
    card.slider.value = 41
    draft = card.package()
    assert draft.themes["light"] == source.default
    opened = []
    open_editor = studio.open_editor
    monkeypatch.setattr(studio, "open_editor", lambda package: opened.append(open_editor(package)))
    card.edit.emit("click")
    (editor,) = opened
    assert editor.lighting.visible and editor.package() == draft
    assert editor.card.theme == draft.default and editor.light_rows["glow_opacity"][2].value == 41
    editor.light_rows["glow_opacity"][2].value = 69
    assert editor.package().default.surface_style.glow_opacity == 0.69
    assert card.package() == draft and studio.source == source
    editor.window.close()
    assert studio.windows == [studio.window]


def test_original_comparison_keeps_each_variant_and_restores_the_gallery(
    studio, monkeypatch, tmp_path
):
    studio.same.checked = studio.light.checked = True
    for card, value in zip(studio.cards, (13, 47, 98), strict=True):
        card.slider.value = value
    gallery = [card.package() for card in studio.cards]
    source = _open_sample(studio, monkeypatch, tmp_path, default="dark")
    drafts = {}
    for key, levels in (("dark", (5, 21, 90)), ("light", (11, 39, 67))):
        studio.light.checked = key == "light"
        for card, value in zip(studio.cards, levels, strict=True):
            card.slider.value = value
            assert card.package().default.surface_style.glow_opacity == value / 100
        drafts[key] = [card.package() for card in studio.cards]
    studio.original.checked = True
    for key in ("light", "dark"):
        studio.light.checked = key == "light"
        for card in studio.cards:
            assert card.surface.theme == source.themes[key] and not card.slider.enabled
    studio.original.checked = False
    for key in ("light", "dark"):
        studio.light.checked = key == "light"
        for card, package in zip(studio.cards, drafts[key], strict=True):
            assert card.slider.enabled
            assert card.slider.value / 100 == package.default.surface_style.glow_opacity
            assert card.package() == package and card.surface.theme == package.default
    studio.gallery_button.emit("click")
    assert studio.source is None and studio.same.visible and not studio.original.visible
    assert studio.same.checked and studio.light.checked
    assert [card.package() for card in studio.cards] == gallery


def test_cancel_invalid_json_and_unsupported_import_keep_the_current_draft(
    studio, monkeypatch, tmp_path
):
    source = _open_sample(studio, monkeypatch, tmp_path)
    studio.light.checked = False
    studio.cards[1].slider.value = 57
    draft = [card.package() for card in studio.cards]
    invalid = tmp_path / "broken.json"
    invalid.write_text("{", encoding="utf-8")
    unsupported = tmp_path / "only-light.json"
    replace(source, themes={"light": source.default}).save(unsupported)
    for path in (None, invalid, unsupported):
        monkeypatch.setattr(Window, "choose_open_file", Mock(return_value=path))
        studio.open_button.emit("click")
        assert studio.source == source and not studio.light.checked
        assert [card.package() for card in studio.cards] == draft
        assert [card.surface.theme for card in studio.cards] == [p.default for p in draft]
        assert studio.windows == [studio.window]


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


def test_failed_second_accent_upload_preserves_both_previews_and_retries(
    studio, monkeypatch, tmp_path
):
    source = _open_sample(studio, monkeypatch, tmp_path)
    card = studio.cards[0]
    card.slider.value = 56
    draft = card.package()
    active = studio.art_keys
    replacement = replace(studio.cards[2].package(), name="Kolejny")
    path = tmp_path / "replacement.json"
    replacement.save(path)
    monkeypatch.setattr(Window, "choose_open_file", Mock(return_value=path))
    art = Mock()
    art.register_frame.side_effect = [None, RuntimeError("gpu upload"), None, None]
    draw = Mock(return_value=art)
    monkeypatch.setitem(studio.open_theme.__func__.__globals__, "rzezba", draw)
    studio.open_button.emit("click")
    assert studio.source == source and card.package() == draft and studio.note.text != studio.tip
    assert studio.art_keys == active and card.art.resource_id == active[1]
    studio.light.toggle()
    assert card.art.resource_id == active[0]
    studio.open_button.emit("click")
    assert studio.source == replacement and studio.note.text == studio.tip
    ids = [call.args[1] for call in art.register_frame.call_args_list]
    assert ids == list(studio.art_keys) * 2 and set(ids).isdisjoint(active)
    assert [call.args[1] for call in draw.call_args_list] == [
        replacement.themes[key].palette.accent for key in ("dark", "light") * 2
    ]
    assert all(c.art.resource_id == studio.art_keys[1] for c in studio.cards)


def test_glow_does_not_rebuild_packages_or_palettes_while_dragging(studio, monkeypatch):
    card = studio.cards[1]
    palette = card.surface.theme.palette
    with monkeypatch.context() as guard:
        guard.setattr(ThemePackage, "__post_init__", Mock(side_effect=AssertionError))
        guard.setattr(type(palette), "__post_init__", Mock(side_effect=AssertionError))
        for level in (12, 49, 100, 0, 57):
            card.slider.value = level
            assert card.surface.theme.palette is palette
            assert card.surface.theme.surface_style.glow_opacity == level / 100
            assert card.level.text == f"{level}%"
    assert card.package().default == card.surface.theme


def test_original_comparison_moves_focus_from_disabled_slider(studio, monkeypatch, tmp_path):
    _open_sample(studio, monkeypatch, tmp_path)
    card = studio.cards[1]
    studio.window.focus_component(card.slider)
    studio.original.checked = True
    assert not card.slider.enabled
    assert studio.window.focused_component is studio.original
    assert studio.window.focus_next() is studio.light
    studio.original.checked = False
    assert card.slider.enabled
    assert studio.window.focused_component is studio.light
    assert studio.window.focus_next() is studio.cards[0].slider


def test_import_and_gallery_keep_focus_on_available_controls(studio, monkeypatch, tmp_path):
    studio.window.focus_component(studio.same)
    _open_sample(studio, monkeypatch, tmp_path)
    assert studio.window.focused_component is studio.original
    studio.window.focus_component(studio.light)
    studio.show_gallery(None)
    assert studio.window.focused_component is studio.light
    _open_sample(studio, monkeypatch, tmp_path)
    studio.window.focus_component(studio.original)
    studio.show_gallery(None)
    assert studio.window.focused_component is studio.open_button


def test_comparison_slider_accessibility_matches_displayed_percentage(
    studio, monkeypatch, tmp_path
):
    card = studio.cards[1]

    def check(expected):
        node = build_accessibility_tree(studio.root).find(card.slider.key)
        assert node is not None
        assert card.level.text == node.value_text == expected
        assert node.value == card.slider.value

    check("32%")
    source = _open_sample(studio, monkeypatch, tmp_path)
    check("32%")
    studio.original.checked = True
    check("≈22%")
    assert not card.slider.enabled and card.surface.theme == source.default
    studio.original.checked = False
    check("32%")
    card.slider.value = 22
    check("22%")
    studio.original.checked = True
    check("≈22%")
    studio.original.checked = False
    check("22%")


def test_import_and_gallery_refresh_each_card_once(studio, monkeypatch, tmp_path):
    studio.light.checked = True
    gallery = [card.package() for card in studio.cards]
    refreshes = []
    for card in studio.cards:
        refresh = Mock(wraps=card.refresh)
        monkeypatch.setattr(card, "refresh", refresh)
        refreshes.append(refresh)

    source = _open_sample(studio, monkeypatch, tmp_path, default="dark")
    assert [refresh.call_count for refresh in refreshes] == [1, 1, 1]
    studio.original.checked = True
    for refresh in refreshes:
        refresh.reset_mock()

    # Replacing an original comparison changes both toolbar switches.
    replacement = replace(source, default_theme="light")
    path = tmp_path / "replacement.json"
    replacement.save(path)
    monkeypatch.setattr(Window, "choose_open_file", Mock(return_value=path))
    studio.open_button.emit("click")
    assert studio.source == replacement and studio.light.checked and not studio.original.checked
    assert [refresh.call_count for refresh in refreshes] == [1, 1, 1]
    assert [card.surface.theme for card in studio.cards] == [
        card.package().default for card in studio.cards
    ]

    studio.light.checked = False
    for refresh in refreshes:
        refresh.reset_mock()
    studio.show_gallery(None)
    assert [refresh.call_count for refresh in refreshes] == [1, 1, 1]
    assert [card.package() for card in studio.cards] == gallery


@pytest.mark.parametrize("mode", ["variant", "import", "gallery"])
def test_mode_change_ends_glow_drag_before_editing_another_design(
    studio, monkeypatch, tmp_path, mode
):
    if mode != "import":
        _open_sample(studio, monkeypatch, tmp_path)
    card = studio.cards[1]
    window = studio.window
    slider = card.slider
    left, right, y = slider._track_geometry()

    def pointer(kind, value):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=left + (right - left) * value / 100,
            y=y, button=PointerButton.LEFT,
        ))

    pointer(PlatformEventKind.POINTER_DOWN, 32)
    assert window.pointer_capture_component is slider
    pointer(PlatformEventKind.POINTER_MOVE, 47)
    assert slider.value == 47
    if mode == "variant":
        studio.light.checked = not studio.light.checked
    elif mode == "import":
        _open_sample(studio, monkeypatch, tmp_path)
    else:
        studio.show_gallery(None)
    expected = card.package()
    assert window.pointer_capture_component is None
    assert window.focused_component is slider
    pointer(PlatformEventKind.POINTER_MOVE, 65)
    pointer(PlatformEventKind.POINTER_UP, 75)
    assert card.package() == expected
    assert card.surface.theme == expected.default
    assert slider.value == 32

    pointer(PlatformEventKind.POINTER_DOWN, 32)
    pointer(PlatformEventKind.POINTER_UP, 52)
    assert slider.value == 52
    assert card.surface.theme.surface_style.glow_opacity == 0.52
    assert window.pointer_capture_component is None
