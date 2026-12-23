from dataclasses import replace

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    AnimationController,
    App,
    Button,
    Modal,
    Panel,
    ScrollView,
    SurfaceInteraction,
    SurfaceStyle,
    Switch,
    ThemeSurface,
    Window,
    mount,
)
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import NullRenderer, Rect


def setup_surface(**options):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=500, height=300))
    root = Panel(bounds=Rect(0, 0, 500, 300), theme=FUTURE_DARK)
    surface = ThemeSurface(bounds=Rect(40, 40, 300, 180))
    button = Button("Keep working", bounds=Rect(70, 90, 180, 40))
    surface.add(button)
    root.add(surface)
    mount(window, root)
    driver = AnimationController(app, window)
    effect = SurfaceInteraction(driver, surface, **options)
    app.start()
    return app, window, root, surface, button, driver, effect


def pointer(window, kind=PlatformEventKind.POINTER_MOVE, x=55, y=55):
    window._apply_platform_event(PlatformEvent(
        kind, window.native_handle, x=x, y=y, button=PointerButton.LEFT,
    ))


def test_surface_feedback_uses_real_hit_paths_preserves_children_and_retargets():
    app, window, root, surface, button, driver, effect = setup_surface()
    bounds = button.bounds
    authored = SurfaceStyle(kind="glass", elevation=14, depth_layers=3)
    surface.style = authored
    try:
        pointer(window)
        driver.tick(.04)
        first = effect.progress
        assert 0 < first < 1
        for _ in range(100):
            pointer(window, x=400, y=260)
            pointer(window)
        assert driver.active_count == 1 and effect.progress == first
        driver.tick(1)
        assert effect.progress == 1 and driver.active_count == 0
        scene = surface.build_scene_node()
        assert len(tuple(scene.walk())) < 80
        assert all(not n.hit_testable for n in scene.walk() if n is not scene)
        assert surface.style is authored and button.bounds == bounds
        clicks = []
        button.on("click", clicks.append)
        pointer(window, PlatformEventKind.POINTER_DOWN, 100, 110)
        driver.tick(1)
        assert effect.progress == .35
        pointer(window, PlatformEventKind.POINTER_UP, 100, 110)
        driver.tick(1)
        assert len(clicks) == 1 and effect.progress == 1
        pointer(window, x=400, y=260)
        driver.tick(1)
        assert effect.progress == .65  # Keyboard focus inside the surface remains visible.
        window.focus_component(None)
        driver.tick(1)
        assert effect.progress == 0 and surface.style is authored
        root.theme = FUTURE_LIGHT
        assert surface.effective_theme is FUTURE_LIGHT
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_release_commits_reduced_motion_switch_and_surface_feedback_in_one_scene():
    app, window, _, surface, _, driver, effect = setup_surface(tilt_degrees=12)
    motion = Switch("Animations", checked=True, bounds=Rect(70, 150, 180, 40))
    surface.add(motion)
    events = []

    def change(event):
        events.append(("checked", event.data["checked"]))
        surface.theme = replace(FUTURE_DARK, reduced_motion=not motion.checked)

    def observe(_event):
        events.append(("scene", motion.checked, surface.theme.reduced_motion, effect.progress))

    motion.on("changed", change)
    surface.on("pointer_up", lambda _: events.append("bubble"))
    window.on("pointer_up", lambda _: events.append(("window", effect.progress)))
    try:
        pointer(window, PlatformEventKind.POINTER_DOWN, 90, 170)
        driver.tick(1)
        assert motion.pressed and effect.progress == .35
        window.on("scene_changed", observe)
        pointer(window, PlatformEventKind.POINTER_UP, 90, 170)
        assert events == [
            ("checked", False), "bubble", ("window", 1), ("scene", False, True, 1),
        ]
        assert not motion.pressed and driver.active_count == 0
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_cancelled_release_keeps_routing_and_capture_until_after_the_window_event():
    app, window, _, surface, button, driver, effect = setup_surface()
    events = []

    def cancel(event):
        events.append("capture")
        event.prevent_default()
        event.stop_propagation()
        button.text = "Cancelled"

    def observe(event):
        assert event.data["routed_event"].default_prevented
        assert event.data["pointer_captured"] and window.pointer_capture_component is button
        events.append("window")

    try:
        window.capture_pointer(button)
        surface.on("pointer_up", cancel, capture=True)
        button.on("pointer_up", lambda _: events.append("target"))
        window.on("pointer_up", observe)
        window.on("scene_changed", lambda _: events.append("scene"))
        button.on("pointer_capture_lost", lambda _: events.append("lost"))
        pointer(window, PlatformEventKind.POINTER_UP, 400, 260)
        assert events == ["capture", "window", "scene", "lost"]
        assert window.pointer_capture_component is None
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_reduced_motion_disable_and_unmount_cancel_without_losing_authored_style():
    app, window, root, surface, button, driver, effect = setup_surface()
    try:
        pointer(window)
        driver.tick(.02)
        root.theme = replace(FUTURE_LIGHT, reduced_motion=True)
        assert effect.progress == 1 and driver.active_count == 0
        surface.enabled = False
        assert effect.progress == 0 and driver.active_count == 0
        surface.enabled = True
        pointer(window)
        assert effect.progress == 1
        surface.style = SurfaceStyle(glow_radius=30)
        assert surface.effective_style.glow_radius == 30
        root.remove(surface)
        assert effect.disposed and effect.progress == 0 and driver.active_count == 0
        assert not surface.build_scene_node().hit_testable
        effect.dispose()
        assert surface.style.glow_radius == 30 and button.parent is surface
    finally:
        driver.dispose()
        app.stop()


