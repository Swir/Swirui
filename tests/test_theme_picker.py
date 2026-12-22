"""Variant selection, live swatches and routed input without a desktop."""

from dataclasses import replace

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    App,
    Button,
    ButtonStyle,
    Component,
    ThemePackage,
    ThemePicker,
    Window,
    build_accessibility_tree,
    mount,
)
from swirui.core import AccessibilityRole
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Point, Rect

BOX = Rect(12, 16, 180, 36)
PACK = ThemePackage("Sky", {
    "dawn": FUTURE_LIGHT, "night": FUTURE_DARK, "dusk": FUTURE_DARK.with_accent("#CB80AB"),
}, "night")


def test_default_filtered_order_and_programmatic_selection():
    picker = ThemePicker(PACK, bounds=BOX)
    assert picker.keys == ("dawn", "night", "dusk")
    assert picker.selected_theme is PACK.default
    changes = []
    picker.on("changed", lambda event: changes.append(event.data))
    picker.set_package(PACK, keys=["dusk", "dawn"])
    assert picker.keys == ("dusk", "dawn") and picker.selected_key == "dusk"
    picker.selected_key = "dawn"
    picker.selected_key = "dawn"
    with pytest.raises(ValueError):
        picker.selected_key = "night"
    assert picker.selected_theme is PACK.themes["dawn"]
    assert changes == [
        {"old_value": "night", "value": "dusk"}, {"old_value": "dusk", "value": "dawn"},
    ]


def test_set_package_validates_before_changing_and_publishes_a_complete_selection():
    picker = ThemePicker(PACK, bounds=BOX, selected_key="dusk")
    new = ThemePackage("Day", {"sun": FUTURE_LIGHT, "sky": FUTURE_DARK}, "sun")
    seen = []
    picker.on("changed", lambda e: seen.append((
        e.data, picker.package, picker.keys, picker.accessible_value_text, picker.selected_theme,
    )))
    for keys in ((), ("sun", "sun"), ("sun", "missing"), ("sun", 1)):
        with pytest.raises(ValueError):
            picker.set_package(new, keys=keys)
    with pytest.raises(TypeError):
        picker.set_package(new, keys="sun")
    with pytest.raises(ValueError):
        picker.set_package(new, keys=("sky",), selected_key="sun")
    assert picker.package is PACK and picker.selected_key == "dusk" and not seen
    picker.set_package(new, keys=("sky", "sun"))
    change = {"old_value": "dusk", "value": "sun"}
    assert seen == [(change, new, ("sky", "sun"), "sun", new.default)]


@pytest.fixture
def controls():
    app = App(platform_backend=NullPlatformBackend())
    window = app.add_window(Window(width=340, height=168))
    picker = ThemePicker(PACK, bounds=BOX, key="theme")
    other = Button("Apply", bounds=Rect(12, 70, 120, 36))
    mount(window, Component(theme=FUTURE_DARK).add(picker, other))
    with app:
        yield window, picker, other


def test_one_tab_stop_arrows_wrap_and_shortcuts_are_ignored(controls):
    window, picker, other = controls
    changes = []
    picker.on("changed", lambda event: changes.append(event.data["value"]))

    def key(code, **flags):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, window.native_handle, key_code=code, **flags,
        ))

    key(0x09)
    assert window.focused_component is picker
    assert picker.build_scene_node().fill == FUTURE_DARK.surface_color("focus")
    for modifier in ("ctrl", "meta", "alt"):
        key(0x27, **{modifier: True})
    for code in (0x24, 0x25, 0x27, 0x23, 0x23, 0x09, 0x25):
        key(code)
    assert changes == ["dawn", "dusk", "dawn", "dusk"]
    assert window.focused_component is other
    picker.set_package(PACK, keys=("dusk",))
    assert not any(n.key.endswith((":prev", ":next")) for n in picker.build_scene_node().children)
    window.focus_component(picker)
    key(0x27)
    assert len(changes) == 4


@pytest.mark.parametrize("scale", [1, 1.5, 2])
def test_pointer_halves_focus_and_disabled_state(controls, scale):
    window, picker, other = controls
    window._set_scale(scale)
    window.focus_component(other)

    def click(x, button=PointerButton.LEFT):
        for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
            window._apply_platform_event(PlatformEvent(
                kind, window.native_handle, button=button, x=x * scale, y=32 * scale,
            ))

    middle = BOX.x + BOX.width / 2
    click(middle, PointerButton.RIGHT)
    assert picker.selected_key == "night"
    click(middle)
    assert picker.selected_key == "dusk" and window.focused_component is picker
    click(middle - 1)
    assert picker.selected_key == "night"
    picker.enabled = False
    click(middle)
    assert picker.selected_key == "night"
    assert picker.build_scene_node().hit_test(Point(middle, 32)) is None
    assert all(not c.enabled for c in build_accessibility_tree(picker).children)


def test_compact_label_preserves_accessible_names_and_checked_state():
    name = "bright-summer-night-with-an-ocean-view"
    pack = ThemePackage("Coast", {"day": FUTURE_LIGHT, name: FUTURE_DARK}, name)
    picker = ThemePicker(pack, bounds=Rect(4, 2, 112, 32), accessible_name="Variant")
    scene = picker.build_scene_node()
    label = next(n for n in scene.children if n.key.endswith(":label"))
    assert "…" in label.text and label.bounds.right <= picker.bounds.right - 28
    assert not any(":swatch:" in n.key for n in scene.children)
    node = build_accessibility_tree(picker)
    assert node.name == "Variant" and node.value_text == name
    assert [c.name for c in node.children] == ["day", name]
    assert all(c.role == AccessibilityRole.RADIO and not c.focusable for c in node.children)
    assert [c.checked and c.selected for c in node.children] == [False, True]
    picker.bounds = Rect(4, 2, 560, 32)
    assert any(n.text == name for n in picker.build_scene_node().children)


def test_editing_selected_variant_refreshes_swatches_without_a_selection_event(controls):
    window, picker, _ = controls
    changes = []
    picker.on("changed", changes.append)

    def swatches():
        return [n.fill for n in window.scene.root.walk() if n.key.startswith("theme:swatch:")]

    assert swatches() == [PACK.default.surface_color("accent")]
    style = ButtonStyle(("#5555CC", "#44FF99", "#F9C200"), offsets=(0, .3, 1))
    edited = replace(PACK.default, button_style=style)
    picker.set_package(PACK.with_variant("night", edited), selected_key="night")
    assert picker.selected_theme is edited and not changes
    assert swatches() == [style.gradient.color_at(t) for t in (0, .5, 1)]
