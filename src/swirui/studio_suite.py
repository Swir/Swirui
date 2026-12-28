"""Complete integrated SwirUI Studio shell."""

from __future__ import annotations

import json
from dataclasses import replace

from . import (
    AnimationController,
    App,
    Button,
    ButtonVariant,
    CommandItem,
    CommandPalette,
    DockPane,
    DockWorkspace,
    Label,
    Modal,
    SilkLoop,
    SurfaceInteraction,
    Toast,
    TreeNode,
    TreeView,
    Window,
    mount,
)
from .core import Event
from .platforms import PlatformEvent, PlatformEventKind
from .rendering import Color, Rect, WgpuRenderer
from .studio import Studio
from .studio_actions import StudioAction
from .studio_comparison import bind_comparison
from .studio_focus import StudioFocus
from .studio_operations import StudioDashboard, StudioSettings
from .theme import FUTURE_LIGHT
from .theme_presets import NEON_BLUE


class StudioSuite(Studio):
    """The complete Studio shell with dashboard, settings and notifications."""

    theme_button: StudioAction

    def __init__(self, *, animations: AnimationController | None = None) -> None:
        super().__init__()
        empty = Rect(0, 0, 0, 0)
        self.dashboard = StudioDashboard(animations=animations)
        self.settings = StudioSettings(animations=animations)
        self.logo = SilkLoop(bounds=empty, phase=.37, twist=.94,
                             secondary=Color.from_srgb_hex("#9370FF"))
        self.brand = Label("SwirUI Studio", bounds=empty, font_size=21,
                           font_family="Segoe UI Semibold", vertical_align="center")
        self.tagline.visible = False
        self.dashboard_button = StudioAction("Overview", "\ue80f", quiet=True)
        self.preview_button = StudioAction("Preview", "\ue7f4", quiet=True)
        self.code_button = StudioAction("Code", "\ue943", quiet=True)
        self.assets_button = StudioAction("Assets", "\ue8b7", quiet=True)
        self.settings_button = StudioAction("Settings", "\ue713", quiet=True)
        self.theme_button = StudioAction("Light theme", "\ue706")
        self.command_button = StudioAction("Ctrl+K", "\ue721", hint="Search commands")
        self.command_button.accessible_name = "Search commands (Ctrl+K)"
        self.panels_button = StudioAction("Panels", "\ue8a1", hint="Toggle side panels with F9")
        self.panels_button.on("click", lambda _: self.toggle_panels())
        self.theme_button.on("click", lambda _: self.toggle_theme())
        self.command_button.on("click", lambda _: self.open_commands())
        self.dashboard_button.on("click", lambda _: self.activate("dashboard"))
        self.preview_button.on("click", lambda _: self.activate("preview"))
        self.code_button.on("click", lambda _: self.activate("code"))
        self.assets_button.on("click", lambda _: self.activate("assets"))
        self.settings_button.on("click", lambda _: self.activate("settings"))
        self._center_only = {"dashboard"}
        self.hierarchy = TreeView(
            [
                TreeNode(
                    "app",
                    "Studio application",
                    (
                        TreeNode(
                            "window",
                            "Main window",
                            (
                                TreeNode(
                                    "root",
                                    "Neon workspace",
                                    (
                                        TreeNode("dashboard", "Overview"),
                                        TreeNode("preview", "Preview canvas"),
                                        TreeNode("code", "Code editor"),
                                        TreeNode("assets", "Asset library"),
                                        TreeNode("settings", "Settings"),
                                        TreeNode("inspector", "Inspector"),
                                        TreeNode("console", "Console"),
                                    ),
                                ),
                            ),
                        ),
                    ),
                )
            ],
            bounds=empty,
            expanded_keys=["app", "window", "root"],
            item_height=40,
        )
        self.workspace = DockWorkspace(
            [
                DockPane("hierarchy", "Hierarchy", self.hierarchy, dock="left", extent=250),
                DockPane("inspector", "Inspector", self.inspector, dock="right", extent=330),
                DockPane("console", "Console", self.terminal, dock="bottom", extent=130),
                DockPane("dashboard", "Overview", self.dashboard),
                DockPane("preview", "Preview canvas", self.preview),
                DockPane("code", "Code", self.editor),
                DockPane("assets", "Assets", self.assets),
                DockPane("settings", "Settings", self.settings),
            ],
            bounds=empty,
            active_key="dashboard",
            center_only=True,
            header_height=34,
            min_center_extent=460,
            accessible_name="SwirUI Studio workspace",
        )
        self.palette = CommandPalette(
            [
                CommandItem("dashboard", "Open overview dashboard"),
                CommandItem("preview", "Show preview canvas"),
                CommandItem("code", "Open code editor"),
                CommandItem("assets", "Open asset library"),
                CommandItem("settings", "Open Studio settings"),
                CommandItem("panels", "Show or hide workspace panels (F9)"),
                CommandItem("pulse", "Generate a demo sample"),
                CommandItem("notify", "Show a Studio notification"),
                CommandItem("theme", "Switch light / dark appearance"),
                CommandItem("reset", "Reset preview design"),
                CommandItem("clear", "Clear console"),
            ],
            bounds=Rect(0, 0, 620, 368),
            max_visible_rows=8,
        )
        self.command_dialog = Modal(
            bounds=self.bounds,
            dialog_bounds=Rect(410, 190, 620, 368),
            content=self.palette,
            open=False,
            accessible_name="Studio commands",
        )
        self.toast = Toast(
            "Studio is ready.",
            title="SwirUI Studio",
            bounds=empty,
            kind="success",
            duration_seconds=4,
        )
        self.toast.visible = False
        self.palette.on("command_invoked", self._command_invoked)
        self.palette.on("dismissed", self._palette_dismissed)
        self.command_dialog.on("dismissed", self._commands_dismissed)
        self.settings.on("settings_changed", self._settings_changed)
        self.settings.on("accent_changed", self._accent_changed)
        self.dashboard.on("sampled", self._sampled)
        self.preview.on("design_changed", self._sync_material)
        for material_button in self.dashboard.material_buttons:
            material_button.on("click", self._open_material)
        self.clear()
        self.add(
            self.logo,
            self.brand,
            self.active,
            self.dashboard_button,
            self.preview_button,
            self.code_button,
            self.assets_button,
            self.settings_button,
            self.panels_button,
            self.theme_button,
            self.command_button,
            self.workspace,
            self.toast,
            self.command_dialog,
        )
        self._focus = StudioFocus(self)
        self._focus.connect_hierarchy()
        self.workspace.on("active_pane_changed", self._pane_changed)
        self.dashboard.on("choose_accent", self._choose_accent)
        self.dashboard.on("edit_accent", self._edit_accent)
        self._sync_panels()
        self.resize_to(1440, 900)
        self._sync_navigation()

    def bind_interactions(self, controller: AnimationController) -> tuple[SurfaceInteraction, ...]:
        """Attach optional material feedback after mounting this Studio."""
        return tuple(SurfaceInteraction(controller, surface, tilt_degrees=14) for surface in (
            *self.dashboard.metric_cards, self.preview.surface,
        ))

    def prepare_layout(self, viewport: Rect) -> None:
        if not hasattr(self, "dashboard_button"):
            super().prepare_layout(viewport)
            return
        super().prepare_layout(viewport)
        width = viewport.width
        small = width < 1200
        margin = 18.0 if small else 30.0
        x, y = viewport.x + margin, viewport.y + (14 if small else 18)
        self.active.visible = False
        self.logo._set_layout_bounds(Rect(x - 4, y - 4, 48, 48))
        self.brand._set_layout_bounds(Rect(x + 48, y, 136, 40))
        right = viewport.right - margin
        for action, span in ((self.command_button, 90), (self.theme_button, 128),
                             (self.panels_button, 96)):
            right -= span
            action._set_layout_bounds(Rect(right, y, span, 40))
            right -= 8
        widths = (92, 82, 65, 73, 85) if small else (112, 104, 84, 90, 105)
        start = x + 190
        start += max(0, (right - start - sum(widths) - 16) * .46)
        buttons = (self.dashboard_button, self.preview_button, self.code_button,
                   self.assets_button, self.settings_button)
        for button, span in zip(buttons, widths, strict=True):
            button._set_layout_bounds(Rect(start, y, span, 40))
            start += span + 4
        top = y + (54 if small else 58)
        inset = 0 if self.workspace.center_only else margin
        self.workspace._set_layout_bounds(Rect(
            viewport.x + inset, top, max(0, width - 2 * inset),
            max(0, viewport.bottom - top - inset),
        ))
        self.toast._set_layout_bounds(Rect(viewport.right - margin - 360, top + 12, 360, 94))

    def _sync_panels(self) -> None:
        hidden = self.workspace.center_only
        self.panels_button.variant = ButtonVariant.SECONDARY if hidden else ButtonVariant.PRIMARY
        self.panels_button.accessible_name = ("Show" if hidden else "Hide") + " panels (F9)"

    def _pane_changed(self, event: Event) -> None:
        key = str(self.workspace.active_center_key)
        if event.data["key"] == key:
            self.workspace.center_only = key in self._center_only
        else:
            self._center_only.discard(key)
        self._sync_panels()
        self._focus.pane_changed()

    def toggle_panels(self) -> None:
        """Keep a separate panel preference for each tool during this session."""
        key = str(self.workspace.active_center_key)
        if self.workspace.center_only:
            self._center_only.discard(key)
        else:
            self._center_only.add(key)
        self.workspace.center_only = key in self._center_only
        self._sync_panels()
        self._focus.pane_changed()

    def open_commands(self) -> None:
        self._focus.open_commands()

    def _commands_dismissed(self, event: Event) -> None:
        if event.source is self.command_dialog:
            self._focus.restore()

    def _choose_accent(self, event: Event) -> None:
        self.settings.set_accent(str(event.data["color"]))

    def _edit_accent(self, _event: Event) -> None:
        self.activate("settings")
        if self.mounted_window:
            self.mounted_window.focus_component(self.settings.accent_input)

    def activate(self, key: str) -> None:
        if not hasattr(self, "dashboard_button"):
            super().activate(key)
            return
        if key not in {"dashboard", "preview", "code", "assets", "settings"}:
            raise ValueError(f"Unknown center pane: {key}")
        self.workspace.activate_pane(key)
        self._sync_navigation()
        self.terminal.writeln(f"\x1b[36mActive pane:\x1b[0m {key}")

    def toggle_theme(self) -> None:
        super().toggle_theme()
        self.theme_button.glyph = "\ue708" if self.light else "\ue706"
        if hasattr(self, "settings"):
            reduced = self.settings.reduced_motion.checked
            assert self.theme is not None and self.preview.theme is not None
            self.theme = replace(self.theme, reduced_motion=reduced)
            self.preview.reduced_motion = reduced
            self.preview.apply_theme()
            self._apply_accent()

    def _open_material(self, event: Event) -> None:
        button = event.source
        if isinstance(button, Button):
            self.inspector.set_value("material", button.text.lower())
            if self.preview.material != button.text.lower():
                self.preview.set_material(button.text)
            self.activate("preview")
            if self.mounted_window is not None:
                self.mounted_window.focus_component(self.preview.project)

    def _sync_material(self, _event: Event) -> None:
        for button in self.dashboard.material_buttons:
            current = button.text.lower() == self.preview.material
            button.variant = ButtonVariant.PRIMARY if current else ButtonVariant.SECONDARY

    def _accent_changed(self, _event: Event) -> None:
        self._apply_accent()
        if self.settings.accent is None:
            assert self.theme is not None
            self.settings.accent_input.value = self.theme.palette.accent

    def _apply_accent(self) -> None:
        base = FUTURE_LIGHT if self.light else NEON_BLUE
        accent = self.settings.accent
        if accent is not None:
            base = base.with_accent(accent)
        self.theme = replace(base, reduced_motion=self.settings.reduced_motion.checked)
        self.preview.accent = accent
        self.preview.apply_theme()

    def execute_command(self, key: str) -> None:
        if key in {"dashboard", "settings"}:
            self.activate(key)
        elif key == "panels":
            self.toggle_panels()
        elif key == "pulse":
            if self.settings.live_metrics.checked:
                self.dashboard.pulse()
            else:
                self.terminal.writeln("\x1b[33mDemo samples are paused in Settings.\x1b[0m")
        elif key == "notify":
            self.show_notification(
                "The integrated workspace is ready for the next build.",
                kind="success",
            )
        else:
            super().execute_command(key)

    def show_notification(
        self,
        message: str,
        *,
        title: str = "SwirUI Studio",
        kind: str = "info",
    ) -> bool:
        if not self.settings.notifications.checked:
            self.terminal.writeln("Notification suppressed by Studio settings.")
            return False
        self.toast.title = title
        self.toast.message = message
        self.toast.kind = kind
        self.toast.show(reason="studio")
        return True

    def _sync_navigation(self) -> None:
        if not hasattr(self, "dashboard_button"):
            super()._sync_navigation()
            return
        key = str(self.workspace.active_center_key)
        self.active.text = key.upper()
        for pane, button in (
            ("dashboard", self.dashboard_button),
            ("preview", self.preview_button),
            ("code", self.code_button),
            ("assets", self.assets_button),
            ("settings", self.settings_button),
        ):
            button.variant = (
                ButtonVariant.PRIMARY if pane == key else ButtonVariant.SECONDARY
            )

    def _settings_changed(self, event: Event) -> None:
        key = str(event.data["key"])
        value = event.data["value"]
        if key == "reduced_motion":
            assert self.theme is not None and self.preview.theme is not None
            self.theme = replace(self.theme, reduced_motion=bool(value))
            self.preview.reduced_motion = bool(value)
            self.preview.apply_theme()
        elif key == "density":
            self._apply_density(float(value))
        elif key == "live_metrics":
            self.dashboard.pulse_button.enabled = bool(value)
        self.terminal.writeln(f"Setting changed: {key} = {value}")

    def _apply_density(self, value: float) -> None:
        scale = max(0.75, min(1.5, value / 100.0))
        extents = {
            "hierarchy": 250.0 * scale,
            "inspector": 330.0 * scale,
            "console": 130.0 * scale,
        }
        panes = tuple(
            replace(pane, extent=extents.get(str(pane.key), pane.extent))
            for pane in self.workspace.panes
        )
        self.workspace.set_panes(panes)
        self.workspace.prepare_layout(self.workspace.bounds)

    def _sampled(self, event: Event) -> None:
        cpu = float(event.data["cpu"])
        gpu = float(event.data["gpu"])
        if max(cpu, gpu) >= 85:
            self.show_notification(
                f"Demo threshold reached · CPU {cpu:.0f}% / GPU {gpu:.0f}%",
                title="Sample preview",
                kind="warning",
            )

    def _shortcut(self, event: Event) -> None:
        routed = event.data.get("routed_event")
        if event.default_prevented or isinstance(routed, Event) and routed.default_prevented:
            return
        native = event.data.get("event")
        if not isinstance(native, PlatformEvent) or native.kind is not PlatformEventKind.KEY_DOWN:
            return
        if native.key_code is None or native.alt or native.meta:
            return
        if not native.ctrl:
            if native.key_code == 0x78 and not native.shift and not self.command_dialog.is_open:
                self.toggle_panels()
                event.prevent_default()
            return
        if self.command_dialog.is_open and native.key_code != 0x4B:
            return
        if native.key_code == 0x4B:
            if self.command_dialog.is_open:
                self.command_dialog.dismiss()
            else:
                self.open_commands()
            event.prevent_default()
            return
        pane = {
            0x31: "dashboard",
            0x32: "preview",
            0x33: "code",
            0x34: "assets",
            0x35: "settings",
        }.get(native.key_code)
        if pane is not None:
            self.activate(pane)
            event.prevent_default()


