from pathlib import Path
from runpy import run_path
from unittest.mock import Mock

import pytest

from swirui import (
    AccessibilityRole,
    Button,
    Input,
    Label,
    RadioButton,
    Switch,
    ThemePackage,
    ThemeSurface,
    build_accessibility_tree,
)
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Rect
from swirui.rendering.geometry import linear_contrast_ratio

EXAMPLES = Path(__file__).parents[1] / "examples"
gallery = run_path(str(EXAMPLES / "custom_theme_gallery.py"))
build_window = gallery["build_window"]


def test_material_choices_are_one_tab_stop_and_report_the_previewed_material():
    window = build_window()
    root = window.root
    surface, _ = (widget for widget in root.walk() if isinstance(widget, ThemeSurface))
    field, = (widget for widget in surface.walk() if isinstance(widget, Input))
    field.value = "My material"
    handle = NativeWindowHandle(1)

    def press(key_code: int, *, shift: bool = False) -> None:
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, handle, key_code=key_code, shift=shift,
        ))

    press(9)
    assert window.focused_component.text == "Glass"
    for arrow, material in ((0x27, "Acrylic"), (0x27, "Solid"), (0x27, "Glass"), (0x25, "Solid")):
        press(arrow)
        assert surface.effective_style.kind == material.lower()
        tree = build_accessibility_tree(root, focused=window.focused_component)
        group = tree.find("material-picker")
        assert group.role is AccessibilityRole.GROUP and group.name == "Preview material"
        assert [node.name for node in group.children] == ["Glass", "Acrylic", "Solid"]
        assert all(node.role is AccessibilityRole.RADIO for node in group.children)
        assert [node.name for node in group.children if node.checked] == [material]
        assert [node.name for node in group.children if node.focused] == [material]
    press(9)
    assert window.focused_component is field and field.value == "My material"
    press(9, shift=True)
    assert window.focused_component.text == "Solid"


def test_material_gallery_reflows_without_replacing_controls():
    window = build_window()
    root = window.root
    primary, aside = (widget for widget in root.walk() if isinstance(widget, ThemeSurface))
    field, = (widget for widget in primary.walk() if isinstance(widget, Input))
    switch, = (widget for widget in primary.walk() if isinstance(widget, Switch))
    choices = {widget.text: widget for widget in root.walk() if isinstance(widget, RadioButton)}
    footer = next(widget for widget in root.children if widget.key == "export-status")
    choices["Acrylic"].checked = True
    field.value = "My studio"
    switch.checked = False
    window.focus_component(field)

    for width, height in ((400, 560), (799, 720), (800, 680), (820, 560),
                          (1440, 900), (1100, 760), (400, 560)):
        window.resize(width, height)
        assert root.bounds == Rect(0, 0, width, height)
        assert 0 <= primary.bounds.x < primary.bounds.right <= width
        assert 0 <= aside.bounds.x < aside.bounds.right <= width
        assert footer.bounds.bottom <= height
        if width < 800:
            assert aside.bounds.y >= primary.bounds.bottom + 40
            assert footer.bounds.y >= aside.bounds.bottom + 10
        else:
            assert aside.bounds.x > primary.bounds.right
            assert footer.bounds.y >= primary.bounds.bottom + 40

        previous_bottom = primary.bounds.y
        for widget in primary.walk():
            if isinstance(widget, (Label, Input, Switch, Button)):
                box = widget.bounds
                assert primary.bounds.x <= box.x < box.right <= primary.bounds.right
                assert previous_bottom <= box.y < box.bottom <= primary.bounds.bottom
                previous_bottom = box.bottom
        previous_right = 0.0
        for choice in choices.values():
            assert previous_right <= choice.bounds.x < choice.bounds.right <= width
            assert choice.bounds.bottom < primary.bounds.y
            previous_right = choice.bounds.right
        assert window.focused_component is field and field.value == "My studio"
        assert not switch.checked and primary.effective_style.kind == "acrylic"


