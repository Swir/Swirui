"""Exercise the installed Studio overview through the retained input and layout paths."""

from itertools import combinations

import pytest

from swirui import AnimationController, App, Window, mount
from swirui.platforms import NullPlatformBackend, PlatformEvent, PlatformEventKind, PointerButton
from swirui.rendering import NullRenderer
from swirui.studio_appearance import SWATCHES
from swirui.studio_suite import StudioSuite


@pytest.fixture
def overview():
    app = App(platform_backend=NullPlatformBackend(), renderer=NullRenderer())
    window = app.add_window(Window(width=1024, height=720))
    clock = AnimationController(app, window)
    root = StudioSuite(animations=clock)
    root.resize_to(window.width, window.height)
    mount(window, root)
    try:
        with app:
            yield window, root, clock
    finally:
        clock.dispose()


def _key(window, code, *, ctrl=False):
    for kind in (PlatformEventKind.KEY_DOWN, PlatformEventKind.KEY_UP):
        window._apply_platform_event(
            PlatformEvent(kind, window.native_handle, key_code=code, ctrl=ctrl)
        )


def _click(window, button):
    assert window.can_focus(button)
    b = button.bounds
    for kind in (PlatformEventKind.POINTER_DOWN, PlatformEventKind.POINTER_UP):
        window._apply_platform_event(PlatformEvent(
            kind, window.native_handle, button=PointerButton.LEFT,
            x=b.x + b.width / 2, y=b.y + b.height / 2,
        ))


def test_header_and_shortcuts_remember_panel_visibility_per_tool(overview):
    window, studio, _ = overview
    workspace = studio.workspace
    buttons = (studio.dashboard_button, studio.preview_button, studio.code_button,
               studio.assets_button, studio.settings_button)
    keys = ("dashboard", "preview", "code", "assets", "settings")

    def check(number, *, panels):
        assert workspace.active_center_key == keys[number - 1]
        assert [b for b in buttons if b.variant.value == "primary"] == [buttons[number - 1]]
        assert workspace.center_only is not panels
        assert all(item.visible is panels for item in (
            studio.hierarchy, studio.inspector, studio.terminal,
        ))
        action = "Hide" if panels else "Show"
        assert studio.panels_button.accessible_name == f"{action} panels (F9)"

    check(1, panels=False)
    for n in (2, 3, 4, 5, 1):
        _key(window, ord(str(n)), ctrl=True)
        check(n, panels=n != 1)

    _key(window, 0x78)  # F9
    check(1, panels=True)
    _click(window, studio.preview_button)
    _click(window, studio.panels_button)
    check(2, panels=False)
    _click(window, studio.dashboard_button)
    check(1, panels=True)
    _key(window, ord("2"), ctrl=True)
    check(2, panels=False)
    _key(window, ord("K"), ctrl=True)
    _key(window, 0x78)
    assert studio.command_dialog.is_open and workspace.center_only
    studio.palette.activate_key("panels")
    check(2, panels=True)


def test_overview_material_shortcuts_open_the_retained_project(overview):
    window, studio, _ = overview
    field = studio.preview.project
    field.value = "Unsubmitted project"
    for button, kind in zip(studio.dashboard.material_buttons, ("glass", "acrylic", "solid"),
                            strict=True):
        _click(window, button)
        assert studio.workspace.active_center_key == "preview"
        assert studio.preview.material == studio.preview.theme.surface_style.kind == kind
        assert window.focused_component is field and field.value == "Unsubmitted project"
        _click(window, studio.dashboard_button)


def test_live_accents_are_shared_across_overview_preview_and_settings(overview):
    window, studio, _ = overview
    panel = studio.dashboard.appearance
    assert len(panel.swatches) == 6
    for swatch, (name, color) in zip(panel.swatches, SWATCHES, strict=True):
        _click(window, swatch)
        assert window.focused_component is swatch
        assert studio.settings.accent == studio.settings.accent_input.value == color
        assert studio.preview.theme.palette.accent == studio.theme.palette.accent == color
        assert panel.current.text == color
        assert [b for b in panel.swatches if b.text] == [swatch]
        assert name in swatch.accessible_name and color in swatch.accessible_name
    _click(window, studio.theme_button)
    assert studio.light and panel.current.text == SWATCHES[-1][1]
    _click(window, panel.edit)
    assert studio.workspace.active_center_key == "settings"
    assert window.focused_component is studio.settings.accent_input
    studio.settings.set_accent("#345678")
    _click(window, studio.dashboard_button)
    assert panel.current.text == "#345678"
    assert not any(swatch.text for swatch in panel.swatches)


