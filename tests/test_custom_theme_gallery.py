from pathlib import Path
from runpy import run_path

from swirui import Button, Input, Label, Switch, ThemeSurface
from swirui.rendering import Rect

build_window = run_path(str(Path(__file__).parents[1] / "examples/custom_theme_gallery.py"))[
    "build_window"
]


def test_material_gallery_reflows_without_replacing_controls():
    window = build_window()
    root = window.root
    primary, aside = (widget for widget in root.walk() if isinstance(widget, ThemeSurface))
    field, = (widget for widget in primary.walk() if isinstance(widget, Input))
    switch, = (widget for widget in primary.walk() if isinstance(widget, Switch))
    choices = {widget.text: widget for widget in root.children if isinstance(widget, Button)}
    footer = next(widget for widget in root.children
                  if isinstance(widget, Label) and widget.text.startswith("One theme."))
    choices["Acrylic"].emit("click")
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
