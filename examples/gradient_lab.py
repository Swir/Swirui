"""Edit 2–32 stops in any gradient variant of a SwirUI theme package."""

import argparse
import re
from collections import deque
from dataclasses import replace
from math import pi, sin
from pathlib import Path

import swirui as ui
from swirui.media import decode_image
from swirui.rendering import Color, Rect, WgpuRenderer
from swirui.widgets import Image, ImageFit

OPAL = Path(__file__).with_name("themes") / "opal.swirui-theme.json"

CAPTIONS = {
    "en": {
        "language": "Language",
        "variant": "Theme variant",
        "variant_help": "Left and Right change variants. Home and End jump to the first and last.",
        "next": "Next color   →",
        "light": "Light mode",
        "rail": "Gradient stops",
        "rail_help": "Click a swatch or use Up and Down to select. Left and Right move the stop.",
        "hex": "HEX color with optional alpha",
        "add": "Add color",
        "remove": "Remove",
        "plane": "Stop color",
        "plane_help": "Arrows change saturation and brightness. Page Up and Page Down "
                      "change hue. Hold Shift with those keys for opacity. "
                      "Drag with Shift for finer control.",
        "hue": "Hue", "saturation": "Saturation", "value": "Brightness", "alpha": "Opacity",
        "channel": "Color channel",
        "angle": "Angle",
        "gloss": "Gloss",
        "finish": "Angle and gloss",
        "palette": "Color palette",
        "undo": "Undo",
        "redo": "Redo",
        "open": "Open theme…",
        "save": "Save as…",
        "open_title": "Open theme",
        "save_title": "Save theme",
        "selection": "Color {number} of {total}",
        "position": "Position   {value}",
        "backdrop": "Check contrast against the background",
        "contrast": "Text contrast",
        "low": "Low contrast",
        "low_short": "Low",
        "repair": "Adjust",
        "repair_help": "Adjust this gradient for readable text. Undo restores its colors.",
        "adjusted": "Gradient adjusted. Undo restores your colors.",
        "plane_tip": "Shift + drag for finer control   ·   PgUp / PgDn for hue",
        "finish_tip": "Shift + ← →    move the selected stop by 0.1%",
        "invalid": "Enter a color as #RRGGBB or #RRGGBBAA.",
        "open_error": "Choose a theme with at least one button gradient.",
        "saved": "Theme saved with all variants.",
        "save_error": "Could not save the file.",
    },
    "pl": {
        "language": "Język",
        "variant": "Wariant motywu",
        "variant_help": "Lewo i prawo zmieniają wariant. Home i End wybierają pierwszy i ostatni.",
        "next": "Następny kolor   →",
        "light": "Jasny tryb",
        "rail": "Kolory gradientu",
        "rail_help": "Kliknij próbkę lub użyj strzałek góra i dół. Lewo i prawo przesuwają punkt.",
        "hex": "Kolor HEX z opcjonalnym kanałem alfa",
        "add": "Dodaj kolor",
        "remove": "Usuń",
        "plane": "Kolor punktu",
        "plane_help": "Strzałki zmieniają nasycenie i jasność. Page Up i Page Down "
                      "zmieniają barwę, z Shift zmieniają krycie. "
                      "Przeciągaj z Shift, aby dokładniej dobrać kolor.",
        "hue": "Barwa", "saturation": "Nasycenie", "value": "Jasność", "alpha": "Krycie",
        "channel": "Kanał koloru",
        "angle": "Kąt",
        "gloss": "Połysk",
        "finish": "Kąt i połysk",
        "palette": "Paleta kolorów",
        "undo": "Cofnij",
        "redo": "Ponów",
        "open": "Otwórz motyw…",
        "save": "Zapisz jako…",
        "open_title": "Otwórz motyw",
        "save_title": "Zapisz motyw",
        "selection": "Kolor {number} z {total}",
        "position": "Pozycja   {value}",
        "backdrop": "Sprawdź kontrast na tle",
        "contrast": "Kontrast tekstu",
        "low": "Niski kontrast",
        "low_short": "Niski",
        "repair": "Popraw",
        "repair_help": "Popraw kontrast w tym wariancie. Cofnij przywróci poprzednie kolory.",
        "adjusted": "Poprawiono gradient. Cofnij przywróci kolory.",
        "plane_tip": "Przeciągaj z Shift dla precyzji   ·   PgUp / PgDn zmieniają barwę",
        "finish_tip": "Shift + ← →    krok gradientu 0,1%",
        "invalid": "Wpisz kolor w formacie #RRGGBB lub #RRGGBBAA.",
        "open_error": "Wybierz motyw z gradientem przycisku.",
        "saved": "Zapisano motyw razem ze wszystkimi wariantami.",
        "save_error": "Nie udało się zapisać pliku.",
    },
}


