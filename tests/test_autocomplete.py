from __future__ import annotations

import pytest

from swirui import Autocomplete as PublicAutocomplete
from swirui import AutocompleteProvider as PublicAutocompleteProvider
from swirui import Button, Panel, Window, mount
from swirui.platforms import NativeWindowHandle, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering.geometry import Point, Rect
from swirui.rendering.scene import SceneNodeKind
from swirui.widgets import Autocomplete as WidgetsAutocomplete
from swirui.widgets import AutocompleteProvider as WidgetsAutocompleteProvider
from swirui.widgets.autocomplete import Autocomplete, AutocompleteProvider

_WINDOW = NativeWindowHandle(1)


def test_autocomplete_public_api_exports_retained_component() -> None:
    assert PublicAutocomplete is Autocomplete
    assert WidgetsAutocomplete is Autocomplete
    assert PublicAutocompleteProvider is AutocompleteProvider
    assert WidgetsAutocompleteProvider is AutocompleteProvider


def _event(
    kind: PlatformEventKind,
    *,
    key_code: int | None = None,
    text: str | None = None,
    ctrl: bool = False,
) -> PlatformEvent:
    return PlatformEvent(
        kind=kind,
        window=_WINDOW,
        key_code=key_code,
        text=text,
        ctrl=ctrl,
    )


def test_autocomplete_filters_prefix_and_renders_bounded_popup() -> None:
    control = Autocomplete(
        "",
        bounds=Rect(10.0, 20.0, 320.0, 44.0),
        items=("Alpha", "Alpine", "Beta"),
        max_suggestions=2,
    )
    control.emit("focus_gained")
    typed = control.emit(
        "text_input",
        event=_event(PlatformEventKind.TEXT_INPUT, text="a"),
    )
    scene = control.build_scene_node()
    suggestion_nodes = [
        node
        for node in scene.walk()
        if node.kind is SceneNodeKind.TEXT and ":suggestion:" in node.key
    ]

    assert typed.default_prevented
    assert control.value == "a"
    assert control.suggestions == ("Alpha", "Alpine")
    assert control.suggestions_open
    assert not scene.clip_to_bounds
    assert [node.text for node in suggestion_nodes] == ["Alpha", "Alpine"]
    assert "2 suggestions" in (control.accessible_value_text or "")


def test_autocomplete_keyboard_selection_accepts_suggestion() -> None:
    control = Autocomplete(
        "sw",
        bounds=Rect(0.0, 0.0, 360.0, 44.0),
        items=("SwirUI", "SwirEngine", "Something"),
    )
    accepted: list[str] = []
    control.on(
        "suggestion_accepted",
        lambda event: accepted.append(str(event.data["suggestion"])),
    )
    control.emit("focus_gained")

    down = control.emit(
        "key_down",
        event=_event(PlatformEventKind.KEY_DOWN, key_code=0x28),
    )
    control.emit("key_down", event=PlatformEvent(
        PlatformEventKind.KEY_DOWN, NativeWindowHandle(1), key_code=0x09, native_tab=False,
    ))
    assert control.value == "sw" and not accepted
    enter = control.emit(
        "key_down",
        event=_event(PlatformEventKind.KEY_DOWN, key_code=0x0D),
    )

    assert down.default_prevented
    assert enter.default_prevented
    assert control.value == "SwirUI"
    assert accepted == ["SwirUI"]
    assert not control.suggestions_open
    assert control.selected_suggestion is None


def test_autocomplete_read_only_does_not_swallow_unaccepted_tab() -> None:
    control = Autocomplete(
        "sw",
        bounds=Rect(0.0, 0.0, 360.0, 44.0),
        items=("SwirUI", "SwirEngine"),
        read_only=True,
    )
    accepted: list[str] = []
    control.on(
        "suggestion_accepted",
        lambda event: accepted.append(str(event.data["suggestion"])),
    )
    control.emit("focus_gained")
    control.emit(
        "key_down",
        event=_event(PlatformEventKind.KEY_DOWN, key_code=0x28),
    )

    tab = control.emit(
        "key_down",
        event=_event(PlatformEventKind.KEY_DOWN, key_code=0x09),
    )

    assert not tab.default_prevented
    assert control.value == "sw"
    assert accepted == []
    assert control.suggestions_open


