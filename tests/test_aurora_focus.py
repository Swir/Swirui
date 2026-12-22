"""Run Aurora's focus timer on a deterministic clock and the null backend."""

import importlib
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from swirui import ThemePackage, Window, build_accessibility_tree
from swirui.platforms import DisplayInfo, NullPlatformBackend, PlatformEvent, PlatformEventKind
from swirui.rendering import NullRenderer, Point

EXAMPLES = Path(__file__).parents[1] / "examples"


@pytest.fixture
def clock():
    return Mock(return_value=1000.0)


@pytest.fixture
def focus(monkeypatch, clock):
    monkeypatch.syspath_prepend(str(EXAMPLES))
    module = importlib.import_module("aurora_focus")
    monkeypatch.setattr(module, "decode_image", Mock(return_value=Mock(width=1350, height=1200)))
    monkeypatch.setattr("aurora_light_studio.decode_image", module.decode_image)
    monkeypatch.setattr(module, "monotonic", clock)
    app = module.FocusApp(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    try:
        app.start()
        yield app
    finally:
        app.stop()


def test_pause_preserves_fractional_seconds_and_completion_stops_the_clock(focus, clock):
    assert focus.time_label.text == "25:00" and focus.ring.value == 100
    focus.play.emit("click")
    assert focus.deadline == 2500
    clock.return_value = 1060.25
    focus.process_events()
    assert focus.time_label.text == "24:00"
    # Pause in the same displayed second as the previous update.
    clock.return_value = 1060.75
    focus.play.emit("click")
    paused = focus.ring.value
    assert focus.deadline is None and 0 < paused < 100
    clock.return_value = 2000
    focus.process_events()
    assert focus.time_label.text == "24:00" and focus.ring.value == paused
    focus.play.emit("click")
    assert focus.deadline == 3439.25
    clock.return_value = 3439
    focus.process_events()
    assert focus.time_label.text == "00:01"
    clock.return_value = 3439.25
    focus.process_events()
    assert focus.deadline is None and focus.ring.value == 0 and focus.time_label.text == "00:00"
    finished = focus.state.text, focus.play.text
    clock.return_value += 60
    focus.process_events()
    assert (focus.state.text, focus.play.text) == finished and focus.deadline is None
    focus.play.emit("click")
    assert focus.deadline == clock.return_value + 1500 and focus.ring.value == 100


def test_presets_and_reset_start_a_fresh_interval(focus, clock):
    for minutes in (5, 50, 25):
        focus.play.emit("click")
        clock.return_value += 6
        focus.process_events()
        assert focus.ring.value < 100
        focus.presets[minutes].emit("click")
        assert focus.deadline is None and focus.ring.value == 100
        assert focus.time_label.text == f"{minutes:02d}:00"
    focus.play.emit("click")
    clock.return_value += 90
    focus.process_events()
    focus.clear.emit("click")
    assert focus.deadline is None and focus.time_label.text == "25:00"
    assert focus.ring.value == 100


def test_theme_changes_and_failed_reloads_preserve_running_session(
    focus, clock, tmp_path, monkeypatch
):
    original = ThemePackage.load(EXAMPLES / "themes" / "laguna.swirui-theme.json")
    assert focus.package == original
    focus.play.emit("click")
    deadline = focus.deadline
    focus.light.checked = True
    assert focus.root.theme == original.themes["light"] and focus.deadline == deadline

    path = tmp_path / "Mój motyw.json"
    package = replace(original, name="Moja Laguna", default_theme="light")
    package.save(path)
    choose = Mock(return_value=path)
    monkeypatch.setattr(Window, "choose_open_file", choose)
    focus.open_button.emit("click")
    assert focus.package == package and focus.light.checked and focus.deadline == deadline
    loaded = focus.note.text
    choose.return_value = None
    focus.open_button.emit("click")
    assert focus.package == package and focus.root.theme == package.default
    assert focus.deadline == deadline and focus.note.text == loaded

    path.write_text("{", encoding="utf-8")
    focus.refresh.emit("click")
    assert focus.package == package and focus.root.theme == package.default
    assert focus.deadline == deadline and focus.note.text != loaded
    light = package.default.with_accent("#A75220")
    edited = replace(package, themes={**package.themes, "light": light})
    edited.save(path)
    focus.refresh.emit("click")
    assert focus.package == edited and focus.root.theme == light and focus.deadline == deadline
    assert focus.note.text == loaded
    clock.return_value += 90
    focus.process_events()
    assert focus.time_label.text == "23:30"


def test_studio_package_styles_only_primary_actions_mid_session(focus):
    focus.play.emit("click")
    deadline = focus.deadline
    focus.load_theme(EXAMPLES / "themes" / "aurora-buttons.swirui-theme.json")
    for light in (False, True):
        focus.light.checked = light
        style = focus.root.theme.button_style
        assert style.gradient is not None and style.gloss == .8
        for primary in (focus.presets[25], focus.play):
            assert primary.fill_gradient == style.gradient and primary.gloss == style.gloss
        for secondary in (focus.presets[5], focus.clear):
            assert secondary.fill_gradient is None and secondary.gloss == 0
        assert focus.deadline == deadline
    focus.presets[5].emit("click")
    assert focus.presets[5].fill_gradient == style.gradient
    assert focus.presets[25].fill_gradient is None


def test_refresh_keeps_the_selected_material_and_respects_a_custom_default(focus, tmp_path):
    path = tmp_path / "zapis.json"
    focus.package.save(path)
    focus.load_theme(path)
    focus.light.checked = True
    variants = dict(focus.package.themes)
    variants["light"] = variants["light"].with_accent("#845611")
    replace(focus.package, themes=variants).save(path)
    focus.refresh.emit("click")
    assert focus.light.checked and focus.root.theme == variants["light"]
    variants["custom"] = variants["dark"].with_accent("#DAD28D")
    replace(focus.package, themes=variants, default_theme="custom").save(path)
    focus.refresh.emit("click")
    assert not focus.light.enabled and focus.root.theme == variants["custom"]


@pytest.mark.parametrize("refresh", [True, False])
def test_single_variant_moves_focus_to_reload_without_interrupting_timer(
    focus, clock, tmp_path, refresh
):
    path = tmp_path / "motyw.json"
    pair = focus.package
    pair.save(path)
    focus.load_theme(path)
    focus.play.emit("click")
    deadline = focus.deadline
    focus.window.focus_component(focus.light)
    single = replace(pair, themes={"dark": pair.themes["dark"]}, default_theme="dark")
    single.save(path)
    focus.load_theme(path, refresh=refresh)
    assert not focus.light.enabled
    assert focus.window.focused_component is focus.refresh
    assert focus.deadline == deadline

    # The fallback can immediately reload with Space after an external edit.
    pair.save(path)
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        focus.window._apply_platform_event(
            PlatformEvent(kind, focus.window.native_handle, key_code=32)
        )
    assert focus.package == pair and focus.light.enabled
    assert focus.window.focused_component is focus.refresh
    assert focus.deadline == deadline

    # Do not steal focus from a different, still usable control.
    focus.window.focus_component(focus.play)
    single.save(path)
    focus.load_theme(path, refresh=refresh)
    assert focus.window.focused_component is focus.play
    assert focus.deadline == deadline


def test_gradient_follows_theme_and_keyboard_without_restarting_timer(focus, clock, tmp_path):
    def key(code):
        for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
            focus.window._apply_platform_event(
                PlatformEvent(kind, focus.window.native_handle, key_code=code)
            )

    def check_palette(theme):
        stops = focus.ring.sweep_stops
        assert stops[0].color == stops[-1].color == theme.surface_color("accent")
        assert len({stop.color for stop in stops}) >= 3
        assert focus.window.focused_component is focus.gradient
        assert focus.deadline == deadline and focus.ring.value == remaining

    assert not focus.gradient.checked and focus.ring.sweep_stops is None
    focus.play.emit("click")
    deadline = focus.deadline
    clock.return_value += 47.5
    focus.process_events()
    remaining = focus.ring.value
    focus.window.focus_component(focus.light)
    key(9)  # Tab
    assert focus.window.focused_component is focus.gradient
    key(32)  # Space
    switch = build_accessibility_tree(focus.root).find(focus.gradient.key)
    assert switch.name == "Gradient" and switch.checked
    check_palette(focus.package.themes["dark"])
    focus.light.checked = True
    check_palette(focus.package.themes["light"])

    path = tmp_path / "gradient.json"
    single = focus.package.default.with_accent("#B85AFF")
    replace(focus.package, themes={"custom": single}, default_theme="custom").save(path)
    focus.load_theme(path)
    assert not focus.light.enabled
    check_palette(single)
    edited = single.with_accent("#FF9A47")
    replace(focus.package, themes={"custom": edited}).save(path)
    focus.refresh.emit("click")
    check_palette(edited)
    key(32)
    assert not focus.gradient.checked and focus.ring.sweep_stops is None
    assert focus.deadline == deadline and focus.ring.value == remaining


@pytest.mark.parametrize("size", [(600, 300), (640, 360), (840, 520)])
def test_timer_controls_fit_and_keep_their_hit_targets(focus, size):
    window = focus.window
    window.resize(*size)
    assert (window.width, window.height) == size
    card = focus.card.bounds
    assert 0 <= card.x < card.right <= window.width
    assert 0 <= card.y < card.bottom <= window.height
    for child in focus.card.children:
        b = child.bounds
        assert card.x <= b.x < b.right <= card.right
        assert card.y <= b.y < b.bottom <= card.bottom
    assert focus.light.bounds.right < focus.gradient.bounds.x
    assert focus.clear.bounds.bottom < focus.gradient.bounds.y == focus.light.bounds.y
    switch = focus.language_switch.bounds
    assert card.bottom < switch.y < switch.bottom <= window.height
    assert focus.note.bounds.right < switch.x < switch.right <= window.width
    for part in (.25, .75):
        point = Point(switch.x + switch.width * part, switch.y + switch.height / 2)
        assert window.scene.hit_test(point).key == focus.language_switch.key
    for control in (
        *focus.presets.values(), focus.play, focus.clear, focus.light, focus.gradient,
        focus.open_button, focus.refresh,
    ):
        b = control.bounds
        center = Point(b.x + b.width / 2, b.y + b.height / 2)
        assert window.scene.hit_test(center).key == control.key


@pytest.mark.parametrize("placement", ["primary", "larger", "smaller"])
def test_timer_first_show_fits_actual_display_and_preserves_later_resize(
    monkeypatch, placement
):
    monkeypatch.syspath_prepend(str(EXAMPLES))
    module = importlib.import_module("aurora_focus")
    decoder = Mock(return_value=Mock(width=1350, height=1200))
    monkeypatch.setattr(module, "decode_image", decoder)
    monkeypatch.setattr("aurora_light_studio.decode_image", decoder)
    backend = NullPlatformBackend()
    small = DisplayInfo("laptop", 1280, 720, primary=placement != "smaller",
                        scale=2, work_height=680)
    large = DisplayInfo("desktop", 1920, 1080, primary=placement == "smaller")
    target = large if placement == "larger" else small
    monkeypatch.setattr(backend, "displays", lambda: (small, large))
    monkeypatch.setattr(backend, "window_display", lambda _: target)
    monkeypatch.setattr(backend, "window_scale", lambda _: target.scale)
    renderer = NullRenderer()
    app = module.FocusApp(language="pl", platform_backend=backend, renderer=renderer)
    try:
        window = app.window
        window.resize(900, 550)
        app.start()
        expected = (900, 550) if placement == "larger" else (608, 300)
        assert (window.width, window.height) == expected
        client = backend._windows[window.native_handle]
        surface = renderer.surfaces[window.native_handle.value]
        assert (client.width, client.height) == window.pixel_size == (surface.width, surface.height)
        assert app.open_button.bounds.bottom <= window.height
        assert app.state.text == "Czas na skupienie" and app.language_switch.selected_index == 1
        assert app.time_label.text == "25:00" and app.ring.value == 100
        window.resize(600, 300)
        window.hide()
        window.show()
        assert (window.width, window.height) == (600, 300)
    finally:
        app.stop()


def test_timer_transitions_publish_one_consistent_scene(focus, clock):
    focus.strings.language = "pl"
    scenes = []
    focus.window.on(
        "scene_changed",
        lambda _: scenes.append((focus.play.text, focus.state.text, focus.time_label.text)),
    )

    focus.play.emit("click")
    assert scenes == [("Pauza", "Sesja trwa", "25:00")]
    scenes.clear()
    clock.return_value += 61.25
    focus.play.emit("click")
    assert scenes == [("Wznów", "Pauza", "23:59")]
    scenes.clear()
    focus.play.emit("click")
    assert scenes == [("Pauza", "Sesja trwa", "23:59")]
    clock.return_value = focus.deadline
    focus.process_events()
    assert focus.deadline is None
    scenes.clear()
    focus.play.emit("click")
    assert scenes == [("Pauza", "Sesja trwa", "25:00")]


def test_duration_preset_accessibility_tracks_selection(focus, tmp_path):
    focus.strings.language = "pl"

    def assert_selection(minutes):
        tree = build_accessibility_tree(focus.root)
        for length, preset in focus.presets.items():
            node = tree.find(preset.key)
            assert node.name == f"{length} min"
            assert node.description == ("Wybrano" if length == minutes else "Nie wybrano")

    assert_selection(25)
    for minutes in (5, 50):
        focus.window.focus_component(focus.presets[minutes])
        for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
            focus.window._apply_platform_event(
                PlatformEvent(kind, focus.window.native_handle, key_code=32)
            )
        assert focus.minutes == minutes
        assert_selection(minutes)
    focus.play.emit("click")
    focus.clear.emit("click")
    assert_selection(50)
    path = tmp_path / "theme.json"
    focus.package.save(path)
    focus.load_theme(path)
    assert_selection(50)


@pytest.mark.parametrize("refresh", [False, True])
@pytest.mark.parametrize("default", ["light", "custom"])
def test_loading_theme_refreshes_gradient_only_once(
    focus, tmp_path, monkeypatch, refresh, default
):
    focus.gradient.checked = True
    focus.play.emit("click")
    deadline = focus.deadline
    package = focus.package
    themes = {**package.themes, "light": package.themes["light"].with_accent("#A75220")}
    if default == "custom":
        focus.light.checked = True
        themes = {"custom": themes["light"]}
    edited = replace(package, themes=themes, default_theme=default)
    path = tmp_path / "gradient-theme.json"
    edited.save(path)
    recolor = Mock(wraps=focus.recolor_ring)
    monkeypatch.setattr(focus, "recolor_ring", recolor)
    focus.load_theme(path, refresh=refresh)
    expected = themes["dark"] if refresh and default == "light" else edited.default
    assert focus.root.theme == expected
    assert focus.ring.sweep_stops[0].color == expected.surface_color("accent")
    assert focus.deadline == deadline
    assert recolor.call_count == 1
    recolor.reset_mock()
    focus.load_theme(path, refresh=refresh)
    assert focus.root.theme == expected and recolor.call_count == 1


def test_language_switch_updates_the_running_timer_in_one_scene(focus, clock):
    assert focus.strings.language == "en" and focus.language_switch.selected_index == 0
    assert focus.window.title == "SwirUI · Focus" and focus.state.text == "Time to focus"
    focus.presets[5].emit("click")
    focus.light.checked = focus.gradient.checked = True
    focus.play.emit("click")
    clock.return_value += 13.75
    focus.process_events()
    remaining = focus.deadline, focus.left, focus.time_label.text, focus.ring.value
    material = focus.root.theme, focus.ring.sweep_stops
    switch = focus.language_switch
    focus.window.focus_component(switch)
    scenes = []
    focus.window.on("scene_changed", lambda _: scenes.append(
        (focus.window.title, focus.state.text, focus.play.text, switch.selected_index)
    ))
    focus.window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, focus.window.native_handle, key_code=0x27)
    )
    assert scenes == [("SwirUI · Skupienie", "Sesja trwa", "Pauza", 1)]
    assert focus.strings.language == "pl" and focus.note.text.endswith(focus.package.name)
    assert focus.title.text.endswith("Skupienie") and focus.note.text.startswith("Motyw")
    tree = build_accessibility_tree(focus.root)
    for control, name in (
        (focus.language_switch, "Język"), (focus.ring, "Pozostały czas"),
        (focus.open_button, "Otwórz motyw…"), (focus.refresh, "Odśwież"),
        (focus.light, "Jasny wariant"), (focus.clear, "Od nowa"), (focus.play, "Pauza"),
    ):
        assert tree.find(control.key).name == name
    assert tree.find(focus.gradient.key).description == "Wielokolorowy pierścień czasu"
    assert tree.find(focus.presets[5].key).description == "Wybrano"
    scenes.clear()
    focus.strings.language = "en"
    assert scenes == [("SwirUI · Focus", "In progress", "Pause", 0)]
    assert focus.window.focused_component is focus.language_switch
    assert focus.language_switch.accessible_name == "Language"
    assert focus.presets[5].accessible_description == "Selected"
    assert focus.presets[25].accessible_description == "Not selected"
    assert (focus.deadline, focus.left, focus.time_label.text, focus.ring.value) == remaining
    assert (focus.root.theme, focus.ring.sweep_stops) == material