def gradient_keys(package):
    return tuple(key for key, theme in package.themes.items()
                 if theme.button_style and theme.button_style.colors)


def read_package(path):
    package = ui.ThemePackage.load(path)
    if not gradient_keys(package):
        raise ValueError("No button gradients.")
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
parser.add_argument("--lang", choices=tuple(CAPTIONS), default="en", help="Interface language")
args = parser.parse_args()
strings = ui.Translations(CAPTIONS, language=args.lang)
tr = strings.text
try:
    package = read_package(args.theme)
except (ValueError, OSError) as error:
    parser.error(f"{tr('open_error')} {error}")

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
variant_picker = ui.ThemePicker(package, keys=gradient_keys(package),
                                bounds=Rect(798, 33, 186, 40))
sample = ui.ThemeSurface(bounds=Rect(38, 392, 376, 170), theme=variant_picker.selected_theme)
contrast = label("", 66, 420, 320, 17, min_font_size=14)
repair = ui.Button(tr("repair"), bounds=Rect(284, 415, 102, 40), padding=6, font_size=15,
                   text_align="center", variant=ui.ButtonVariant.SECONDARY, corner_radius=12)
preview = ui.Button(tr("next"), bounds=Rect(66, 466, 320, 64),
                    text_align="center", font_size=20, animations=clock)
sample.add(contrast, repair, preview)

language_switch = ui.SegmentedControl(
    tuple(code.upper() for code in strings.languages),
    bounds=Rect(678, 34, 108, 38), selected_index=strings.languages.index(args.lang),
    accessible_name=tr("language"), animations=clock,
)
light = ui.Switch(tr("light"), bounds=Rect(832, 32, 152, 42), font_size=16)
position = label("", 806, 86, 178, 17, right=True)
selection = label("", 492, 86, 300, 18)
editor = ui.GradientEditor(
    variant_picker.selected_theme.button_style, bounds=Rect(492, 117, 492, 80),
    show_swatches=True,
    accessible_name=tr("rail"), accessible_description=tr("rail_help"),
)
color = ui.Input("", bounds=Rect(492, 206, 184, 44), max_length=9, font_size=17,
                 font_family="Consolas", accessible_name=tr("hex"))
add = action(tr("add"), 690, 206, 150)
remove = action(tr("remove"), 852, 206, 132)
plane = ui.ColorPlane(
    bounds=Rect(492, 262, 492, 168), accessible_name=tr("plane"),
    accessible_description=tr("plane_help"), drag_preview=True,
)
angle = ui.Slider(bounds=Rect(492, 303, 492, 36), maximum=360, accessible_name=tr("angle"))
gloss = ui.Slider(bounds=Rect(492, 381, 492, 36), accessible_name=tr("gloss"))
degrees = label("", 844, 274, 140, right=True)
strength = label("", 844, 352, 140, right=True)
angle_label = label(tr("angle"), 492, 274, 260, 18)
gloss_label = label(tr("gloss"), 492, 352, 260, 18)
finish = (angle_label, degrees, angle, gloss_label, strength, gloss)
for item in finish:
    item.visible = False
mode = action(tr("finish"), 732, 442, 252)
undo = action(tr("undo"), 492, 442, 108)
redo = action(tr("redo"), 612, 442, 108)
status = label("", 492, 496, 492, 15, min_font_size=12)
open_button = action(tr("open"), 492, 538, 212)
save = ui.Button(tr("save"), bounds=Rect(718, 538, 266, 44), text_align="center",
                 font_size=17, corner_radius=12, animations=clock)
