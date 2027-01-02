"""Exercise the shipped material example without starting a desktop loop."""

import sys
from pathlib import Path
from runpy import run_path

import pytest

import swirui as ui
from swirui import App
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import Rect


def load_studio(monkeypatch, *args):
    example = Path(__file__).parents[1] / "examples" / "silk_studio.py"
    monkeypatch.setattr(sys, "argv", [str(example), *args])
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    return run_path(str(example))


def test_silk_studio_reverses_from_current_position_and_respects_reduced_motion(monkeypatch):
    demo = load_studio(monkeypatch, "--accent", "23a477")
    clock, root = demo["clock"], demo["root"]
    sweep = demo["sweep"]

    def check(value):
        assert demo["position"].value == value
        assert demo["percent"].text == f"{value:g}%"
        assert demo["ribbon"].glint_position == pytest.approx(value / 100)

    with demo["app"]:
        check(27)
        assert root.theme.palette.accent == demo["color_code"].text == "#23A477"
        sweep.emit("click")
        clock.tick(.7)
        check(63.5)
        sweep.emit("click")
        assert clock.active_count == 1
        check(63.5)
        clock.tick(.5)
        assert 0 < demo["position"].value < 63.5
        root.find("Iris").emit("click")
        demo["light"].checked = True
        assert root.theme.palette.accent == demo["color_code"].text == "#A496FF"
        assert clock.active_count == 1
        demo["reduced"].checked = True
        assert root.theme.reduced_motion and not clock.active_count
        check(0)
        sweep.emit("click")
        assert not clock.active_count
        check(100)
        root.find("Base").emit("click")
        assert root.theme.palette.accent == "#23A477"
    assert clock.disposed


