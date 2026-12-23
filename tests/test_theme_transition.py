from dataclasses import replace

import pytest

from swirui import (
    FUTURE_DARK,
    FUTURE_LIGHT,
    THEME_PRESETS,
    AnimationController,
    AnimationStatus,
    App,
    Input,
    Panel,
    SurfaceStyle,
    ThemeController,
    ThemeTransition,
    Tween,
    Window,
    mount,
)
from swirui.animation import linear
from swirui.platforms import NullPlatformBackend
from swirui.rendering import Rect
from swirui.theme import ButtonStyle


def test_linear_light_midpoint_exact_endpoints_and_font_switch():
    first = replace(FUTURE_DARK, palette=replace(FUTURE_DARK.palette, surface="#000000"))
    last = replace(FUTURE_LIGHT, palette=replace(FUTURE_LIGHT.palette, surface="#FFFFFF"),
                   font_family="Other", control_radius=20)
    samples, completed = [], []
    transition = ThemeTransition(first, last, 1, samples.append, easing=linear,
                                 on_complete=lambda: completed.append(True)).start()
    assert samples[-1] is first
    transition.advance(.5)
    assert samples[-1].palette.surface == "#BCBCBC"
    assert samples[-1].font_family == first.font_family
    assert samples[-1].control_radius == (first.control_radius + 20) / 2
    assert transition.advance(.75) == pytest.approx(.25)
    transition.advance(1)
    assert samples[-1] is last and completed == [True]
    assert transition.status is AnimationStatus.COMPLETED


def test_alpha_interpolation_is_premultiplied_and_zero_alpha_is_valid():
    first = replace(FUTURE_DARK, palette=replace(FUTURE_DARK.palette, surface="#FF000000",
                                               canvas="#FF000000"))
    last = replace(first, palette=replace(first.palette, surface="#0000FF", canvas="#00FF0000"))
    samples = []
    transition = ThemeTransition(first, last, 1, samples.append, easing=linear).start()
    transition.advance(.5)
    assert samples[-1].palette.surface == "#0000FF80"
    assert samples[-1].palette.canvas == "#00000000"


def test_button_stops_move_and_mix_in_linear_light_across_the_angle_seam():
    first = replace(FUTURE_DARK, button_style=ButtonStyle(
        colors=("#000000", "#FF000000", "#FFFFFF"), offsets=(0, .1, 1),
        angle=350, gloss=.1,
    ))
    last = replace(FUTURE_LIGHT, button_style=ButtonStyle(
        colors=("#FFFFFF", "#0000FF", "#000000"), angle=10, gloss=.9,
    ))
    samples = []
    motion = ThemeTransition(first, last, 1, samples.append, easing=linear).start()
    assert samples[-1] is first
    motion.advance(.5)
    style = samples[-1].button_style
    assert style.colors == ("#BCBCBC", "#0000FF80", "#BCBCBC")
    assert style.offsets == pytest.approx((0, .3, 1))
    assert style.angle == pytest.approx(0)
    assert style.gloss == pytest.approx(.5)
    motion.advance(.5)
    assert samples[-1] is last


@pytest.mark.parametrize("reverse", [False, True])
def test_solid_button_fades_at_each_stop_and_keeps_the_gradient_direction(reverse):
    first = FUTURE_DARK.with_accent("#000000")
    last = replace(first, button_style=ButtonStyle(
        colors=("#FFFFFF", "#FF0000"), angle=125, gloss=1,
    ))
    if reverse:
        first, last = last, first
    samples = []
    ThemeTransition(first, last, 1, samples.append).start().advance(.5)
    style = samples[-1].button_style
    assert style.colors == ("#BCBCBC", "#BC0000")
    assert style.angle == 125 and style.gloss == .5


def test_button_ramps_with_different_stop_counts_use_both_sets_of_offsets():
    first = replace(FUTURE_DARK, button_style=ButtonStyle(colors=("#000000", "#FFFFFF")))
    last = replace(FUTURE_DARK, button_style=ButtonStyle(
        colors=("#000000", "#000000", "#FFFFFF"), offsets=(0, .25, 1),
    ))
    samples = []
    ThemeTransition(first, last, 1, samples.append).start().advance(.5)
    style = samples[-1].button_style
    assert style.offsets == (0, .25, 1)
    assert style.colors == ("#000000", "#636363", "#FFFFFF")


