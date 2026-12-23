import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    Button,
    Component,
    Label,
    Modal,
    RangeSlider,
    ScrollView,
    Slider,
    Window,
    build_accessibility_tree,
    mount,
    state_transaction,
)
from swirui.core import AccessibilityRole, Event
from swirui.platforms import (
    NativeWindowHandle,
    PlatformEvent,
    PlatformEventKind,
    PointerButton,
)
from swirui.rendering import Color, LinearGradient, Point, Rect, Scene, SceneNode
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


def _key(window: Window, key_code: int, *, shift: bool = False) -> None:
    window._apply_platform_event(
        PlatformEvent(
            PlatformEventKind.KEY_DOWN,
            NativeWindowHandle(1),
            key_code=key_code,
            shift=shift,
        )
    )


@pytest.mark.parametrize("interval", [False, True])
def test_slider_and_dependent_label_commit_one_scene_per_change(interval):
    window = Window(width=420, height=180)
    bounds = Rect(20, 20, 300, 44)
    slider = RangeSlider(bounds=bounds) if interval else Slider(bounds=bounds, value=25)
    label = Label("25", bounds=Rect(20, 80, 300, 40))
    root = Component("root")
    root.add(slider, label)
    mount(window, root)
    window.focus_component(slider)
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=90, y=42)

    def value():
        return slider.lower_value if interval else slider.value

    changes = []
    scenes = []

    def update(_event):
        changes.append(value())
        label.text = str(int(value()))

    slider.on("changed", update)
    window.on("scene_changed", lambda _: scenes.append((value(), label.text)))

    if interval:
        slider.lower_value = 26
    else:
        slider.value = 26
    assert scenes == [(26, "26")]
    _key(window, 0x27)
    assert scenes[-1] == (27, "27")
    for kind, x in (
        (PlatformEventKind.POINTER_DOWN, 60),
        (PlatformEventKind.POINTER_MOVE, 85),
        (PlatformEventKind.POINTER_UP, 100),
    ):
        _pointer(window, kind, x=x, y=42)
    assert len(changes) == 5
    assert scenes == [(v, str(int(v))) for v in changes]
    with state_transaction():
        _key(window, 0x27)
        _key(window, 0x27)
        assert len(changes) == 7
        assert len(scenes) == 5
    assert scenes[5:] == [(value(), str(int(value())))]


def test_slider_compiles_visuals_and_numeric_accessibility() -> None:
    root = Component("root")
    slider = Slider(
        key="volume",
        bounds=Rect(20.0, 30.0, 300.0, 44.0),
        value=35.0,
        accessible_name="Volume",
    )
    root.add(slider)

    scene = compile_component_scene(root, width=400.0, height=160.0)
    tree = build_accessibility_tree(root)

    assert scene is not None
    assert scene.hit_test(Point(100.0, 50.0)) is not None
    assert _node(scene, "volume:track").hit_testable is False
    assert _node(scene, "volume:fill").bounds.width > 0.0
    assert _node(scene, "volume:thumb").bounds.width == slider.thumb_size
    assert tree is not None
    semantics = tree.find("volume")
    assert semantics is not None
    assert semantics.role is AccessibilityRole.SLIDER
    assert semantics.name == "Volume"
    assert semantics.value == 35.0
    assert semantics.min_value == 0.0
    assert semantics.max_value == 100.0
    assert semantics.value_text == "35"


def test_slider_pointer_and_keyboard_update_value_and_rebuild_scene() -> None:
    window = Window(width=420, height=180)
    root = Component("root")
    slider = Slider(
        key="gain",
        bounds=Rect(20.0, 20.0, 300.0, 44.0),
        value=0.0,
        step=5.0,
    )
    root.add(slider)
    runtime = mount(window, root)
    changes: list[Event] = []
    slider.on("changed", changes.append)
    initial_generation = runtime.generation

    _pointer(window, PlatformEventKind.POINTER_DOWN, x=170.0, y=42.0)
    _pointer(window, PlatformEventKind.POINTER_UP, x=170.0, y=42.0)

    assert window.focused_component is slider
    assert slider.value == 50.0
    assert changes
    assert runtime.generation > initial_generation

    _key(window, 0x27)
    assert slider.value == 55.0
    _key(window, 0x24)
    assert slider.value == 0.0
    _key(window, 0x23)
    assert slider.value == 100.0
    assert window.scene is not None
    assert _node(window.scene, "gain:thumb")