def test_lens_keeps_its_settings_without_interrupting_the_sweep(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    lens, blur, clock = demo["lens"], demo["blur"], demo["clock"]
    with demo["app"]:
        assert lens.visible and blur.visible and not demo["fold"].visible
        assert lens.style.kind == "glass" and lens.style.blur_radius == 28
        demo["sweep"].emit("click")
        clock.tick(.7)
        blur.value = 64
        demo["acrylic"].checked = True
        demo["light"].checked = True
        assert clock.active_count == 1
        assert lens.style.kind == "acrylic" and lens.style.blur_radius == 64
        assert demo["radius"].text == "64"
        demo["show_lens"].checked = False
        assert not lens.visible and not blur.visible and demo["fold"].visible
        assert not any(node.key.startswith("lens:") for node in demo["window"].scene.walk())
        demo["show_lens"].checked = True
        assert lens.style.kind == "acrylic" and lens.style.blur_radius == 64
        blur.value = 0
        assert lens.style.blur_radius == 1
        clock.tick(.7)
        assert demo["position"].value == 100


def test_blur_reverses_from_a_fractional_radius_and_reduced_motion_finishes_both(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    clock, button = demo["clock"], demo["blur_sweep"]

    def check(value):
        assert demo["blur"].value == demo["lens"].style.blur_radius == value
        assert demo["radius"].text == f"{value:g}"

    with demo["app"]:
        button.emit("click")
        demo["sweep"].emit("click")
        clock.tick(.4)
        check(29.2)
        button.emit("click")  # Reverse before reaching the midpoint of the range.
        check(29.2)
        assert clock.active_count == 2
        demo["acrylic"].checked = True
        clock.tick(.5)
        check(27.4)
        assert demo["lens"].style.kind == "acrylic"
        demo["reduced"].checked = True
        assert not clock.active_count and demo["position"].value == 100
        check(1)
        button.emit("click")
        check(64)
        assert not clock.active_count


def test_lens_keyboard_and_visibility_leave_the_light_sweep_running(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    window, clock, blur = demo["window"], demo["clock"], demo["blur"]
    button, light = demo["blur_sweep"], demo["sweep"]

    def key(code):
        for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
            window._apply_platform_event(PlatformEvent(kind, window.native_handle, key_code=code))

    with demo["app"]:
        window.focus_component(light)
        key(0x20)
        key(0x09)
        assert window.focused_component is button and light.bounds.right < button.bounds.x
        key(0x20)
        clock.tick(.4)
        assert clock.active_count == 2
        window.focus_component(blur)
        key(0x24)
        assert blur.value == 1 and clock.active_count == 1
        button.emit("click")
        key(0x24)  # Home also takes control when the thumb is already at the minimum.
        assert clock.active_count == 1
        button.emit("click")
        clock.tick(.5)
        current = blur.value
        assert current > 1
        demo["show_lens"].checked = False
        assert not button.visible and light.bounds.width == 264 and clock.active_count == 1
        clock.tick(2)
        assert demo["position"].value == 100 and not clock.active_count
        demo["show_lens"].checked = True
        assert button.visible and demo["lens"].style.blur_radius == current


@pytest.mark.parametrize("slider, button, other", [
    ("position", "sweep", "blur_sweep"),
    ("blur", "blur_sweep", "sweep"),
])
def test_grabbing_the_current_handle_stops_only_its_sweep(monkeypatch, slider, button, other):
    demo = load_studio(monkeypatch, "--lens")
    window, clock = demo["window"], demo["clock"]
    control = demo[slider]
    with demo["app"]:
        demo[button].emit("click")
        demo[other].emit("click")
        clock.tick(.7)
        current = control.value
        thumb = next(node for node in window.scene.walk() if node.key == f"{control.key}:thumb")
        for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
            window._apply_platform_event(PlatformEvent(
                kind, window.native_handle, button=PointerButton.LEFT,
                x=thumb.bounds.x + thumb.bounds.width / 2,
                y=thumb.bounds.y + thumb.bounds.height / 2,
            ))
        assert clock.active_count == 1
        clock.tick(2)
        assert not clock.active_count and control.value == current
        other_control = demo["blur" if slider == "position" else "position"]
        assert other_control.value == other_control.maximum
        demo[button].emit("click")
        clock.tick(.1)
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, window.native_handle, key_code=0x24,
        ))
        assert not clock.active_count and control.value == control.minimum


def test_silk_studio_rejects_translucent_accent_before_startup(monkeypatch):
    with pytest.raises(SystemExit) as exc:
        load_studio(monkeypatch, "--accent", "12345678")
    assert exc.value.code == 2


@pytest.mark.parametrize("control", ["blur", "acrylic", "blur_sweep"])
def test_hiding_lens_restores_keyboard_focus(monkeypatch, control):
    demo = load_studio(monkeypatch, "--lens")
    window, toggle = demo["window"], demo["show_lens"]
    with demo["app"]:
        window.focus_component(demo[control])
        toggle.checked = False
        assert window.focused_component is toggle
        for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
            window._apply_platform_event(PlatformEvent(kind, window.native_handle, key_code=0x20))
        assert toggle.checked and demo[control].visible


def test_hiding_lens_releases_blur_drag(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    window, blur, toggle = demo["window"], demo["blur"], demo["show_lens"]
    with demo["app"]:
        b = blur.bounds

        def pointer(kind, x):
            window._apply_platform_event(PlatformEvent(
                kind, window.native_handle, x=x * window.scale,
                y=(b.y + b.height / 2) * window.scale,
                button=None if kind == PlatformEventKind.POINTER_MOVE else PointerButton.LEFT,
            ))

        pointer(PlatformEventKind.POINTER_DOWN, b.x + b.width / 2)
        assert window.pointer_capture_component is blur
        before = blur.value
        toggle.checked = False
        assert window.pointer_capture_component is None
        toggle.checked = True
        pointer(PlatformEventKind.POINTER_MOVE, b.right - 20)
        pointer(PlatformEventKind.POINTER_UP, b.right - 20)
        assert blur.value == before
        pointer(PlatformEventKind.POINTER_DOWN, b.right - 20)
        pointer(PlatformEventKind.POINTER_UP, b.right - 20)
        assert blur.value != before


def test_lens_toggle_keeps_unrelated_focus_and_light_sweep(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    window, clock = demo["window"], demo["clock"]
    with demo["app"]:
        window.focus_component(demo["position"])
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        clock.tick(.4)
        demo["show_lens"].checked = False
        assert window.focused_component is demo["position"]
        assert clock.active_count == 1
        demo["show_lens"].checked = True
        assert window.focused_component is demo["position"]
        clock.tick(2)
        assert demo["position"].value == 100


def test_closing_studio_releases_both_sweeps(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    clock = demo["clock"]
    with demo["app"]:
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        clock.tick(.4)
        assert clock.active_count == len(demo["motions"]) == 2
        demo["window"].close()
        assert clock.disposed and not clock.active_count
        assert not demo["motions"]


@pytest.mark.parametrize("failure", [None, "startup", "loop"])
def test_studio_cli_disposes_controller_when_run_exits(monkeypatch, failure):
    controllers = []
    original = ui.AnimationController

    def capture(app, window):
        clock = original(app, window)
        controllers.append(clock)
        return clock

    def run(app):
        if failure == "startup":
            raise RuntimeError("startup failed")
        app.start()
        if failure == "loop":
            raise RuntimeError("loop failed")
        return 0

    example = Path(__file__).parents[1] / "examples" / "silk_studio.py"
    monkeypatch.setattr(sys, "argv", [str(example)])
    monkeypatch.setattr("swirui.app.create_platform_backend", NullPlatformBackend)
    monkeypatch.setattr(ui, "AnimationController", capture)
    monkeypatch.setattr(App, "run", run)
    if failure:
        with pytest.raises(RuntimeError, match=f"{failure} failed"):
            run_path(str(example), run_name="__main__")
    else:
        run_path(str(example), run_name="__main__")
    assert len(controllers) == 1
    clock = controllers[0]
    assert clock.disposed and not clock.active_count and not clock.app.running


def test_studio_does_not_subscribe_before_mount_succeeds(monkeypatch):
    controllers = []
    original = ui.AnimationController

    def capture(app, window):
        clock = original(app, window)
        controllers.append(clock)
        return clock

    def fail_mount(*args, **kwargs):
        raise RuntimeError("mount failed")

    monkeypatch.setattr(ui, "AnimationController", capture)
    monkeypatch.setattr(ui, "mount", fail_mount)
    with pytest.raises(RuntimeError, match="mount failed"):
        load_studio(monkeypatch)
    assert not controllers


@pytest.mark.parametrize("show_lens", [False, True])
def test_silk_accessibility_explains_units_and_keyboard_sweeps(monkeypatch, show_lens):
    demo = load_studio(monkeypatch, *(("--lens",) if show_lens else ()))
    window, clock = demo["window"], demo["clock"]

    def node(control):
        tree = ui.build_accessibility_tree(demo["root"], focused=window.focused_component)
        assert tree is not None
        return tree.find(demo[control].key)

    with demo["app"]:
        assert node("position").value_text == "27%"
        assert "Home" in node("position").description
        assert "reverse" in node("sweep").description
        if not show_lens:
            assert node("blur") is None
            demo["show_lens"].checked = True
        assert node("blur").value_text == "28 logical pixels"
        assert "Home" in node("blur").description
        assert "reverse" in node("blur_sweep").description
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        clock.tick(.7)
        assert node("position").value_text == "63.5%"
        assert node("blur").value_text == f'{demo["blur"].value:g} logical pixels'
        window.focus_component(demo["blur"])
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, window.native_handle, key_code=0x24,
        ))
        assert node("blur").value_text == "1 logical pixel"
        assert node("blur").focused and clock.active_count == 1
        demo["light"].checked = True
        demo["show_lens"].checked = False
        assert node("blur") is None
        demo["show_lens"].checked = True
        assert node("blur").value_text == "1 logical pixel"
        demo["reduced"].checked = True
        assert node("position").value_text == "100%"


@pytest.mark.parametrize("slider, button, duration", [
    ("position", "sweep", 1.4),
    ("blur", "blur_sweep", 2.0),
])
def test_completion_does_not_forget_a_sweep_started_by_a_value_observer(
    monkeypatch, slider, button, duration,
):
    demo = load_studio(monkeypatch, "--lens")
    control, trigger = demo[slider], demo[button]
    clock, motions = demo["clock"], demo["motions"]

    def reverse_at_endpoint(_event):
        if control.value == control.maximum:
            trigger.emit("click")

    with demo["app"]:
        control.on("changed", reverse_at_endpoint)
        trigger.emit("click")
        first = motions[control]
        clock.tick(duration)
        assert clock.active_count == 1
        assert motions[control] is not first
        assert motions[control].to_value == control.minimum
        clock.tick(duration / 4)
        assert control.minimum < control.value < control.maximum
        demo["reduced"].checked = True
        assert clock.active_count == 0 and not motions
        assert control.value == control.minimum


@pytest.mark.parametrize("slider, button, other", [
    ("position", "sweep", "blur_sweep"),
    ("blur", "blur_sweep", "sweep"),
])
@pytest.mark.parametrize("reduced", [False, True])
def test_sweep_does_not_compete_with_a_captured_slider(
    monkeypatch, slider, button, other, reduced,
):
    demo = load_studio(monkeypatch, "--lens")
    window, clock, control = demo["window"], demo["clock"], demo[slider]
    with demo["app"]:
        demo["reduced"].checked = reduced
        thumb = next(node for node in window.scene.walk() if node.key == f"{control.key}:thumb")
        x = (thumb.bounds.x + thumb.bounds.width / 2) * window.scale
        y = (thumb.bounds.y + thumb.bounds.height / 2) * window.scale
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.POINTER_DOWN, window.native_handle,
            button=PointerButton.LEFT, x=x, y=y,
        ))
        assert window.pointer_capture_component is control
        current = control.value
        # Simulate a programmatic activation while the pointer owns the thumb.
        demo[other].emit("click")
        demo[button].emit("click")
        assert clock.active_count == (0 if reduced else 1)
        assert control not in demo["motions"]
        clock.tick(.7)
        assert control.value == current
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.POINTER_UP, window.native_handle,
            button=PointerButton.LEFT, x=x, y=y,
        ))
        assert window.pointer_capture_component is None
        demo[button].emit("click")
        assert (control in demo["motions"]) is not reduced
        clock.tick(2)
        assert control.value == control.maximum
        assert not clock.active_count


