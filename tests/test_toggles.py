from dataclasses import replace
from types import SimpleNamespace

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    AnimationController,
    App,
    Checkbox,
    Column,
    Component,
    CrossAxisAlignment,
    Label,
    RadioButton,
    Switch,
    ThemeSurface,
    Window,
    build_accessibility_tree,
    mount,
)
from swirui.core import AccessibilityRole, Event
from swirui.platforms import (
    NativeWindowHandle,
    PlatformEvent,
    PlatformEventKind,
    PointerButton,
)
from swirui.rendering import Color, Point, Rect, Scene, SceneNode, SceneNodeKind, Size
from swirui.rendering.geometry import linear_contrast_ratio
from swirui.widgets import compile_component_scene


def _node(scene: Scene, key: str) -> SceneNode:
    return next(node for node in scene.walk() if node.key == key)


def _pointer(window: Window, kind: PlatformEventKind, *, x: float, y: float) -> None:
    window._apply_platform_event(
        PlatformEvent(
            kind,
            NativeWindowHandle(1),
            x=x,
            y=y,
            button=PointerButton.LEFT,
        )
    )


def _key(window: Window, kind: PlatformEventKind, key_code: int) -> None:
    window._apply_platform_event(
        PlatformEvent(kind, NativeWindowHandle(1), key_code=key_code)
    )


def test_checkbox_compiles_retained_visuals_and_checked_semantics() -> None:
    root = Component("root")
    checkbox = Checkbox(
        "Enable GPU effects",
        key="effects",
        bounds=Rect(20.0, 24.0, 260.0, 40.0),
        checked=True,
    )
    root.add(checkbox)

    scene = compile_component_scene(root, width=400.0, height=180.0)
    tree = build_accessibility_tree(root)

    assert scene is not None
    hit = scene.hit_test(Point(120.0, 44.0))
    assert hit is not None
    assert hit.key == "effects"
    assert _node(scene, "effects:indicator").hit_testable is False
    assert _node(scene, "effects:mark").kind is SceneNodeKind.PATH
    assert _node(scene, "effects:label").text == "Enable GPU effects"
    assert tree is not None
    semantics = tree.find("effects")
    assert semantics is not None
    assert semantics.role is AccessibilityRole.CHECKBOX
    assert semantics.name == "Enable GPU effects"
    assert semantics.checked is True


def test_nested_auto_height_reflows_on_font_provider_and_scale_changes():
    window = Window()
    root = Component()
    column = Column(bounds=Rect(0, 0, 180, 200), cross_alignment=CrossAxisAlignment.STRETCH)
    check = Checkbox("Keep copies", bounds=Rect(0, 0, 180, 26), auto_height=True)
    root.add(column)
    column.add(check)
    mount(window, root)
    assert check.bounds.height == 26
    provider = SimpleNamespace(wrapped_line_count=lambda text, size, family, scale, w, h:
                               2 if scale == 1 else 3)
    window._set_text_shaper(provider)
    assert check.bounds.height == 40
    window._set_scale(1.5)
    assert check.bounds.height == 60
    check.auto_height = False
    assert check.bounds.height == 26
    check.auto_height = True
    window._set_text_shaper(None)
    assert check.bounds.height == 26


@pytest.mark.parametrize("control_type", [Checkbox, RadioButton, Switch])
def test_auto_height_measures_caption_and_keeps_authored_minimum(control_type):
    control = control_type("First\nSecond\nThird", bounds=Rect(0, 0, 190, 28))
    assert control.measure(Size(190, 200)).height == 28
    control.auto_height = True
    assert control.measure(Size(190, 200)) == Size(190, 60)
    control.text = "Short"
    assert control.measure().height == 28
    control.text = "Keep local copies of all completed exports"
    control.set_layout_constraints(max_width=130, max_height=45)
    assert control.measure(Size(500, 400)) == Size(130, 45)
    control.text = ""
    assert control.measure(Size(500, 400)) == Size(130, 28)