def test_glow_edits_do_not_restart_hover_or_tilt():
    app, window, _, surface, _, driver, effect = setup_surface(tilt_degrees=20)
    style = SurfaceStyle(kind="glass", depth_layers=3, glow_radius=32)
    theme = replace(FUTURE_DARK, surface_style=style, motion_duration=.16)

    def plane():
        return next(n.path for n in surface.build_scene_node().walk() if n.key.endswith(":depth:0"))

    try:
        surface.theme = theme
        resting = plane()
        pointer(window, x=115, y=85)
        for _ in range(12):
            driver.tick(.016)
        tilted = plane()
        assert tilted != resting and effect.progress == 1 and driver.active_count == 0
        pointer(window, x=460, y=245)
        driver.tick(1)
        assert effect.progress == 0 and plane() == resting

        pointer(window, x=115, y=85)
        for step in range(1, 13):
            surface.theme = replace(theme, surface_style=replace(style, glow_opacity=step / 100))
            driver.tick(.016)
        assert effect.progress == 1 and driver.active_count == 0
        assert plane() == tilted and surface.effective_style.glow_opacity == .12
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


@pytest.mark.parametrize("motion", [{"motion_duration": 0}, {"reduced_motion": True}])
@pytest.mark.parametrize("entering", [True, False])
def test_motion_policy_change_snaps_an_in_flight_transition(motion, entering):
    app, window, root, _, _, driver, effect = setup_surface(tilt_degrees=12)
    try:
        pointer(window)
        if not entering:
            driver.tick(1)
            pointer(window, x=460, y=245)
        driver.tick(.032)
        assert 0 < effect.progress < 1 and driver.active_count == 1
        root.theme = replace(FUTURE_DARK, **motion)
        assert effect.progress == float(entering) and driver.active_count == 0
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_pointer_tilt_tracks_child_hits_and_returns_to_rest_with_keyboard_focus():
    app, window, root, surface, button, driver, effect = setup_surface(tilt_degrees=20)
    authored = SurfaceStyle(kind="glass", depth_layers=4, tilt_x=3, tilt_y=-4)
    surface.style = authored

    def plane():
        return next(n for n in surface.build_scene_node().walk() if n.key.endswith(":depth:0"))

    def expected(x, y):
        style = replace(authored, tilt_x=x, tilt_y=y)
        return style.to_scene_node(surface.key, surface.bounds, FUTURE_DARK).children[0]

    try:
        window.focus_component(button)
        driver.tick(1)
        pointer(window, x=115, y=85)  # quarter-width, quarter-height
        for _ in range(12):
            pointer(window, x=120, y=90)
            pointer(window, x=115, y=85)
        assert driver.active_count == 1
        driver.tick(1)
        assert plane().path == expected(13, -14).path
        pointer(window, x=190, y=130)  # over the button, at the card center
        driver.tick(1)
        assert plane().path == expected(3, -4).path
        for x in (210, 220, 230, 250):
            pointer(window, x=x, y=175)
        pointer(window, x=265, y=175)
        assert driver.active_count == 1 and plane().path == expected(3, -4).path
        driver.tick(1)
        assert plane().path == expected(-7, 6).path
        pointer(window, x=460, y=245)
        driver.tick(.04)
        assert plane().path not in (expected(-7, 6).path, expected(3, -4).path)
        driver.tick(1)
        assert effect.progress == .65 and plane().path == expected(3, -4).path
        root.theme = replace(FUTURE_LIGHT, reduced_motion=True)
        pointer(window, x=115, y=85)
        assert effect.progress == 1 and driver.active_count == 0
        assert plane().path == expected(3, -4).path
        assert surface.style is authored and window.focused_component is button
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_binding_requires_correct_mount_and_rejects_duplicate_owner():
    app, window, root, surface, _, driver, effect = setup_surface()
    try:
        with pytest.raises(ValueError, match="already"):
            SurfaceInteraction(driver, surface)
        other = ThemeSurface(bounds=surface.bounds)
        with pytest.raises(ValueError, match="Mount"):
            SurfaceInteraction(driver, other)
        window.emit("focus_changed", focused=False)
        assert effect.progress == 0
        effect.dispose()
        rebound = SurfaceInteraction(driver, surface)
        window.close()
        assert rebound.disposed
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