@pytest.mark.parametrize("reduced", [False, True])
def test_sweep_ignores_stale_activation_after_close(monkeypatch, reduced):
    demo = load_studio(monkeypatch, "--lens")
    clock, motions = demo["clock"], demo["motions"]
    with demo["app"]:
        demo["reduced"].checked = reduced
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        clock.tick(.4)
        demo["window"].close()
        before = demo["position"].value, demo["blur"].value
        assert clock.disposed and not motions
        # A queued application callback may still retain the old controls.
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        assert (demo["position"].value, demo["blur"].value) == before
        assert not clock.active_count and not motions


@pytest.mark.parametrize("reduced", [False, True])
def test_hiding_lens_rejects_sweep_from_focus_loss(monkeypatch, reduced):
    demo = load_studio(monkeypatch, "--lens")
    window, clock, blur = demo["window"], demo["clock"], demo["blur"]
    with demo["app"]:
        demo["reduced"].checked = reduced
        window.focus_component(blur)
        blur.on("focus_lost", lambda _: demo["blur_sweep"].emit("click"))
        before = blur.value
        demo["show_lens"].checked = False
        assert window.focused_component is demo["show_lens"]
        assert not blur.visible and blur not in demo["motions"]
        assert not clock.active_count
        clock.tick(2)
        assert blur.value == before
        demo["show_lens"].checked = True
        demo["blur_sweep"].emit("click")
        clock.tick(2)
        assert blur.value == blur.maximum
        assert not clock.active_count