@pytest.mark.parametrize("control_type", [Checkbox, RadioButton, Switch])
def test_toggle_caption_uses_complete_lines_and_recenters_after_resize(control_type):
    control = control_type("Keep\r\nlocal copies", key="setting", bounds=Rect(8, 10, 240, 66))

    def caption():
        return next(n for n in control.build_scene_node().children if n.key == "setting:label")

    assert (caption().bounds.y, caption().bounds.height) == (23, 40)
    control.text = "Keep local copies of completed exports"
    control.bounds = Rect(8, 10, 145, 66)
    assert caption().bounds.height > 20
    assert caption().bounds.bottom <= control.bounds.bottom
    assert control.accessible_name == control.text
    control.bounds = Rect(8, 10, 520, 66)
    assert (caption().bounds.y, caption().bounds.height) == (33, 20)
    control.bounds = Rect(8, 10, 145, 32)
    assert (caption().bounds.y, caption().bounds.height) == (16, 20)
    control.text = "One\nTwo\nThree"
    control.bounds = Rect(8, 10, 240, 54)
    assert (caption().bounds.y, caption().bounds.height) == (17, 40)


@pytest.mark.parametrize("size", [(22, 22), (22, 12), (12, 22)])
def test_checkmark_fits_face_and_follows_inherited_palette(size):
    w, h = size
    window = Window()
    root = Component(theme=FUTURE_DARK)
    checkbox = Checkbox("", key="choice", checked=True, bounds=Rect(8, 10, w, h))
    root.add(checkbox)
    mount(window, root)
    for theme in (FUTURE_DARK, FUTURE_LIGHT):
        root.theme = theme
        for enabled in (True, False):
            checkbox.enabled = enabled
            if enabled:
                window.focus_component(checkbox)
            mark = _node(window.scene, "choice:mark")
            face = _node(window.scene, "choice:indicator").bounds
            assert mark.fill == theme.surface_color("on_accent" if enabled else "disabled_text")
            assert not mark.hit_testable
            assert (face.x < mark.bounds.x < mark.bounds.right < face.right
                    and face.y < mark.bounds.y < mark.bounds.bottom < face.bottom)
            assert mark.bounds.x - face.x == pytest.approx(face.right - mark.bounds.right)
            assert mark.bounds.y - face.y == pytest.approx(face.bottom - mark.bounds.bottom)
            assert checkbox.accessible_checked
    checkbox.checked = False
    assert not any(n.key == "choice:mark" for n in window.scene.walk())


def test_locked_radio_dot_and_switch_thumb_follow_the_inherited_disabled_palette():
    root = Component(theme=FUTURE_DARK)
    radio = RadioButton("Balanced", key="quality", bounds=Rect(10, 10, 180, 36), checked=True)
    switch = Switch("Refresh", key="refresh", bounds=Rect(10, 60, 180, 36))
    root.add(radio, switch)
    window = Window()
    mount(window, root)
    radio.enabled = switch.enabled = False
    for theme in (FUTURE_LIGHT, FUTURE_DARK):
        root.theme = theme
        assert _node(window.scene, "quality:mark").fill == theme.surface_color("disabled_text")
        for checked in (True, False):
            switch.checked = checked
            knob = _node(window.scene, "refresh:knob")
            assert knob.fill == theme.surface_color("disabled_text")
            assert switch.accessible_checked is checked
            switch.enabled = True
            enabled_knob = _node(window.scene, "refresh:knob")
            assert enabled_knob.fill == theme.surface_color("on_accent" if checked else "text")
            assert enabled_knob.bounds == knob.bounds
            switch.enabled = False
    radio.enabled = True
    assert _node(window.scene, "quality:mark").fill == FUTURE_DARK.surface_color("on_accent")


@pytest.mark.parametrize("control", [Checkbox, RadioButton, Switch])
def test_toggle_publishes_checked_state_and_dependent_label_together(control):
    window = Window()
    option = control("Light mode", bounds=Rect(0, 0, 180, 36))
    label = Label("Dark", key="preview", bounds=Rect(0, 50, 180, 36))
    mount(window, Component(theme=FUTURE_LIGHT).add(option, label))
    events = []

    def update(event):
        events.append(("changed", event.data["checked"], option.accessible_checked))
        label.text = "Light" if option.checked else "Dark"

    def record(_event):
        events.append(("scene", option.checked, _node(window.scene, "preview").text))

    option.on("changed", update)
    window.on("scene_changed", record)
    option.checked = True
    assert events == [("changed", True, True), ("scene", True, "Light")]
    events.clear()
    option.checked = True
    assert events == []
    option.checked = False
    assert events == [("changed", False, False), ("scene", False, "Dark")]
    events.clear()
    option.toggle()
    assert events == [("changed", True, True), ("scene", True, "Light")]