@pytest.mark.parametrize("interrupt", ["hide", "blur", "blur_without_focus_event"])
@pytest.mark.parametrize("move_first", [False, True])
def test_interrupted_pointer_press_drops_tilt_and_cannot_toggle_on_return(interrupt, move_first):
    app, window, _, surface, _, driver, effect = setup_surface(tilt_degrees=12)
    surface.style = SurfaceStyle(kind="glass", depth_layers=3)
    motion = Switch("Animations", bounds=Rect(70, 150, 180, 40), animations=driver)
    surface.add(motion)

    def focus(active):
        window._apply_platform_event(PlatformEvent(
            PlatformEventKind.FOCUS, window.native_handle, focused=active,
        ))

    try:
        if interrupt != "blur_without_focus_event":
            focus(True)
        if move_first:
            pointer(window, x=90, y=170)
        pointer(window, PlatformEventKind.POINTER_DOWN, 90, 170)
        driver.tick(.04)
        assert motion.pressed and effect.progress > 0 and surface._interaction_tilt != (0, 0)
        scenes = []
        stop = window.on("scene_changed", lambda _: scenes.append(
            (motion.pressed, motion.hovered, effect.progress),
        ))
        if interrupt == "hide":
            window.hide()
        else:
            focus(False)
        stop()
        assert scenes == [(False, False, 0)]
        assert effect.progress == 0 and surface._interaction_tilt == (0, 0)
        assert driver.active_count == 0 and window.focused_component is motion
        if interrupt == "hide":
            window.show()
        else:
            focus(True)
        driver.tick(1)
        assert effect.progress == .65 and surface._interaction_tilt == (0, 0)
        pointer(window, PlatformEventKind.POINTER_UP, 90, 170)
        assert not motion.checked
        pointer(window, PlatformEventKind.POINTER_DOWN, 90, 170)
        pointer(window, PlatformEventKind.POINTER_UP, 90, 170)
        assert motion.checked
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


