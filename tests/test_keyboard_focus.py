from swirui import App, Autocomplete, CodeEditor, Component, Dialog, Window, mount
from swirui.core import Event, EventPhase
from swirui.platforms import (
    NativeWindowHandle,
    NullPlatformBackend,
    PlatformEvent,
    PlatformEventKind,
)
from swirui.rendering import Color, Rect, Scene, SceneNode, SceneNodeKind


def test_can_focus_tracks_window_membership_and_ancestor_state() -> None:
    window = Window()
    field = Component(focusable=True)
    parent = Component().add(field)
    window.set_root(parent)
    assert window.can_focus(field)
    assert not window.can_focus(parent) and not window.can_focus(None)
    assert not Window().can_focus(field)
    parent.visible = False
    assert not window.can_focus(field)
    parent.visible = True
    parent.enabled = False
    assert not window.can_focus(field)
    parent.enabled = True
    parent.remove(field)
    assert not window.can_focus(field)
    assert window.focused_component is None


def _focused_app() -> tuple[App, NullPlatformBackend, Window, Component, Component, Component]:
    backend = NullPlatformBackend()
    app = App(platform_backend=backend)
    window = Window()
    root = Component("root", key="root")
    panel = Component("panel", key="panel")
    field = Component("field", key="field", focusable=True)
    panel.add(field)
    root.add(panel)
    window.set_root(root)
    app.add_window(window)
    app.start()
    window.focus_component(field)
    return app, backend, window, root, panel, field


def test_keyboard_event_routes_capture_target_and_bubble() -> None:
    app, backend, window, root, panel, field = _focused_app()
    assert window.native_handle is not None
    calls: list[tuple[str, EventPhase]] = []

    root.on("key_down", lambda event: calls.append(("root-capture", event.phase)), capture=True)
    panel.on("key_down", lambda event: calls.append(("panel-capture", event.phase)), capture=True)
    field.on("key_down", lambda event: calls.append(("field-capture", event.phase)), capture=True)
    field.on("key_down", lambda event: calls.append(("field", event.phase)))
    panel.on("key_down", lambda event: calls.append(("panel", event.phase)))
    root.on("key_down", lambda event: calls.append(("root", event.phase)))

    backend.post_event(
        PlatformEvent(
            PlatformEventKind.KEY_DOWN,
            window.native_handle,
            key_code=65,
        )
    )
    app.process_events()

    assert calls == [
        ("root-capture", EventPhase.CAPTURE),
        ("panel-capture", EventPhase.CAPTURE),
        ("field-capture", EventPhase.TARGET),
        ("field", EventPhase.TARGET),
        ("panel", EventPhase.BUBBLE),
        ("root", EventPhase.BUBBLE),
    ]
    app.stop()


def test_non_tab_key_does_not_indent_accept_a_suggestion_or_move_modal_focus():
    bounds = Rect(0, 0, 300, 100)
    editor = CodeEditor("", bounds=bounds)
    search = Autocomplete(items=("Violet",), minimum_prefix_length=0, open_on_focus=True,
                          bounds=bounds)
    dialog = Dialog(bounds=bounds, dialog_bounds=bounds, content=Component().add(editor, search))
    window = Window()
    mount(window, dialog)
    handle = NativeWindowHandle(1)
    letter = PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=9, native_tab=False)
    text = PlatformEvent(PlatformEventKind.TEXT_INPUT, handle, text="v")

    window.focus_component(editor)
    window._apply_platform_event(letter)
    window._apply_platform_event(text)
    assert editor.value == "v" and window.focused_component is editor

    window.focus_component(search)
    window._apply_platform_event(PlatformEvent(PlatformEventKind.KEY_DOWN, handle, key_code=0x28))
    assert search.selected_suggestion == "Violet"
    window._apply_platform_event(letter)
    window._apply_platform_event(text)
    assert search.value == "v" and window.focused_component is search