def test_reduced_motion_finishes_turn_and_keeps_the_next_turn_instant(overview):
    window, studio, clock = overview
    dashboard = studio.dashboard
    start = dashboard.loop.phase
    _click(window, dashboard.turn)
    clock.tick(.2)
    assert start < dashboard.loop.phase < start + .25
    studio.settings.reduced_motion.checked = True
    assert dashboard.loop.phase == pytest.approx(start + .25)
    _click(window, dashboard.turn)
    assert dashboard.loop.phase == pytest.approx(start + .5)
    clock.tick(2)
    assert dashboard.loop.phase == pytest.approx(start + .5)


def _check_layout(container, *controls):
    boxes = [c.bounds for c in controls if c.visible]
    for box in boxes:
        assert box.width > 0 and box.height > 0
        assert container.x <= box.x and box.right <= container.right + 1e-6
        assert container.y <= box.y and box.bottom <= container.bottom + 1e-6
    for a, b in combinations(boxes, 2):
        assert a.right <= b.x or b.right <= a.x or a.bottom <= b.y or b.bottom <= a.y


@pytest.mark.parametrize(("width", "height"), [(1024, 720), (1280, 800), (1440, 900)])
def test_overview_regions_and_hit_targets_fit_with_and_without_panels(overview, width, height):
    window, studio, _ = overview
    window.resize(width, height)
    studio.resize_to(width, height)
    d = studio.dashboard
    panel = d.appearance
    for center_only in (True, False, True):
        if studio.workspace.center_only != center_only:
            _click(window, studio.panels_button)
        _check_layout(studio.bounds, studio.logo, studio.brand, studio.dashboard_button,
                      studio.preview_button, studio.code_button, studio.assets_button,
                      studio.settings_button, studio.panels_button, studio.theme_button,
                      studio.command_button, studio.workspace)
        _check_layout(d.bounds, d.hero, *d.metric_cards, d.chart_surface, panel, d.status,
                      d.disclaimer, d.pulse_button)
        _check_layout(d.hero.bounds, d.heading, d.subtitle, *d.material_buttons, d.turn)
        if center_only:
            assert d.turn.visible and panel.visible
        if panel.visible:
            _check_layout(panel.bounds, panel.heading, panel.current, *panel.swatches, panel.edit)
        for button in (*panel.swatches, panel.edit):
            assert window.can_focus(button) == panel.visible
        assert window.can_focus(d.turn) == d.turn.visible
        before = d.sample_index
        _click(window, d.pulse_button)
        assert d.sample_index == before + 1


def test_readout_tracks_both_series_and_returns_to_latest(overview):
    _, studio, _ = overview
    dash = studio.dashboard
    chart = dash.chart
    assert dash.time_label.text == "T12"
    chart.select(0, 4)
    assert dash.time_label.text == "T5"
    assert [item.text for item in dash.readings] == ["CPU  57%", "GPU  32%"]
    studio.toggle_theme()
    studio.toggle_panels()
    studio.toggle_panels()
    assert dash.time_label.text == "T5"
    chart.clear_selection()
    assert dash.time_label.text == "T12"
    dash.record_sample(87, 62, 10)
    assert dash.time_label.text == "T13"
    assert [item.text for item in dash.readings] == ["CPU  87%", "GPU  62%"]
    assert dash.frame_percent.text == "69%"
    assert dash.frame_percent.vertical_align == "center"


def test_custom_accents_leave_distinct_legible_sample_labels(overview):
    from swirui.rendering import Color
    from swirui.rendering.geometry import linear_contrast_ratio

    _, studio, _ = overview
    dash = studio.dashboard
    for _ in range(2):
        for accent in ("#000000", "#FFFFFF", studio.theme.palette.success):
            studio.settings.set_accent(accent)
            cpu, gpu = dash.readings
            assert cpu.color != gpu.color
            for index, label in enumerate((cpu, gpu)):
                assert label.color == Color.from_hex(dash.chart.series_color(index).to_srgb_hex())
                surface = studio.theme.surface_color("surface")
                assert linear_contrast_ratio(dash.chart.series_color(index), surface) >= 4.5
        studio.toggle_theme()


def test_material_shortcut_highlight_follows_preview_and_reset(overview):
    _, studio, _ = overview
    studio.inspector.set_value("material", "acrylic")
    buttons = studio.dashboard.material_buttons
    assert [b.text for b in buttons if b.variant.value == "primary"] == ["Acrylic"]
    studio.execute_command("reset")
    assert [b.text for b in buttons if b.variant.value == "primary"] == ["Glass"]