def test_extreme_finite_angles_and_rounding_of_neighboring_stops_keep_a_valid_ramp():
    colors = ("#000000", "#FFFFFF", "#000000")
    first = replace(FUTURE_DARK, button_style=ButtonStyle(
        colors=colors, angle=1e308, offsets=(.1, .10000000000000002, .75),
    ))
    last = replace(first, button_style=ButtonStyle(
        colors=colors, angle=-1e308, offsets=(.2, .20000000000000004, 1),
    ))
    samples = []
    ThemeTransition(first, last, 1, samples.append).start().advance(.5)
    mid = samples[-1].button_style
    assert mid.angle == 0 and mid.offsets[0] < mid.offsets[1]
    assert mid.offsets[0] == pytest.approx(.15)
    assert mid.offsets[-1] == .875


@pytest.mark.parametrize("reverse", [False, True])
def test_dense_button_ramps_blend_across_the_angle_seam_without_an_endpoint_jump(reverse):
    first = replace(FUTURE_DARK, button_style=ButtonStyle(("#000000",) * 31, angle=350))
    last = replace(first, button_style=ButtonStyle(("#FFFFFF",) * 32, angle=10, gloss=.8))
    if reverse:
        first, last = last, first
    samples = []
    motion = ThemeTransition(first, last, 1, samples.append, easing=linear).start()
    assert samples[-1] is first
    motion.advance(.5)
    mid = samples[-1].button_style
    assert mid.colors == ("#BCBCBC",) * 32
    assert mid.angle == 0 and mid.gloss == .4
    motion.advance(.4999)
    assert set(samples[-1].button_style.colors) == set(last.button_style.colors)
    motion.advance(.001)
    assert samples[-1] is last


def _button_midpoint(first, last):
    samples = []
    ThemeTransition(first, last, 1, samples.append, easing=linear).start().advance(.5)
    return samples[-1].button_style


def test_dense_button_ramps_preserve_narrow_edges_and_sample_the_largest_gaps():
    # The union has 36 stops. Extend the shorter gradient at .625, then .8125.
    short = tuple(i / 64 for i in range(14)) + (.249998, .25, 1.)
    long = tuple(i / 128 for i in range(1, 32, 2)) + (.625, .8125, .875)
    first = replace(FUTURE_DARK, button_style=ButtonStyle(
        ("#000000",) * 15 + ("#FFFFFF", "#000000"), offsets=short,
    ))
    last = replace(first, button_style=ButtonStyle(("#000000",) * len(long), offsets=long))
    mid = _button_midpoint(first, last)
    padded = (*short[:-1], .625, .8125, 1.)
    assert mid.offsets == tuple((a + b) / 2 for a, b in zip(padded, long, strict=True))
    assert mid.colors == ("#000000",) * 15 + ("#BCBCBC", "#898989", "#636363", "#000000")
    assert mid == _button_midpoint(last, first)


def test_dense_translucent_ramps_mix_premultiplied_colors_and_survive_reversal():
    first = replace(FUTURE_DARK, button_style=ButtonStyle(("#FF000000",) * 19))
    last = replace(first, button_style=ButtonStyle(("#0000FF",) * 20))
    mid = _button_midpoint(first, last)
    assert mid.colors == ("#0000FF80",) * 20
    back = _button_midpoint(replace(first, button_style=mid), first)
    assert back.colors == ("#0000FF40",) * 20


def test_dense_button_ramps_keep_adjacent_floating_point_stops_ordered():
    # The first two positions collapse to one float if interpolated naively.
    left = (.1, .10000000000000002, *(i / 64 for i in range(20, 35)))
    right = (.2, .20000000000000004, *(i / 64 for i in range(36, 52)))
    first = replace(FUTURE_DARK, button_style=ButtonStyle(("#000000",) * len(left), left))
    last = replace(first, button_style=ButtonStyle(("#FFFFFF",) * len(right), right))
    mid = _button_midpoint(first, last)
    assert len(mid.offsets) == len(set(mid.offsets)) == len(right)
    assert mid.offsets[0] == pytest.approx(.15)
    assert mid.offsets[-1] == right[-1]


