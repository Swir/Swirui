"""SwirUI desktop starter. Run with python welcome.py [--lang en] [--reduced-motion]."""

import argparse
from dataclasses import replace

import swirui as ui
from swirui.rendering import Color, LinearGradient, Rect

COLORS = (("#BA8CFF", "#45D6FF"), ("#56E6C3", "#3B64FF"), ("#FF9B75", "#DB3998"))
STRINGS = {
    "pl": dict(
        title="Witaj w Studiu", sub="Na początek wybierz wygląd aplikacji.",
        palette="Paleta kolorów", choices=("Irys", "Laguna", "Koral"),
        light="Jasny motyw", reduce="Ogranicz ruch", next="Otwórz projekt",
        turn="Obróć", language="Język", edit="Zmień wygląd", tasks="Mój projekt",
        labels=("Zapisz pomysł", "Zbuduj prototyp", "Przygotuj prezentację"),
        count="Ukończone zadania", saved="Wszystkie zadania ukończone",
    ),
    "en": dict(
        title="Welcome to Studio", sub="Choose a look for your workspace.",
        palette="Color palette", choices=("Iris", "Lagoon", "Coral"),
        light="Light theme", reduce="Reduce motion", next="Open project",
        turn="Turn", language="Language", edit="Edit appearance", tasks="My project",
        labels=("Write down the idea", "Build a prototype", "Prepare the presentation"),
        count="Tasks complete", saved="All tasks complete",
    ),
}


def label(size, *, bold=False, opacity=1):
    return ui.Label("", bounds=box, font_size=size, min_font_size=14,
                    font_family="Segoe UI Semibold" if bold else "Segoe UI",
                    text_align="left", vertical_align="center", opacity=opacity)


def sync(_event=None):
    tr = STRINGS[("pl", "en")[language.selected_index]]
    primary, reverse = COLORS[palette.selected_index]
    base = ui.FUTURE_LIGHT if light.checked else ui.FUTURE_DARK
    colors = replace(base.palette, canvas="#EEF2FA", surface="#FAFCFF",
                     text="#111731", raised="#DEE6F6") if light.checked else replace(
        base.palette, canvas="#080B16", surface="#12192D", text="#F1F6FF", raised="#232941",
    )
    theme = replace(base, palette=colors, reduced_motion=reduced.checked,
                    control_radius=20).with_accent(primary)
    done = sum(c.checked for c in checks)
    with ui.state_transaction():
        root.theme = theme
        root.background = theme.surface_color("canvas")
        loop.secondary = Color.from_srgb_hex(reverse)
        palette.labels = tr["choices"]
        language.accessible_name = tr["language"]
        light.text = tr["light"]
        reduced.text = tr["reduce"]
        legend.text = palette.accessible_name = tr["palette"]
        headline.text = tr["tasks" if project else "title"]
        counter = tr["saved"] if done == 3 else f'{tr["count"]}    {done} / 3'
        sub.text = counter if project else tr["sub"]
        forward.text = tr["edit" if project else "next"]
        forward.fill_gradient = LinearGradient.from_srgb_hex(primary, reverse, angle=12)
        turn.text = tr["turn"]
        name.text = tr["choices"][palette.selected_index]
        codes.text = primary + "   /   " + reverse
        bar.value = done
        bar.accessible_name = tr["count"]
        for control, text in zip(checks, tr["labels"], strict=True):
            control.text = text
        for control in (legend, palette, light, reduced):
            control.visible = not project
        for control in (bar, *checks):
            control.visible = project


def switch_page(_event):
    global project
    project = not project
    sync()
    window.focus_component(checks[0] if project else palette)


def layout(_event=None):
    w, h = window.width, window.height
    size = min(w * .81, h * 1.24)
    left = max(28, (w - 988) / 2)
    top = (h - 470) / 2 + 18
    x, width = left + 38, 360
    right = w - left
    with ui.state_transaction():
        root.bounds = Rect(0, 0, w, h)
        logo.bounds = Rect(left, 18, 280, 40)
        language.bounds = Rect(right - 120, 19, 120, 36)
        loop.bounds = Rect(right - size * .82, (h - size) / 2 + 12, size, size)
        pane.bounds = Rect(left, top, width + 76, 470)
        headline.bounds = Rect(x, top + 35, width, 59)
        sub.bounds = Rect(x, top + 98, width, 30)
        legend.bounds = Rect(x, top + 153, width, 27)
        palette.bounds = Rect(x, top + 192, width, 44)
        light.bounds = Rect(x, top + 253, width, 46)
        reduced.bounds = Rect(x, top + 306, width, 46)
        bar.bounds = Rect(x, top + 165, width, 10)
        for i, item in enumerate(checks):
            item.bounds = Rect(x, top + 206 + i * 51, width, 46)
        forward.bounds = Rect(x, top + 382, width, 54)
        swatch.bounds = Rect(right - 352, top + 384, 352, 86)
        name.bounds = Rect(right - 328, top + 398, 188, 29)
        codes.bounds = Rect(right - 328, top + 429, 192, 25)
        turn.bounds = Rect(right - 122, top + 405, 100, 44)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang", choices=STRINGS, default="pl")
    parser.add_argument("--reduced-motion", action="store_true")
    args = parser.parse_args()
    app = ui.App("Studio")
    window = app.add_window(ui.Window(title="SwirUI · Studio", width=1056, height=660,
                                      min_width=900, min_height=600))
    clock = ui.AnimationController(app, window)
    box = Rect(0, 0, 0, 0)
    project = False
    root = ui.Panel(bounds=box)
    logo = label(21, bold=True)
    logo.text = "SwirUI    /    Studio"
    language = ui.SegmentedControl(("PL", "EN"), bounds=box,
                                   selected_index=int(args.lang == "en"))
    loop = ui.SilkLoop(bounds=box, phase=.37, twist=.93, animations=clock)
    pane = ui.ThemeSurface(bounds=box, style=ui.SurfaceStyle(
        kind="glass", tint_opacity=.82, blur_radius=32, reflection=.15, elevation=9,
    ))
    headline, sub, legend = label(38, bold=True), label(18, opacity=.81), label(16, bold=True)
    palette = ui.SegmentedControl(STRINGS["pl"]["choices"], bounds=box, animations=clock)
    light = ui.Switch("", bounds=box, animations=clock)
    reduced = ui.Switch("", bounds=box, checked=args.reduced_motion)
    forward = ui.Button("", bounds=box, gloss=.5, font_size=17, text_align="center",
                        animations=clock)
    bar = ui.ProgressBar(bounds=box, maximum=3, animations=clock)
    checks = [ui.Checkbox("", bounds=box, font_size=17) for _ in range(3)]
    swatch = ui.ThemeSurface(bounds=box, style=ui.SurfaceStyle(
        kind="glass", tint_opacity=.86, blur_radius=26, reflection=.29,
    ))
    name, codes = label(20, bold=True), label(15, opacity=.87)
    turn = ui.Button("", bounds=box, text_align="center", variant=ui.ButtonVariant.SECONDARY)
    swatch.add(name, codes, turn)
    pane.add(headline, sub, legend, palette, light, reduced, bar, *checks, forward)
    root.add(loop, logo, language, pane, swatch)
    layout()
    sync()
    for control in (language, palette, light, reduced, *checks):
        control.on("changed", sync)
    forward.on("click", switch_page)
    turn.on("click", lambda _: loop.turn_by())
    window.on("resized", layout)
    ui.mount(window, root)
    try:
        app.run()
    finally:
        clock.dispose()