@pytest.mark.parametrize("pointer", [False, True])
def test_switch_release_commits_the_press_and_appearance_in_one_scene(pointer):
    window = Window()
    switch = Switch("Light mode", bounds=Rect(0, 0, 180, 36))
    root = Component(theme=FUTURE_DARK).add(switch)
    mount(window, root)
    switch.on("changed", lambda _: setattr(root, "theme", FUTURE_LIGHT))
    if pointer:
        _pointer(window, PlatformEventKind.POINTER_DOWN, x=18, y=18)
    else:
        window.focus_component(switch)
        _key(window, PlatformEventKind.KEY_DOWN, 0x20)
    assert switch.pressed and not switch.checked
    scenes = []
    window.on("scene_changed", lambda _: scenes.append(
        (switch.pressed, switch.checked, switch.effective_theme == FUTURE_LIGHT)
    ))
    if pointer:
        _pointer(window, PlatformEventKind.POINTER_UP, x=18, y=18)
    else:
        _key(window, PlatformEventKind.KEY_UP, 0x20)
    assert scenes == [(False, True, True)]


def test_radio_selection_keeps_signal_order_without_an_empty_group_scene():
    window = Window()
    dark = RadioButton("Dark", bounds=Rect(0, 0, 120, 36), checked=True)
    light = RadioButton("Light", bounds=Rect(0, 40, 120, 36))
    mount(window, Component(theme=FUTURE_DARK).add(dark, light))
    events = []
    dark.on("changed", lambda e: events.append(("dark", e.data["checked"])))
    light.on("changed", lambda e: events.append(("light", e.data["checked"])))
    window.on("scene_changed", lambda _: events.append(("scene", dark.checked, light.checked)))
    light.checked = True
    assert events == [("dark", False), ("light", True), ("scene", False, True)]


def test_checkbox_pointer_activation_emits_change_and_rebuilds_scene() -> None:
    window = Window(width=420, height=220)
    root = Component("root")
    checkbox = Checkbox(
        "Telemetry",
        key="telemetry",
        bounds=Rect(20.0, 20.0, 220.0, 40.0),
    )
    root.add(checkbox)
    runtime = mount(window, root)
    changes: list[Event] = []
    checkbox.on("changed", changes.append)
    initial_generation = runtime.generation

    _pointer(window, PlatformEventKind.POINTER_DOWN, x=90.0, y=40.0)
    assert window.focused_component is checkbox
    assert checkbox.pressed is True
    _pointer(window, PlatformEventKind.POINTER_UP, x=90.0, y=40.0)

    assert checkbox.checked is True
    assert checkbox.pressed is False
    assert len(changes) == 1
    assert changes[0].data["old_checked"] is False
    assert changes[0].data["checked"] is True
    assert runtime.generation > initial_generation
    assert window.scene is not None
    assert _node(window.scene, "telemetry:mark")


def test_switch_keyboard_activation_updates_knob_and_semantics() -> None:
    window = Window(width=420, height=220)
    root = Component("root")
    switch = Switch(
        "High refresh mode",
        key="refresh",
        bounds=Rect(20.0, 20.0, 260.0, 40.0),
    )
    root.add(switch)
    mount(window, root)
    window.focus_component(switch)
    assert window.focused_component is switch
    assert window.scene is not None
    before = _node(window.scene, "refresh:knob").bounds.x

    _key(window, PlatformEventKind.KEY_DOWN, 0x20)
    assert switch.pressed is True
    _key(window, PlatformEventKind.KEY_UP, 0x20)

    assert switch.checked is True
    assert switch.pressed is False
    assert window.scene is not None
    after = _node(window.scene, "refresh:knob").bounds.x
    assert after > before
    tree = build_accessibility_tree(root, focused=switch)
    assert tree is not None
    semantics = tree.find("refresh")
    assert semantics is not None
    assert semantics.role is AccessibilityRole.SWITCH
    assert semantics.checked is True
    assert semantics.focused is True