def test_light_and_dark_previews_keep_the_selected_material_and_edited_name():
    window = build_window()
    root = window.root
    card, _ = (widget for widget in root.walk() if isinstance(widget, ThemeSurface))
    field, = (widget for widget in card.walk() if isinstance(widget, Input))
    switch, = (widget for widget in card.walk() if isinstance(widget, Switch))
    choices = {widget.text: widget for widget in root.walk() if isinstance(widget, RadioButton)}
    field.value = "My ocean"
    dark_palette = root.theme.palette
    light_palette = gallery["OCEAN_LIGHT"].palette
    assert dark_palette != light_palette
    choices["Acrylic"].checked = True
    window.focus_component(switch)
    for dark in (False, True):
        for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
            window._apply_platform_event(PlatformEvent(kind, NativeWindowHandle(1), key_code=32))
        node = build_accessibility_tree(root, focused=window.focused_component).find(switch.key)
        assert node.name == "Dark appearance" and node.checked is dark and node.focused
        assert choices["Acrylic"].checked and card.effective_style.kind == "acrylic"
        expected_palette = dark_palette if dark else light_palette
        for name in ("Solid", "Glass", "Acrylic"):
            choices[name].checked = True
            assert card.effective_style.kind == name.lower()
            assert field.effective_theme.palette == expected_palette
            assert root.background == root.theme.surface_color("canvas")
            assert linear_contrast_ratio(root.background, root.theme.surface_color("text")) >= 4.5
            assert window.focused_component is switch and field.value == "My ocean"


def test_default_gallery_package_matches_the_shipped_theme():
    shipped = ThemePackage.load(EXAMPLES / "themes/ocean-studio.swirui-theme.json")
    assert gallery["make_package"]().dumps() == shipped.dumps()


@pytest.mark.parametrize(("dark", "material"), [(True, "Solid"), (False, "Acrylic")])
def test_save_exports_the_named_palette_and_selected_default(tmp_path, monkeypatch, dark, material):
    window = build_window()
    widgets = list(window.root.walk())
    field, = (w for w in widgets if isinstance(w, Input))
    switch, = (w for w in widgets if isinstance(w, Switch))
    action, = (w for w in widgets if isinstance(w, Button))
    choice = next(w for w in widgets if isinstance(w, RadioButton) and w.text == material)
    field.value = "  Bałtyk  "
    switch.checked = dark
    choice.checked = True
    target = tmp_path / "Bałtyk.json"
    choose = Mock(return_value=target)
    monkeypatch.setattr(window, "choose_save_file", choose)
    window.focus_component(action)
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        window._apply_platform_event(PlatformEvent(kind, NativeWindowHandle(1), key_code=13))
    choose.assert_called_once()
    package = ThemePackage.load(target)
    assert package.name == "Bałtyk" and package.default_theme == material.lower()
    assert package.default == window.root.theme
    assert set(package.themes) == {"glass", "acrylic", "solid"}
    for key, theme in package.themes.items():
        assert theme.surface_style.kind == key and theme.palette == package.default.palette
    assert window.focused_component is action and field.value == "  Bałtyk  "
    status = next(w for w in widgets if w.key == "export-status")
    assert "Saved" in status.text
    message = status.text
    window.resize(400, 560)
    assert status.text == message


def test_export_recovers_from_invalid_name_cancellation_and_save_errors(tmp_path, monkeypatch):
    window = build_window()
    widgets = list(window.root.walk())
    field, = (w for w in widgets if isinstance(w, Input))
    action, = (w for w in widgets if isinstance(w, Button))
    target = tmp_path / "theme.json"
    choose = Mock(side_effect=[None, NotImplementedError(), tmp_path / "missing" / "file", target])
    monkeypatch.setattr(window, "choose_save_file", choose)
    field.value = "   "
    action.emit("click")
    choose.assert_not_called()
    assert window.focused_component is field
    status = next(w for w in widgets if w.key == "export-status")
    assert "name" in status.text
    field.value = "My glass"
    for expected in ("cancelled", "unavailable", "retry", "Saved"):
        action.emit("click")
        assert expected in status.text
        assert target.exists() == (expected == "Saved")
        assert field.value == "My glass"
    assert ThemePackage.load(target).name == "My glass"