@pytest.mark.parametrize("attribute", ["visible", "enabled"])
@pytest.mark.parametrize("owner", ["control", "ancestor"])
@pytest.mark.parametrize("gesture", ["pointer", "hover", "keyboard"])
def test_unavailable_branch_cancels_only_its_press(attribute, owner, gesture):
    app, window, root, surface, button, driver, effect = setup_surface(tilt_degrees=12)
    surface.style = SurfaceStyle(kind="glass", depth_layers=3)
    motion = Switch("Animations", bounds=Rect(70, 150, 180, 40), animations=driver)
    surface.add(motion)
    branch = motion if owner == "control" else root

    def press(down):
        if gesture == "keyboard":
            kind = PlatformEventKind.KEY_DOWN if down else PlatformEventKind.KEY_UP
            window._apply_platform_event(PlatformEvent(kind, window.native_handle, key_code=32))
        else:
            kind = PlatformEventKind.POINTER_DOWN if down else PlatformEventKind.POINTER_UP
            pointer(window, kind, 90, 170)

    try:
        window.focus_component(motion)
        if gesture == "hover":
            pointer(window, x=90, y=170)
        press(True)
        driver.tick(1)
        setattr(button, attribute, False)
        assert motion.pressed and effect.progress > 0
        scenes = []
        stop = window.on("scene_changed", lambda _: scenes.append(
            (motion.pressed, motion.hovered, effect.progress),
        ))
        setattr(branch, attribute, False)
        stop()
        assert scenes == [(False, False, 0)] and surface._interaction_tilt == (0, 0)
        setattr(branch, attribute, True)
        assert window.focused_component is motion
        press(False)
        assert not motion.checked
        press(True)
        press(False)
        assert motion.checked
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_hide_during_click_cannot_restart_the_surface_animation_from_the_same_event():
    app, window, _, surface, button, driver, effect = setup_surface(tilt_degrees=12)
    surface.style = SurfaceStyle(kind="glass", depth_layers=3)
    button.on("click", lambda _: window.hide())
    try:
        pointer(window, PlatformEventKind.POINTER_DOWN, 90, 110)
        driver.tick(1)
        pointer(window, PlatformEventKind.POINTER_UP, 90, 110)
        assert not window.visible and driver.active_count == 0
        window.show()
        driver.tick(1)
        assert effect.progress == .65 and surface._interaction_tilt == (0, 0)
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_client_exit_resets_material_tilt_and_keeps_keyboard_focus():
    app, window, _, surface, button, driver, effect = setup_surface(tilt_degrees=20)
    surface.style = SurfaceStyle(kind="glass", depth_layers=3)
    try:
        pointer(window, x=88, y=100)
        pointer(window, PlatformEventKind.POINTER_DOWN, x=88, y=100)
        driver.tick(1)
        assert window.focused_component is button and effect.progress == .35
        assert surface._interaction_tilt != (0, 0)
        window._apply_platform_event(PlatformEvent(PlatformEventKind.POINTER_EXIT,
                                                  window.native_handle))
        driver.tick(.04)
        assert .35 < effect.progress < .65
        driver.tick(1)
        assert effect.progress == .65 and surface._interaction_tilt == (0, 0)
        assert window.focused_component is button and not button.hovered and not button.pressed
        pointer(window, x=88, y=100)
        driver.tick(1)
        assert effect.progress == 1 and surface._interaction_tilt != (0, 0)
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