@pytest.mark.parametrize("control", [Checkbox, RadioButton, Switch])
@pytest.mark.parametrize(("backend", "keys", "ordinary_keys"), [
    ("win32", (0x20, 0x0D), (0x55, 0x57, 0x31, 0x24)),
    ("x11", (0x20, 0xFF0D, 0xFF8D, 0xFF80), (ord("u"), ord("w"))),
    ("cocoa", (0x31, 0x24, 0x4C), (0x20, 0x0D)),
])
def test_focused_toggle_uses_its_backend_activation_keys(control, backend, keys, ordinary_keys):
    window = Window()
    option = control("Renderer telemetry", bounds=Rect(10, 10, 220, 40))
    mount(window, option)
    window._platform_backend = SimpleNamespace(name=backend)
    window.focus_component(option)
    changes = []
    option.on("changed", changes.append)

    for code in ordinary_keys:
        _key(window, PlatformEventKind.KEY_DOWN, code)
        assert not option.pressed
        _key(window, PlatformEventKind.KEY_UP, code)
        assert not option.checked and not changes

    for code in keys:
        option.checked = False
        changes.clear()
        _key(window, PlatformEventKind.KEY_DOWN, code)
        _key(window, PlatformEventKind.KEY_DOWN, code)
        assert option.pressed and not option.checked
        _key(window, PlatformEventKind.KEY_UP, code)
        assert not option.pressed and option.checked and option.accessible_checked
        assert len(changes) == 1 and window.focused_component is option


@pytest.mark.parametrize("control", [Checkbox, RadioButton, Switch])
@pytest.mark.parametrize("cancel_on", ["key_down", "key_up"])
def test_parent_can_handle_activation_without_changing_the_setting(control, cancel_on):
    window, form = Window(), Component("settings")
    option = control("Light appearance", bounds=Rect(10, 10, 220, 40))
    form.add(option)
    mount(window, form)
    window.focus_component(option)
    changes = []
    option.on("changed", changes.append)
    unsubscribe = form.on(cancel_on, lambda event: event.prevent_default(), capture=True)

    _key(window, PlatformEventKind.KEY_DOWN, 0x20)
    assert option.pressed is (cancel_on == "key_up")
    _key(window, PlatformEventKind.KEY_UP, 0x20)
    assert not option.pressed and not option.checked and not changes
    assert option.accessible_checked is False and window.focused_component is option

    unsubscribe()
    _key(window, PlatformEventKind.KEY_DOWN, 0x20)
    _key(window, PlatformEventKind.KEY_UP, 0x20)
    assert option.checked and option.accessible_checked and len(changes) == 1


def test_radio_group_keeps_one_checked_and_emits_both_state_changes() -> None:
    root = Component("quality")
    balanced = RadioButton(
        "Balanced",
        key="balanced",
        bounds=Rect(20.0, 20.0, 200.0, 40.0),
        checked=True,
        group="quality",
    )
    quality = RadioButton(
        "Quality",
        key="quality",
        bounds=Rect(20.0, 70.0, 200.0, 40.0),
        group="quality",
    )
    unrelated = RadioButton(
        "Other group",
        key="other",
        bounds=Rect(20.0, 120.0, 200.0, 40.0),
        checked=True,
        group="other",
    )
    root.add(balanced, quality, unrelated)
    balanced_changes: list[Event] = []
    quality_changes: list[Event] = []
    balanced.on("changed", balanced_changes.append)
    quality.on("changed", quality_changes.append)

    quality.checked = True

    assert quality.checked is True
    assert balanced.checked is False
    assert unrelated.checked is True
    assert len(balanced_changes) == 1
    assert balanced_changes[0].data["checked"] is False
    assert len(quality_changes) == 1
    assert quality_changes[0].data["checked"] is True


