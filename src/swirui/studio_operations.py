"""Operational dashboard and settings surfaces for SwirUI Studio."""

from __future__ import annotations

import math
from collections.abc import Callable

from . import (
    AnimationController,
    Badge,
    Button,
    ButtonVariant,
    ChartPoint,
    Input,
    Label,
    Panel,
    ProgressRing,
    ScrollView,
    SilkLoop,
    Slider,
    StreamingChartSeries,
    SurfaceStyle,
    Switch,
    ThemeSurface,
)
from .core import Event
from .rendering import Color, CornerRadius, GradientStop, Rect, SceneNode, SceneNodeKind
from .studio_actions import StudioAction
from .studio_appearance import BOLD, SWATCHES, AccentPanel, StudioHero
from .studio_chart import StudioActivityChart, activity_colors
from .theme import FUTURE_DARK, ColorRole, Theme


class StudioSampleBars(Panel):
    """Small decorative history using the same samples as the main chart."""

    def __init__(self, stream: StreamingChartSeries, role: ColorRole) -> None:
        super().__init__(bounds=Rect(0, 0, 0, 0))
        self.stream = stream
        self.role = role

    def build_scene_node(self) -> SceneNode:
        node = SceneNode(self.key, SceneNodeKind.GROUP, self.bounds, hit_testable=False)
        if self.bounds.width <= 0 or self.bounds.height <= 0:
            return node
        theme = self.effective_theme or FUTURE_DARK
        points = self.stream.snapshot().points[-12:]
        ink = activity_colors(theme)[0 if self.role == "accent" else 1]
        step = self.bounds.width / len(points)
        for index, point in enumerate(points):
            height = max(2, self.bounds.height * point.value / 100)
            node.add(SceneNode(
                f"{self.key}:bar:{index}", SceneNodeKind.RECTANGLE,
                Rect(self.bounds.x + index * step, self.bounds.bottom - height,
                     max(1, step - 3), height),
                fill=ink.with_alpha(
                    .25 + .65 * (index + 1) / len(points)),
                corner_radius=CornerRadius.uniform(2), hit_testable=False,
            ))
        return node