@pytest.mark.parametrize("mode", ["hover", "focused", "press", "direct", "capture", "reduced"])
def test_resize_releases_stale_surface_feedback_without_sending_pointer_moves(mode):
    app, window, root, surface, button, driver, effect = setup_surface(tilt_degrees=12)
    surface.style = SurfaceStyle(kind="glass", depth_layers=3)
    button.bounds = Rect(270, 90, 70, 40)
    clicks, moves = [], []
    button.on("click", clicks.append)
    button.on("pointer_move", moves.append)
    try:
        if mode == "reduced":
            root.theme = replace(FUTURE_DARK, reduced_motion=True)
        if mode != "direct":
            pointer(window, x=328, y=110)
        if mode == "focused":
            window.focus_component(button)
        if mode in {"press", "direct", "capture"}:
            pointer(window, PlatformEventKind.POINTER_DOWN, 328, 110)
            assert button.pressed
        if mode == "capture":
            window.capture_pointer(button)
        driver.tick(1)
        assert effect.progress == (.35 if button.pressed else 1)
        assert (surface._interaction_tilt == (0, 0)) is (mode == "reduced")
        moves.clear()

        window.resize(320, 300)
        assert not button.hovered and not button.pressed
        if mode == "reduced":
            assert effect.progress == 0 and driver.active_count == 0
        driver.tick(1)
        focused = mode not in {"hover", "reduced"}
        assert window.focused_component is (button if focused else None)
        assert window.pointer_capture_component is (button if mode == "capture" else None)
        assert effect.progress == (.65 if focused else 0)
        assert surface._interaction_tilt == (0, 0) and driver.active_count == 0
        window.resize(500, 300)
        pointer(window, PlatformEventKind.POINTER_UP, 328, 110)
        assert not moves and not clicks and window.pointer_capture_component is None
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_stationary_pointer_tilt_uses_new_card_bounds_when_the_same_child_is_hit():
    app, window, _, surface, button, driver, effect = setup_surface(tilt_degrees=20)
    surface.style = SurfaceStyle(kind="glass", depth_layers=3)
    try:
        pointer(window, x=190, y=130)
        driver.tick(1)
        assert button.hovered and surface._interaction_tilt == (0, 0)
        surface.bounds = Rect(40, 40, 400, 180)
        driver.tick(1)
        assert button.hovered and surface._interaction_tilt == pytest.approx((0, -5))
        assert effect.progress == 1 and driver.active_count == 0
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_prevented_pointer_down_keeps_hover_feedback_without_depressing_the_card():
    app, window, root, _, button, driver, effect = setup_surface()
    root.on("pointer_down", lambda event: event.prevent_default(), capture=True)
    try:
        pointer(window, PlatformEventKind.POINTER_DOWN, 110, 110)
        driver.tick(1)
        assert not button.pressed and effect.progress == 1 and driver.active_count == 0
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_disabling_an_unfocused_ancestor_clears_hover_and_tilt():
    app, window, root, surface, _, driver, effect = setup_surface(tilt_degrees=12)
    surface.style = SurfaceStyle(kind="glass", depth_layers=3)
    try:
        pointer(window)
        driver.tick(1)
        assert effect.progress == 1 and window.focused_component is None
        root.enabled = False
        driver.tick(1)
        assert effect.progress == 0 and surface._interaction_tilt == (0, 0)
        root.enabled = True
        driver.tick(1)
        assert effect.progress == 0 and driver.active_count == 0
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


@pytest.mark.parametrize("material", ["glass", "acrylic", "solid"])
def test_reflection_tracks_pointer_without_depth_layers_and_resets_on_live_edit(material):
    app, window, _, surface, _, driver, effect = setup_surface(tilt_degrees=20)
    style = SurfaceStyle(kind=material, reflection=.7, tilt_x=3, tilt_y=-4)
    surface.style = style

    def reflections():
        return [layer.reflection for layer in surface.build_scene_node().walk()
                if getattr(layer, "reflection", None)]

    try:
        pointer(window, x=115, y=85)
        driver.tick(1)
        expected = (0, 0) if material == "solid" else (10, -10)
        assert surface._interaction_tilt == pytest.approx(expected)
        if material == "solid":
            assert not reflections()
        else:
            assert reflections()[0] == pytest.approx((.7, 13 / 35, -14 / 35))
        surface.style = replace(style, reflection=0)
        driver.tick(1)
        assert not reflections() and surface._interaction_tilt == (0, 0) and effect.progress == 1
        surface.style = style
        driver.tick(1)
        assert surface._interaction_tilt == pytest.approx(expected) and driver.active_count == 0
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


def test_dialog_tilt_uses_local_coordinates_and_clamps_the_authored_angles():
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=580, height=400))
    style = SurfaceStyle(depth_layers=3, tilt_x=28, tilt_y=-28)
    surface = ThemeSurface(bounds=Rect(20, 20, 200, 100), style=style)
    dialog = Modal(bounds=Rect(0, 0, 580, 400), dialog_bounds=Rect(150, 90, 260, 180),
                   content=surface, theme=FUTURE_DARK)
    mount(window, dialog)
    driver = AnimationController(app, window)
    effect = SurfaceInteraction(driver, surface, tilt_degrees=24)
    try:
        app.start()
        # Use the rendered origin because a modal arranges its content to its dialog bounds.
        b = surface.bounds
        x, y = dialog.dialog_bounds.x + b.x, dialog.dialog_bounds.y + b.y
        pointer(window, x=x + b.width / 4, y=y + b.height / 4)
        driver.tick(1)
        actual = surface.build_scene_node().children[0]
        clipped = replace(style, tilt_x=35, tilt_y=-35)
        assert actual.path == clipped.to_scene_node(surface.key, b, FUTURE_DARK).children[0].path
        effect.dispose()
        assert surface.build_scene_node().children[0].path == (
            style.to_scene_node(surface.key, b, FUTURE_DARK).children[0].path)
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