@pytest.mark.parametrize(("backend", "arrows", "ordinary_key"), [
    ("win32", (0x25, 0x26, 0x27, 0x28), 0x7B),
    ("x11", (0xFF51, 0xFF52, 0xFF53, 0xFF54), 0x25),
    ("cocoa", (0x7B, 0x7E, 0x7C, 0x7D), 0x25),
])
def test_radio_arrows_move_selection_and_focus_within_the_current_group(
    backend, arrows, ordinary_key,
):
    window, root = Window(), Component()
    rect = Rect(10, 10, 120, 32)
    first, disabled, hidden, unfocusable, middle, last = [
        RadioButton(label, bounds=rect) for label in ("A", "B", "C", "D", "E", "F")
    ]
    disabled.enabled = False
    hidden.visible = False
    unfocusable.focusable = False
    other = RadioButton("Other", group="secondary", bounds=rect, checked=True)
    nested = RadioButton("Nested", bounds=rect, checked=True)
    root.add(first, disabled, hidden, other, Component().add(nested), unfocusable, middle, last)
    mount(window, root)
    window._platform_backend = SimpleNamespace(name=backend)
    first.checked = True
    window.focus_component(first)
    changes = []
    middle.on("changed", changes.append)
    left, up, right, down = arrows
    for modifier in ("shift", "ctrl", "alt", "meta"):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=down, **{modifier: True}
        ))
    _key(window, PlatformEventKind.KEY_DOWN, ordinary_key)
    assert window.focused_component is first and first.checked and not changes
    for key, target in ((down, middle), (right, last), (right, first), (up, last), (left, middle)):
        _key(window, PlatformEventKind.KEY_DOWN, key)
        _key(window, PlatformEventKind.KEY_UP, key)
        assert window.focused_component is target and target.accessible_checked
        assert [option for option in (first, middle, last) if option.checked] == [target]
        assert other.checked and nested.checked
    assert [event.data["checked"] for event in changes] == [True, False, True]
    assert changes[0].data["input_event"].source is first
    _key(window, PlatformEventKind.KEY_DOWN, 0x09)
    assert window.focused_component is other


def test_explicit_key_command_takes_precedence_over_raw_radio_arrows():
    rect = Rect(0, 0, 120, 32)
    first = RadioButton("Balanced", bounds=rect, checked=True)
    second = RadioButton("Ultra", bounds=rect)
    window = Window()
    mount(window, Component().add(first, second))
    window._platform_backend = SimpleNamespace(name="x11")
    window.focus_component(first)

    event = PlatformEvent(PlatformEventKind.KEY_DOWN, NativeWindowHandle(1),
                          key_code=0xFF54, editing_code=0)
    window._apply_platform_event(event)
    assert first.checked and window.focused_component is first
    window._apply_platform_event(replace(event, key_code=0xFF99, editing_code=0x28))
    assert second.checked and window.focused_component is second


def test_tab_enters_the_checked_radio_at_the_group_position_and_skips_the_other_members():
    window = Window()
    rect = Rect(0, 0, 120, 32)
    first = RadioButton("Low", bounds=rect)
    selected = RadioButton("High", bounds=rect, checked=True)
    between = Switch("Preview", bounds=rect)
    independent = RadioButton("Local", bounds=rect)
    root = Component().add(first, between, selected, Component().add(independent))
    mount(window, root)
    changes = []
    selected.on("changed", changes.append)
    assert window.focus_next() is selected
    assert window.focus_next() is between
    assert window.focus_next(reverse=True) is selected
    assert window.focus_next(reverse=True) is independent
    window.focus_component(first)
    assert window.focus_next() is between
    selected.enabled = False
    assert window.focus_next(reverse=True) is first
    assert window.focus_next() is between
    assert selected.checked and not first.checked and not changes
    selected.enabled = True
    selected.checked = False
    assert window.focus_next(reverse=True) is first
    assert not first.checked and not selected.checked