def test_button_union_at_capacity_keeps_every_authored_offset():
    first = replace(FUTURE_DARK, button_style=ButtonStyle(("#000000",) * 2))
    inner = tuple(i / 31 for i in range(1, 31))
    last = replace(first, button_style=ButtonStyle(("#FFFFFF",) * len(inner), offsets=inner))
    assert _button_midpoint(first, last).offsets == (0., *inner, 1.)


def test_button_gloss_transitions_without_a_ramp_and_honors_reduced_motion():
    target = replace(FUTURE_LIGHT, button_style=ButtonStyle(gloss=.8))
    samples = []
    ThemeTransition(FUTURE_DARK, target, 1, samples.append).start().advance(.5)
    assert samples[-1].button_style == ButtonStyle(gloss=.4)
    reduced = replace(target, reduced_motion=True)
    motion = ThemeTransition(FUTURE_DARK, reduced, 1, samples.append).start()
    assert samples[-1] is reduced and motion.status is AnimationStatus.COMPLETED


def test_partitioned_time_matches_one_step_and_cancel_freezes_sample():
    a, b, completed = [], [], []
    one = ThemeTransition(FUTURE_DARK, FUTURE_LIGHT, 1, a.append).start()
    many = ThemeTransition(FUTURE_DARK, FUTURE_LIGHT, 1, b.append,
                           on_complete=lambda: completed.append(True)).start()
    one.advance(.5)
    for _ in range(4):
        many.advance(.125)
    assert a[-1] == b[-1]
    assert many.cancel() and not many.cancel()
    sample_count = len(b)
    many.advance(10)
    assert len(b) == sample_count and not completed


@pytest.mark.parametrize("source", [True, False])
def test_either_endpoint_can_request_reduced_motion(source):
    first = replace(FUTURE_DARK, reduced_motion=source)
    last = replace(FUTURE_LIGHT, reduced_motion=not source)
    samples = []
    transition = ThemeTransition(first, last, 1, samples.append).start()
    assert samples[-1] is last and transition.status is AnimationStatus.COMPLETED
    with pytest.raises(ValueError):
        ThemeTransition(first, last, float("nan"), samples.append)


def test_contrast_guard_avoids_equal_grey_text_on_grey_surface():
    first = replace(FUTURE_DARK, palette=replace(FUTURE_DARK.palette, surface="#000000",
                    canvas="#000000", raised="#000000", hover="#000000", pressed="#000000",
                    selection="#000000", text="#FFFFFF"))
    last = replace(first, palette=replace(first.palette, surface="#FFFFFF", canvas="#FFFFFF",
                   raised="#FFFFFF", hover="#FFFFFF", pressed="#FFFFFF", selection="#FFFFFF",
                   text="#000000"))
    raw, guarded = [], []
    ThemeTransition(first, last, 1, raw.append, protect_text_contrast=False).start().advance(.5)
    ThemeTransition(first, last, 1, guarded.append).start().advance(.5)
    assert raw[-1].palette.text == raw[-1].palette.surface == "#BCBCBC"
    assert guarded[-1].palette.text == "#000000"


@pytest.fixture
def animated_window():
    app = App(platform_backend=NullPlatformBackend())
    window = app.add_window(Window())
    root = Panel(bounds=Rect(0, 0, 600, 300))
    field = Input("Unsaved draft", bounds=Rect(20, 20, 300, 44))
    local = Input("Local", bounds=Rect(20, 90, 300, 44), theme=FUTURE_DARK)
    root.add(field, local)
    mount(window, root)
    driver = AnimationController(app, window)
    controller = ThemeController(window, mode="dark", animations=driver)
    app.start()
    window.focus_component(field)
    field.select(0, 7)
    yield app, window, root, driver, controller
    controller.close()
    driver.dispose()
    app.stop()