def test_range_slider_selects_nearest_thumb_and_preserves_order() -> None:
    window = Window(width=460, height=200)
    root = Component("root")
    slider = RangeSlider(
        key="range",
        bounds=Rect(20.0, 20.0, 320.0, 44.0),
        lower_value=20.0,
        upper_value=80.0,
        step=5.0,
        accessible_name="Allowed range",
    )
    root.add(slider)
    mount(window, root)

    _pointer(window, PlatformEventKind.POINTER_DOWN, x=300.0, y=42.0)
    _pointer(window, PlatformEventKind.POINTER_UP, x=300.0, y=42.0)

    assert window.focused_component is slider
    assert slider.active_thumb == "upper"
    assert slider.upper_value == 90.0
    assert slider.lower_value == 20.0

    slider.lower_value = 95.0
    assert slider.lower_value == 90.0
    assert slider.upper_value == 90.0
    assert slider.active_thumb == "lower"
    _key(window, 0x25)
    assert slider.lower_value == 85.0

    tree = build_accessibility_tree(root, focused=slider)
    assert tree is not None
    semantics = tree.find("range")
    assert semantics is not None
    assert semantics.role is AccessibilityRole.SLIDER
    assert semantics.value is None
    assert semantics.min_value == 0.0
    assert semantics.max_value == 100.0
    assert semantics.value_text == "85–90"
    assert semantics.focused is True


@pytest.mark.parametrize("active,scale", [("lower", 1), ("upper", 2)])
def test_range_hover_previews_nearest_thumb_without_moving_keyboard_focus(active, scale):
    window = Window(width=320, height=120)
    window._set_scale(scale)
    slider = RangeSlider(key="range", bounds=Rect(20, 20, 218, 40), lower_value=20,
                         upper_value=60, theme=FUTURE_DARK)
    runtime = mount(window, slider)
    window.focus_component(slider)
    if active == "upper":
        _key(window, 0x09)
    initial = build_accessibility_tree(slider, focused=slider)
    changes = []
    slider.on("changed", changes.append)

    def move(x, preview, updates):
        before = runtime.generation
        _pointer(window, PlatformEventKind.POINTER_MOVE, x=x * scale, y=40 * scale)
        assert runtime.generation == before + updates
        for name in ("lower", "upper"):
            thumb = _node(window.scene, f"range:{name}:thumb")
            token = "accent_hover" if name == preview else "text"
            assert thumb.fill == FUTURE_DARK.surface_color(token)
        assert window.focused_component is slider and slider.active_thumb == active
        assert build_accessibility_tree(slider, focused=slider) == initial
        assert (slider.lower_value, slider.upper_value) == (20, 60) and not changes

    # Centers are at 69 and 149. The tie is at 109, not the track center (129).
    opposite = "upper" if active == "lower" else "lower"
    move(149 if active == "lower" else 69, opposite, 1)
    move(110 if active == "lower" else 108, opposite, 0)
    move(109, active, 1)
    move(69 if active == "lower" else 149, active, 0)
    move(260, None, 1)


@pytest.mark.parametrize("theme", [FUTURE_DARK, FUTURE_LIGHT])
def test_slider_value_tip_reserves_space_and_stays_in_bounds(theme):
    window = Window(width=320, height=120)
    slider = Slider(key="level", bounds=Rect(20, 20, 218, 66), step=.01, theme=theme,
                    value_tip=lambda value: f"{value:g} dB")
    mount(window, slider)
    track = _node(window.scene, "level:track").bounds
    assert not any(":tip" in n.key for n in window.scene.walk())
    window.focus_component(slider)
    for value in (0, 88.88, 100):
        slider.value = value
        box = _node(window.scene, "level:tip")
        text = _node(window.scene, "level:tip:text")
        assert text.text == f"{value:g} dB"
        assert box.fill == theme.surface_color("accent")
        assert text.fill == theme.text_color("on_accent")
        assert not box.hit_testable and not text.hit_testable
        assert slider.bounds.x <= box.bounds.x < box.bounds.right <= slider.bounds.right
        assert slider.bounds.y == box.bounds.y
        assert box.bounds.bottom < _node(window.scene, "level:focus").bounds.y
        assert text.bounds.x + text.bounds.width / 2 == pytest.approx(
            box.bounds.x + box.bounds.width / 2)
        assert _node(window.scene, "level:track").bounds == track
    slider.enabled = False
    assert not any(":tip" in n.key or ":halo" in n.key for n in window.scene.walk())