@pytest.mark.parametrize("control", ["blur", "acrylic", "blur_sweep"])
def test_focus_loss_can_reopen_lens_without_stale_visibility(monkeypatch, control):
    demo = load_studio(monkeypatch, "--lens")
    window, toggle = demo["window"], demo["show_lens"]
    with demo["app"]:
        window.focus_component(demo[control])
        demo[control].on("focus_lost", lambda _: setattr(toggle, "checked", True))
        toggle.checked = False
        assert toggle.checked
        assert window.focused_component is toggle
        for name in ("lens", "blur_label", "blur", "radius", "acrylic", "blur_sweep"):
            assert demo[name].visible
        assert not demo["upper_edge"].visible and not demo["fold"].visible
        assert demo["sweep"].bounds.right < demo["blur_sweep"].bounds.x
        demo["blur_sweep"].emit("click")
        demo["clock"].tick(2)
        assert demo["blur"].value == demo["blur"].maximum


@pytest.mark.parametrize("focus_elsewhere", [False, True])
def test_capture_loss_can_reopen_lens_without_stale_visibility(monkeypatch, focus_elsewhere):
    demo = load_studio(monkeypatch, "--lens")
    window, toggle, blur = demo["window"], demo["show_lens"], demo["blur"]
    with demo["app"]:
        thumb = next(node for node in window.scene.walk() if node.key == f"{blur.key}:thumb")
        x = (thumb.bounds.x + thumb.bounds.width / 2) * window.scale
        y = (thumb.bounds.y + thumb.bounds.height / 2) * window.scale
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.POINTER_DOWN, window.native_handle,
            button=PointerButton.LEFT, x=x, y=y,
        ))
        assert window.pointer_capture_component is blur
        if focus_elsewhere:
            window.focus_component(demo["position"])
            # Capture can also be requested independently of keyboard focus.
            window.capture_pointer(blur)
        blur.on("pointer_capture_lost", lambda _: setattr(toggle, "checked", True))
        toggle.checked = False
        assert toggle.checked and window.pointer_capture_component is None
        assert window.focused_component is demo["position" if focus_elsewhere else "show_lens"]
        for name in ("lens", "blur_label", "blur", "radius", "acrylic", "blur_sweep"):
            assert demo[name].visible, name
        assert not demo["upper_edge"].visible and not demo["fold"].visible
        assert demo["sweep"].bounds.right < demo["blur_sweep"].bounds.x
        demo["blur_sweep"].emit("click")
        demo["clock"].tick(2)
        assert blur.value == blur.maximum


@pytest.mark.parametrize("show", [False, True])
def test_visibility_observer_can_reverse_lens_toggle(monkeypatch, show):
    demo = load_studio(monkeypatch, *(("--lens",) if not show else ()))
    toggle, label = demo["show_lens"], demo["upper_edge"]

    def reverse(_event):
        if toggle.checked == show and label.visible == (not show):
            toggle.checked = not show

    with demo["app"]:
        label.on("invalidated", reverse)
        toggle.checked = show
        assert toggle.checked is not show
        for name in ("lens", "blur_label", "blur", "radius", "acrylic", "blur_sweep"):
            assert demo[name].visible is not show, name
        assert label.visible is show and demo["fold"].visible is show
        assert demo["sweep"].bounds.width == (264 if show else 126)