def test_shift_tab_leaves_highlighted_suggestion_without_committing() -> None:
    window = Window()
    root = Panel(bounds=Rect(0, 0, 400, 220))
    before = Button("Before", bounds=Rect(10, 10, 100, 32))
    field = Autocomplete("sw", items=("SwirUI", "SwirEngine"), bounds=Rect(10, 60, 260, 44))
    after = Button("After", bounds=Rect(10, 170, 100, 32))
    root.add(before, field, after)
    mount(window, root)
    window.focus_component(field)
    accepted = []
    field.on("suggestion_accepted", lambda event: accepted.append(event.data["suggestion"]))

    def press(key_code: int, *, shift: bool = False) -> None:
        window._apply_platform_event(
            PlatformEvent(PlatformEventKind.KEY_DOWN, _WINDOW, key_code=key_code, shift=shift)
        )

    press(0x28)
    assert field.selected_suggestion == "SwirUI"
    press(0x09, shift=True)
    assert window.focused_component is before
    assert field.value == "sw" and not field.suggestions_open and not accepted

    press(0x09)
    assert window.focused_component is field
    press(0x28)
    press(0x09)
    assert window.focused_component is field and field.value == "SwirUI"
    assert accepted == ["SwirUI"] and not field.suggestions_open
    press(0x09)
    assert window.focused_component is after


def test_tab_leaves_a_filtered_query_when_its_highlighted_suggestion_disappears() -> None:
    window = Window()
    field = Autocomplete(items=("Build a new workspace", "Design a calmer canvas"),
                         bounds=Rect(10, 10, 300, 44), open_on_focus=True)
    after = Button("Appearance", bounds=Rect(10, 130, 120, 32))
    root = Panel(bounds=Rect(0, 0, 400, 200))
    root.add(field, after)
    mount(window, root)
    window.focus_component(field)
    accepted = []
    field.on("suggestion_accepted", lambda event: accepted.append(event.data["suggestion"]))

    window._apply_platform_event(_event(PlatformEventKind.KEY_DOWN, key_code=0x28))
    assert field.selected_suggestion == "Build a new workspace"
    window._apply_platform_event(_event(PlatformEventKind.TEXT_INPUT, text="D"))
    assert field.suggestions == ("Design a calmer canvas",) and field.suggestions_open
    assert field.selected_suggestion is None
    assert "selected" not in (field.accessible_value_text or "")
    window._apply_platform_event(_event(PlatformEventKind.KEY_DOWN, key_code=0x09))
    assert window.focused_component is after and field.value == "D"
    assert not accepted and not field.suggestions_open


def test_provider_reordering_keeps_the_highlight_on_the_chosen_text() -> None:
    matches = ["Swift", "SwirUI", "Switch"]
    field = Autocomplete("Sw", bounds=Rect(10, 10, 300, 44), provider=lambda *_: matches)
    field.emit("focus_gained")
    for _ in range(2):
        field.emit("key_down", event=_event(PlatformEventKind.KEY_DOWN, key_code=0x28))
    assert field.selected_suggestion == "SwirUI"
    matches[:] = ["Swatch", "Switch", "SwirUI", "Swift"]
    field.refresh_suggestions()
    assert field.selected_suggestion == "SwirUI"
    assert "selected 3: SwirUI" in (field.accessible_value_text or "")
    field.emit("key_down", event=_event(PlatformEventKind.KEY_DOWN, key_code=0x0D))
    assert field.value == "SwirUI"


def test_autocomplete_ctrl_space_forces_open_and_escape_closes() -> None:
    control = Autocomplete(
        "",
        bounds=Rect(0.0, 0.0, 300.0, 44.0),
        items=("one", "two", "three"),
        minimum_prefix_length=3,
        max_suggestions=2,
    )
    control.emit("focus_gained")
    assert not control.suggestions_open

    forced = control.emit(
        "key_down",
        event=_event(
            PlatformEventKind.KEY_DOWN,
            key_code=0x20,
            ctrl=True,
        ),
    )
    assert forced.default_prevented
    assert control.suggestions == ("one", "two")
    assert control.selected_suggestion == "one"

    escaped = control.emit(
        "key_down",
        event=_event(PlatformEventKind.KEY_DOWN, key_code=0x1B),
    )
    assert escaped.default_prevented
    assert not control.suggestions_open


