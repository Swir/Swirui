"""Edit 2–32 stops in a pair of SwirUI button themes, preserving other variants."""

import argparse
import re
from collections import deque
from dataclasses import replace
from math import pi, sin
from pathlib import Path

import swirui as ui
from swirui.media import decode_image
from swirui.rendering import Color, Rect, WgpuRenderer
from swirui.rendering.geometry import linear_contrast_ratio
from swirui.widgets import Image, ImageFit

OPAL = Path(__file__).with_name("themes") / "opal.swirui-theme.json"


def read_package(path):
    package = ui.ThemePackage.load(path)
    if package.default_theme not in ("light", "dark"):
        raise ValueError("Expected a light or dark default.")
    for key in ("dark", "light"):
        theme = package.themes.get(key)
        if not theme or not theme.button_style or not theme.button_style.colors:
            raise ValueError("Both dark and light themes need gradient buttons.")
    return package


def orbit():
    """A static background for inspecting how the theme handles highlights and blur."""
    svg = ["""<svg xmlns="http://www.w3.org/2000/svg" width="452" height="620">
    <defs><radialGradient id="sky" cx=".46" cy=".45" r=".62">
    <stop stop-color="#464584"/><stop offset=".4" stop-color="#23265C"/>
    <stop offset="1" stop-color="#06091A"/></radialGradient>
    <linearGradient id="opal" x1="0" x2="1" y1="0" y2=".42">
    <stop stop-color="#40238D"/><stop offset=".18" stop-color="#786BFF"/>
    <stop offset=".32" stop-color="#43BDD1"/><stop offset=".44" stop-color="#B2FFF5"/>
    <stop offset=".6" stop-color="#5983ED"/><stop offset=".75" stop-color="#AF85FF"/>
    <stop offset=".9" stop-color="#FFB2CE"/><stop offset="1" stop-color="#6B449B"/>
    </linearGradient></defs><rect width="452" height="620" fill="url(#sky)"/>
    <g fill="none" stroke="url(#opal)">"""]
    for i in range(130):
        u = i / 129
        angle = -66 + 125 * u
        width = 162 + 58 * sin(2 * pi * u)
        height = 92 + 32 * sin(3 * pi * u)
        light = .11 + .58 * (.5 + .5 * sin(18 * u)) ** 5
        svg.append(f'<ellipse cx="227" cy="298" rx="{width:.2f}" ry="{height:.2f}" '
                   f'transform="rotate({angle:.2f} 227 298)" stroke-width="2.1" '
                   f'stroke-opacity="{light:.2f}"/>')
    return ("".join(svg) + "</g></svg>").encode()


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("theme", type=Path, nargs="?", default=OPAL)
try:
    package = read_package(parser.parse_args().theme)
except (ValueError, OSError) as error:
    parser.error(str(error))

app = ui.App("Gradient Lab")
window = app.add_window(ui.Window(title="SwirUI · Gradient Lab", width=1024, height=620,
                                 min_width=748, min_height=450))
clock = ui.AnimationController(app, window)
window.on("closed", lambda _: clock.dispose())
root = ui.Panel(bounds=Rect(0, 0, 1024, 620), theme=ui.FUTURE_DARK,
                background=Color.from_srgb_hex("#10121A"))
if isinstance(app.renderer, WgpuRenderer):
    art = decode_image(orbit(), width=904, height=1240)
    art.register_frame(app.renderer, "orbit")
    root.add(Image("orbit", pixel_width=904, pixel_height=1240, bounds=Rect(0, 0, 452, 620),
                   fit=ImageFit.COVER))


def label(text, x, y, width, size=17, *, right=False, height=30, **kw):
    return ui.Label(text, bounds=Rect(x, y, width, height), font_size=size, vertical_align="center",
                    text_align="right" if right else "left", clip_to_bounds=True, **kw)


def action(text, x, y, width):
    return ui.Button(text, bounds=Rect(x, y, width, 44), text_align="center",
                     variant=ui.ButtonVariant.SECONDARY, font_size=16, corner_radius=12)


name = label("", 38, 64, 378, 56, height=82, min_font_size=18)
sample = ui.ThemeSurface(bounds=Rect(38, 392, 376, 170), theme=package.default)
contrast = label("", 66, 420, 320, 17, min_font_size=14)
preview = ui.Button("Następny kolor   →", bounds=Rect(66, 466, 320, 64),
                    text_align="center", font_size=20, animations=clock)
sample.add(contrast, preview)

