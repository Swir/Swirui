"""Application lifecycle, native event loop and render scheduling for SwirUI."""

from __future__ import annotations

import time
from collections.abc import Callable
from types import TracebackType

from .core import (
    AdaptiveQualityController,
    AdaptiveQualityDecision,
    AdaptiveQualityStats,
    AppConfig,
    Event,
    EventEmitter,
    VisualQuality,
    configure_logging,
)
from .platforms import (
    NativeWindowSpec,
    NullPlatformBackend,
    PlatformBackend,
    PlatformEvent,
    PlatformEventKind,
    create_platform_backend,
)
from .rendering import FrameScheduler, NullRenderer, Renderer, create_renderer
from .window import Window

_IDLE_POLL_SECONDS = 0.004


class App(EventEmitter):
    """Top-level SwirUI application object."""

    def __init__(
        self,
        name: str = "SwirUI App",
        *,
        config: AppConfig | None = None,
        platform_backend: PlatformBackend | None = None,
        renderer: Renderer | None = None,
    ) -> None:
        super().__init__()
        self.name = name
        self.config = config or AppConfig()
        self.logger = configure_logging(debug=self.config.debug)
        self.platform_backend = platform_backend or create_platform_backend()
        if renderer is not None:
            self.renderer = renderer
        elif isinstance(self.platform_backend, NullPlatformBackend):
            self.renderer = NullRenderer()
        else:
            self.renderer = create_renderer(self.config)
        self.windows: list[Window] = []
        self.running = False
        self.exit_code = 0
        self._frame_schedulers: dict[Window, FrameScheduler] = {}
        self._window_unsubscribers: dict[Window, list[Callable[[], None]]] = {}
        self._quality_controller = AdaptiveQualityController(self.config.visual_quality)

    @property
    def effective_visual_quality(self) -> VisualQuality:
        """Return the concrete quality profile currently used by the runtime."""

        return self._quality_controller.resolved_quality

    @property
    def quality_stats(self) -> AdaptiveQualityStats:
        """Return immutable adaptive-quality telemetry for diagnostics."""

        return self._quality_controller.stats

    def add_window(self, window: Window) -> Window:
        if window not in self.windows:
            self.windows.append(window)
            self._observe_window(window)
            if self.running and not window.closed:
                self._attach_window(window)
                window.show()
                self.invalidate(window)
            self.emit("window_added", window=window)
        return window

    def remove_window(self, window: Window) -> None:
        try:
            self.windows.remove(window)
        except ValueError as exc:
            raise ValueError("Window does not belong to this application.") from exc
        if not window.closed:
            window.close()
        self._unobserve_window(window)
        self._frame_schedulers.pop(window, None)
        self.emit("window_removed", window=window)

    def start(self) -> None:
        if self.running:
            return
        self.platform_backend.initialize()
        self.renderer.initialize()
        self.running = True
        self.logger.debug(
            "Starting application %s with platform=%s renderer=%s",
            self.name,
            self.platform_backend.name,
            self.renderer.name,
        )
        self.emit("started")
        for window in self.windows:
            if not window.closed:
                self._attach_window(window)
                window.show()
                self.invalidate(window)
        self.render_pending()

    def process_events(self) -> int:
        """Process one native event batch and render any due invalidated frames."""

        if not self.running:
            return 0

        events = self._normalize_dpi_resize_order(self.platform_backend.poll_events())
        for event in events:
            self._dispatch_platform_event(event)

        self.render_pending()
        if (
            self.platform_backend.name != NullPlatformBackend.name
            and self.windows
            and all(window.closed for window in self.windows)
        ):
            self.stop(self.exit_code)
        return len(events)

    @staticmethod
    def _normalize_dpi_resize_order(
        events: tuple[PlatformEvent, ...],
    ) -> list[PlatformEvent]:
        """Ensure a new DPI scale is visible before its synchronous Win32 resize.

        ``SetWindowPos`` inside ``WM_DPICHANGED`` may synchronously enqueue a
        ``WM_SIZE`` before the backend can append its normalized DPI event. When
        those two adjacent events target the same HWND, swap them so physical
        resize dimensions are converted with the new scale instead of the old
        monitor scale. Other event ordering remains untouched.
        """

        ordered = list(events)
        for index in range(1, len(ordered)):
            current = ordered[index]
            previous = ordered[index - 1]
            if (
                current.kind is PlatformEventKind.DPI_CHANGED
                and previous.kind is PlatformEventKind.RESIZE
                and current.window == previous.window
            ):
                ordered[index - 1], ordered[index] = current, previous
        return ordered

    def invalidate(self, window: Window | None = None) -> None:
        """Request a future frame for one window or every attached window."""

        if window is not None:
            scheduler = self._frame_schedulers.get(window)
            if scheduler is not None:
                scheduler.invalidate()
            return
        for scheduler in self._frame_schedulers.values():
            scheduler.invalidate()

    def set_target_fps(self, target_fps: int) -> None:
        """Retarget every attached frame scheduler without recreating windows.

        ``target_fps`` is an application ceiling. Native windows cap that value
        to the active display refresh rate so a 144 Hz application naturally
        runs at 60 Hz on a 60 Hz display and retargets when moved between screens.
        Headless windows keep the configured ceiling unchanged.
        """

        if target_fps <= 0:
            raise ValueError("target_fps must be positive.")
        old_target_fps = self.config.target_fps
        if target_fps == old_target_fps:
            return

        self.config.target_fps = target_fps
        for window in self._frame_schedulers:
            self._retarget_window_scheduler(window)
        self.emit(
            "target_fps_changed",
            old_target_fps=old_target_fps,
            target_fps=target_fps,
        )

    def set_visual_quality(self, quality: VisualQuality) -> None:
        """Switch fixed/AUTO visual quality without recreating native windows.

        Fixed profiles remain fixed. ``AUTO`` starts from the policy's balanced
        baseline and then adapts from measured frame telemetry. Applications that
        build quality-aware retained effects can listen for
        ``visual_quality_changed`` and rebuild those subtrees with
        :attr:`effective_visual_quality`.
        """

        normalized = VisualQuality(quality)
        old_mode = VisualQuality(self.config.visual_quality)
        if normalized is old_mode and self._quality_controller.mode is normalized:
            return

        old_quality = self.effective_visual_quality
        self.config.visual_quality = normalized
        _, new_quality = self._quality_controller.set_mode(normalized)
        self.invalidate()
        self._emit_quality_change(
            old_quality=old_quality,
            new_quality=new_quality,
            old_mode=old_mode,
            new_mode=normalized,
            reason="configuration",
            smoothed_fps=None,
            target_fps=None,
            render_duration_seconds=None,
        )

    def window_target_fps(self, window: Window) -> int:
        """Return the effective frame-rate ceiling for one application window."""

        if window not in self.windows:
            raise ValueError("Window does not belong to this application.")
        scheduler = self._frame_schedulers.get(window)
        if scheduler is not None:
            return scheduler.target_fps
        return self._effective_target_fps(window)

    def seconds_until_next_frame(self, now: float | None = None) -> float | None:
        """Return the earliest pending frame deadline across visible windows."""

        if not self.running:
            return None
        frame_time = time.monotonic() if now is None else now
        waits: list[float] = []
        for window, scheduler in self._frame_schedulers.items():
            if window.closed or not window.visible or window.minimized:
                continue
            wait = scheduler.seconds_until_due(frame_time)
            if wait is not None:
                waits.append(wait)
        return min(waits) if waits else None

    def render_pending(self, now: float | None = None) -> int:
        """Render invalidated windows whose frame interval has elapsed."""

        if not self.running:
            return 0
        self._sync_visual_quality_mode()
        frame_time = time.monotonic() if now is None else now
        frames = 0
        for window, scheduler in tuple(self._frame_schedulers.items()):
            if window.closed or not window.visible or window.minimized:
                continue
            if scheduler.consume(frame_time):
                rendered_quality = self.effective_visual_quality
                render_started = time.perf_counter()
                self.renderer.render(window, window.root)
                render_duration_seconds = time.perf_counter() - render_started
                frames += 1
                stats = scheduler.stats
                decision = self._quality_controller.observe_frame(
                    stats.smoothed_fps,
                    scheduler.target_fps,
                    render_duration_seconds=render_duration_seconds,
                )
                if decision is not None:
                    self._apply_adaptive_quality_decision(decision)
                self.emit(
                    "frame_rendered",
                    window=window,
                    frame_number=stats.frame_number,
                    frame_time=frame_time,
                    target_fps=scheduler.target_fps,
                    configured_target_fps=self.config.target_fps,
                    display_refresh_rate_hz=(
                        window.display.refresh_rate_hz if window.display is not None else None
                    ),
                    frame_interval=scheduler.frame_interval,
                    frame_delta=stats.last_frame_delta,
                    instantaneous_fps=stats.instantaneous_fps,
                    smoothed_fps=stats.smoothed_fps,
                    pacing_error=stats.pacing_error,
                    render_duration_seconds=render_duration_seconds,
                    render_budget_utilization=(render_duration_seconds * scheduler.target_fps),
                    visual_quality=rendered_quality,
                    effective_visual_quality=self.effective_visual_quality,
                    configured_visual_quality=self.config.visual_quality,
                )
        return frames

    def stop(self, exit_code: int = 0) -> None:
        if not self.running:
            self.exit_code = exit_code
            return
        self.exit_code = exit_code
        for window in tuple(self.windows):
            if not window.closed:
                window.close()
        self.renderer.shutdown()
        self.platform_backend.shutdown()
        self._frame_schedulers.clear()
        self.running = False
        self.emit("stopped", exit_code=exit_code)
        self.logger.debug("Stopped application %s with code %d", self.name, exit_code)

    def run(self) -> int:
        """Start the application and run the native event loop when available.

        The headless backend remains non-blocking for deterministic tests and CI.
        Native backends keep pumping events until all application windows close
        or :meth:`stop` is called. Idle sleeps are shortened to the nearest frame
        deadline so 120/144+ Hz targets are not quantized by a fixed poll delay.
        """

        self.start()
        if self.platform_backend.name == NullPlatformBackend.name:
            return self.exit_code

        while self.running:
            processed = self.process_events()
            if self.running and processed == 0:
                sleep_seconds = self._idle_sleep_seconds()
                if sleep_seconds > 0.0:
                    time.sleep(sleep_seconds)
        return self.exit_code

    def _idle_sleep_seconds(self, now: float | None = None) -> float:
        frame_wait = self.seconds_until_next_frame(now)
        if frame_wait is None:
            return _IDLE_POLL_SECONDS
        return min(_IDLE_POLL_SECONDS, max(0.0, frame_wait))

    def _effective_target_fps(self, window: Window) -> int:
        display = window.display
        if display is None:
            return self.config.target_fps
        display_limit = max(1, round(display.refresh_rate_hz))
        return min(self.config.target_fps, display_limit)

    def _retarget_window_scheduler(self, window: Window) -> None:
        scheduler = self._frame_schedulers.get(window)
        if scheduler is None:
            return
        target_fps = self._effective_target_fps(window)
        old_target_fps = scheduler.target_fps
        if target_fps == old_target_fps:
            return
        scheduler.target_fps = target_fps
        scheduler.invalidate()
        self.emit(
            "window_target_fps_changed",
            window=window,
            old_target_fps=old_target_fps,
            target_fps=target_fps,
            configured_target_fps=self.config.target_fps,
            display=window.display,
        )

    def _sync_visual_quality_mode(self) -> None:
        """Honor direct ``AppConfig.visual_quality`` mutation at frame boundaries."""

        configured_mode = VisualQuality(self.config.visual_quality)
        if configured_mode is self._quality_controller.mode:
            return
        old_mode = self._quality_controller.mode
        old_quality = self.effective_visual_quality
        self.config.visual_quality = configured_mode
        _, new_quality = self._quality_controller.set_mode(configured_mode)
        self.invalidate()
        self._emit_quality_change(
            old_quality=old_quality,
            new_quality=new_quality,
            old_mode=old_mode,
            new_mode=configured_mode,
            reason="configuration",
            smoothed_fps=None,
            target_fps=None,
            render_duration_seconds=None,
        )

    def _apply_adaptive_quality_decision(self, decision: AdaptiveQualityDecision) -> None:
        self.invalidate()
        self._emit_quality_change(
            old_quality=decision.old_quality,
            new_quality=decision.new_quality,
            old_mode=VisualQuality.AUTO,
            new_mode=VisualQuality.AUTO,
            reason=decision.reason,
            smoothed_fps=decision.smoothed_fps,
            target_fps=decision.target_fps,
            render_duration_seconds=decision.render_duration_seconds,
        )

    def _emit_quality_change(
        self,
        *,
        old_quality: VisualQuality,
        new_quality: VisualQuality,
        old_mode: VisualQuality,
        new_mode: VisualQuality,
        reason: str,
        smoothed_fps: float | None,
        target_fps: int | None,
        render_duration_seconds: float | None,
    ) -> None:
        self.emit(
            "visual_quality_changed",
            old_quality=old_quality,
            quality=new_quality,
            old_mode=old_mode,
            mode=new_mode,
            reason=reason,
            smoothed_fps=smoothed_fps,
            target_fps=target_fps,
            render_duration_seconds=render_duration_seconds,
            render_budget_utilization=(
                render_duration_seconds * target_fps
                if render_duration_seconds is not None and target_fps is not None
                else None
            ),
        )

    def _initial_window_scale(self) -> float:
        """Choose the scale used to translate initial logical size to native pixels."""

        displays = self.platform_backend.displays()
        if not displays:
            return 1.0
        primary = next((display for display in displays if display.primary), displays[0])
        return primary.scale

    def _attach_window(self, window: Window) -> None:
        if window.native_handle is not None:
            return
        initial_scale = self._initial_window_scale()
        handle = self.platform_backend.create_window(
            NativeWindowSpec(
                title=window.title,
                width=max(1, round(window.width * initial_scale)),
                height=max(1, round(window.height * initial_scale)),
                min_width=max(1, round(window.min_width * initial_scale)),
                min_height=max(1, round(window.min_height * initial_scale)),
            )
        )
        window._bind_native(self.platform_backend, handle)
        # Placement can land on a display with a different scale. Reconcile the
        # client before the first GPU surface, even if the DIP size is unchanged.
        if window.scale != initial_scale:
            set_minimum = getattr(self.platform_backend, "set_logical_min_size", None)
            if callable(set_minimum):
                set_minimum(handle, window.min_width, window.min_height)
            self.platform_backend.resize_window(handle, *window.pixel_size)
        self.renderer.create_surface(window)
        self._frame_schedulers[window] = FrameScheduler(self._effective_target_fps(window))

    def _dispatch_platform_event(self, event: PlatformEvent) -> None:
        window = next(
            (candidate for candidate in self.windows if candidate.native_handle == event.window),
            None,
        )
        if window is None:
            return

        if event.kind is PlatformEventKind.CLOSE:
            self.platform_backend.destroy_window(event.window)
        window._apply_platform_event(event)
        self.emit("platform_event", event=event, window=window)

    def _observe_window(self, window: Window) -> None:
        if window in self._window_unsubscribers:
            return

        def invalidate_window(_event: Event) -> None:
            self.invalidate(window)

        def resume_window(_event: Event) -> None:
            scheduler = self._frame_schedulers.get(window)
            if scheduler is not None and window.visible and not window.minimized:
                scheduler.resume()

        def resize_surface(_event: Event) -> None:
            if self.running and window.native_handle is not None:
                self.renderer.resize_surface(window, window.pixel_width, window.pixel_height)
            self.invalidate(window)

        def display_changed(_event: Event) -> None:
            self._retarget_window_scheduler(window)
            self.invalidate(window)

        def close_surface(_event: Event) -> None:
            if window.native_handle is not None:
                self.renderer.destroy_surface(window)
            self._frame_schedulers.pop(window, None)

        self._window_unsubscribers[window] = [
            window.on("root_changed", invalidate_window),
            window.on("scene_changed", invalidate_window),
            window.on("shown", resume_window),
            window.on("minimized_changed", resume_window),
            window.on("resized", resize_surface),
            window.on("scale_changed", resize_surface),
            window.on("display_changed", display_changed),
            window.on("closed", close_surface),
        ]

    def _unobserve_window(self, window: Window) -> None:
        for unsubscribe in self._window_unsubscribers.pop(window, ()):
            unsubscribe()

    def __enter__(self) -> App:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        del exc_type, traceback
        self.stop(1 if exc is not None else 0)