@pytest.mark.parametrize("release", ["same", "another row", "outside", "capture lost", "changed"])
def test_popup_click_accepts_only_the_pressed_suggestion(release: str) -> None:
    window = Window()
    panel = Panel(bounds=Rect(0, 0, 400, 240))
    field = Autocomplete("Sw", items=("SwirUI", "SwirEngine", "SwirRoot"),
                         bounds=Rect(16, 12, 260, 42), z_index=5, key="ideas")
    field.visual_offset = Point(10, 20)
    underneath = Button("Underlying action", bounds=Rect(12, 54, 300, 140))
    panel.add(underneath, field)
    mount(window, panel)
    window.focus_component(field)
    accepted = []
    clicks = []
    field.on("suggestion_accepted", lambda event: accepted.append(event.data["suggestion"]))
    underneath.on("click", lambda _: clicks.append(True))
    assert window.scene is not None
    rows = {node.key: node.bounds for node in window.scene.walk()}
    middle = rows["ideas:suggestion:1"]
    y = middle.y + middle.height / 2
    # The entire row is clickable, including the padding to the left of the text.
    x = rows["ideas:suggestions"].x + 2

    def pointer(kind: PlatformEventKind, y: float) -> None:
        window._apply_platform_event(PlatformEvent(
            kind, _WINDOW, x=x, y=y, button=PointerButton.LEFT,
        ))

    pointer(PlatformEventKind.POINTER_DOWN, y)
    assert window.pointer_capture_component is field and window.focused_component is field
    assert field.selected_suggestion == "SwirEngine" and field.value == "Sw"
    if release == "outside":
        y = underneath.bounds.bottom - 2
    elif release == "another row":
        y += middle.height
    elif release == "capture lost":
        window.release_pointer_capture()
    elif release == "changed":
        field.items = ("SwirUI", "SwirStudio", "SwirRoot")
    pointer(PlatformEventKind.POINTER_UP, y)
    assert window.pointer_capture_component is None
    assert window.focused_component is field and not clicks
    if release == "same":
        assert accepted == ["SwirEngine"] and field.value == "SwirEngine"
        assert not field.suggestions_open
    else:
        assert not accepted and field.value == "Sw" and field.suggestions_open


@pytest.mark.parametrize("mode", ["right button", "read only", "disabled parent"])
def test_non_editing_popup_clicks_preserve_the_query(mode: str) -> None:
    window = Window()
    panel = Panel(bounds=Rect(0, 0, 400, 240))
    field = Autocomplete("Sw", items=("SwirUI",), bounds=Rect(16, 12, 260, 42),
                         read_only=mode == "read only")
    panel.add(field)
    mount(window, panel)
    field.open_suggestions()
    if mode == "disabled parent":
        panel.set_enabled(False)
    assert window.scene is not None
    row = next(node for node in window.scene.walk() if node.key.endswith(":suggestion:0"))
    x, y = row.bounds.x + 2, row.bounds.y + 4
    if mode == "disabled parent":
        assert window.scene.hit_test_xy(x, y) is None
    for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
        window._apply_platform_event(PlatformEvent(
            kind, _WINDOW, x=x, y=y,
            button=PointerButton.RIGHT if mode == "right button" else PointerButton.LEFT,
        ))
        assert window.pointer_capture_component is None
    assert field.value == "Sw" and field.selected_suggestion is None