def test_value_tip_changes_at_runtime_and_never_clips_a_reading():
    window = Window(width=320, height=120)
    slider = Slider(key="gain", bounds=Rect(20, 20, 100, 60))
    mount(window, slider)
    window.focus_component(slider)
    compact = _node(window.scene, "gain:track").bounds
    with pytest.raises(TypeError, match="value_tip"):
        slider.value_tip = "percent"
    for text in ("", "long value " * 10, "10\ndB"):
        slider.value_tip = lambda _, text=text: text
        assert not any(":tip" in n.key for n in window.scene.walk())
    slider.value_tip = lambda value: f"{value:g}%"
    assert _node(window.scene, "gain:tip:text").text == "0%"
    slider.value_tip = None
    assert _node(window.scene, "gain:track").bounds == compact
    assert not any(":tip" in n.key for n in window.scene.walk())
    slider.bounds = Rect(20, 20, 100, 40)
    slider.value_tip = str
    assert _node(window.scene, "gain:track").bounds.y == 37
    assert not any(":tip" in n.key for n in window.scene.walk())


def test_range_tip_follows_keyboard_and_pointer_independently_of_focus():
    window = Window(width=320, height=120)
    slider = RangeSlider(key="range", bounds=Rect(20, 20, 218, 66),
                         value_tip=lambda value: f"{value:g}%")
    runtime = mount(window, slider)
    window.focus_component(slider)

    def readings():
        return [node.text for node in window.scene.walk() if node.key.endswith(":tip:text")]

    assert readings() == ["25%"]
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=179, y=66)
    assert readings() == ["75%"] and slider.active_thumb == "lower"
    halo = _node(window.scene, "range:upper:halo")
    assert not halo.hit_testable
    generation = runtime.generation
    _key(window, 0x27)
    assert readings() == ["26%"] and runtime.generation == generation + 1
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=179, y=66)
    assert readings() == ["26%"] and runtime.generation == generation + 1
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=179, y=67)
    assert readings() == ["75%"]
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=60, y=67)
    _key(window, 0x09)
    assert readings() == ["75%"] and slider.active_thumb == "upper"
    _pointer(window, PlatformEventKind.POINTER_DOWN, x=179, y=66)
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=300, y=110)
    assert readings() == ["100%"]
    _pointer(window, PlatformEventKind.POINTER_UP, x=300, y=110)
    window.focus_component(None)
    assert readings() == []


def test_range_tip_tracks_content_scrolling_beneath_a_stationary_pointer():
    window = Window(width=320, height=120)
    view = ScrollView(bounds=Rect(0, 0, 180, 100), content_width=350)
    slider = RangeSlider(key="range", bounds=Rect(20, 20, 218, 66), value_tip=str)
    view.add(slider)
    mount(window, view)
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=110, y=66)
    assert _node(window.scene, "range:lower:tip:text").text == "25.0"
    view.scroll_to(x=55)
    assert _node(window.scene, "range:upper:tip:text").text == "75.0"
    assert slider.active_thumb == "lower"


def test_range_tip_stays_on_dragged_handle_when_listener_updates_opposite_limit():
    window = Window(width=320, height=120)
    slider = RangeSlider(key="range", bounds=Rect(20, 20, 218, 66), value_tip=str)
    mount(window, slider)

    def update_other(event):
        if event.data["active_thumb"] == "lower":
            slider.upper_value = 85

    slider.on("changed", update_other)
    _pointer(window, PlatformEventKind.POINTER_DOWN, x=79, y=66)
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=89, y=115)
    assert slider.lower_value == 30 and slider.upper_value == 85
    assert slider.active_thumb == "lower"
    assert _node(window.scene, "range:lower:tip:text").text == "30.0"
    _pointer(window, PlatformEventKind.POINTER_UP, x=89, y=115)