@pytest.mark.parametrize("first, second", [("position", "blur"), ("blur", "position")])
def test_reduced_motion_reversal_does_not_finish_the_other_sweep(monkeypatch, first, second):
    demo = load_studio(monkeypatch, "--lens")
    reduced, clock = demo["reduced"], demo["clock"]
    buttons = {"position": demo["sweep"], "blur": demo["blur_sweep"]}
    with demo["app"]:
        buttons[first].emit("click")
        buttons[second].emit("click")
        clock.tick(.4)
        value = demo[second].value

        def resume(_event):
            if reduced.checked:
                reduced.checked = False
                buttons[second].emit("click")

        demo[first].on("changed", resume)
        reduced.checked = True
        assert not reduced.checked and not demo["root"].theme.reduced_motion
        assert demo[second].value == value
        assert clock.active_count == 1
        clock.tick(2)
        assert demo[second].value == demo[second].minimum
        assert not clock.active_count


@pytest.mark.parametrize("observer", ["root", "lens"])
def test_theme_observer_can_change_accent_without_stale_material(monkeypatch, observer):
    demo = load_studio(monkeypatch, "--lens")
    root, lens = demo["root"], demo["lens"]
    with demo["app"]:
        demo["sweep"].emit("click")
        demo["clock"].tick(.3)
        position = demo["position"].value
        demo["window"].focus_component(demo["position"])
        changed = False

        def select_accent(_event):
            nonlocal changed
            if not changed:
                changed = True
                root.find("Rose").emit("click")

        demo[observer].on("theme_changed", select_accent)
        demo["light"].checked = True
        assert changed
        assert root.theme.palette.accent == lens.theme.palette.accent == "#FF789A"
        assert demo["color_code"].text == "#FF789A"
        assert lens.theme.control_radius == 38
        assert demo["position"].value == position
        assert demo["window"].focused_component is demo["position"]
        assert demo["clock"].active_count == 1


