import pytest

from swirui import THEME_PRESETS, Button, Chip, Component, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind
from swirui.rendering import Color, Point, Rect
from swirui.rendering.geometry import linear_contrast_ratio


@pytest.mark.parametrize("selected_chip", [False, True])
def test_tab_focus_stays_visible_on_hovered_button_across_theme_changes(selected_chip):
    window = Window()
    root = Component(theme=THEME_PRESETS["neon_blue"])
    bounds = Rect(16, 14, 160, 42)
    control = (
        Chip("Pinned", bounds=bounds, key="target", selected=True)
        if selected_chip
        else Button("Save", bounds=bounds, key="target")
    )
    following = Button("Next", bounds=Rect(16, 70, 160, 42))
    root.add(control, following)
    runtime = mount(window, root)
    try:
        handle = NativeWindowHandle(1)
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.POINTER_MOVE, handle, x=80, y=30)
        )
        assert control.hovered
        before = {node.key: node for node in window.scene.walk()}
        assert before["target"].fill == root.theme.surface_color("focus")
        tab = PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x09)
        window._apply_platform_event(tab)
        assert window.focused_component is control
        for theme in THEME_PRESETS.values():
            root.theme = theme
            nodes = {node.key: node for node in window.scene.walk()}
            ring = nodes["target"]
            gap = nodes["target:focus-gap"]
            face = nodes["target:focus-surface"]
            assert ring.bounds == bounds and ring.fill == theme.surface_color("focus")
            assert gap.fill == theme.surface_color("canvas")
            assert linear_contrast_ratio(ring.fill, gap.fill) >= 3
            assert face.fill == theme.surface_color("accent_hover")
            assert gap.bounds == Rect(18, 16, 156, 38)
            assert face.bounds == Rect(19, 17, 154, 36)
            assert not gap.hit_testable and not face.hit_testable
            assert nodes["target:content"].bounds == before["target:content"].bounds
            assert window.scene.hit_test(Point(96, 16.5)).key == "target"
        window._apply_platform_event(tab)
        assert window.focused_component is following
        assert not any(n.key.startswith("target:focus-") for n in window.scene.walk())
        if selected_chip:
            assert control.selected and control.accessible_checked
    finally:
        runtime.unmount()


def test_compact_focus_preserves_custom_face_and_disappears_when_disabled():
    face_color = Color(0.15, 0.3, 0.6)
    button = Button(
        "", key="small", bounds=Rect(10, 9, 5, 7), theme=THEME_PRESETS["oled"],
        focused_background=face_color, corner_radius=0,
    )
    window = Window()
    runtime = mount(window, button)
    try:
        window.focus_component(button)
        nodes = {node.key: node for node in window.scene.walk()}
        gap = nodes["small:focus-gap"]
        face = nodes["small:focus-surface"]
        assert face.fill == face_color
        assert button.bounds.x < gap.bounds.x < face.bounds.x < face.bounds.right
        assert face.bounds.right < gap.bounds.right < button.bounds.right
        assert face.bounds.height > 0
        assert gap.corner_radius.top_left == face.corner_radius.top_left == 0
        button.enabled = False
        assert not any(n.key.startswith("small:focus-") for n in window.scene.walk())
    finally:
        runtime.unmount()