class StudioDashboard(Panel):
    """Responsive visual workspace with explicitly labelled demonstration data."""

    def __init__(self, *, animations: AnimationController | None = None) -> None:
        super().__init__(bounds=Rect(0, 0, 760, 540))
        self._theme_styles["_background"] = ("surface", "canvas", self.background)
        empty = Rect(0, 0, 0, 0)
        cpu_points = tuple(
            ChartPoint(index, f"T{index + 1}", value)
            for index, value in enumerate((32, 44, 40, 61, 57, 38, 52, 77, 65, 68, 42, 49))
        )
        gpu_points = tuple(
            ChartPoint(index, f"T{index + 1}", value)
            for index, value in enumerate((21, 26, 48, 36, 32, 45, 30, 42, 40, 56, 62, 46))
        )
        self.cpu_stream = StreamingChartSeries(
            "cpu", "CPU", cpu_points, capacity=60
        )
        self.gpu_stream = StreamingChartSeries(
            "gpu", "GPU", gpu_points, capacity=60
        )
        self.chart = StudioActivityChart(
            (self.cpu_stream, self.gpu_stream),
            bounds=empty,
            key="studio-live-performance",
            y_min=0,
            y_max=100,
        )
        self.status = Badge("DEMO DATA", bounds=empty)
        self.heading = Label("Material playground", bounds=empty, font_size=42, font_family=BOLD)
        self.subtitle = Label("Choose a surface to customize in the preview.", bounds=empty,
                              font_size=17, opacity=.85)
        self.loop = SilkLoop(bounds=empty, phase=.37, twist=.94, animations=animations,
                             secondary=Color.from_srgb_hex("#9972FF"))
        self.turn = StudioAction("Turn", "\ue7ad")
        self.turn.accessible_name = "Rotate the silk loop"
        self.turn.on("click", lambda _: self.loop.turn_by(duration=1.1))
        self.material_buttons = tuple(
            StudioAction(kind, icon) for kind, icon in (
                ("Glass", "\ue81e"), ("Acrylic", "\ue91b"), ("Solid", "\ue739"),
            )
        )
        self.material_buttons[0].variant = ButtonVariant.PRIMARY
        for button in self.material_buttons:
            button.accessible_name = f"Open {button.text.lower()} material preview"
        self.cpu_label = Label("CPU 49%", bounds=empty, font_size=18, font_family=BOLD)
        self.gpu_label = Label("GPU 46%", bounds=empty, font_size=18, font_family=BOLD)
        self.frame_label = Label("144 FPS · 6.9 ms", bounds=empty, font_size=16, font_family=BOLD)
        self.frame_ring = ProgressRing(
            bounds=empty,
            value=100, animations=animations, smooth_sweep=True,
            accessible_name="Demonstration frame budget",
        )
        self.pulse_button = Button("Next sample", bounds=empty, font_family=BOLD,
                                   font_size=14, text_align="center")
        self.pulse_button.on("click", lambda _: self.pulse())
        self._sample_index = len(cpu_points)
        self.hero = StudioHero(bounds=empty)
        self.hero.add(self.loop, self.heading, self.subtitle, *self.material_buttons, self.turn)
        self.metric_cards = tuple(ThemeSurface(
            bounds=empty, style=SurfaceStyle(elevation=1, border_opacity=.42),
        ) for _ in range(3))
        self.metric_captions = tuple(Label(text, bounds=empty, font_size=12, opacity=.78)
                                     for text in ("PROCESSOR", "GRAPHICS", "FRAME BUDGET"))
        for card, caption, value in zip(
            self.metric_cards, self.metric_captions,
            (self.cpu_label, self.gpu_label, self.frame_label), strict=True,
        ):
            card.add(caption, value)
        self.frame_percent = Label("100%", bounds=empty, font_size=13,
                                   font_family=BOLD, text_align="center", vertical_align="center")
        self.metric_cards[2].add(self.frame_ring, self.frame_percent)
        self.sample_bars = (StudioSampleBars(self.cpu_stream, "accent"),
                            StudioSampleBars(self.gpu_stream, "success"))
        for card, bars in zip(self.metric_cards[:2], self.sample_bars, strict=True):
            card.add(bars)
        self.chart_surface = ThemeSurface(
            bounds=empty, style=SurfaceStyle(elevation=2, border_opacity=.35),
        )
        self.chart_title = Label("Sample activity", bounds=empty, font_family=BOLD, font_size=19,
                                 vertical_align="center")
        self.time_label = Label("", bounds=empty, font_size=14, text_align="right",
                                vertical_align="center")
        self.readings = tuple(Label("", bounds=empty, font_size=14, font_family=BOLD,
                                    text_align="right", vertical_align="center") for _ in range(2))
        self.chart_surface.add(self.chart_title, self.time_label, *self.readings, self.chart)
        self.chart.on("selection_changed", self._show_readings)
        self._show_readings()
        self._update_colors(self.effective_theme or FUTURE_DARK)
        self.appearance = AccentPanel()
        self.appearance.on("choose_accent", self._choose_accent)
        self.appearance.edit.on("click", self._edit_accent)
        self.disclaimer = Label("Generated samples · not device telemetry", bounds=empty,
                                font_size=12, opacity=.8)
        self.add(self.hero, self.status, *self.metric_cards, self.chart_surface,
                 self.appearance, self.disclaimer, self.pulse_button)

    def _show_readings(self, _event: Event | None = None) -> None:
        selected = self.chart.selection
        index = selected.point_index if selected else -1
        self.time_label.text = self.chart.series[0].points[index].label
        for label, series in zip(self.readings, self.chart.series, strict=True):
            label.text = f"{str(series.key).upper()}  {series.points[index].value:.0f}%"

    def _update_colors(self, theme: Theme) -> None:
        cpu, gpu = activity_colors(theme)
        self.cpu_label.color = self.readings[0].color = Color.from_hex(cpu.to_srgb_hex())
        self.gpu_label.color = self.readings[1].color = Color.from_hex(gpu.to_srgb_hex())
        self.frame_ring.sweep_stops = (
            GradientStop(0, cpu), GradientStop(.55, gpu), GradientStop(1, cpu),
        )

    def on_theme_changed(self, previous: Theme | None, current: Theme | None) -> None:
        super().on_theme_changed(previous, current)
        if hasattr(self, "readings"):
            self._update_colors(current or FUTURE_DARK)

    def _choose_accent(self, event: Event) -> None:
        self.emit("choose_accent", color=event.data["color"])

    def _edit_accent(self, _event: Event) -> None:
        self.emit("edit_accent")

    @property
    def sample_index(self) -> int:
        return self._sample_index

    def record_sample(self, cpu: float, gpu: float, frame_ms: float) -> None:
        cpu_value = self._percentage(cpu, "cpu")
        gpu_value = self._percentage(gpu, "gpu")
        frame_value = float(frame_ms)
        if not math.isfinite(frame_value) or frame_value <= 0:
            raise ValueError("frame_ms must be finite and greater than zero.")
        index = self._sample_index
        label = f"T{index + 1}"
        self.chart.append(
            "cpu",
            ChartPoint(index, label, cpu_value),
            refresh=False,
        )
        self.chart.append(
            "gpu",
            ChartPoint(index, label, gpu_value),
            refresh=False,
        )
        self.chart.refresh()
        self._show_readings()
        for bars in self.sample_bars:
            bars.invalidate()
        self._sample_index += 1
        fps = min(999.0, 1000.0 / frame_value)
        self.cpu_label.text = f"CPU {cpu_value:.0f}%"
        self.gpu_label.text = f"GPU {gpu_value:.0f}%"
        self.frame_label.text = f"{fps:.0f} FPS · {frame_value:.1f} ms"
        self.frame_ring.value = min(100.0, fps / 1.44)
        self.frame_percent.text = f"{self.frame_ring.value:.0f}%"
        self.emit(
            "sampled",
            cpu=cpu_value,
            gpu=gpu_value,
            frame_ms=frame_value,
            fps=fps,
        )

    def pulse(self) -> None:
        index = self._sample_index
        cpu = 38.0 + float((index * 13) % 47)
        gpu = 32.0 + float((index * 17) % 53)
        frame_ms = 6.4 + float(index % 6) * 1.25
        self.record_sample(cpu, gpu, frame_ms)

    def prepare_layout(self, viewport: Rect) -> None:
        self._set_layout_bounds(viewport)
        compact = viewport.height < 450
        wide = viewport.width >= 900 and viewport.height >= 600
        pad = (32 if viewport.width >= 1200 else 22) if wide else (12 if compact else 18)
        gap = (18 if viewport.height > 730 else 14) if wide else (8 if compact else 12)
        width = min(1540, max(0.0, viewport.width - 2 * pad))
        x = viewport.x + (viewport.width - width) / 2
        y = viewport.y + (20 if wide else pad)
        hero_height = min(332, viewport.height * .34) if wide else min(
            76 if compact else 175, viewport.height * .25,
        )
        card_height = min(126, viewport.height * .15) if wide else min(
            56 if compact else 104, viewport.height * .19,
        )
        self.hero._set_layout_bounds(Rect(x, y, width, hero_height))
        inset = (46 if width >= 1100 else 32) if wide else (12 if compact else 20)
        detail = hero_height >= 120
        button_height = (46 if wide else 36) if detail else 28
        button_width = min(118 if wide else 90, max(0.0, (width - 2 * inset - 36) / 3))
        spacing = 12 if wide else 6
        controls_width = 3 * button_width + 2 * spacing
        heading_height = 68 if wide else (44 if detail else 26)
        block = heading_height + (62 if wide else (35 if detail else 6)) + button_height
        start = y + max(0, (hero_height - block) / 2)
        self.heading.font_size = (48 if width >= 1100 else 39) if wide else (26 if detail else 19)
        heading_width = max(0, min(width - inset, 510 if wide else controls_width + 8))
        self.heading._set_layout_bounds(Rect(x + inset, start, heading_width, heading_height))
        self.subtitle.visible = detail
        self.subtitle.font_size = 17 if wide else 13
        self.subtitle._set_layout_bounds(Rect(x + inset, start + heading_height,
                                              412 if wide else controls_width, 25))
        for index, button in enumerate(self.material_buttons):
            button._set_layout_bounds(Rect(x + inset + index * (button_width + spacing),
                                           start + block - button_height,
                                           button_width, button_height))
        center = x + width * .747
        size = min(width * .50, hero_height * 1.87)
        if not wide:
            left = x + inset + controls_width + 12
            center = (left + x + width) / 2
            size = max(0, min(x + width - left, hero_height * 1.65))
        self.loop._set_layout_bounds(Rect(center - size / 2, y + (hero_height - size) / 2,
                                          size, size))
        self.turn.visible = wide
        self.turn._set_layout_bounds(Rect(x + width - 108, y + hero_height - 56, 90, 38))

        cards_y = y + hero_height + gap
        card_width = max(0, (width - 2 * gap) / 3)
        for index, (card, caption, value) in enumerate(zip(
            self.metric_cards, self.metric_captions,
            (self.cpu_label, self.gpu_label, self.frame_label), strict=True,
        )):
            left = x + index * (card_width + gap)
            card._set_layout_bounds(Rect(left, cards_y, card_width, card_height))
            inset = 22 if wide else 12
            caption.font_size = 12 if card_width >= 160 else 10
            caption._set_layout_bounds(Rect(left + inset, cards_y + (card_height / 2 - 30
                                             if wide else 6), max(0, card_width - 24), 18))
            if wide:
                value.font_size = 30 if index < 2 else (23 if card_width > 350 else 19)
            else:
                value.font_size = (25 if index < 2 else 18) if card_width >= 200 else 14
                if compact:
                    value.font_size = min(18, value.font_size)
            value._set_layout_bounds(Rect(left + inset, cards_y + (card_height / 2 - 6 if wide
                                          else 25 if compact else 32),
                                          max(0, card_width - 2 * inset), 40 if wide
                                          else 36 if value.font_size > 20 else 24))
        for card, bars in zip(self.metric_cards[:2], self.sample_bars, strict=True):
            bars.visible = wide or card_height >= 90
            if wide:
                bw = min(170, card_width * .40)
                bars._set_layout_bounds(Rect(card.bounds.right - bw - 20, cards_y + 12,
                                             bw, max(0, card_height - 40)))
            else:
                bars._set_layout_bounds(Rect(card.bounds.x + 12, cards_y + card_height - 27,
                                             max(0, card_width - 24), 20))
        self.frame_ring.visible = card_width >= 270 and card_height >= 60
        ring = min(64, card_height - 24) if wide else 36
        self.frame_ring._set_layout_bounds(Rect(self.metric_cards[2].bounds.right - ring - 20,
                                                cards_y + (card_height - ring) / 2, ring, ring))

        self.frame_percent.visible = self.frame_ring.visible and ring >= 54
        self.frame_percent._set_layout_bounds(self.frame_ring.bounds)
        chart_y = cards_y + card_height + gap
        footer_y = viewport.bottom - (20 if wide else pad) - 36
        chart_height = max(0, footer_y - chart_y - gap)
        split = wide and chart_height >= 184
        self.appearance.visible = split
        chart_width = 2 * card_width + gap if split else width
        self.appearance._set_layout_bounds(Rect(x + 2 * (card_width + gap), chart_y,
                                                 card_width, chart_height))
        self.chart_surface._set_layout_bounds(Rect(x, chart_y, chart_width, chart_height))
        self.chart_title.visible = chart_height >= 204
        self.chart_title._set_layout_bounds(Rect(x + 22, chart_y + 18, 260, 28))
        for i, label in enumerate((self.time_label, *self.readings)):
            label.visible = self.chart_title.visible and chart_width >= 504
            left = x + chart_width - 22 - (3 - i) * 98
            label._set_layout_bounds(Rect(left, chart_y + 19, 98, 26))
        inset = 6 if compact else 12
        heading = 42 if self.chart_title.visible else 0
        self.chart._set_layout_bounds(Rect(x + inset, chart_y + inset + heading,
                                           max(0, chart_width - 2 * inset),
                                           max(0, chart_height - 2 * inset - heading)))
        self.status._set_layout_bounds(Rect(x, footer_y + 2, 98, 30))
        self.disclaimer.visible = width >= 540
        self.disclaimer._set_layout_bounds(Rect(x + 112, footer_y + 7,
                                                max(0, width - 274), 20))
        self.pulse_button._set_layout_bounds(Rect(x + max(0, width - 132), footer_y, 132, 34))

    @staticmethod
    def _percentage(value: float, name: str) -> float:
        result = float(value)
        if not math.isfinite(result) or not 0.0 <= result <= 100.0:
            raise ValueError(f"{name} must be finite and in [0, 100].")
        return result


