"""Exercise Halo Lab's live preview and its generated card without opening a window."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

import swirui as ui
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Bloom, Color, Glow, Point


@pytest.fixture
def lab(monkeypatch, request):
    script = Path(__file__).parents[1] / "examples" / "halo_lab.py"
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr(ui.App, "run", lambda self: 0)
    monkeypatch.setattr(sys, "argv", [str(script), *getattr(request, "param", [])])
    demo = run_path(str(script))
    with demo["app"]:
        yield demo


def _press(window, control, key):
    window.focus_component(control)
    window._apply_platform_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, window.native_handle, key_code=key)
    )


def _check_snippet(lab):
    namespace = {}
    exec(lab["code"].value, namespace)
    card, preview = namespace["card"], lab["disk"]
    assert isinstance(card, ui.Card)
    assert card.shadow == preview.shadow and card.glow == preview.glow
    assert card.background == preview.background and card.border_color == preview.border_color
    assert card.corner_radius == preview.corner_radius


@pytest.mark.parametrize("lab", [["--lang", "pl"]], indirect=True)
def test_language_switch_preserves_the_edited_preview_and_code(lab):
    language, disk = lab["language"], lab["disk"]
    assert language.selected_index == 1 and language.accessible_name == "Język"
    assert lab["heading"].text == "Światło" and lab["reset"].text == "Przywróć"
    assert lab["settings"]["angle"][0].accessible_name == "Kierunek"
    assert lab["dial"].accessible_name == "Kierunek"
    lab["palette"].selected_index = 1
    lab["settings"]["power"][0].value = 43
    effects = disk.shadow, disk.glow
    lab["source"].emit("click")
    code = lab["code"]
    assert code.visible and code.read_only and lab["source"].text == "Edytuj"
    before = code.value
    _press(lab["window"], language, 0x25)  # Left
    assert lab["words"].language == "en" and lab["source"].text == "Edit"
    assert code.accessible_name == "Python for the card" and code.value == before
    assert (disk.shadow, disk.glow) == effects
    lab["source"].emit("click")
    assert not code.visible and lab["palette"].selected_index == 1
    assert lab["settings"]["angle"][0].accessible_name == "Direction"
    assert lab["dial"].accessible_name == "Direction"
    assert lab["dial"].accessible_description == lab["hint"].text
    assert lab["settings"]["power"][0].value == 43


def test_dial_and_slider_drive_the_same_live_shadow_across_zero(lab):
    window, dial, disk = lab["window"], lab["dial"], lab["disk"]
    angle, _, readout, *_ = lab["settings"]["angle"]
    assert angle.maximum == 359 and angle.value == dial.value == 45
    angle.value = 90
    assert dial.value == 90 and disk.shadow.offset == Point(0, 32)
    dial.value = 180
    assert angle.value == 180 and readout.text == "180°"
    assert disk.shadow.offset == Point(-32, 0)
    _press(window, angle, 0x23)  # End
    assert dial.value == angle.value == 359
    _press(window, dial, 0x27)  # Right
    assert dial.value == angle.value == 0 and disk.shadow.offset == Point(32, 0)
    _press(window, dial, 0x25)  # Left
    assert dial.value == angle.value == 359 and readout.text == "359°"


def test_dragging_the_preview_updates_the_visible_python_and_hidden_slider(lab):
    window, dial = lab["window"], lab["dial"]
    window.resize(784, 500)
    lab["source"].emit("click")
    angle = lab["settings"]["angle"][0]
    assert not angle.visible and lab["code"].visible
    thumb, box = dial.thumb_center(), dial.bounds

    def pointer(kind, x, y):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, x=x, y=y, button=PointerButton.LEFT,
        ))

    pointer(PlatformEventKind.POINTER_DOWN, thumb.x, thumb.y)
    assert window.pointer_capture_component is dial
    pointer(PlatformEventKind.POINTER_MOVE, box.x + box.width / 2, box.y + 12)
    assert angle.value == dial.value == 270 and lab["disk"].shadow.offset == Point(0, -32)
    _check_snippet(lab)
    pointer(PlatformEventKind.POINTER_UP, box.right - 12, box.y + box.height / 2)
    assert window.pointer_capture_component is None and angle.value == dial.value == 0
    _check_snippet(lab)


@pytest.mark.parametrize(("profile", "effect"), [(0, Glow), (1, Bloom)])
def test_exported_card_recreates_edited_disabled_and_reset_effects(lab, profile, effect):
    disk, enabled = lab["disk"], lab["enabled"]
    original = disk.shadow, disk.glow
    lab["palette"].selected_index = 2
    lab["profile"].selected_index = profile
    for key, value in (("radius", 100), ("power", 73), ("offset", 19), ("angle", 134)):
        lab["settings"][key][0].value = value
    assert isinstance(disk.glow, effect)
    assert disk.glow.color == Color.from_srgb_hex("#E52B5E").with_alpha(.73)
    assert disk.shadow.color == Color.from_srgb_hex("#FFAE38").with_alpha(.73)
    lab["source"].emit("click")
    assert lab["code"].visible and not lab["palette"].visible
    _check_snippet(lab)
    enabled.checked = False
    assert disk.shadow is None and disk.glow is None
    _check_snippet(lab)
    lab["reset"].emit("click")
    assert enabled.checked and (disk.shadow, disk.glow) == original
    assert lab["profile"].selected_index == lab["palette"].selected_index == 0
    _check_snippet(lab)


def test_disabling_effects_preserves_adjustments_for_reactivation(lab):
    dial, disk = lab["dial"], lab["disk"]
    dial.value = 270
    lab["settings"]["offset"][0].value = 51
    assert disk.shadow.offset == Point(0, -51)
    effects = disk.shadow, disk.glow
    controls = [dial, lab["profile"], lab["palette"], *(row[0] for row in lab["settings"].values())]
    lab["enabled"].checked = False
    assert all(not control.enabled for control in controls)
    assert not lab["hint"].visible
    assert disk.shadow is disk.glow is None
    lab["enabled"].checked = True
    assert all(control.enabled for control in controls)
    assert (disk.shadow, disk.glow) == effects
    lab["reset"].emit("click")
    assert dial.value == lab["settings"]["angle"][0].value == 45
    assert lab["settings"]["offset"][0].value == 32


@pytest.mark.parametrize("size", [(784, 500), (784, 720), (1440, 900)])
def test_resize_keeps_controls_inside_and_the_preview_round(lab, size):
    window = lab["window"]
    window.resize(*size)
    for widget in lab["root"].walk():
        box = widget.bounds
        assert 0 <= box.x < box.right <= window.width
        assert 0 <= box.y < box.bottom <= window.height
    disk, dial = lab["disk"].bounds, lab["dial"].bounds
    assert disk.width == disk.height < dial.width == dial.height
    assert disk.x + disk.right == dial.x + dial.right
    assert disk.y + disk.bottom == dial.y + dial.bottom
    assert lab["language"].bounds.bottom < dial.y < dial.bottom < lab["hint"].bounds.y
    assert lab["stage"].bounds.right <= lab["palette"].bounds.x
    assert lab["reset"].bounds.right < lab["source"].bounds.x