@pytest.mark.parametrize("elapsed", [0, 31.625])
def test_language_change_preserves_paused_and_finished_phases(focus, clock, elapsed):
    focus.play.emit("click")
    clock.return_value += elapsed
    focus.play.emit("click")
    focus.language_switch.selected_index = 1
    assert (focus.state.text, focus.play.text) == ("Pauza", "Wznów")
    assert focus.deadline is None and focus.left == 1500 - elapsed
    clock.return_value += 100
    focus.play.emit("click")
    assert focus.deadline == clock.return_value + 1500 - elapsed
    clock.return_value = focus.deadline
    focus.process_events()
    assert (focus.state.text, focus.play.text) == ("Koniec sesji", "Jeszcze raz")
    focus.language_switch.selected_index = 0
    assert (focus.state.text, focus.play.text) == ("Session complete", "Start again")
    assert focus.deadline is None and focus.time_label.text == "00:00" and focus.ring.value == 0


def test_language_switch_translates_the_current_feedback_and_dialog(focus, monkeypatch, tmp_path):
    choose = Mock(side_effect=OSError)
    monkeypatch.setattr(Window, "choose_open_file", choose)
    focus.open_button.emit("click")
    choose.assert_called_once_with(extension="json", title="Open SwirUI theme")
    assert focus.note.text == "Could not open the file picker."
    focus.strings.language = "pl"
    assert focus.note.text == "Nie można otworzyć okna wyboru pliku."
    choose.side_effect = None
    choose.return_value = tmp_path / "missing.json"
    focus.open_button.emit("click")
    choose.assert_called_with(extension="json", title="Otwórz motyw SwirUI")
    assert focus.note.text == "Nie można wczytać motywu. Sprawdź plik JSON."
    focus.strings.language = "en"
    assert focus.note.text == "Could not load the theme. Check the JSON file."
    focus.refresh.emit("click")
    assert focus.note.text.startswith("Theme") and focus.note.text.endswith(focus.package.name)


@pytest.mark.parametrize(("args", "language"), [([], "en"), (["--lang", "pl"], "pl")])
def test_focus_command_line_language(monkeypatch, args, language):
    monkeypatch.syspath_prepend(str(EXAMPLES))
    module = importlib.import_module("aurora_focus")
    launch = Mock()
    monkeypatch.setattr(module, "FocusApp", launch)
    monkeypatch.setattr(sys, "argv", ["aurora_focus.py", *args])
    module.main()
    launch.assert_called_once_with(module.LAGUNA, language=language)
    launch.return_value.show.assert_called_once_with()