def run(*, smoke_test: bool = False) -> int:
    renderer = WgpuRenderer()
    app = App("SwirUI Studio", renderer=renderer)
    window = Window(
        title="SwirUI Studio",
        width=1440,
        height=900,
        min_width=1024,
        min_height=720,
    )
    animations = AnimationController(app, window)
    root = StudioSuite(animations=animations)
    window.on("resized", lambda _: root.resize_to(window.width, window.height))
    mount(window, root)
    app.add_window(window)
    bind_comparison(app, window, root.preview)
    interactions = root.bind_interactions(animations)
    try:
        if not smoke_test:
            return app.run()
        app.start()
        app.process_events()
        root.dashboard.pulse()
        last_frame = app._frame_schedulers[window].stats.last_frame_time
        if last_frame is None:
            raise RuntimeError("Studio frame scheduler did not record its first frame")
        app.render_pending(last_frame + 1.0)
        if renderer.frames_rendered < 1 or not renderer.adapter_name:
            raise RuntimeError("No native Studio frame was rendered")
        print(
            json.dumps(
                {
                    "rendered": True,
                    "frames": renderer.frames_rendered,
                    "adapter": renderer.adapter_name,
                    "backend": renderer.graphics_backend,
                    "active_pane": root.workspace.active_center_key,
                    "metrics_samples": root.dashboard.sample_index,
                }
            )
        )
        return 0
    finally:
        for interaction in interactions:
            interaction.dispose()
        animations.dispose()
        app.stop()
