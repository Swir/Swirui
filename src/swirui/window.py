"""Window model for SwirUI."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

from .clipboard import ClipboardError, TextClipboard
from .core import Component, Event, EventEmitter, EventPhase, state_transaction
from .core.state import schedule_reactive_update
from .platforms import (
    ColorScheme,
    DisplayInfo,
    NativeWindowHandle,
    PlatformBackend,
    PlatformEvent,
    PlatformEventKind,
    PointerButton,
)

if TYPE_CHECKING:
    from .appearance import ThemeController
    from .rendering.scene import Scene, SceneNode
    from .rendering.text_layout import TextShaper


_POINTER_EVENTS = {
    PlatformEventKind.POINTER_MOVE,
    PlatformEventKind.POINTER_DOWN,
    PlatformEventKind.POINTER_UP,
}
_KEYBOARD_EVENTS = {
    PlatformEventKind.KEY_DOWN,
    PlatformEventKind.KEY_UP,
    PlatformEventKind.TEXT_INPUT,
}
_ESCAPE_KEY_CODES = {"win32": 0x1B, "x11": 0xFF1B, "cocoa": 0x35}


class Window(EventEmitter):
    """Framework-level window model independent of a specific native backend.

    Public geometry is expressed in logical device-independent pixels (DIPs).
    Native backends may receive physical pixel coordinates; SwirUI converts them
    at the window boundary so prepared scenes and routed input use one stable
    coordinate space across mixed-DPI monitors.
    """

    def __init__(
        self,
        *,
        title: str = "SwirUI",
        width: int = 960,
        height: int = 640,
        min_width: int = 320,
        min_height: int = 240,
        clipboard: TextClipboard | None = None,
    ) -> None:
        super().__init__()
        if width <= 0 or height <= 0:
            raise ValueError("Window dimensions must be positive.")
        if min_width <= 0 or min_height <= 0:
            raise ValueError("Minimum window dimensions must be positive.")

        self.title = title
        self.width = width
        self.height = height
        self.min_width = min_width
        self.min_height = min_height
        self.scale = 1.0
        self.display: DisplayInfo | None = None
        self.root: Component | None = None
        self.scene: Scene | None = None
        self.hovered_scene_node: SceneNode | None = None
        self._hover_input: tuple[PlatformEvent, tuple[Component, ...]] | None = None
        # Unlike hover, a hit can begin with a press before any pointer move.
        self._pointer_hit: tuple[PlatformEvent, tuple[Component, ...]] | None = None
        self._tooltip_escape_held = False
        self.focused_component: Component | None = None
        self.pointer_capture_component: Component | None = None
        self._pointer_press: Component | None = None
        self.visible = False
        self.minimized = False
        self.closed = False
        self.focused = False
        self.native_handle: NativeWindowHandle | None = None
        self._platform_backend: PlatformBackend | None = None
        self._clipboard = clipboard
        self._text_shaper: TextShaper | None = None
        self._theme_controller: ThemeController | None = None

    def get_system_color_scheme(self) -> ColorScheme | None:
        """Read the native app appearance preference, or None if unavailable.

        This optional backend capability does not change the PlatformBackend
        protocol. Headless and unsupported backends report None.
        """
        reader = getattr(self._platform_backend, "get_system_color_scheme", None)
        if self.native_handle is None or not callable(reader):
            return None
        try:
            result = reader()
            return ColorScheme(result) if result is not None else None
        except (OSError, RuntimeError, TypeError, ValueError):
            return None

    def _set_text_shaper(self, shaper: TextShaper | None) -> None:
        if self._text_shaper is shaper:
            return
        self._text_shaper = shaper
        self._refresh_text_geometry()

    def _refresh_text_geometry(self) -> None:
        if self.root is not None:
            with state_transaction():
                self.emit("_text_metrics_changed")
                self.root.invalidate(reason="text_editing_geometry")

    def choose_open_file(self, *, extension: str = "", title: str = "Open") -> Path | None:
        """Choose one existing file in the owned Windows dialog, or None on cancel.

        Supply a bare extension such as ``json`` for an initial file filter.
        The caller reads and validates the file. Unsupported backends raise
        NotImplementedError.
        """
        if (extension and not extension.isalnum()) or "\0" in title:
            raise ValueError("Use a bare alphanumeric extension and a title without NULs.")
        choose = getattr(self._platform_backend, "choose_open_file", None)
        if self.native_handle is None or not callable(choose):
            raise NotImplementedError("This window has no native Open dialog.")
        source: Path | None = choose(self.native_handle, extension, title)
        return source

    def choose_save_file(self, suggested_name: str, *, title: str = "Save As") -> Path | None:
        """Choose a destination in the owned Windows dialog. Cancel returns None.

        The filename's suffix supplies the initial filter and default extension.
        The caller writes the selected file. A backend without a native dialog
        raises NotImplementedError.
        """
        if not suggested_name or "\0" in suggested_name or "\0" in title:
            raise ValueError("Supply a filename and dialog text without NUL characters.")
        choose = getattr(self._platform_backend, "choose_save_file", None)
        if self.native_handle is None or choose is None:
            raise NotImplementedError("This window has no native Save As dialog.")
        destination: Path | None = choose(self.native_handle, suggested_name, title)
        return destination

    def get_clipboard_text(self) -> str | None:
        """Read plain Unicode text using the native or explicitly supplied clipboard."""
        if self._clipboard is not None:
            return self._clipboard.read_text()
        reader = getattr(self._platform_backend, "get_clipboard_text", None)
        if self.native_handle is None or reader is None:
            raise ClipboardError("This window has no text clipboard provider.")
        value: str | None = reader(self.native_handle)
        return value

    def set_clipboard_text(self, text: str) -> None:
        """Replace clipboard contents with plain Unicode text."""
        if self._clipboard is not None:
            self._clipboard.write_text(text)
            return
        writer = getattr(self._platform_backend, "set_clipboard_text", None)
        if self.native_handle is None or writer is None:
            raise ClipboardError("This window has no text clipboard provider.")
        writer(self.native_handle, text)

    @property
    def pixel_width(self) -> int:
        """Current client width in physical pixels for renderer surfaces."""

        return max(1, round(self.width * self.scale))

    @property
    def pixel_height(self) -> int:
        """Current client height in physical pixels for renderer surfaces."""

        return max(1, round(self.height * self.scale))

    @property
    def pixel_size(self) -> tuple[int, int]:
        """Current physical-pixel size corresponding to the logical window size."""

        return (self.pixel_width, self.pixel_height)

    def logical_to_physical(self, value: float) -> float:
        """Convert one logical DIP coordinate or extent to physical pixels."""

        return value * self.scale

    def physical_to_logical(self, value: float) -> float:
        """Convert one physical-pixel coordinate or extent to logical DIPs."""

        return value / self.scale

    def set_root(self, component: Component | None) -> Window:
        old_root = self.root
        if self.focused_component is not None and not self._component_belongs_to(
            component, self.focused_component
        ):
            self.focus_component(None)
        if self.pointer_capture_component is not None and not self._component_belongs_to(
            component, self.pointer_capture_component
        ):
            self.release_pointer_capture()
        self.root = component
        self.emit("root_changed", old_root=old_root, root=component)
        return self

    def set_scene(self, scene: Scene | None, *, retain_hover: bool = False) -> Window:
        """Attach a scene, keeping hover if the pointer still hits the same control."""

        old_scene = self.scene
        self.scene = scene
        previous = self.hovered_scene_node
        pointer = self._pointer_hit
        path = self._pointer_hit_path(pointer[0]) if retain_hover and pointer else ()
        hit = self._component_path_for_scene_target(path[-1]) if path else ()
        self._pointer_hit = (pointer[0], hit) if path and pointer else None
        if previous is not None:
            hover = self._hover_input
            if hover is not None and path and path[-1].key == previous.key and hit == hover[1]:
                self.hovered_scene_node = path[-1]
            else:
                self._clear_hover()
        if (self.scene is scene and pointer is not None and self._pointer_press is not None
                and (not hit or hit[-1] is not self._pointer_press)):
            self._cancel_pointer_press()
        if self.scene is scene:  # A leave handler can cause another rebuild.
            self.emit("scene_changed", old_scene=old_scene, scene=scene)
        return self

    def can_focus(self, component: Component | None) -> bool:
        """Return whether a component can receive logical keyboard focus in this window."""

        return component is not None and self._component_is_focus_candidate(component)

    def focus_component(
        self,
        component: Component | None,
        *,
        preserve_selection: bool = False,
        preserve_edit: bool = False,
    ) -> None:
        """Move logical keyboard focus to a focusable component in this window.

        Focus is independent from the operating-system window activation state.
        Keyboard and text-input platform events are routed through the focused
        component's ancestry using capture → target → bubble phases.
        Set preserve_selection to retain a text field's selection across this move.
        Set preserve_edit to keep a DataGrid cell's uncommitted draft during the move.
        """

        if component is self.focused_component:
            return
        if component is not None:
            component_path = self._component_path_for_component(component)
            if not component_path or any(
                not any(sibling is child for sibling in parent.children)
                for parent, child in pairwise(component_path)
            ):
                raise ValueError("Focused component must belong to the window root tree.")
            if not component.focusable:
                raise ValueError("Focused component must be focusable.")
            if any(not item.enabled or not item.visible for item in component_path):
                raise ValueError("Focused component and its ancestors must be enabled and visible.")

        old_component = self.focused_component
        self.focused_component = component
        if old_component is not None:
            old_component.emit("focus_lost", window=self, related_target=component,
                               preserve_selection=preserve_selection, preserve_edit=preserve_edit)
        if component is not None:
            component.emit("focus_gained", window=self, related_target=old_component)
        self.emit(
            "component_focus_changed",
            old_component=old_component,
            component=component,
        )

    def capture_pointer(self, component: Component) -> None:
        """Capture subsequent pointer routing to one mounted component.

        Capture remains logically active until explicit release, pointer-up,
        focus loss, hiding, closing, or removal of the captured component from
        the current root tree. Native backends may additionally acquire their
        operating-system pointer grab so moves/up events continue outside the
        window while a retained drag is active.
        """

        component_path = self._component_path_for_component(component)
        if not component_path:
            raise ValueError("Pointer capture component must belong to the window root tree.")
        if any(not item.enabled or not item.visible for item in component_path):
            raise ValueError("Pointer capture component and ancestors must be enabled and visible.")
        if component is self.pointer_capture_component:
            return

        old_component = self.pointer_capture_component
        self.pointer_capture_component = component
        native_acquired = self._set_native_pointer_capture(True)
        if old_component is not None:
            old_component.emit(
                "pointer_capture_lost",
                window=self,
                related_target=component,
            )
        component.emit(
            "pointer_capture_gained",
            window=self,
            related_target=old_component,
            native=native_acquired,
        )
        self.emit(
            "pointer_capture_changed",
            old_component=old_component,
            component=component,
            native=native_acquired,
        )

    def release_pointer_capture(self, component: Component | None = None) -> None:
        """Release the current pointer capture if owned by ``component`` when supplied."""

        captured = self.pointer_capture_component
        if captured is None or (component is not None and captured is not component):
            return
        self.pointer_capture_component = None
        native_released = self._set_native_pointer_capture(False)
        captured.emit(
            "pointer_capture_lost",
            window=self,
            related_target=None,
            native=native_released,
        )
        self.emit(
            "pointer_capture_changed",
            old_component=captured,
            component=None,
            native=native_released,
        )

    def focus_next(self, *, reverse: bool = False) -> Component | None:
        """Move focus through eligible components in deterministic tree order."""

        if self.root is None:
            self.focus_component(None)
            return None
        return self._advance_focus(self._focus_candidates(self.root), reverse=reverse)

    def _focus_candidates(self, scope: Component, *, include_scope: bool = True) -> list[Component]:
        """Collect eligible components in tree order, skipping whole inactive subtrees."""
        path = self._component_path_for_component(scope)
        if not path or any(not item.visible or not item.enabled for item in path):
            return []
        pending = [scope] if include_scope else list(reversed(scope.children))
        candidates = []
        while pending:
            item = pending.pop()
            if not item.visible or not item.enabled:
                continue
            if item.focusable:
                candidates.append(item)
            pending.extend(reversed(item.children))
        return candidates

    def _advance_focus(self, candidates: list[Component], *, reverse: bool,
                       fallback: Component | None = None) -> Component | None:
        if not candidates:
            self.focus_component(fallback)
            return fallback

        step = -1 if reverse else 1
        current = self.focused_component
        entries: dict[object, Component] = {}
        current_slot = None
        for candidate in candidates:
            slot, preferred = candidate._keyboard_tab_stop()
            if slot not in entries or preferred:
                entries[slot] = candidate
            if candidate is current:
                current_slot = slot
        stops = list(entries.values())
        if current is None or current_slot is None:
            next_component = stops[-1] if reverse else stops[0]
        else:
            if current._step_keyboard_focus(reverse=reverse, entering=False):
                self._request_keyboard_focus_reveal(current)
                return current
            current_index = stops.index(entries[current_slot])
            next_component = stops[(current_index + step) % len(stops)]
        next_component._step_keyboard_focus(reverse=reverse, entering=True)
        self.focus_component(next_component)
        self._request_keyboard_focus_reveal(next_component)
        return next_component

    def _request_keyboard_focus_reveal(self, target: Component) -> None:
        def reveal_if_current() -> None:
            if self.focused_component is target and self._component_is_focus_candidate(target):
                self.emit("scroll_into_view_requested", component=target)

        # Focus and selection handlers can move the control or redirect focus.
        # Use the settled layout when the move is part of a state transaction.
        schedule_reactive_update((id(self), id(target)), reveal_if_current)

    def set_title(self, title: str) -> None:
        if title == self.title:
            return
        old_title = self.title
        self.title = title
        if self._platform_backend is not None and self.native_handle is not None:
            self._platform_backend.set_window_title(self.native_handle, title)
        self.emit("title_changed", old_title=old_title, title=title)

    def resize(self, width: int, height: int) -> None:
        """Resize using logical DIPs while the backend receives physical pixels."""

        width = max(width, self.min_width)
        height = max(height, self.min_height)
        if (width, height) == (self.width, self.height):
            return
        old_size = (self.width, self.height)
        self.width = width
        self.height = height
        if self._platform_backend is not None and self.native_handle is not None:
            self._platform_backend.resize_window(
                self.native_handle,
                self.pixel_width,
                self.pixel_height,
            )
        self.emit("resized", old_size=old_size, size=(width, height))

    def show(self) -> None:
        if self.closed:
            raise RuntimeError("A closed window cannot be shown again.")
        if not self.visible:
            if self._platform_backend is not None and self.native_handle is not None:
                self._platform_backend.show_window(self.native_handle)
            self.visible = True
            self.emit("shown")

    def hide(self) -> None:
        if self.visible:
            with state_transaction():
                self._cancel_pending_input()
                if self._platform_backend is not None and self.native_handle is not None:
                    self._platform_backend.hide_window(self.native_handle)
                self.visible = False
                self._clear_hover()
            self.emit("hidden")

    def _cancel_pointer_press(self) -> None:
        control, self._pointer_press = self._pointer_press, None
        if control is not None:
            control.emit("_cancel_press", window=self, pointer_only=True)

    def _cancel_pending_input(self) -> None:
        self._tooltip_escape_held = False
        self._pointer_hit = None
        self.release_pointer_capture()
        # A key or pointer may be released in another window. Keep logical
        # focus intact so editors retain their selection and unfinished drafts.
        if self.focused_component is not None:
            self.focused_component.emit("_cancel_press", window=self)
        self._cancel_pointer_press()
        self.emit("_cancel_press")

    def close(self) -> None:
        if self.closed:
            return
        self.release_pointer_capture()
        if self._platform_backend is not None and self.native_handle is not None:
            self._platform_backend.destroy_window(self.native_handle)
        self._mark_closed()
        self._unbind_native()

    def _bind_native(self, backend: PlatformBackend, handle: NativeWindowHandle) -> None:
        if self.native_handle is not None:
            raise RuntimeError("Window is already bound to a native handle.")
        self._platform_backend = backend
        self.native_handle = handle
        initial_scale = backend.window_scale(handle)
        if initial_scale > 0.0:
            self.scale = initial_scale
        self._refresh_display()
        self.emit("native_bound", handle=handle, scale=self.scale, display=self.display)

    def _unbind_native(self) -> None:
        self._tooltip_escape_held = False
        if self.pointer_capture_component is not None:
            self.release_pointer_capture()
        if self.native_handle is None:
            self._platform_backend = None
            self.display = None
            return
        old_handle = self.native_handle
        self.native_handle = None
        self._platform_backend = None
        self.display = None
        self.emit("native_unbound", handle=old_handle)

    def _apply_platform_event(self, event: PlatformEvent) -> None:
        if event.kind is PlatformEventKind.CLOSE:
            self._mark_closed()
            self._unbind_native()
            return

        if event.kind is PlatformEventKind.RESIZE:
            if event.width is None or event.height is None:
                return
            was_minimized = self.minimized
            self.minimized = event.minimized
            if not self.minimized:
                width = max(round(self.physical_to_logical(event.width)), self.min_width)
                height = max(round(self.physical_to_logical(event.height)), self.min_height)
                if (width, height) != (self.width, self.height):
                    old_size = (self.width, self.height)
                    self.width = width
                    self.height = height
                    self.emit("resized", old_size=old_size, size=(width, height))
            if self.minimized != was_minimized:
                self.emit("minimized_changed", minimized=self.minimized)
            return

        if event.kind is PlatformEventKind.DPI_CHANGED:
            if event.scale is not None and event.scale > 0.0:
                self._set_scale(event.scale)
            self._refresh_display()
            return

        if event.kind is PlatformEventKind.DISPLAY_CHANGED:
            self._refresh_display()
            return

        if event.kind is PlatformEventKind.FOCUS:
            focused = bool(event.focused)
            if not focused:
                with state_transaction():
                    self._cancel_pending_input()
                    self._clear_hover()
            if focused != self.focused:
                self.focused = focused
                self.emit("focus_changed", focused=focused)
            return

        if event.kind is PlatformEventKind.POINTER_EXIT:
            self._pointer_hit = None
            self._clear_hover(event)
            self._cancel_pointer_press()
            self.emit(event.kind.value, event=event)
            return

        if event.kind in _POINTER_EVENTS:
            self._apply_pointer_event(self._logical_pointer_event(event))
            return

        if event.kind in _KEYBOARD_EVENTS:
            self._apply_keyboard_event(event)
            return

        self.emit(event.kind.value, event=event)

    def _set_scale(self, scale: float) -> None:
        if scale <= 0.0 or scale == self.scale:
            return
        old_scale = self.scale
        self.scale = scale
        # Physical font metrics can change wrapping at the same logical width.
        if self._text_shaper is not None:
            self._refresh_text_geometry()
        self.emit(
            "scale_changed",
            old_scale=old_scale,
            scale=scale,
            pixel_size=self.pixel_size,
        )

    def _refresh_display(self) -> None:
        backend = self._platform_backend
        handle = self.native_handle
        if backend is None or handle is None:
            return
        resolver = getattr(backend, "window_display", None)
        display = resolver(handle) if callable(resolver) else None
        self._set_display(display)

    def _set_display(self, display: DisplayInfo | None) -> None:
        if display == self.display:
            return
        old_display = self.display
        self.display = display
        if display is not None:
            self._set_scale(display.scale)
        self.emit("display_changed", old_display=old_display, display=display)

    def _set_native_pointer_capture(self, capture: bool) -> bool:
        backend = self._platform_backend
        handle = self.native_handle
        if backend is None or handle is None:
            return False
        method = getattr(
            backend,
            "capture_pointer" if capture else "release_pointer",
            None,
        )
        if not callable(method):
            return False
        try:
            result = method(handle)
        except (OSError, RuntimeError, ValueError):
            return False
        return result is not False

    def _logical_pointer_event(self, event: PlatformEvent) -> PlatformEvent:
        """Translate native physical pointer coordinates into logical DIPs."""

        if event.x is None and event.y is None:
            return event
        return replace(
            event,
            x=self.physical_to_logical(event.x) if event.x is not None else None,
            y=self.physical_to_logical(event.y) if event.y is not None else None,
        )

    def _pointer_hit_path(self, event: PlatformEvent) -> tuple[SceneNode, ...]:
        if (self.scene is not None and event.x is not None and event.y is not None
                and 0 <= event.x < self.width and 0 <= event.y < self.height):
            return self.scene.hit_path_xy(event.x, event.y)
        return ()

    def _apply_pointer_event(self, event: PlatformEvent) -> None:
        scene_path = self._pointer_hit_path(event)
        scene_target = scene_path[-1] if scene_path else None
        hit_component_path = self._component_path_for_scene_target(scene_target)
        hit_component_target = hit_component_path[-1] if hit_component_path else None
        self._pointer_hit = (event, hit_component_path) if scene_target is not None else None

        captured = self.pointer_capture_component
        component_path = hit_component_path
        if captured is not None:
            captured_path = self._component_path_for_component(captured)
            if captured_path and all(item.enabled and item.visible for item in captured_path):
                component_path = captured_path
            else:
                self.release_pointer_capture(captured)
        component_target = component_path[-1] if component_path else None

        if (
            event.kind is PlatformEventKind.POINTER_DOWN
            and hit_component_target is not None
            and self._component_is_focus_candidate(hit_component_target)
        ):
            self.focus_component(hit_component_target)

        pointer_target_changed = (
            event.kind is PlatformEventKind.POINTER_MOVE
            and scene_target is not self.hovered_scene_node
        )
        if pointer_target_changed:
            previous_scene_target = self.hovered_scene_node
            previous_input = self._hover_input
            self.hovered_scene_node = scene_target
            self._hover_input = (event, hit_component_path) if scene_target is not None else None

            if previous_scene_target is not None and previous_input is not None:
                self._send_hover_leave(event, previous_scene_target, previous_input[1])

            if scene_target is not None:
                routed_enter = self._dispatch_direct_component_pointer_event(
                    "pointer_enter",
                    event,
                    scene_target,
                    hit_component_path,
                )
                self.emit(
                    "pointer_enter",
                    event=event,
                    target=scene_target,
                    path=scene_path,
                    component_target=hit_component_target,
                    component_path=hit_component_path,
                    routed_event=routed_enter,
                )
        elif event.kind is PlatformEventKind.POINTER_MOVE and scene_target is not None:
            self._hover_input = (event, hit_component_path)

        # A release can change a control and clear its window-level press feedback.
        # Publish both together, while keeping capture until dispatch has finished.
        releasing = event.kind is PlatformEventKind.POINTER_UP
        left_release = releasing and event.button is PointerButton.LEFT
        with state_transaction() if releasing else nullcontext():
            # A press can start without a prior move, so there may be no
            # pointer_leave to cancel it. Do not redirect input like capture.
            pressed = self._pointer_press
            outside = pressed is not hit_component_target
            if pressed is not None and (
                (event.kind is PlatformEventKind.POINTER_MOVE and outside)
                or (left_release and (outside or pressed is not component_target))
            ):
                self._cancel_pointer_press()
            routed_event = self._route_component_pointer_event(
                event.kind.value,
                event,
                scene_target,
                scene_path,
                component_path,
            )
            # A parent may have stopped the release before the control saw it.
            if (left_release and routed_event is not None and routed_event.propagation_stopped
                    and pressed is self._pointer_press):
                self._cancel_pointer_press()
            self.emit(
                event.kind.value,
                event=event,
                target=scene_target,
                path=scene_path,
                component_target=component_target,
                component_path=component_path,
                hit_component_target=hit_component_target,
                hit_component_path=hit_component_path,
                pointer_captured=self.pointer_capture_component is not None,
                routed_event=routed_event,
            )

        if releasing:
            self.release_pointer_capture()

    def _clear_hover(self, event: PlatformEvent | None = None) -> None:
        target, previous = self.hovered_scene_node, self._hover_input
        self.hovered_scene_node = self._hover_input = None
        if target is not None and previous is not None:
            self._send_hover_leave(event or previous[0], target, previous[1])

    def _send_hover_leave(self, event: PlatformEvent, target: SceneNode,
                          path: tuple[Component, ...]) -> None:
        routed = self._dispatch_direct_component_pointer_event("pointer_leave", event, target, path)
        self.emit("pointer_leave", event=event, target=target, component_path=path,
                  component_target=path[-1] if path else None, routed_event=routed)

    @property
    def _escape_key_code(self) -> int:
        backend = self._platform_backend
        return _ESCAPE_KEY_CODES.get(backend.name, 0x1B) if backend else 0x1B

    def _dismiss_tooltips_on_escape(self, event: PlatformEvent) -> bool:
        if event.kind is PlatformEventKind.TEXT_INPUT:
            return self._tooltip_escape_held and event.text == "\x1b"
        if event.key_code != self._escape_key_code:
            return False
        if self._tooltip_escape_held:
            if event.kind is PlatformEventKind.KEY_UP:
                self._tooltip_escape_held = False
            return True
        if (event.kind is PlatformEventKind.KEY_DOWN
                and not (event.alt or event.ctrl or event.meta or event.shift)):
            # Offer Escape to visible hints before a focused editor or modal sees it.
            self._tooltip_escape_held = self.emit("_dismiss_tooltips").default_prevented
        return self._tooltip_escape_held

    def _apply_keyboard_event(self, event: PlatformEvent) -> None:
        focused = self.focused_component
        if focused is not None and not self._component_is_focus_candidate(focused):
            self.focus_component(None)
        if self._dismiss_tooltips_on_escape(event):
            return

        component_path = self._component_path_for_component(self.focused_component)
        component_target = component_path[-1] if component_path else None
        routed_event = self._route_component_keyboard_event(
            event.kind.value,
            event,
            component_path,
        )
        if (
            event.kind is PlatformEventKind.KEY_UP
            and event.key_code is not None
            and routed_event is not None
            and routed_event.propagation_stopped
            and component_target is not None
        ):
            # Capture may swallow the release. Disarm that key without clicking
            # or interrupting a separate pointer gesture on the same control.
            component_target.emit("_cancel_press", window=self, released_key=event.key_code)
        window_event = self.emit(
            event.kind.value,
            event=event,
            component_target=component_target,
            component_path=component_path,
            routed_event=routed_event,
        )

        is_tab_traversal = (
            event.kind is PlatformEventKind.KEY_DOWN
            and event.is_tab
            and not event.ctrl
            and not event.alt
            and not event.meta
        )
        if not is_tab_traversal:
            return
        if window_event.default_prevented or (
            routed_event is not None and routed_event.default_prevented
        ):
            return

        previous = self.focused_component
        component = self.focus_next(reverse=event.shift)
        self.emit(
            "keyboard_focus_traversed",
            previous=previous,
            component=component,
            reverse=event.shift,
            event=event,
        )

    def _component_path_for_scene_target(
        self,
        scene_target: SceneNode | None,
    ) -> tuple[Component, ...]:
        """Map a prepared SceneNode back to its component by stable key."""

        if self.root is None or scene_target is None:
            return ()
        target = self.root.find(scene_target.pointer_target_key or scene_target.key)
        return self._component_path_for_component(target)

    def _component_path_for_component(
        self,
        target: Component | None,
    ) -> tuple[Component, ...]:
        if self.root is None or target is None:
            return ()

        path: list[Component] = []
        current: Component | None = target
        while current is not None:
            path.append(current)
            current = current.parent
        path.reverse()
        if not path or path[0] is not self.root:
            return ()
        return tuple(path)

    def _component_is_focus_candidate(self, component: Component) -> bool:
        if not component.focusable:
            return False
        component_path = self._component_path_for_component(component)
        return bool(component_path) and all(
            item.enabled and item.visible for item in component_path
        )

    @staticmethod
    def _component_belongs_to(root: Component | None, target: Component) -> bool:
        return root is not None and any(component is target for component in root.walk())

    def _route_component_pointer_event(
        self,
        event_type: str,
        platform_event: PlatformEvent,
        scene_target: SceneNode | None,
        scene_path: tuple[SceneNode, ...],
        component_path: tuple[Component, ...],
    ) -> Event | None:
        if not component_path:
            return None

        local_events = self._pointer_events_for_path(platform_event, component_path)
        target = component_path[-1]
        routed = Event(
            type=event_type,
            source=target,
            data={
                "event": platform_event,
                "window_event": platform_event,
                "scene_target": scene_target,
                "scene_path": scene_path,
                "component_target": target,
                "component_path": component_path,
            },
        )

        for component, local_event in zip(component_path[:-1], local_events[:-1], strict=True):
            routed.data["event"] = local_event
            routed.phase = EventPhase.CAPTURE
            component.dispatch(routed, capture=True)
            if routed.propagation_stopped:
                return routed

        routed.data["event"] = local_events[-1]
        routed.phase = EventPhase.TARGET
        target.dispatch(routed, capture=True)
        if routed.propagation_stopped:
            return routed
        target.dispatch(routed)
        if routed.propagation_stopped:
            return routed

        for component, local_event in reversed(
            tuple(zip(component_path[:-1], local_events[:-1], strict=True))
        ):
            routed.data["event"] = local_event
            routed.phase = EventPhase.BUBBLE
            component.dispatch(routed)
            if routed.propagation_stopped:
                break
        return routed

    def _route_component_keyboard_event(
        self,
        event_type: str,
        platform_event: PlatformEvent,
        component_path: tuple[Component, ...],
    ) -> Event | None:
        if not component_path:
            return None

        target = component_path[-1]
        routed = Event(
            type=event_type,
            source=target,
            data={
                "event": platform_event,
                "window": self,
                "component_target": target,
                "component_path": component_path,
            },
        )

        for component in component_path[:-1]:
            routed.phase = EventPhase.CAPTURE
            component.dispatch(routed, capture=True)
            if routed.propagation_stopped:
                return routed

        routed.phase = EventPhase.TARGET
        target.dispatch(routed, capture=True)
        if routed.propagation_stopped:
            return routed
        target.dispatch(routed)
        if routed.propagation_stopped:
            return routed

        for component in reversed(component_path[:-1]):
            routed.phase = EventPhase.BUBBLE
            component.dispatch(routed)
            if routed.propagation_stopped:
                break
        return routed

    @staticmethod
    def _pointer_events_for_path(
        event: PlatformEvent, component_path: tuple[Component, ...]
    ) -> tuple[PlatformEvent, ...]:
        if not component_path:
            return ()
        events = [event]
        for parent, child in pairwise(component_path):
            event = parent._map_child_pointer_event(child, event)
            events.append(event)
        return tuple(events)

    def _dispatch_direct_component_pointer_event(
        self,
        event_type: str,
        platform_event: PlatformEvent,
        scene_target: SceneNode,
        component_path: tuple[Component, ...],
    ) -> Event | None:
        if not component_path:
            return None
        target = component_path[-1]
        routed = Event(
            type=event_type,
            source=target,
            data={
                "event": self._pointer_events_for_path(platform_event, component_path)[-1],
                "window_event": platform_event,
                "scene_target": scene_target,
                "component_target": target,
                "component_path": component_path,
            },
            phase=EventPhase.DIRECT,
        )
        target.dispatch(routed)
        return routed

    def _mark_closed(self) -> None:
        if self.closed:
            return
        self.release_pointer_capture()
        self.focus_component(None)
        self._cancel_pointer_press()
        self.visible = False
        self.focused = False
        self.closed = True
        self._pointer_hit = None
        self._clear_hover()
        self.emit("closed")

    def __repr__(self) -> str:
        display_name = self.display.name if self.display is not None else None
        return (
            f"Window(title={self.title!r}, width={self.width}, height={self.height}, "
            f"scale={self.scale}, pixel_size={self.pixel_size}, display={display_name!r}, "
            f"visible={self.visible}, closed={self.closed})"
        )