def test_range_hover_stays_on_grabbed_thumb_until_release():
    window = Window(width=320, height=120)
    slider = RangeSlider(key="range", bounds=Rect(20, 20, 218, 40), lower_value=25,
                         upper_value=35, step=5, theme=FUTURE_LIGHT)
    mount(window, slider)
    # Grab the right edge of the lower thumb (center 79) and drag it to 89.
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=87, y=40)
    _pointer(window, PlatformEventKind.POINTER_DOWN, x=87, y=40)
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=96, y=40)
    assert (slider.lower_value, slider.upper_value) == (30, 35)
    assert window.pointer_capture_component is slider
    # The upper thumb at 99 is now closer, but the lower thumb owns the drag.
    hover = FUTURE_LIGHT.surface_color("accent_hover")
    idle = FUTURE_LIGHT.surface_color("text")
    assert _node(window.scene, "range:lower:thumb").fill == hover
    assert _node(window.scene, "range:upper:thumb").fill == idle
    _pointer(window, PlatformEventKind.POINTER_UP, x=96, y=40)
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=97, y=40)
    assert window.pointer_capture_component is None and slider.active_thumb == "lower"
    assert _node(window.scene, "range:lower:thumb").fill == idle
    assert _node(window.scene, "range:upper:thumb").fill == hover


@pytest.mark.parametrize("thumb", ["single", "lower", "upper"])
@pytest.mark.parametrize("offset", [-8, 8])
def test_grabbing_a_thumb_keeps_its_offset_until_release(thumb, offset):
    bounds = Rect(20, 20, 218, 40)  # The track runs from 29 to 229, two pixels per step.
    slider = (Slider(bounds=bounds, value=42) if thumb == "single" else
              RangeSlider(bounds=bounds, lower_value=25, upper_value=75))
    attribute = "value" if thumb == "single" else thumb + "_value"
    initial = getattr(slider, attribute)
    grab = 29 + 2 * initial + offset
    window = Window(width=300, height=120)
    mount(window, slider)
    changes = []
    slider.on("changed", lambda event: changes.append(getattr(slider, attribute)))

    _pointer(window, PlatformEventKind.POINTER_DOWN, x=grab, y=40)
    assert getattr(slider, attribute) == initial and not changes
    if thumb != "single":
        assert slider.active_thumb == thumb
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=grab + 12, y=40)
    _pointer(window, PlatformEventKind.POINTER_UP, x=grab + 18, y=80)
    assert changes == [initial + 6, initial + 9]
    assert window.pointer_capture_component is None

    # A new press above the handle is a track click, even within its horizontal span.
    track_x = 29 + 2 * (initial + 9) + offset
    _pointer(window, PlatformEventKind.POINTER_DOWN, x=track_x, y=23)
    _pointer(window, PlatformEventKind.POINTER_UP, x=track_x, y=23)
    assert changes == [initial + 6, initial + 9, initial + 9 + offset / 2]


@pytest.mark.parametrize("direction", [-1, 1])
def test_drag_reopens_coincident_handles_without_jumping_or_switching_ends(direction):
    window = Window(width=360, height=120)
    slider = RangeSlider(bounds=Rect(20, 20, 218, 40), lower_value=50, upper_value=50, step=5)
    mount(window, slider)
    # Start with the handle that cannot move in the requested direction.
    if direction < 0:
        slider.upper_value = 50
    changes = []
    slider.on("changed", lambda event: changes.append(event.data["active_thumb"]))
    # The shared center is x=129. Grab the opposite edge of the painted handle.
    grab = 129 - direction * 8
    _pointer(window, PlatformEventKind.POINTER_DOWN, x=grab, y=40)
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=grab - direction * 2, y=40)
    assert (slider.lower_value, slider.upper_value) == (50, 50) and not changes
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=grab + direction * 40, y=40)
    thumb = "upper" if direction > 0 else "lower"
    assert (slider.lower_value, slider.upper_value) == ((50, 70) if direction > 0 else (30, 50))
    assert slider.active_thumb == thumb and changes == [thumb]
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=grab - direction * 80, y=40)
    assert (slider.lower_value, slider.upper_value) == (50, 50)
    _pointer(window, PlatformEventKind.POINTER_UP, x=grab - direction * 90, y=40)
    assert changes == [thumb, thumb] and window.pointer_capture_component is None

    # A fresh drag can open the other side, including with no intervening move event.
    _pointer(window, PlatformEventKind.POINTER_DOWN, x=129, y=40)
    _pointer(window, PlatformEventKind.POINTER_UP, x=129 - direction * 40, y=40)
    assert (slider.lower_value, slider.upper_value) == ((30, 50) if direction > 0 else (50, 70))