root.add(
    label("SwirUI    /    Gradient Lab", 40, 30, 368, 19, min_font_size=15), name, sample,
    label("Gradient", 492, 25, 168, 34, height=52, min_font_size=24),
    language_switch, light, variant_picker, selection, position,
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
                left = right - 142
            top, bottom = round(box.y * h / 620), round(box.bottom * h / 620)
            widget.bounds = Rect(left, top, right - left, bottom - top)
        update_contrast()


def fit(event):
    display = window.display
    if display:
        window.resize(min(1024, int(display.effective_work_width / display.scale) - 32),
                      min(620, int(display.effective_work_height / display.scale) - 56))
    # Native font metrics are available once the window is bound.
    update_contrast()
    window.off("shown", fit)


window.on("resized", layout)
window.on("scale_changed", lambda _: update_contrast())
window.on("shown", fit)
syncing = False
drag = None
notice_key = None


def show_status(key=None):
    global notice_key
    notice_key = key
    status.text = tr(key or ("plane_tip" if plane.visible else "finish_tip"))


def update_contrast():
    ratio = preview.gradient_label_contrast
    low = ratio is not None and ratio < 4.5
    with ui.state_transaction():
        repair.visible = low
        repair.enabled = low and save.enabled
        # The preview shows the unmodified finish. Keep the file action readable
        # even while designing a transparent or low-contrast button.
        save.theme = sample.theme if ratio is not None and not low else ui.FUTURE_DARK
        if save.enabled and (save.gradient_label_contrast or 0) < 4.5:
            save.theme = ui.FUTURE_DARK
        right = repair.bounds.x - 8 if low else preview.bounds.right
        contrast.bounds = replace(contrast.bounds, width=max(0, right - contrast.bounds.x))
        if ratio is None:
            contrast.text = tr("backdrop")
        else:
            decimal = "," if strings.language == "pl" else "."
            title = "low_short" if low and contrast.bounds.width < 184 else "low"
            text = tr(title if low else "contrast")
            contrast.text = f"{text}   {ratio:.2f} ∶ 1".replace(".", decimal)


def adjust_contrast(event):
    if drag is not None or not repair.enabled or not repair.visible or not save.enabled:
        return
    focused = window.focused_component is repair
    with ui.state_transaction():
        # Use the normal edit path for a single undoable change in this variant.
        editor.value = editor.value.with_text_contrast()
        show_status("adjusted")
        if focused:
            window.focus_component(preview)


def update_readouts():
    style = editor.value
    stops = style.gradient.stops
    decimal = "," if strings.language == "pl" else "."
    selection.text = tr("selection", number=editor.selected_index + 1, total=len(stops))
    position.text = tr("position", value=f"{editor.selected_offset:.1%}".replace(".", decimal))
    degrees.text = f"{style.angle:g}°".replace(".", decimal)
    strength.text = f"{style.gloss:.1%}".replace(".0%", "%").replace(".", decimal)
    update_contrast()


def translate(language):
    # Update captions in place. Never reapply a style or replace a partially typed HEX value.
    language_switch.selected_index = strings.languages.index(language)
    for widget, key in (
        (preview, "next"), (repair, "repair"), (light, "light"), (add, "add"), (remove, "remove"),
        (angle_label, "angle"), (gloss_label, "gloss"), (undo, "undo"), (redo, "redo"),
        (open_button, "open"), (save, "save"),
    ):
        widget.text = tr(key)
    for widget, key in (
        (language_switch, "language"), (editor, "rail"), (color, "hex"),
        (plane, "plane"), (angle, "angle"), (gloss, "gloss"), (variant_picker, "variant"),
    ):
        widget.accessible_name = tr(key)
    variant_picker.accessible_description = tr("variant_help")
    editor.accessible_description = tr("rail_help")
    repair.accessible_description = tr("repair_help")
    plane.accessible_description = tr("plane_help")
    plane.set_channel_labels(hue=tr("hue"), saturation=tr("saturation"), value=tr("value"),
                             alpha=tr("alpha"), description=tr("channel"))
    mode.text = tr("finish" if plane.visible else "palette")
    show_status(notice_key)
    update_readouts()


def select_language(event):
    strings.language = strings.languages[language_switch.selected_index]


def load_variants(source):
    global package, past, future, selected, syncing
    keys = gradient_keys(source)
    with ui.state_transaction():
        if drag is not None:
            window.release_pointer_capture()
        focused = window.focused_component
        package = source
        past = {key: deque(maxlen=64) for key in keys}
        future = {key: deque(maxlen=64) for key in keys}
        selected = dict.fromkeys(keys, 0)
        syncing = True
        try:
            variant_picker.set_package(package, keys=keys)
            light.visible = set(keys) == {"dark", "light"}
            variant_picker.visible = not light.visible
            light.checked = variant_picker.selected_key == "light"
        finally:
            syncing = False
        refresh()
        if focused in (light, variant_picker) and not focused.visible:
            window.focus_component(light if light.visible else variant_picker)


def selected_rgba():
    code = editor.selected_color.upper()
    return code + "FF" if len(code) == 7 else code


def refresh(*, keep_input=False):
    global syncing
    syncing = True
    try:
        with ui.state_transaction():
            variant = variant_picker.selected_key
            theme = package.themes[variant]
            style = theme.button_style
            sample.theme = theme
            name.text = " ".join(package.name.split())
            editor.value = style
            editor.selected_index = selected[variant]
            # Keep sub-byte HSV positions while dragging, including hue on a gray stop.
            if plane.hex_value != selected_rgba():
                plane.set_hex(editor.selected_color)
            angle.value = style.angle % 360 if style.angle != 360 else 360
            gloss.value = style.gloss * 100
            if not keep_input:
                color.value = editor.selected_color
            save.enabled = True
            update_readouts()
            add.enabled, remove.enabled = len(style.colors) < 32, len(style.colors) > 2
            undo.enabled, redo.enabled = bool(past[variant]), bool(future[variant])
            show_status()
    finally:
        syncing = False


def remember(before, variant=None):
    if variant is None:
        variant = variant_picker.selected_key
    if before != editor.value:
        past[variant].append(before)
        future[variant].clear()


def begin_drag(event):
    global drag
    drag = variant_picker.selected_key, editor.value


def end_drag(event):
    global drag
    if drag is not None:
        (variant, before), drag = drag, None
        remember(before, variant)
        if variant == variant_picker.selected_key:
            refresh()


def switch_variant(event):
    if syncing:
        return
    if event.source is light:
        if light.visible:
            variant_picker.selected_key = "light" if light.checked else "dark"
        return
    with ui.state_transaction():
        # Finish the captured gesture before loading the other variant.
        if drag is not None:
            window.release_pointer_capture()
        refresh()


def travel(backwards):
    source, target = (past, future) if backwards else (future, past)
    key = variant_picker.selected_key
    if drag is None and source[key]:
        target[key].append(editor.value)
        set_style(source[key].pop())


def set_style(style):
    global package
    key = variant_picker.selected_key
    theme = replace(package.themes[key], button_style=style)
    package = package.with_variant(key, theme)
    selected[key] = min(editor.selected_index, len(style.colors) - 1)
    typed = "#" + color.value.removeprefix("#")
    with ui.state_transaction():
        variant_picker.set_package(package, keys=variant_picker.keys, selected_key=key)
        keep = window.focused_component is color and typed == style.colors[selected[key]]
        refresh(keep_input=keep)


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
        selected[variant_picker.selected_key] = editor.selected_index
        refresh()


def switch_mode(event):
    with ui.state_transaction():
        plane.visible = not plane.visible
        for item in finish:
            item.visible = not plane.visible
        mode.text = tr("finish" if plane.visible else "palette")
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
            repair.enabled = False
            show_status("invalid")
            return
        editor.selected_color = "#" + color.value.removeprefix("#")
        save.enabled = True
        repair.enabled = repair.visible
        show_status()


def open_file(event):
    try:
        path = window.choose_open_file(extension="json", title=tr("open_title"))
        if not path:
            return
        source = read_package(path)
    except (OSError, ValueError, NotImplementedError):
        show_status("open_error")
        return
    load_variants(source)


def save_file(event):
    if save.enabled:
        try:
            path = window.choose_save_file("gradient.swirui-theme.json", title=tr("save_title"))
            if path:
                package.save(path)
                show_status("saved")
        except (OSError, ValueError, NotImplementedError):
            show_status("save_error")


load_variants(package)
light.on("changed", switch_variant)
variant_picker.on("changed", switch_variant)
repair.on("click", adjust_contrast)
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
language_switch.on("changed", select_language)
strings.subscribe(translate, immediate=True)
ui.mount(window, root)
interaction = ui.SurfaceInteraction(clock, sample, tilt_degrees=10)
window.on("closed", lambda _: interaction.dispose())
app.run()