def test_autocomplete_provider_is_bounded_deduplicated_and_receives_caret() -> None:
    calls: list[tuple[str, int]] = []

    def provider(value: str, caret: int):
        calls.append((value, caret))
        yield "apple"
        yield "APPLE"
        yield "application"
        yield "apricot"
        yield from (f"app-{index}" for index in range(2_000))

    control = Autocomplete(
        "ap",
        bounds=Rect(0.0, 0.0, 320.0, 44.0),
        provider=provider,
        max_suggestions=3,
    )
    control.emit("focus_gained")

    assert calls[-1] == ("ap", 2)
    assert control.suggestions == ("apple", "application", "apricot")
    assert len(control.suggestions) == 3


def test_static_matches_can_fill_the_popup_without_calling_the_provider() -> None:
    def provider(value: str, caret: int):
        pytest.fail("Static matches already filled the popup")

    control = Autocomplete(
        "ap",
        bounds=Rect(0.0, 0.0, 320.0, 44.0),
        items=("AP", "Apple", "APPLE", "Banana", "Apricot"),
        provider=provider,
        max_suggestions=2,
    )
    control.open_suggestions()
    assert control.suggestions == ("Apple", "Apricot")


def test_provider_iteration_stops_as_soon_as_the_last_slot_is_filled() -> None:
    def provider(value: str, caret: int):
        yield from ("Apple", "pear", "AP", "Apricot")
        pytest.fail("Fetching another candidate after filling the last slot")

    control = Autocomplete(
        "ap",
        bounds=Rect(0.0, 0.0, 320.0, 44.0),
        items=("APPLE",),
        provider=provider,
        max_suggestions=2,
    )
    control.open_suggestions()
    assert control.suggestions == ("APPLE", "Apricot")


def test_provider_scan_limit_applies_even_with_no_matches() -> None:
    examined = []

    def provider(value: str, caret: int):
        for index in range(1025):
            examined.append(index)
            yield "Apricot" if index == 1024 else "Pear"

    control = Autocomplete("ap", bounds=Rect(0, 0, 320, 44), provider=provider)
    control.open_suggestions()
    assert not control.suggestions and not control.suggestions_open
    assert len(examined) == 1024


def test_autocomplete_case_sensitive_matching_and_focus_loss() -> None:
    control = Autocomplete(
        "Sw",
        bounds=Rect(0.0, 0.0, 320.0, 44.0),
        items=("SwirUI", "swirl", "Switch"),
        case_sensitive=True,
    )
    control.emit("focus_gained")

    assert control.suggestions == ("SwirUI", "Switch")
    control.emit("focus_lost")
    assert not control.suggestions_open


def test_autocomplete_case_insensitive_matching_excludes_current_identity() -> None:
    control = Autocomplete(
        "swirui",
        bounds=Rect(0.0, 0.0, 320.0, 44.0),
        items=("SwirUI", "SwirEngine", "SWIRUI"),
        case_sensitive=False,
    )
    control.emit("focus_gained")

    assert control.suggestions == ()


def test_autocomplete_programmatic_changes_stay_closed_while_unfocused() -> None:
    control = Autocomplete(
        "sw",
        bounds=Rect(0.0, 0.0, 320.0, 44.0),
        items=("SwirUI", "SwirEngine"),
    )
    control.emit("focus_gained")
    assert control.suggestions_open

    control.emit("focus_lost")
    assert not control.suggestions_open

    control.value = "s"
    control.items = ("SwirUI", "SwirPhotoClean")
    control.provider = lambda value, caret: (f"{value}-{caret}",)

    assert not control.suggestions_open

    control.emit("focus_gained")
    assert control.suggestions == ("SwirUI", "SwirPhotoClean", "s-1")
    assert control.suggestions_open


def test_autocomplete_rejects_invalid_configuration() -> None:
    bounds = Rect(0.0, 0.0, 320.0, 44.0)

    with pytest.raises(ValueError, match="minimum_prefix_length"):
        Autocomplete(bounds=bounds, minimum_prefix_length=-1)

    with pytest.raises(ValueError, match="max_suggestions"):
        Autocomplete(bounds=bounds, max_suggestions=0)

    with pytest.raises(ValueError, match="max_suggestions"):
        Autocomplete(bounds=bounds, max_suggestions=33)

    with pytest.raises(TypeError, match="provider"):
        Autocomplete(bounds=bounds, provider=object())  # type: ignore[arg-type]