light = ui.Switch("Jasny wariant", bounds=Rect(814, 32, 170, 42), font_size=16)
position = label("", 806, 103, 178, 17, right=True)
selection = label("", 492, 103, 300, 18)
editor = ui.GradientEditor(
    package.default.button_style, bounds=Rect(492, 138, 492, 56),
    accessible_name="Kolory gradientu",
    accessible_description="Góra i dół wybierają kolor. Lewo i prawo zmieniają pozycję.",
)
color = ui.Input("", bounds=Rect(492, 206, 184, 44), max_length=9, font_size=17,
                 font_family="Consolas", accessible_name="Kolor HEX z opcjonalnym kanałem alfa")
add = action("Dodaj kolor", 690, 206, 150)
remove = action("Usuń", 852, 206, 132)
plane = ui.ColorPlane(
    bounds=Rect(492, 262, 492, 168), accessible_name="Kolor punktu",
    accessible_description="Strzałki zmieniają nasycenie i jasność. Page Up i Page Down "
                           "zmieniają barwę, z Shift zmieniają krycie.",
)
angle = ui.Slider(bounds=Rect(492, 303, 492, 36), maximum=360, accessible_name="Kąt")
gloss = ui.Slider(bounds=Rect(492, 381, 492, 36), accessible_name="Połysk")
degrees = label("", 844, 274, 140, right=True)
strength = label("", 844, 352, 140, right=True)
finish = (label("Kąt", 492, 274, 260, 18), degrees, angle,
          label("Połysk", 492, 352, 260, 18), strength, gloss)
for item in finish:
    item.visible = False
mode = action("Kąt i połysk", 732, 442, 252)
undo = action("Cofnij", 492, 442, 108)
redo = action("Ponów", 612, 442, 108)
status = label("", 492, 496, 492, 15, min_font_size=12)
open_button = action("Otwórz motyw…", 492, 538, 212)
save = ui.Button("Zapisz jako…", bounds=Rect(718, 538, 266, 44), text_align="center",
                 font_size=17, corner_radius=12, animations=clock)
root.add(
    label("SwirUI    /    Gradient Lab", 40, 30, 368, 19, min_font_size=15), name, sample,
    label("Gradient", 492, 25, 290, 34, height=52, min_font_size=24), light, selection, position,
    editor, color, add, remove, plane, *finish, undo, redo, mode,
    status, open_button, save,
)

design = [(widget, widget.bounds) for widget in root.walk(include_self=False)]


def layout(event):
    w, h = window.width, window.height
    split = min(w - 440, round(w * 452 / 1024))
    with ui.state_transaction():
        root.bounds = Rect(0, 0, w, h)
        for widget, box in design:
            if box.x < 452:
                x, scale = 0, split / 452
            else:
                scale = (w - split) / 572
                x = split - 452 * scale
            left, right = round(x + box.x * scale), round(x + box.right * scale)
            if widget is light:
                left = right - 170
            top, bottom = round(box.y * h / 620), round(box.bottom * h / 620)
            widget.bounds = Rect(left, top, right - left, bottom - top)


def fit(event):
    display = window.display
    if display:
        window.resize(min(1024, int(display.effective_work_width / display.scale) - 32),
                      min(620, int(display.effective_work_height / display.scale) - 56))
    window.off("shown", fit)


window.on("resized", layout)
window.on("shown", fit)
syncing = False
drag = None


def reset_history():
    global past, future, selected
    past = [deque(maxlen=64), deque(maxlen=64)]
    future = [deque(maxlen=64), deque(maxlen=64)]
    selected = [0, 0]


def selected_rgba():
    code = editor.selected_color.upper()
    return code + "FF" if len(code) == 7 else code


def refresh(*, keep_input=False):
    global syncing
    syncing = True
    try:
        with ui.state_transaction():
            variant = "light" if light.checked else "dark"
            theme = package.themes[variant]
            style = theme.button_style
            gradient = style.gradient
            sample.theme = save.theme = theme
            name.text = " ".join(package.name.split())
            editor.value = style
            editor.selected_index = selected[light.checked]
            # Keep sub-byte HSV positions while dragging, including hue on a gray stop.
            if plane.hex_value != selected_rgba():
                plane.set_hex(editor.selected_color)
            angle.value = style.angle % 360 if style.angle != 360 else 360
            gloss.value = style.gloss * 100
            if not keep_input:
                color.value = editor.selected_color
            selection.text = f"Kolor {editor.selected_index + 1} z {len(style.colors)}"
            position.text = f"Pozycja   {editor.selected_offset:.1%}".replace(".", ",")
            degrees.text = f"{style.angle:g}°"
            strength.text = f"{style.gloss:.1%}".replace(".0%", "%").replace(".", ",")
            if any(stop.color.a != 1 for stop in gradient.stops):
                contrast.text = "Sprawdź kontrast na tle"
            else:
                ratio = max(min(linear_contrast_ratio(s.color, ink) for s in gradient.stops)
                            for ink in (Color(0, 0, 0), Color(1, 1, 1)))
                text = "Kontrast tekstu" if ratio >= 4.5 else "Niski kontrast"
                contrast.text = f"{text}     {ratio:.2f} ∶ 1".replace(".", ",")
            save.enabled = True
            add.enabled, remove.enabled = len(style.colors) < 32, len(style.colors) > 2
            undo.enabled, redo.enabled = bool(past[light.checked]), bool(future[light.checked])
            status.text = ("Strzałki  ·  nasycenie i jasność     PgUp / PgDn  ·  barwa"
                           if plane.visible else "Shift + ← →    krok gradientu 0,1%")
    finally:
        syncing = False