def test_radio_arrow_respects_cancelled_keys_and_focus_redirects():
    window, root = Window(), Component()
    first = RadioButton("A", bounds=Rect(0, 0, 120, 32), checked=True)
    second = RadioButton("B", bounds=Rect(0, 40, 120, 32))
    after = Checkbox("Next", bounds=Rect(0, 80, 120, 32))
    root.add(first, second, after)
    mount(window, root)
    window.focus_component(first)
    cancel = root.on("key_down", lambda ev: ev.prevent_default(), capture=True)
    _key(window, PlatformEventKind.KEY_DOWN, 0x28)
    assert window.focused_component is first and first.checked
    cancel()
    lock = root.on("key_down", lambda _: root.set_enabled(False), capture=True)
    _key(window, PlatformEventKind.KEY_DOWN, 0x28)
    assert first.checked and not second.checked
    lock()
    root.enabled = True
    window.focus_component(first)
    second.on("focus_gained", lambda _: window.focus_component(after))
    _key(window, PlatformEventKind.KEY_DOWN, 0x28)
    assert window.focused_component is after and first.checked and not second.checked


def test_disabled_toggle_is_semantic_but_not_interactive() -> None:
    window = Window(width=360, height=180)
    root = Component("root")
    checkbox = Checkbox(
        "Locked",
        key="locked",
        bounds=Rect(20.0, 20.0, 180.0, 40.0),
    )
    checkbox.enabled = False
    root.add(checkbox)
    mount(window, root)

    _pointer(window, PlatformEventKind.POINTER_DOWN, x=60.0, y=40.0)
    _pointer(window, PlatformEventKind.POINTER_UP, x=60.0, y=40.0)

    assert checkbox.checked is False
    assert window.focused_component is None
    assert window.scene is not None
    assert _node(window.scene, "locked").hit_testable is False
    tree = build_accessibility_tree(root)
    assert tree is not None
    semantics = tree.find("locked")
    assert semantics is not None
    assert semantics.enabled is False
    assert semantics.checked is False


def test_toggle_text_updates_automatic_accessible_name() -> None:
    checkbox = Checkbox("Old label", bounds=Rect(0.0, 0.0, 180.0, 40.0))

    checkbox.text = "New label"

    assert checkbox.accessible_name == "New label"


@pytest.mark.parametrize("control", [Checkbox, RadioButton, Switch])
def test_unchecked_toggle_has_a_distinct_edge_on_themed_surfaces(control):
    window = Window()
    card = ThemeSurface(theme=FUTURE_LIGHT, bounds=Rect(0, 0, 240, 90))
    widget = control("Motion", key="option", bounds=Rect(12, 14, 160, 38))
    card.add(widget)
    mount(window, card)
    face_key = "option:track" if control is Switch else "option:indicator"
    for theme in (FUTURE_LIGHT, FUTURE_DARK):
        card.theme = theme
        face = _node(window.scene, face_key)
        edge = _node(window.scene, "option:outline")
        assert not edge.hit_testable and edge.bounds == face.bounds
        assert linear_contrast_ratio(edge.fill, theme.surface_color("surface")) >= 3
        assert linear_contrast_ratio(edge.fill, theme.surface_color("canvas")) >= 3
        assert _node(window.scene, "option:inset").fill == theme.surface_color("raised")
        widget.emit("pointer_enter")
        assert _node(window.scene, "option:inset").fill == theme.surface_color("hover")
        widget.emit("pointer_leave")
        widget.enabled = False
        assert _node(window.scene, face_key).fill == theme.surface_color("disabled")
        assert all(n.key != "option:outline" for n in window.scene.walk())
        widget.enabled = True
    window.focus_component(widget)
    assert _node(window.scene, "option:focus").fill == FUTURE_DARK.surface_color("focus")
    assert all(n.key != "option:outline" for n in window.scene.walk())


def test_toggle_respects_local_contrast_border_and_transparent_faces():
    palette = replace(FUTURE_LIGHT.palette, border="#31487C")
    widget = Checkbox("", key="option", bounds=Rect(0, 0, 22, 22),
                      theme=replace(FUTURE_LIGHT, palette=palette))
    window = Window()
    mount(window, Component(theme=FUTURE_DARK).add(widget))
    assert _node(window.scene, "option:outline").fill == widget.theme.surface_color("border")
    for raised in ("#112233", "#11223377"):
        widget.theme = replace(FUTURE_LIGHT, palette=replace(palette, raised=raised))
        assert _node(window.scene, "option:indicator").fill == widget.theme.surface_color("raised")
        assert all(n.key != "option:outline" for n in window.scene.walk())