def test_track_click_opens_a_collapsed_range_to_the_exact_non_step_maximum():
    window = Window(width=360, height=120)
    slider = RangeSlider(bounds=Rect(20, 20, 218, 40), maximum=10, step=3,
                         lower_value=6, upper_value=6)
    mount(window, slider)
    _pointer(window, PlatformEventKind.POINTER_DOWN, x=229, y=40)
    _pointer(window, PlatformEventKind.POINTER_UP, x=229, y=40)
    assert (slider.lower_value, slider.upper_value) == (6, 10)
    assert slider.active_thumb == "upper"


@pytest.mark.parametrize("theme", [FUTURE_LIGHT, FUTURE_DARK])
def test_glass_handle_tracks_live_accent_and_restores_flat_disabled_paint(theme):
    slider = Slider(key="gain", bounds=Rect(0, 0, 226, 44), value=25, theme=theme)
    window = Window()
    mount(window, slider)
    changes = []
    slider.on("changed", changes.append)
    assert not slider.glass_thumb and _node(window.scene, "gain:thumb").bounds.width == 18
    slider.glass_thumb = True
    assert _node(window.scene, "gain:thumb").bounds == Rect(50, 9, 26, 26)
    lens = _node(window.scene, "gain:lens")
    assert lens.children[0].gradient.color_at(.45) == theme.surface_color("accent")
    slider.theme = theme.with_accent("#FA3098")
    face = _node(window.scene, "gain:lens").children[0].gradient
    assert face.color_at(.45) == slider.theme.surface_color("accent")
    slider.enabled = False
    assert _node(window.scene, "gain:thumb").fill == slider.theme.surface_color("disabled_text")
    assert not any(n.key.endswith((":rim", ":lens")) for n in window.scene.walk())
    slider.enabled = True
    slider.glass_thumb = False
    assert _node(window.scene, "gain:thumb").bounds.width == 18 and not changes
    with pytest.raises(TypeError, match="glass_thumb"):
        slider.glass_thumb = "false"


@pytest.mark.parametrize(("angle", "sample"), [(0, .25), (45, .375), (90, .5), (180, .75)])
def test_glass_handle_samples_centerline_of_full_track(angle, sample):
    ramp = LinearGradient.from_srgb_hex("#FD2345", "#1AFD90", angle=angle)
    slider = RangeSlider(key="range", bounds=Rect(0, 0, 300, 40), glass_thumb=True,
                         fill_gradient=ramp, minimum=-20, maximum=20,
                         lower_value=-10, upper_value=5)
    scene = compile_component_scene(slider, width=300, height=40)
    lens = _node(scene, "range:lower:lens")
    assert lens.children[0].gradient.color_at(.45) == ramp.color_at(sample)


def test_renaming_overlapping_glass_handles_preserves_focus_and_paint_order():
    window = Window()
    slider = RangeSlider(key="range", bounds=Rect(0, 0, 226, 66), glass_thumb=True,
                         lower_value=50, upper_value=50, value_tip=str)
    mount(window, slider)
    window.focus_component(slider)
    _key(window, 0x09)
    slider.thumb_names = ("Początek", "Koniec")
    tree = build_accessibility_tree(slider, focused=window.focused_component)
    assert tree.children[1].focused and [n.name for n in tree.children] == ["Początek", "Koniec"]
    children = sorted(window.scene.root.children, key=lambda n: n.z_index)
    order = [n.key for n in children]
    keys = ["lower:lens", "upper:focus", "upper:lens",
            "upper:badge", "upper:direction", "upper:tip"]
    indexes = [order.index("range:" + key) for key in keys]
    assert indexes == sorted(indexes)
    for invalid in (None, "ab", ("a",), ("start", " "), (1, 2)):
        with pytest.raises(ValueError, match="thumb_names"):
            slider.thumb_names = invalid
    assert slider.thumb_names == ("Początek", "Koniec")