def test_text_input_routes_only_to_focused_branch() -> None:
    app, backend, window, root, _panel, field = _focused_app()
    assert window.native_handle is not None
    other = Component("other", key="other", focusable=True)
    root.add(other)
    seen: list[tuple[str, str | None]] = []

    field.on(
        "text_input",
        lambda event: seen.append(("field", event.data["event"].text)),
    )
    other.on(
        "text_input",
        lambda event: seen.append(("other", event.data["event"].text)),
    )

    backend.post_event(
        PlatformEvent(
            PlatformEventKind.TEXT_INPUT,
            window.native_handle,
            text="ą",
        )
    )
    app.process_events()

    assert seen == [("field", "ą")]
    app.stop()


def test_keyboard_capture_can_stop_propagation_before_target() -> None:
    app, backend, window, root, _panel, field = _focused_app()
    assert window.native_handle is not None
    calls: list[str] = []

    def stop_at_root(event: Event) -> None:
        calls.append("root")
        event.stop_propagation()

    root.on("key_up", stop_at_root, capture=True)
    field.on("key_up", lambda _event: calls.append("field"))

    backend.post_event(
        PlatformEvent(
            PlatformEventKind.KEY_UP,
            window.native_handle,
            key_code=13,
        )
    )
    app.process_events()

    assert calls == ["root"]
    app.stop()


def test_pointer_down_focuses_focusable_scene_target() -> None:
    backend = NullPlatformBackend()
    app = App(platform_backend=backend)
    window = Window(width=320, height=240)
    root = Component("root", key="root")
    field = Component("field", key="field", focusable=True)
    root.add(field)
    window.set_root(root)

    scene_root = SceneNode("root", SceneNodeKind.GROUP, Rect(0, 0, 320, 240))
    scene_root.add(
        SceneNode(
            "field",
            SceneNodeKind.RECTANGLE,
            Rect(20, 30, 180, 50),
            fill=Color.from_hex("#225588"),
        )
    )
    window.set_scene(Scene(320, 240, scene_root))
    app.add_window(window)
    app.start()
    assert window.native_handle is not None

    backend.post_event(
        PlatformEvent(
            PlatformEventKind.POINTER_DOWN,
            window.native_handle,
            x=40.0,
            y=50.0,
        )
    )
    app.process_events()

    assert window.focused_component is field
    app.stop()


def test_component_focus_lifecycle_and_root_replacement() -> None:
    window = Window()
    root = Component("root")
    first = Component("first", focusable=True)
    second = Component("second", focusable=True)
    root.add(first, second)
    window.set_root(root)
    lifecycle: list[str] = []
    first.on("focus_gained", lambda _event: lifecycle.append("first-gained"))
    first.on("focus_lost", lambda _event: lifecycle.append("first-lost"))
    second.on("focus_gained", lambda _event: lifecycle.append("second-gained"))

    window.focus_component(first)
    window.focus_component(second)

    assert window.focused_component is second
    assert lifecycle == ["first-gained", "first-lost", "second-gained"]

    replacement = Component("replacement")
    window.set_root(replacement)
    assert window.focused_component is None


def test_focus_next_wraps_and_skips_ineligible_components() -> None:
    window = Window()
    root = Component("root")
    first = Component("first", focusable=True)
    disabled = Component("disabled", focusable=True)
    disabled.enabled = False
    hidden = Component("hidden", focusable=True)
    hidden.visible = False
    second = Component("second", focusable=True)
    root.add(first, disabled, hidden, second)
    window.set_root(root)

    assert window.focus_next() is first
    assert window.focus_next() is second
    assert window.focus_next() is first
    assert window.focus_next(reverse=True) is second


def test_focus_traversal_skips_descendants_of_ineligible_ancestors() -> None:
    window = Window()
    root = Component("root")
    first = Component("first", focusable=True)
    disabled_group = Component("disabled-group")
    disabled_group.enabled = False
    nested_disabled = Component("nested-disabled", focusable=True)
    disabled_group.add(nested_disabled)
    hidden_group = Component("hidden-group")
    hidden_group.visible = False
    nested_hidden = Component("nested-hidden", focusable=True)
    hidden_group.add(nested_hidden)
    second = Component("second", focusable=True)
    root.add(first, disabled_group, hidden_group, second)
    window.set_root(root)

    assert window.focus_next() is first
    assert window.focus_next() is second
    assert window.focus_next() is first