@pytest.mark.parametrize("control", [Checkbox, RadioButton, Switch])
@pytest.mark.parametrize("checked", [False, True])
def test_tab_focus_outlines_toggle_without_moving_label_or_hit_target(control, checked):
    window = Window()
    root = Component(theme=FUTURE_DARK)
    widget = control("Motion", key="option", bounds=Rect(12, 14, 160, 38), checked=checked)
    following = Checkbox("Next", bounds=Rect(12, 60, 160, 38))
    root.add(widget, following)
    mount(window, root)
    initial_label = _node(window.scene, "option:label").bounds
    face_key = "option:track" if control is Switch else "option:indicator"
    footprint = _node(window.scene, face_key).bounds
    _key(window, PlatformEventKind.KEY_DOWN, 0x09)
    assert window.focused_component is widget
    for theme in (FUTURE_DARK, FUTURE_LIGHT):
        root.theme = theme
        ring = _node(window.scene, "option:focus")
        assert ring.bounds == footprint and ring.fill == theme.surface_color("focus")
        assert not ring.hit_testable
        assert _node(window.scene, "option:focus-gap").fill == theme.surface_color("canvas")
        assert _node(window.scene, "option:label").bounds == initial_label
        assert window.scene.hit_test(Point(13, 33)).key == "option"
        assert widget.checked == widget.accessible_checked == checked
    _key(window, PlatformEventKind.KEY_DOWN, 0x09)
    assert window.focused_component is following
    assert not any(n.key == "option:focus" for n in window.scene.walk())
    assert _node(window.scene, face_key).bounds == footprint


def test_compact_standalone_switch_keeps_thumb_and_drops_focus_cue_when_disabled():
    window = Window()
    switch = Switch("", key="compact", bounds=Rect(0, 0, 18, 10), checked=True)
    mount(window, switch)
    window.focus_component(switch)
    ring = _node(window.scene, "compact:focus").bounds
    face = _node(window.scene, "compact:track").bounds
    knob = _node(window.scene, "compact:knob").bounds
    assert ring == switch.bounds and knob.width > 0
    assert face.x < knob.x < knob.right < face.right
    switch.enabled = False
    assert not any(n.key.startswith("compact:focus") for n in window.scene.walk())
    assert switch.checked


def test_switch_reverses_from_the_visible_position_and_commits_each_change_immediately():
    window = Window()
    clock = AnimationController(App(), window)
    root = Component(theme=replace(FUTURE_DARK, motion_duration=1))
    switch = Switch("Sync", bounds=Rect(0, 0, 120, 22), key="sync", animations=clock)
    root.add(switch)
    mount(window, root)
    changes = []
    switch.on("changed", lambda e: changes.append((e.data["checked"], switch.accessible_checked)))
    window.focus_component(switch)

    def x():
        return _node(window.scene, "sync:knob").bounds.x

    def paint():
        return (_node(window.scene, "sync:track").fill, _node(window.scene, "sync:knob").fill)

    start = x()
    off = paint()
    label = _node(window.scene, "sync:label").bounds
    _key(window, PlatformEventKind.KEY_DOWN, 0x20)
    _key(window, PlatformEventKind.KEY_UP, 0x20)
    assert changes == [(True, True)] and x() == start
    assert paint() == off
    assert clock.tick(.25) == 1
    first = x()
    clock.tick(.25)
    middle = x()
    halfway = paint()
    assert start < first < middle
    switch.checked = False
    assert x() == middle and changes[-1] == (False, False)
    assert paint() == halfway
    assert clock.tick(.25) == 1
    assert start < x() < middle
    assert clock.tick(.25) == 0 and x() == start
    assert paint() == off
    switch.checked = True
    clock.tick(.5)
    assert x() == pytest.approx(middle)
    assert paint() == halfway
    assert clock.tick(.5) == 0 and x() == pytest.approx(2 * middle - start)
    on = paint()
    assert on == (FUTURE_DARK.surface_color("accent"), FUTURE_DARK.surface_color("on_accent"))
    assert min(off[0].b, on[0].b) < halfway[0].b < max(off[0].b, on[0].b)
    assert len(changes) == 3 and _node(window.scene, "sync:label").bounds == label
    assert window.focused_component is switch
    clock.dispose()