def test_theme_observer_can_reverse_reduced_motion_before_material_update(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    root, lens, reduced = demo["root"], demo["lens"], demo["reduced"]
    with demo["app"]:
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        demo["clock"].tick(.3)
        values = demo["position"].value, demo["blur"].value

        def resume(_event):
            if reduced.checked:
                reduced.checked = False

        root.on("theme_changed", resume)
        reduced.checked = True
        assert not reduced.checked
        assert not root.theme.reduced_motion and not lens.theme.reduced_motion
        assert (demo["position"].value, demo["blur"].value) == values
        assert demo["clock"].active_count == 2


@pytest.mark.parametrize("key_code", [0x20, 0x0D])
def test_silk_accent_buttons_expose_current_color_and_keyboard_action(monkeypatch, key_code):
    demo = load_studio(monkeypatch, "--lens", "--accent", "23a477")
    root, window = demo["root"], demo["window"]

    def check(active):
        tree = ui.build_accessibility_tree(root, focused=window.focused_component)
        assert tree is not None
        for key in ("Base", "Iris", "Rose"):
            node = tree.find(key)
            assert node is not None and node.role is ui.AccessibilityRole.BUTTON
            assert node.checked is (key == active)
            assert node.description == (
                "Current accent. Press Space or Enter to apply."
                if key == active else "Press Space or Enter to apply this accent."
            )
        label = tree.find(demo["color_code"].key)
        assert label.description == "Current accent color"
        assert label.name == root.theme.palette.accent == demo["lens"].theme.palette.accent

    with demo["app"]:
        check("Base")
        demo["sweep"].emit("click")
        demo["clock"].tick(.3)
        value = demo["position"].value
        for key in ("Iris", "Rose", "Base"):
            button = root.find(key)
            window.focus_component(button)
            for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
                window._apply_platform_event(PlatformEvent(kind, window.native_handle,
                                                           key_code=key_code))
            check(key)
            assert window.focused_component is button
            assert demo["position"].value == value
            assert demo["clock"].active_count == 1
        demo["light"].checked = True
        demo["reduced"].checked = True
        check("Base")


def test_silk_accent_status_follows_reentrant_theme_change(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    root = demo["root"]
    with demo["app"]:
        def select_rose(_event):
            if root.theme.palette.accent == "#A496FF":
                root.find("Rose").emit("click")

        demo["lens"].on("theme_changed", select_rose)
        root.find("Iris").emit("click")
        tree = ui.build_accessibility_tree(root)
        assert tree is not None
        assert root.theme.palette.accent == "#FF789A"
        assert tree.find("Rose").description.startswith("Current accent.")
        assert tree.find("Rose").checked is True
        for key in ("Ice", "Iris"):
            assert tree.find(key).checked is False
            assert tree.find(key).description == "Press Space or Enter to apply this accent."


@pytest.mark.parametrize("redirect", ["acrylic", "blur_sweep", "position"])
def test_hiding_lens_settles_focus_redirected_by_a_listener(monkeypatch, redirect):
    demo = load_studio(monkeypatch, "--lens")
    window, toggle = demo["window"], demo["show_lens"]
    with demo["app"]:
        window.focus_component(demo["blur"])
        demo["blur"].on("focus_lost", lambda _: window.focus_component(demo[redirect]))
        toggle.checked = False
        expected = demo["position"] if redirect == "position" else toggle
        assert window.focused_component is expected
        assert window.can_focus(expected)
        if expected is toggle:
            for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
                window._apply_platform_event(PlatformEvent(kind, window.native_handle,
                                                           key_code=0x20))
            assert toggle.checked and demo["blur"].visible


@pytest.mark.parametrize("color, preset", [("A496FF", "Iris"), ("FF789A", "Rose")])
def test_matching_custom_accent_has_one_current_swatch(monkeypatch, color, preset):
    demo = load_studio(monkeypatch, "--lens", "--accent", color)
    root, window, clock = demo["root"], demo["window"], demo["clock"]

    def check(active):
        tree = ui.build_accessibility_tree(root, focused=window.focused_component)
        assert tree is not None
        current = [key for key in ("Base", "Iris", "Rose")
                   if tree.find(key).description.startswith("Current accent.")]
        assert current == [active]
        for key in ("Base", "Iris", "Rose"):
            assert tree.find(key).checked is (key == active)
        assert root.theme.palette.accent == demo["lens"].theme.palette.accent == f"#{color}"
        assert demo["color_code"].text == f"#{color}"

    with demo["app"]:
        check("Base")
        demo["sweep"].emit("click")
        clock.tick(.3)
        position = demo["position"].value
        for key, code in ((preset, 0x20), ("Base", 0x0D)):
            button = root.find(key)
            window.focus_component(button)
            for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
                window._apply_platform_event(PlatformEvent(kind, window.native_handle,
                                                           key_code=code))
            check(key)
            assert window.focused_component is button
            assert demo["position"].value == position and clock.active_count == 1
            demo["light"].checked = not demo["light"].checked
            check(key)


def test_accent_checked_state_is_independent_of_focus_and_pointer_selection(monkeypatch):
    demo = load_studio(monkeypatch)
    root, window = demo["root"], demo["window"]
    iris, rose = root.find("Iris"), root.find("Rose")

    def check(active, focused):
        tree = ui.build_accessibility_tree(root, focused=window.focused_component)
        assert tree is not None
        for key in ("Ice", "Iris", "Rose"):
            node = tree.find(key)
            assert node.checked is (key == active)
            assert node.focused is (key == focused)

    with demo["app"]:
        window.focus_component(iris)
        check("Ice", "Iris")
        for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
            window._apply_platform_event(PlatformEvent(
                kind, window.native_handle, button=PointerButton.LEFT,
                x=(rose.bounds.x + rose.bounds.width / 2) * window.scale,
                y=(rose.bounds.y + rose.bounds.height / 2) * window.scale,
            ))
        assert root.theme.palette.accent == "#FF789A"
        check("Rose", "Rose")
        window.focus_component(iris)
        check("Rose", "Iris")


@pytest.mark.parametrize("slider, button", [("position", "sweep"), ("blur", "blur_sweep")])
@pytest.mark.parametrize("interceptor", ["root", "slider"])
def test_intercepted_slider_key_does_not_cancel_sweep(monkeypatch, slider, button, interceptor):
    demo = load_studio(monkeypatch, "--lens")
    window, clock, control = demo["window"], demo["clock"], demo[slider]
    target = demo["root"] if interceptor == "root" else control

    def key(code):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, window.native_handle, key_code=code,
        ))

    with demo["app"]:
        demo[button].emit("click")
        clock.tick(.3)
        window.focus_component(control)
        previous = control.value
        remove = target.on("key_down", lambda event: event.prevent_default(), capture=True)
        key(0x24)  # Home was intercepted; the slider never handled it.
        assert control.value == previous and clock.active_count == 1
        clock.tick(.3)
        assert control.value != previous
        remove()
        key(0x24)
        assert control.value == control.minimum and clock.active_count == 0
        demo[button].emit("click")
        key(0x24)  # A handled key at an unchanged endpoint still takes control.
        assert control.value == control.minimum and clock.active_count == 0