class StudioSettingsScroll(ScrollView):
    """Settings viewport with a non-interactive scroll position indicator."""

    def build_scene_node(self) -> SceneNode:
        node = super().build_scene_node()
        if self.max_scroll_y > 0 and self.bounds.height > 0:
            theme = self.effective_theme or FUTURE_DARK
            height = min(self.bounds.height, max(24, self.bounds.height ** 2 / self.content_height))
            top = self.bounds.y + (self.bounds.height - height) * self.scroll_y / self.max_scroll_y
            node.add(SceneNode(
                f"{self.key}:position", SceneNodeKind.RECTANGLE,
                Rect(self.bounds.right - 6, top, 4, height),
                fill=theme.surface_color("muted").with_alpha(.5),
                corner_radius=CornerRadius.uniform(2), z_index=100_000, hit_testable=False,
            ))
        return node


class StudioSettings(Panel):
    """Application-owned settings surface with retained interactive state."""

    def __init__(self, *, animations: AnimationController | None = None) -> None:
        super().__init__(bounds=Rect(0, 0, 760, 540))
        empty = Rect(0, 0, 0, 0)
        self.heading = Label("Make it yours.", bounds=empty, font_size=30)
        self.subtitle = Label(
            "One signature color. A whole new atmosphere.",
            bounds=empty,
            font_size=14,
        )
        self.autosave = Switch("Autosave project state", bounds=empty, checked=True,
                               animations=animations)
        self.notifications = Switch("Show Studio notifications", bounds=empty, checked=True,
                                    animations=animations)
        self.reduced_motion = Switch("Reduce appearance motion", bounds=empty,
                                     animations=animations)
        self.live_metrics = Switch("Enable demo sample actions", bounds=empty, checked=True,
                                   animations=animations)
        self.density = Slider(
            bounds=empty,
            value=100,
            minimum=75,
            maximum=150,
            accessible_name="Workspace density",
        )
        self.density_label = Label("Workspace density · 100%", bounds=empty, font_size=15)
        self.status = Label("Settings are applied to this session.", bounds=empty, font_size=14)
        self.accent: str | None = None
        self.appearance_card = ThemeSurface(
            bounds=empty, style=SurfaceStyle(elevation=3, border_opacity=.4),
        )
        self.accent_caption = Label("SIGNATURE COLOR", bounds=empty, font_size=12, opacity=.8)
        self.accent_input = Input("#62DEFF", bounds=empty, accessible_name="Accent hex color")
        self.apply_accent_button = Button("Apply", bounds=empty)
        self.reset_accent_button = Button("Reset", bounds=empty)
        self.accent_status = Label("Choose a color or enter your own hex.", bounds=empty,
                                   font_size=13)
        self.apply_accent_button.on("click", self._submit_accent)
        self.accent_input.on("changed", self._preview_accent)
        self.accent_input.on("submitted", self._submit_accent)
        self.reset_accent_button.on("click", self._reset_accent)
        self.swatches = tuple(
            Button(name, bounds=empty, theme=FUTURE_DARK.with_accent(color), font_size=14,
                   accessible_name=f"Use {name} accent {color}")
            for name, color in SWATCHES
        )
        for button in self.swatches:
            assert button.theme is not None
            color = button.theme.palette.accent
            button.on("click", self._accent_handler(color))
        self.appearance_card.add(self.accent_caption, self.accent_input,
                                 self.apply_accent_button, self.reset_accent_button,
                                 *self.swatches, self.accent_status)
        self.runtime_heading = Label("Workspace preferences", bounds=empty, font_size=21)
        self.scroll = StudioSettingsScroll(
            bounds=empty, accessible_name="Appearance and workspace settings",
        )
        for control in (self.accent_input, self.apply_accent_button, self.reset_accent_button,
                        *self.swatches, self.autosave, self.notifications, self.reduced_motion,
                        self.live_metrics, self.density):
            control.on("focus_gained", self._reveal_control)
        for key, control in (
            ("autosave", self.autosave),
            ("notifications", self.notifications),
            ("reduced_motion", self.reduced_motion),
            ("live_metrics", self.live_metrics),
        ):
            control.on("changed", self._switch_handler(key))
        self.density.on("changed", self._density_changed)
        self.add(self.scroll)
        self.scroll.add(
            self.heading,
            self.subtitle,
            self.appearance_card,
            self.runtime_heading,
            self.autosave,
            self.notifications,
            self.reduced_motion,
            self.live_metrics,
            self.density_label,
            self.density,
            self.status,
        )

    @property
    def snapshot(self) -> dict[str, bool | float]:
        return {
            "autosave": self.autosave.checked,
            "notifications": self.notifications.checked,
            "reduced_motion": self.reduced_motion.checked,
            "live_metrics": self.live_metrics.checked,
            "density": self.density.value,
        }

    def prepare_layout(self, viewport: Rect) -> None:
        self._set_layout_bounds(viewport)
        self.scroll._set_layout_bounds(viewport)
        # ScrollView children use content-local coordinates, independent of the
        # dock pane's position. Every setting stays reachable on compact windows.
        x, width = 24.0, max(0.0, viewport.width - 48)
        self.heading._set_layout_bounds(Rect(x, 24, width, 42))
        self.subtitle.font_size = 13 if width < 500 else 14
        self.subtitle._set_layout_bounds(Rect(x, 72, width, 24))
        narrow = width < 650
        card_height = 258.0 if narrow else 210.0
        self.appearance_card._set_layout_bounds(Rect(x, 112, width, card_height))
        inner_x, inner_width = x + 16, max(0.0, width - 32)
        self.accent_caption._set_layout_bounds(Rect(inner_x, 132, inner_width, 20))
        input_width = max(0, inner_width - 172)
        self.accent_input._set_layout_bounds(Rect(inner_x, 166, input_width, 42))
        self.apply_accent_button._set_layout_bounds(Rect(inner_x + input_width + 8, 166, 74, 42))
        self.reset_accent_button._set_layout_bounds(Rect(inner_x + input_width + 90, 166, 82, 42))
        columns = 3 if narrow else 6
        swatch_width = max(0, (inner_width - (columns - 1) * 8) / columns)
        for index, swatch in enumerate(self.swatches):
            swatch._set_layout_bounds(Rect(inner_x + (index % columns) * (swatch_width + 8),
                                           226 + (index // columns) * 48, swatch_width, 38))
        self.accent_status._set_layout_bounds(Rect(inner_x, 112 + card_height - 38,
                                                   inner_width, 24))
        y = 112 + card_height + 28
        self.runtime_heading._set_layout_bounds(Rect(x, y, width, 32))
        for index, control in enumerate((self.autosave, self.notifications,
                                         self.reduced_motion, self.live_metrics)):
            control._set_layout_bounds(Rect(x, y + 46 + index * 46, width, 40))
        self.density_label._set_layout_bounds(Rect(x, y + 244, width, 24))
        self.density._set_layout_bounds(Rect(x, y + 278, min(420.0, width), 36))
        self.status._set_layout_bounds(Rect(x, y + 332, width, 26))
        self.scroll.set_content_size(width=viewport.width, height=y + 382)

    def on_theme_changed(self, previous: Theme | None, current: Theme | None) -> None:
        super().on_theme_changed(previous, current)
        if (previous and current and self.accent is None
                and self.accent_input.value == previous.palette.accent):
            self.accent_input.value = current.palette.accent
        self._preview_accent()

    def _preview_accent(self, _event: Event | None = None) -> None:
        theme = self.effective_theme or FUTURE_DARK
        try:
            draft = theme.with_accent(self.accent_input.value)
        except ValueError:
            self.apply_accent_button.theme = None
            self.apply_accent_button.enabled = False
            self.accent_status.text = "Enter an opaque RGB hex color to preview it."
            return
        color = draft.palette.accent
        self.apply_accent_button.enabled = True
        self.apply_accent_button.theme = draft if color != theme.palette.accent else None
        self.accent_status.text = (f"Previewing {color}. Press Enter to apply."
                                   if self.apply_accent_button.theme
                                   else f"{color} is active. Type a hex color to preview it.")

    def set_accent(self, value: str | None) -> bool:
        """Validate before emitting a change; bad input leaves the active theme intact."""
        try:
            theme = self.effective_theme or FUTURE_DARK
            normalized = None if value is None else theme.with_accent(value).palette.accent
        except ValueError:
            self.accent_status.text = "Use an opaque hex color, e.g. #B6A0FF."
            return False
        self.accent = normalized
        if normalized is not None:
            self.accent_input.value = normalized
        self.emit("accent_changed", value=normalized)
        self.accent_status.text = ("Default appearance restored." if normalized is None
                                   else f"{normalized} applied throughout Studio.")
        return True

    def _accent_handler(self, color: str) -> Callable[[Event], None]:
        def choose(_event: Event) -> None:
            self.set_accent(color)
        return choose

    def _submit_accent(self, _event: Event) -> None:
        self.set_accent(self.accent_input.value)

    def _reset_accent(self, _event: Event) -> None:
        self.set_accent(None)

    def _reveal_control(self, event: Event) -> None:
        control = event.source
        if not isinstance(control, (Button, Input, Switch, Slider)):
            return
        top, bottom = self.scroll.scroll_y, self.scroll.scroll_y + self.scroll.bounds.height
        if control.bounds.y < top + 8:
            self.scroll.scroll_to(y=control.bounds.y - 8)
        elif control.bounds.bottom > bottom - 8:
            self.scroll.scroll_to(y=control.bounds.bottom - self.scroll.bounds.height + 8)

    def _switch_handler(self, key: str) -> Callable[[Event], None]:
        def changed(event: Event) -> None:
            self._switch_changed(key, event)

        return changed

    def _switch_changed(self, key: str, _event: Event) -> None:
        value = bool(self.snapshot[key])
        self.status.text = f"{key.replace('_', ' ').title()}: {'on' if value else 'off'}"
        self.emit("settings_changed", key=key, value=value, snapshot=self.snapshot)

    def _density_changed(self, event: Event) -> None:
        value = float(event.data["value"])
        self.density_label.text = f"Workspace density · {value:.0f}%"
        self.status.text = "Workspace density updated for this session."
        self.emit("settings_changed", key="density", value=value, snapshot=self.snapshot)