def test_switch_track_uses_current_theme_and_alpha_during_travel():
    window = Window()
    clock = AnimationController(App(), window)
    palette = replace(FUTURE_DARK.palette, raised="#000000", accent="#FFFFFF",
                      text="#FFFFFF", on_accent="#000000")
    root = Component(theme=replace(FUTURE_DARK, palette=palette, motion_duration=1))
    switch = Switch("Sync", bounds=Rect(0, 0, 120, 22), key="sync", animations=clock)
    root.add(switch)
    mount(window, root)
    switch.checked = True
    clock.tick(.25)
    assert _node(window.scene, "sync:knob").fill == Color(1, 1, 1)
    clock.tick(.25)
    assert _node(window.scene, "sync:knob").fill == Color(0, 0, 0)
    assert _node(window.scene, "sync:track").fill == Color(.5, .5, .5)
    # Fully transparent red contributes no tint to a half-visible blue track.
    palette = replace(palette, raised="#FF000000", accent="#0000FF",
                      text="#FF000000", on_accent="#00FF00")
    root.theme = replace(root.theme, palette=palette)
    assert _node(window.scene, "sync:track").fill == Color(0, 0, 1, .5)
    assert _node(window.scene, "sync:knob").fill == Color(0, 1, 0, .5)
    root.theme = replace(root.theme, reduced_motion=True)
    assert _node(window.scene, "sync:track").fill == Color(0, 0, 1)
    assert _node(window.scene, "sync:knob").fill == Color(0, 1, 0)
    assert clock.active_count == 0 and switch.checked
    clock.dispose()


def test_switch_outline_moves_with_the_thumb_and_reverses_without_flashing():
    window = Window()
    clock = AnimationController(App(), window)
    theme = replace(FUTURE_DARK.with_accent("#A4ECCF"), motion_duration=1)
    switch = Switch("Sync", key="sync", bounds=Rect(0, 0, 120, 22), theme=theme,
                    animations=clock)
    mount(window, switch)
    start = _node(window.scene, "sync:outline").fill
    switch.checked = True
    clock.tick(.5)
    middle = _node(window.scene, "sync:outline").fill
    switch.checked = False
    assert _node(window.scene, "sync:outline").fill == middle
    clock.tick(.5)
    assert _node(window.scene, "sync:outline").fill == start
    switch.checked = True
    clock.tick(1)
    assert all(n.key != "sync:outline" for n in window.scene.walk())
    end = _node(window.scene, "sync:track").fill
    for channel in ("r", "g", "b"):
        assert getattr(start, channel) < getattr(middle, channel) < getattr(end, channel)
    clock.dispose()


@pytest.mark.parametrize("interrupt", ["reduced", "duration", "disabled", "hidden",
                                        "unmount", "dispose"])
def test_switch_finishes_travel_when_motion_stops(interrupt):
    window = Window()
    clock = AnimationController(App(), window)
    root = Component(theme=replace(FUTURE_LIGHT, motion_duration=1))
    switch = Switch("Sync", bounds=Rect(0, 0, 140, 22), key="sync", animations=clock)
    root.add(switch)
    mount(window, root)
    switch.checked = True
    assert clock.tick(.5) == 1

    def knob_x():
        return next(n.bounds.x for n in switch.build_scene_node().walk() if n.key == "sync:knob")

    halfway = knob_x()
    if interrupt == "reduced":
        root.theme = replace(root.theme, reduced_motion=True)
    elif interrupt == "duration":
        root.theme = replace(root.theme, motion_duration=0)
    elif interrupt == "disabled":
        switch.enabled = False
    elif interrupt == "hidden":
        switch.visible = False
    elif interrupt == "unmount":
        root.remove(switch)
    else:
        clock.dispose()
    assert clock.active_count == 0 and switch.accessible_checked
    assert knob_x() > halfway
    switch.checked = False
    assert clock.active_count == 0 and not switch.accessible_checked
    assert knob_x() < halfway
    clock.dispose()