def test_sweep_accessibility_describes_instant_motion_when_reduced(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    root, window, clock = demo["root"], demo["window"], demo["clock"]
    reduced = demo["reduced"]

    def descriptions():
        tree = ui.build_accessibility_tree(root, focused=window.focused_component)
        assert tree is not None
        return tuple(tree.find(demo[name].key).description for name in ("sweep", "blur_sweep"))

    with demo["app"]:
        original = descriptions()
        assert all("reverse" in description for description in original)
        window.focus_component(demo["blur_sweep"])
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        clock.tick(.3)
        reduced.checked = True
        assert not clock.active_count
        assert all("instantly" in description for description in descriptions())
        assert window.focused_component is demo["blur_sweep"]
        blur = demo["blur"]
        assert blur.value == blur.maximum
        for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
            window._apply_platform_event(PlatformEvent(kind, window.native_handle, key_code=0x20))
        assert blur.value == blur.minimum and not clock.active_count
        demo["show_lens"].checked = False
        demo["show_lens"].checked = True
        assert all("instantly" in description for description in descriptions())
        reduced.checked = False
        assert descriptions() == original


@pytest.mark.parametrize("slider, button, other", [
    ("position", "sweep", "blur_sweep"),
    ("blur", "blur_sweep", "sweep"),
])
def test_silk_slider_help_includes_coarse_keyboard_adjustment(monkeypatch, slider, button, other):
    demo = load_studio(monkeypatch, "--lens")
    window, clock, control = demo["window"], demo["clock"], demo[slider]

    def key(code):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.KEY_DOWN, window.native_handle, key_code=code,
        ))

    with demo["app"]:
        window.focus_component(control)
        demo[button].emit("click")
        demo[other].emit("click")
        clock.tick(.3)
        before = control.value
        tree = ui.build_accessibility_tree(demo["root"], focused=window.focused_component)
        node = tree.find(control.key)
        assert "Page Up" in node.description and "Page Down" in node.description
        key(0x21)
        assert control.value == pytest.approx(before + 10 * control.step)
        assert clock.active_count == 1
        key(0x22)
        assert control.value == pytest.approx(before)
        key(0x24)
        assert control.value == control.minimum
        key(0x23)
        assert control.value == control.maximum
        assert window.focused_component is control
        assert clock.active_count == 1


@pytest.mark.parametrize("light_theme", [False, True])
def test_silk_swatch_themes_follow_reduced_motion_without_changing_colors(monkeypatch, light_theme):
    demo = load_studio(monkeypatch, "--lens", "--accent", "23a477")
    root, window, reduced = demo["root"], demo["window"], demo["reduced"]
    swatches = [root.find(key) for key in ("Base", "Iris", "Rose")]
    with demo["app"]:
        demo["light"].checked = light_theme
        window.focus_component(swatches[1])
        swatches[1].emit("click")
        colors = [button.effective_theme.palette for button in swatches]
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        for enabled in (True, False):
            reduced.checked = enabled
            assert all(button.effective_theme.reduced_motion is enabled for button in swatches)
            assert [button.effective_theme.palette for button in swatches] == colors
            assert window.focused_component is swatches[1]
            assert [button.accessible_checked for button in swatches] == [False, True, False]
            assert root.theme.reduced_motion is enabled
            assert demo["lens"].theme.reduced_motion is enabled
            assert demo["clock"].active_count == 0


def test_silk_swatch_motion_observer_can_resume_motion(monkeypatch):
    demo = load_studio(monkeypatch, "--lens")
    root, reduced = demo["root"], demo["reduced"]
    swatches = [root.find(key) for key in ("Ice", "Iris", "Rose")]
    with demo["app"]:
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        demo["clock"].tick(.3)
        values = demo["position"].value, demo["blur"].value

        def resume(_event):
            if reduced.checked:
                reduced.checked = False

        swatches[0].on("theme_changed", resume)
        reduced.checked = True
        assert not reduced.checked
        assert not root.theme.reduced_motion and not demo["lens"].theme.reduced_motion
        assert all(not button.effective_theme.reduced_motion for button in swatches)
        assert (demo["position"].value, demo["blur"].value) == values
        assert demo["clock"].active_count == 2


@pytest.mark.parametrize("scale", [1.0, 1.5, 2.0])
def test_silk_resize_keeps_the_preview_and_controls_reachable(monkeypatch, scale):
    demo = load_studio(monkeypatch, "--lens")
    window, root, clock = demo["window"], demo["root"], demo["clock"]
    with demo["app"]:
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.DPI_CHANGED, window.native_handle, scale=scale,
        ))
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        clock.tick(.3)
        values = demo["position"].value, demo["blur"].value
        window.focus_component(demo["blur"])
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.RESIZE, window.native_handle,
            width=round(1280 * scale), height=round(800 * scale),
        ))
        assert root.bounds.width == 1280 and root.bounds.height == 800
        assert demo["ribbon"].bounds.width == 1200
        assert demo["ribbon"].bounds.height == 570
        assert demo["controls"].bounds.bottom == 768
        lens_bounds = demo["lens"].bounds
        assert lens_bounds.x + lens_bounds.width / 2 == 640
        assert window.focused_component is demo["blur"]
        assert (demo["position"].value, demo["blur"].value) == values
        assert clock.active_count == 2

        rose = root.find("Rose")
        for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
            window._apply_platform_event(PlatformEvent(
                kind, window.native_handle, button=PointerButton.LEFT,
                x=(rose.bounds.x + rose.bounds.width / 2) * scale,
                y=(rose.bounds.y + rose.bounds.height / 2) * scale,
            ))
        assert root.theme.palette.accent == "#FF789A"
        assert window.focused_component is rose and clock.active_count == 2
        demo["show_lens"].checked = False
        assert demo["sweep"].bounds.x == 774
        assert demo["sweep"].bounds.width == 264
        assert clock.active_count == 1
        demo["show_lens"].checked = True
        assert demo["sweep"].bounds.width == 126
        window.resize(920, 600)
        assert root.bounds.width == 920 and root.bounds.height == 600
        assert demo["ribbon"].bounds.width == 840
        assert demo["controls"].bounds.bottom == 568
        assert demo["sweep"].bounds.x == 594
        assert window.focused_component is rose and clock.active_count == 1
        clock.tick(2)
        assert demo["position"].value == 100 and not clock.active_count