@pytest.mark.parametrize("glass", [True, False])
@pytest.mark.parametrize("in_dialog", [False, True])
def test_tab_visits_both_range_ends_in_each_direction(in_dialog, glass):
    window = Window(width=420, height=240)
    controls = Component("controls")
    before = Button("Before", bounds=Rect(16, 10, 100, 32))
    slider = RangeSlider(bounds=Rect(16, 56, 280, 44), lower_value=40, upper_value=40,
                         glass_thumb=glass)
    after = Button("After", bounds=Rect(16, 120, 100, 32))
    controls.add(before, slider, after)
    root = (Modal(bounds=Rect(0, 0, 420, 240), dialog_bounds=Rect(12, 12, 380, 200),
                  content=controls) if in_dialog else controls)
    mount(window, root)
    changes = []
    slider.on("changed", changes.append)
    window.focus_component(before)
    _key(window, 0x09)
    assert window.focused_component is slider and slider.active_thumb == "lower"
    _key(window, 0x09)
    assert window.focused_component is slider and slider.active_thumb == "upper"
    assert (slider.lower_value, slider.upper_value) == (40, 40) and not changes
    tree = build_accessibility_tree(slider, focused=slider)
    lower, upper = tree.children
    assert lower.name == "Lower limit" and upper.name == "Upper limit"
    assert not lower.focused and upper.focused and upper.active
    assert (lower.min_value, lower.value, lower.max_value) == (0, 40, 40)
    assert (upper.min_value, upper.value, upper.max_value) == (40, 40, 100)
    _key(window, 0x27)
    assert (slider.lower_value, slider.upper_value) == (40, 41)
    _key(window, 0x09)
    assert window.focused_component is after
    _key(window, 0x09, shift=True)
    assert window.focused_component is slider and slider.active_thumb == "upper"
    _key(window, 0x09, shift=True)
    assert window.focused_component is slider and slider.active_thumb == "lower"
    _key(window, 0x25)
    assert (slider.lower_value, slider.upper_value) == (39, 41) and len(changes) == 2
    _key(window, 0x09, shift=True)
    assert window.focused_component is before


def test_sole_range_wraps_to_the_other_end_and_skips_disabled_controls():
    root = Component()
    slider = RangeSlider(bounds=Rect(10, 10, 190, 35))
    disabled = Slider(bounds=Rect(10, 70, 190, 35))
    disabled.enabled = False
    root.add(slider, disabled)
    window = Window()
    mount(window, root)
    for reverse, expected in ((True, "upper"), (True, "lower"), (True, "upper"),
                              (False, "lower"), (False, "upper")):
        assert window.focus_next(reverse=reverse) is slider
        assert slider.active_thumb == expected