def remember(before, variant=None):
    if variant is None:
        variant = light.checked
    if before != editor.value:
        past[variant].append(before)
        future[variant].clear()


def begin_drag(event):
    global drag
    drag = light.checked, editor.value


def end_drag(event):
    global drag
    if drag is not None:
        (variant, before), drag = drag, None
        remember(before, variant)
        if variant == light.checked:
            refresh()


def switch_variant(event):
    with ui.state_transaction():
        # Finish the captured gesture before loading the other variant.
        if drag is not None:
            window.release_pointer_capture()
        refresh()


def travel(backwards):
    source, target = (past, future) if backwards else (future, past)
    if drag is None and source[light.checked]:
        target[light.checked].append(editor.value)
        set_style(source[light.checked].pop())


def set_style(style):
    global package
    key = "light" if light.checked else "dark"
    theme = replace(package.themes[key], button_style=style)
    package = replace(package, themes={**package.themes, key: theme})
    selected[light.checked] = min(editor.selected_index, len(style.colors) - 1)
    typed = "#" + color.value.removeprefix("#")
    refresh(keep_input=window.focused_component is color
            and typed == style.colors[selected[light.checked]])


def change(event):
    if syncing:
        return
    if event.source is editor:
        if drag is None:
            remember(event.data["old_value"])
        set_style(editor.value)
    elif event.source is angle:
        editor.value = replace(editor.value, angle=angle.value)
    elif event.source is gloss:
        editor.value = replace(editor.value, gloss=gloss.value / 100)


def choose(event):
    if not syncing:
        selected[light.checked] = editor.selected_index
        refresh()


def switch_mode(event):
    with ui.state_transaction():
        plane.visible = not plane.visible
        for item in finish:
            item.visible = not plane.visible
        mode.text = "Kąt i połysk" if plane.visible else "Paleta kolorów"
        if save.enabled:
            refresh()


def pick_color(event):
    if syncing:
        return
    code = plane.hex_value
    if code != selected_rgba():
        editor.selected_color = code[:7] if code.endswith("FF") else code


def edit_hex(event):
    if not syncing:
        if not re.fullmatch("#?[0-9a-fA-F]{6}([0-9a-fA-F]{2})?", color.value):
            save.enabled = False
            status.text = "Wpisz kolor w formacie #RRGGBB lub #RRGGBBAA."
            return
        editor.selected_color = "#" + color.value.removeprefix("#")
        save.enabled = True
        status.text = ""


def open_file(event):
    global package
    try:
        path = window.choose_open_file(extension="json", title="Otwórz motyw")
        if not path:
            return
        package = read_package(path)
    except (OSError, ValueError, NotImplementedError):
        status.text = "Wybierz motyw z gradientami dla obu wariantów."
        return
    reset_history()
    light.checked = package.default_theme == "light"
    refresh()


def save_file(event):
    if save.enabled:
        try:
            path = window.choose_save_file("gradient.swirui-theme.json", title="Zapisz motyw")
            if path:
                package.save(path)
                status.text = "Zapisano motyw razem ze wszystkimi wariantami."
        except (OSError, ValueError, NotImplementedError):
            status.text = "Nie udało się zapisać pliku."


reset_history()
light.checked = package.default_theme == "light"
light.on("changed", switch_variant)
preview.on("click", lambda _: setattr(editor, "selected_index",
                                     (editor.selected_index + 1) % len(editor.value.colors)))
for widget in (editor, angle, gloss, plane):
    widget.on("pointer_capture_gained", begin_drag)
    widget.on("pointer_capture_lost", end_drag)
    if widget is not plane:
        widget.on("changed", change)
plane.on("color_changed", pick_color)
mode.on("click", switch_mode)
editor.on("selection_changed", choose)
color.on("changed", edit_hex)
add.on("click", lambda _: editor.insert_stop())
remove.on("click", lambda _: editor.remove_stop())
undo.on("click", lambda _: travel(True))
redo.on("click", lambda _: travel(False))
open_button.on("click", open_file)
save.on("click", save_file)
refresh()
ui.mount(window, root)
interaction = ui.SurfaceInteraction(clock, sample, tilt_degrees=10)
window.on("closed", lambda _: interaction.dispose())
app.run()