def test_controller_animates_retargets_and_preserves_widget_state(animated_window):
    _, window, root, driver, controller = animated_window
    controller.mode = "light"
    assert root.theme is FUTURE_DARK and controller.effective_theme is FUTURE_LIGHT
    assert controller.transitioning
    driver.tick(FUTURE_LIGHT.motion_duration / 2)
    midpoint = root.theme
    assert midpoint not in (FUTURE_DARK, FUTURE_LIGHT)
    controller.refresh()
    assert root.theme is midpoint and driver.active_count == 1
    controller.mode = "dark"
    assert root.theme is midpoint
    for key in list(THEME_PRESETS) * 3:
        theme = THEME_PRESETS[key]
        controller.set_themes(light=theme, dark=theme)
        assert driver.active_count <= 1
    driver.tick(1)
    assert root.theme is theme and driver.active_count == 0 and not controller.transitioning
    field, local = root.children
    assert field.value == "Unsaved draft" and field.selected_text == "Unsaved"
    assert window.focused_component is field and local.effective_theme is FUTURE_DARK


def test_close_cancels_only_appearance_animation(animated_window):
    _, _, root, driver, controller = animated_window
    other = driver.play(Tween(0, 1, 2, lambda _: None))
    controller.mode = "light"
    driver.tick(.05)
    midpoint = root.theme
    controller.close()
    assert driver.active_count == 1 and other.status is AnimationStatus.RUNNING
    driver.tick(1)
    assert root.theme is midpoint
    assert driver.cancel(other) and not driver.cancel(other)


def test_reversing_glass_tilt_starts_from_the_displayed_angle(animated_window):
    _, _, root, driver, controller = animated_window
    flat = replace(FUTURE_DARK, surface_style=SurfaceStyle(kind="glass", tilt_y=0))
    angled = replace(flat, surface_style=replace(flat.surface_style, tilt_y=32))
    controller.set_themes(dark=flat, light=angled)
    driver.tick(1)
    controller.mode = "light"
    driver.tick(angled.motion_duration / 2)
    midpoint = root.theme
    assert midpoint.surface_style.tilt_y == pytest.approx(16)
    controller.mode = "dark"
    assert root.theme is midpoint
    driver.tick(flat.motion_duration / 2)
    assert root.theme.surface_style.tilt_y == pytest.approx(8)
    driver.tick(1)
    assert root.theme is flat and driver.active_count == 0


def test_hidden_window_finishes_and_disposed_driver_snaps(animated_window):
    _, window, root, driver, controller = animated_window
    controller.mode = "light"
    window.hide()
    assert root.theme is FUTURE_LIGHT and not controller.transitioning
    controller.mode = "dark"
    assert root.theme is FUTURE_DARK
    window.show()
    driver.dispose()
    controller.mode = "light"
    assert root.theme is FUTURE_LIGHT and not controller.transitioning


def test_native_unbind_during_animation_applies_fallback_immediately(animated_window):
    app, window, root, driver, controller = animated_window
    controller.mode = "light"
    handle = window.native_handle
    app.platform_backend.destroy_window(handle)
    window._unbind_native()
    assert root.theme is FUTURE_LIGHT and driver.active_count == 0


def test_root_replacement_cancels_previous_target(animated_window):
    _, window, root, driver, controller = animated_window
    controller.mode = "light"
    driver.tick(.05)
    old = root.theme
    replacement = Panel(bounds=root.bounds)
    window.set_root(replacement)
    driver.tick(1)
    assert replacement.theme is FUTURE_LIGHT and root.theme is old


def test_reduced_motion_policy_does_not_schedule_frames(animated_window):
    _, _, root, driver, controller = animated_window
    theme = replace(FUTURE_LIGHT, reduced_motion=True)
    controller.set_themes(light=theme, dark=theme)
    assert root.theme is theme and not controller.transitioning and driver.active_count == 0


def test_controller_rejects_driver_from_another_window():
    app = App(platform_backend=NullPlatformBackend())
    window = Window()
    with pytest.raises(ValueError, match="belong"):
        ThemeController(window, animations=AnimationController(app, Window()))
    assert window._theme_controller is None


def test_completion_observer_can_replace_policy_without_stale_frame(animated_window):
    _, _, root, driver, controller = animated_window
    target = replace(FUTURE_DARK, reduced_motion=True)

    def changed(event):
        if event.data["theme"] is FUTURE_LIGHT:
            controller.set_themes(light=target, dark=target)

    root.on("theme_changed", changed)
    controller.mode = "light"
    driver.tick(1)
    assert root.theme is target and controller.effective_theme is target
    assert driver.active_count == 0
