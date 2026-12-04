from pathlib import Path
from runpy import run_path

from swirui import (
    AccessibilityRole,
    Button,
    Input,
    Label,
    RadioButton,
    Switch,
    ThemeSurface,
    build_accessibility_tree,
)
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Rect

build_window = run_path(str(Path(__file__).parents[1] / "examples/custom_theme_gallery.py"))[
    "build_window"
]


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
    footer = next(widget for widget in root.children
                  if isinstance(widget, Label) and widget.text.startswith("One theme."))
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