def test_tab_only_queries_fields_on_available_pages():
    queries = []

    class Field(Component):
        @property
        def focusable(self):
            queries.append(self.key)
            return super().focusable

    window = Window()
    page = Component()
    field = Field(key="draft", focusable=True)
    page.add(field)
    first, last = (Component(key=key, focusable=True) for key in ("first", "last"))
    window.set_root(Component().add(first, page, last))
    page.visible = False
    assert window.focus_next() is first
    assert window.focus_next() is last
    assert queries == []

    page.enabled = False
    page.visible = True
    assert window.focus_next(reverse=True) is first
    assert queries == []

    page.enabled = True
    assert window.focus_next() is field
    assert queries
    assert window.focus_next() is last


def test_tab_default_action_traverses_and_shift_tab_reverses() -> None:
    backend = NullPlatformBackend()
    app = App(platform_backend=backend)
    window = Window()
    root = Component("root")
    first = Component("first", focusable=True)
    second = Component("second", focusable=True)
    third = Component("third", focusable=True)
    root.add(first, second, third)
    window.set_root(root)
    app.add_window(window)
    app.start()
    assert window.native_handle is not None

    traversed: list[tuple[str | None, bool]] = []
    window.on(
        "keyboard_focus_traversed",
        lambda event: traversed.append(
            (
                event.data["component"].name
                if event.data["component"] is not None
                else None,
                event.data["reverse"],
            )
        ),
    )

    backend.post_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, window.native_handle, key_code=9)
    )
    backend.post_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, window.native_handle, key_code=9)
    )
    backend.post_event(
        PlatformEvent(
            PlatformEventKind.KEY_DOWN,
            window.native_handle,
            key_code=9,
            shift=True,
        )
    )
    app.process_events()

    assert window.focused_component is first
    assert traversed == [("first", False), ("second", False), ("first", True)]
    app.stop()


def test_tab_default_action_can_be_prevented_without_stopping_propagation() -> None:
    app, backend, window, root, panel, field = _focused_app()
    assert window.native_handle is not None
    second = Component("second", focusable=True)
    root.add(second)
    calls: list[str] = []

    def prevent_tab(event: Event) -> None:
        calls.append("field")
        event.prevent_default()

    field.on("key_down", prevent_tab)
    panel.on("key_down", lambda _event: calls.append("panel"))
    root.on("key_down", lambda _event: calls.append("root"))

    backend.post_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, window.native_handle, key_code=9)
    )
    app.process_events()

    assert calls == ["field", "panel", "root"]
    assert window.focused_component is field
    app.stop()


def test_modified_tab_is_left_to_application_shortcuts() -> None:
    app, backend, window, _root, _panel, field = _focused_app()
    assert window.native_handle is not None

    backend.post_event(
        PlatformEvent(
            PlatformEventKind.KEY_DOWN,
            window.native_handle,
            key_code=9,
            ctrl=True,
        )
    )
    app.process_events()

    assert window.focused_component is field
    app.stop()


def test_keyboard_event_heals_focus_after_component_becomes_ineligible() -> None:
    app, backend, window, _root, panel, field = _focused_app()
    assert window.native_handle is not None
    lost: list[str] = []
    field.on("focus_lost", lambda _event: lost.append("lost"))
    panel.visible = False

    backend.post_event(
        PlatformEvent(PlatformEventKind.KEY_DOWN, window.native_handle, key_code=65)
    )
    app.process_events()

    assert window.focused_component is None
    assert lost == ["lost"]
    app.stop()


def test_focus_rejects_component_outside_root_nonfocusable_or_disabled() -> None:
    window = Window()
    root = Component("root")
    inside = Component("inside", focusable=True)
    outside = Component("outside", focusable=True)
    root.add(inside)
    window.set_root(root)

    try:
        window.focus_component(outside)
    except ValueError as exc:
        assert "root tree" in str(exc)
    else:
        raise AssertionError("focus_component accepted a component outside the root tree")

    nonfocusable = Component("nonfocusable")
    root.add(nonfocusable)
    try:
        window.focus_component(nonfocusable)
    except ValueError as exc:
        assert "focusable" in str(exc)
    else:
        raise AssertionError("focus_component accepted a non-focusable component")

    inside.enabled = False
    try:
        window.focus_component(inside)
    except ValueError as exc:
        assert "enabled and visible" in str(exc)
    else:
        raise AssertionError("focus_component accepted a disabled component")