@pytest.mark.parametrize("range_control", [False, True])
def test_gradient_fill_stays_anchored_and_transparent_to_input(range_control):
    gradient = LinearGradient.two_color(Color.from_hex("#B997FF"), Color.from_hex("#8FF1BE"))
    bounds = Rect(10, 20, 218, 40)
    slider = (RangeSlider(bounds=bounds, lower_value=20, upper_value=80, fill_gradient=gradient)
              if range_control else Slider(bounds=bounds, value=80, fill_gradient=gradient))
    window = Window(width=260, height=90)
    mount(window, slider)
    track = Rect(19, 37, 200, 6)
    fill_key = f"{slider.key}:fill"
    fill = _node(window.scene, fill_key)
    expected = Rect(59, 37, 120, 6) if range_control else Rect(19, 37, 160, 6)
    assert fill.clip_to_bounds and fill.bounds == expected
    assert all(band.bounds == track for band in fill.children)
    assert not any(node.hit_testable for node in fill.walk())
    assert window.scene.hit_test(Point(119, 40)).key == slider.key

    if range_control:
        slider.lower_value = 35
        slider.upper_value = 65
    else:
        slider.value = 65
    narrower = _node(window.scene, fill_key)
    assert narrower.bounds == (Rect(89, 37, 60, 6) if range_control else Rect(19, 37, 130, 6))
    assert narrower.children[0].path is fill.children[0].path
    assert [b.fill for b in narrower.children] == [b.fill for b in fill.children]
    slider.fill_gradient = LinearGradient.two_color(
        Color.from_hex("#F00B64"), Color.from_hex("#FFDA45")
    )
    alternate = _node(window.scene, fill_key)
    assert alternate.bounds == narrower.bounds
    assert alternate.children[0].fill != fill.children[0].fill
    slider.enabled = False
    muted = _node(window.scene, fill_key)
    assert muted.fill != _node(window.scene, f"{slider.key}:track").fill
    assert muted.bounds == alternate.bounds and not muted.hit_testable
    assert not muted.children and not window.scene.hit_test(Point(119, 40))
    for theme in (FUTURE_DARK, FUTURE_LIGHT):
        slider.theme = theme
        selected = _node(window.scene, fill_key)
        assert selected.fill == theme.surface_color("disabled_text")
        assert 0 < selected.opacity < 1
        assert _node(window.scene, f"{slider.key}:track").fill == theme.surface_color("disabled")
    slider.enabled = True
    assert [n.fill for n in _node(window.scene, fill_key).children] == [
        n.fill for n in alternate.children
    ]
    slider.fill_gradient = None
    assert not _node(window.scene, fill_key).children
    with pytest.raises(TypeError, match="fill_gradient"):
        slider.fill_gradient = "mint"
    slider.fill_gradient = gradient
    slider.bounds = Rect(10, 20, 8, 40)
    assert all(node.key != fill_key for node in window.scene.walk())
    slider.bounds = bounds
    assert _node(window.scene, fill_key).bounds == narrower.bounds
    if range_control:
        slider.lower_value = slider.upper_value
    else:
        slider.value = slider.minimum
    assert all(node.key != fill_key for node in window.scene.walk())


@pytest.mark.parametrize("control", ["single", "lower", "upper"])
def test_step_keys_visit_the_short_final_interval_in_both_directions(control):
    bounds = Rect(10, 15, 218, 44)
    if control == "single":
        slider = Slider(bounds=bounds, maximum=100, step=9, value=100)
        attr = "value"
    else:
        slider = RangeSlider(bounds=bounds, maximum=100, step=9,
                             lower_value=100 if control == "lower" else 0, upper_value=100)
        attr = f"{control}_value"
        setattr(slider, attr, 100)
    window = Window()
    mount(window, slider)
    window.focus_component(slider)
    changes = []
    slider.on("changed", lambda _: changes.append(getattr(slider, attr)))
    assert getattr(slider, attr) == 100
    for key, expected in ((0x25, 99), (0x27, 100), (0x27, 100), (0x22, 18),
                          (0x21, 100), (0x24, 0), (0x23, 100)):
        _key(window, key)
        assert getattr(slider, attr) == expected
    assert changes == [99, 100, 18, 100, 0, 100]
    setattr(slider, attr, 99.4)
    assert getattr(slider, attr) == 99
    setattr(slider, attr, 99.6)
    assert getattr(slider, attr) == 100


@pytest.mark.parametrize("minimum,maximum,step,stops", [
    (-.25, .5, .3, [-.25, .05, .35, .5]),
    (0, .07, .01, [0, .01, .02, .03, .04, .05, .06, .07]),
    (0, 2.1, .7, [0, .7, 1.4, 2.1]),
    (10, 12, 50, [10, 12]),
])
def test_decimal_and_oversized_steps_visit_each_stop_once(minimum, maximum, step, stops):
    slider = Slider(bounds=Rect(10, 15, 218, 44), minimum=minimum, maximum=maximum,
                    step=step, value=minimum)
    window = Window()
    mount(window, slider)
    window.focus_component(slider)
    for key, values in ((0x26, stops[1:]), (0x28, stops[-2::-1])):
        for expected in values:
            _key(window, key)
            assert slider.value == slider.accessible_value == expected