@pytest.mark.skipif(sys.platform != "win32", reason="Windows/wgpu frame readback required")
def test_silk_resize_draws_the_expanded_ribbon_on_native_surface(monkeypatch):
    from swirui.platforms.windows import Win32PlatformBackend
    from swirui.rendering import WgpuRenderer

    backend = Win32PlatformBackend()
    backend._class_name = f"SwirUI.SilkResize.{id(backend):x}"
    monkeypatch.setattr(backend, "show_window", lambda _: None)
    renderer = WgpuRenderer()
    example = Path(__file__).parents[1] / "examples" / "silk_studio.py"
    monkeypatch.setattr(sys, "argv", [str(example)])
    monkeypatch.setattr("swirui.app.create_platform_backend", lambda: backend)
    monkeypatch.setattr("swirui.app.create_renderer", lambda _: renderer)
    demo = run_path(str(example))
    window, root, ribbon = demo["window"], demo["root"], demo["ribbon"]

    def rgb(rgba, width, x, y):
        offset = (int(y * window.scale) * width + int(x * window.scale)) * 4
        return tuple(rgba[offset:offset + 3])

    with demo["app"]:
        for size in ((920, 600), (1280, 800), (920, 600)):
            window.resize(*size)
            renderer.render(window, root)
            context = renderer._contexts[window.native_handle.value]
            width, height, rgba = context.read_scene_rgba()
            assert (width, height) == window.pixel_size
            assert len(rgba) == width * height * 4

            # Sample the interior of the right-hand satin fold, away from the
            # lens, buttons and anti-aliased edges. Readback has no system cursor.
            x = 40 + .8 * (size[0] - 80)
            y = 72 + .28 * (size[1] - 230)
            assert ribbon.bounds.x + ribbon.bounds.width * .8 == pytest.approx(x)
            if size[0] > 920:
                assert x > 920
            background = rgb(rgba, width, size[0] - 10, y)
            satin = rgb(rgba, width, x, y)
            assert sum(abs(a - b) for a, b in zip(satin, background, strict=True)) > 30


@pytest.mark.parametrize("source", ["root", "position", "sweep"])
def test_silk_nested_resize_uses_latest_size(monkeypatch, source):
    demo = load_studio(monkeypatch, "--lens")
    window, clock = demo["window"], demo["clock"]
    final_size = (1440, 900)
    fired = False

    def resize_again(_event):
        nonlocal fired
        if not fired:
            fired = True
            window.resize(*final_size)

    with demo["app"]:
        demo["sweep"].emit("click")
        demo["blur_sweep"].emit("click")
        clock.tick(.3)
        values = demo["position"].value, demo["blur"].value
        window.focus_component(demo["blur"])
        demo[source].on("invalidated", resize_again)
        window.resize(1280, 800)
        assert fired and (window.width, window.height) == final_size
        dx, dy = final_size[0] - 920, final_size[1] - 600
        assert demo["root"].bounds == Rect(0, 0, *final_size)
        assert demo["ribbon"].bounds == Rect(40, 72, 840 + dx, 370 + dy)
        assert demo["lens"].bounds == Rect(345 + dx / 2, 104 + dy / 2, 230, 230)
        assert demo["controls"].bounds == Rect(32, 370 + dy, 856 + dx, 198)
        for widget, bounds in demo["header_bounds"].items():
            assert widget.bounds == Rect(bounds.x + dx, bounds.y, bounds.width, bounds.height)
        for widget, bounds in demo["control_bounds"].items():
            assert widget.bounds == Rect(
                bounds.x + dx / 2, bounds.y + dy, bounds.width, bounds.height,
            )
        assert demo["sweep"].bounds == Rect(594 + dx / 2, 490 + dy, 126, 48)
        assert window.focused_component is demo["blur"]
        assert (demo["position"].value, demo["blur"].value) == values
        assert clock.active_count == 2