@pytest.mark.parametrize("material", ["glass", "acrylic"])
def test_reflection_follows_stationary_pointer_when_dialog_moves(material):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=580, height=400))
    style = SurfaceStyle(kind=material, reflection=.7, tilt_x=0, tilt_y=0)
    surface = ThemeSurface(bounds=Rect(20, 20, 200, 100), style=style)
    button = Button("Keep working", bounds=Rect(40, 40, 160, 60))
    surface.add(button)
    dialog = Modal(bounds=Rect(0, 0, 580, 400), dialog_bounds=Rect(150, 90, 260, 180),
                   content=surface, theme=FUTURE_DARK)
    mount(window, dialog)
    driver = AnimationController(app, window)
    effect = SurfaceInteraction(driver, surface, tilt_degrees=20)
    try:
        app.start()
        pointer(window, x=270, y=160)
        driver.tick(1)
        assert button.hovered and surface._interaction_tilt == (0, 0)
        dialog.dialog_bounds = Rect(170, 100, 260, 180)
        driver.tick(1)
        assert button.hovered and surface.bounds == Rect(20, 20, 200, 100)
        assert surface._interaction_tilt == pytest.approx((4, -4))
        assert effect.progress == 1 and driver.active_count == 0
        reflections = [node.reflection for node in surface.build_scene_node().walk()
                       if getattr(node, "reflection", None)]
        assert reflections and all(
            value == pytest.approx((.7, 4 / 35, -4 / 35)) for value in reflections
        )
        dialog.dialog_bounds = Rect(150, 90, 260, 180)
        driver.tick(1)
        assert surface._interaction_tilt == (0, 0) and driver.active_count == 0
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()


@pytest.mark.parametrize("material", ["glass", "acrylic"])
def test_scrolling_surface_under_stationary_pointer_updates_reflection(material):
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=500, height=300))
    view = ScrollView(bounds=Rect(30, 40, 240, 200), content_height=500,
                      theme=FUTURE_DARK)
    surface = ThemeSurface(bounds=Rect(20, 100, 160, 100),
                           style=SurfaceStyle(kind=material, reflection=.7, tilt_x=0, tilt_y=0))
    button = Button("Action", bounds=Rect(40, 110, 120, 80))
    surface.add(button)
    view.add(surface)
    mount(window, view)
    driver = AnimationController(app, window)
    effect = SurfaceInteraction(driver, surface, tilt_degrees=20)
    try:
        app.start()
        pointer(window, x=130, y=100)
        driver.tick(1)
        assert effect.progress == 0
        view.scroll_to(y=110)
        driver.tick(1)
        assert effect.progress == 1
        assert surface._interaction_tilt == pytest.approx((-8, 0))
        view.scroll_to(y=130)
        driver.tick(1)
        assert surface._interaction_tilt == pytest.approx((-16, 0))
        reflections = [node.reflection for node in surface.build_scene_node().walk()
                       if getattr(node, "reflection", None)]
        assert reflections and all(
            value == pytest.approx((.7, -16 / 35, 0)) for value in reflections
        )
        view.scroll_to(y=250)
        driver.tick(1)
        assert effect.progress == 0 and surface._interaction_tilt == (0, 0)
        view.scroll_to(y=110)
        driver.tick(1)
        assert effect.progress == 1 and driver.active_count == 0
        assert surface._interaction_tilt == pytest.approx((-8, 0))
        assert window.focused_component is None and not button.pressed
        pointer(window, PlatformEventKind.POINTER_EXIT)
        view.scroll_to(y=130)
        driver.tick(1)
        assert effect.progress == 0 and surface._interaction_tilt == (0, 0)
    finally:
        effect.dispose()
        driver.dispose()
        app.stop()