@pytest.mark.parametrize("range_control", [False, True])
def test_pointer_uses_the_nearest_side_of_the_final_short_step(range_control):
    bounds = Rect(10, 15, 218, 44)
    slider = (RangeSlider(bounds=bounds, maximum=10, step=3, lower_value=0, upper_value=9)
              if range_control else Slider(bounds=bounds, maximum=10, step=3, value=9))
    window = Window()
    mount(window, slider)
    # Track x=19..219. The final half-step boundary (9.5) is at x=209.
    _pointer(window, PlatformEventKind.POINTER_DOWN, x=199, y=37)
    for x, expected in ((208, 9), (210, 10), (208, 9)):
        _pointer(window, PlatformEventKind.POINTER_MOVE, x=x, y=37)
        assert (slider.upper_value if range_control else slider.value) == expected
    _pointer(window, PlatformEventKind.POINTER_UP, x=210, y=37)
    assert (slider.upper_value if range_control else slider.value) == 10
    assert window.pointer_capture_component is None


def test_slider_validates_range_and_finite_values() -> None:
    for kwargs in (
        {"minimum": 10.0, "maximum": 10.0},
        {"minimum": 0.0, "maximum": 10.0, "step": 0.0},
        {"minimum": float("nan"), "maximum": 10.0},
    ):
        try:
            Slider(bounds=Rect(0.0, 0.0, 100.0, 30.0), **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid slider range must raise ValueError")

    slider = RangeSlider(
        bounds=Rect(0.0, 0.0, 100.0, 30.0),
        lower_value=25.0,
        upper_value=75.0,
    )
    try:
        slider.lower_value = float("inf")
    except ValueError:
        pass
    else:
        raise AssertionError("non-finite range value must raise ValueError")


def test_range_slider_rejects_reversed_initial_interval() -> None:
    try:
        RangeSlider(
            bounds=Rect(0.0, 0.0, 100.0, 30.0),
            lower_value=80.0,
            upper_value=20.0,
        )
    except ValueError:
        pass
    else:
        raise AssertionError("reversed range must raise ValueError")


@pytest.mark.parametrize("kind", ["single", "range"])
def test_drag_stays_with_slider_outside_track_and_releases_on_button_up(kind):
    bounds = Rect(20, 20, 220, 36)
    window = Window(width=400, height=180)
    slider = (Slider(bounds=bounds, maximum=10, step=3) if kind == "single" else
              RangeSlider(bounds=bounds, maximum=10, step=3, lower_value=3, upper_value=6))
    other = Slider(bounds=Rect(20, 90, 220, 36))
    root = Component("root")
    root.add(slider, other)
    mount(window, root)
    values = []
    slider.on("changed", lambda _: values.append(
        slider.value if isinstance(slider, Slider) else slider.upper_value))
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=150, y=38)
    _pointer(window, PlatformEventKind.POINTER_DOWN, x=150, y=38)
    assert window.pointer_capture_component is slider
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=90, y=105)
    assert values[-1] == 3 and other.value == 0
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=-25, y=105)
    assert values[-1] == (3 if kind == "range" else 0)
    _pointer(window, PlatformEventKind.POINTER_UP, x=470, y=-15)
    assert values[-1] == 10 and window.pointer_capture_component is None
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=30, y=38)
    assert values[-1] == 10
    if isinstance(slider, RangeSlider):
        assert slider.lower_value == 3 and slider.active_thumb == "upper"


@pytest.mark.parametrize("cancel", ["disable", "hide", "unmount", "release", "focus"])
def test_cancelled_slider_drag_never_resumes_on_hover(cancel):
    window = Window(width=400, height=180)
    root = Component("root")
    slider = Slider(bounds=Rect(20, 20, 220, 36))
    root.add(slider)
    mount(window, root)
    _pointer(window, PlatformEventKind.POINTER_DOWN, x=130, y=38)
    assert window.pointer_capture_component is slider and slider.value == 50
    if cancel == "disable":
        slider.enabled = False
        slider.enabled = True
    elif cancel == "hide":
        slider.visible = False
        slider.visible = True
    elif cancel == "unmount":
        root.remove(slider)
        root.add(slider)
    elif cancel == "release":
        window.release_pointer_capture(slider)
    else:
        window.focus_component(None)
    assert window.pointer_capture_component is None
    _pointer(window, PlatformEventKind.POINTER_MOVE, x=200, y=38)
    assert slider.value == 50
