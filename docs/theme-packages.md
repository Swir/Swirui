# Theme packages

`ThemePackage` shares complete appearance variants as a small UTF-8 JSON file.
It includes every semantic palette role, body and monospace fonts, corner radius,
motion duration and reduced-motion preference. Loading does not change a window;
assign a variant to a component to apply the existing runtime inheritance rules.

```python
from dataclasses import replace
from swirui import FUTURE_DARK, FUTURE_LIGHT, ThemePackage

night = replace(FUTURE_DARK, control_radius=8)
package = ThemePackage(
    name="My workspace",
    themes={"night": night, "day": FUTURE_LIGHT},
    default_theme="night",
    version="1.0.0",
    description="Two appearances for the same application.",
)
package.save("workspace.swirui-theme.json")

loaded = ThemePackage.load("workspace.swirui-theme.json")
# root is an existing Panel or other Component:
root.theme = loaded.default
root.theme = loaded.themes["day"]
```

The package copies its variant mapping and exposes it read-only. `Theme` and
`Palette` remain immutable. Explicit widget overrides and local component scopes
continue to take precedence. Text, selection and focus remain in the same controls.

`dumps()` / `loads(text)` provide the same contract without file I/O. `save(path)`
writes a temporary sibling then atomically replaces the destination; a failed
write or replacement leaves an existing file intact. The parent directory must
exist. Filesystem errors propagate as `OSError`; malformed or unsupported packages
raise `ValueError`. Validate first, then apply; failed loading never changes an
active theme.

## Switch variants in your app

Run this example from the repository root with the development build.
The picker previews the start, middle and end of a button gradient, or
the accent if there is no gradient. The app decides which panel to update.

```python
import swirui as ui
from swirui.rendering import Rect

looks = ui.ThemePackage.load("examples/themes/chroma.swirui-theme.json")
app = ui.App("Chroma")
window = app.add_window(ui.Window(width=460, height=240))
picker = ui.ThemePicker(looks, bounds=Rect(105, 38, 250, 44))
panel = ui.Panel(bounds=Rect(0, 0, 460, 240), theme=picker.selected_theme)
sample = ui.Button("Next theme", text_align="center", bounds=Rect(105, 125, 250, 60))

def apply_variant(event):
    appearance.override_theme = picker.selected_theme

def advance(event):
    index = picker.keys.index(picker.selected_key)
    picker.selected_key = picker.keys[(index + 1) % len(picker.keys)]

picker.on("changed", apply_variant)
sample.on("click", advance)
panel.add(picker, sample)
ui.mount(window, panel)
clock = ui.AnimationController(app, window)
appearance = ui.ThemeController(
    window, animations=clock, override_theme=picker.selected_theme,
)
window.on("closed", lambda _: clock.dispose())
app.run()
```

Click the left or right half to step backward or forward. Left and Right
wrap. Home and End jump to the first and last entries. Long names shorten
in the middle while the accessibility tree retains their full spelling.

By default the picker follows the order in the file. Pass
`keys=("iris", "pearl")` to limit and order the choices. The initial key is
`selected_key`, the package default if available, or the first available
key. The `changed` event includes `value` and `old_value` when the key changes.

To update a live preview, replace one existing variant. The original
package stays intact. The edited theme goes through the same token checks
as a newly constructed package. Other variants keep their identity. A
missing key raises `KeyError`. Use the constructor to add or remove keys.
For example, insert this before `app.run()` above.

```python
from dataclasses import replace

key = picker.selected_key
style = ui.ButtonStyle(("#63E5ED", "#80FFBB", "#C2CDFF"), angle=25, gloss=.6)
edited = replace(picker.selected_theme, button_style=style)
looks = picker.package.with_variant(key, edited)
picker.set_package(looks, keys=picker.keys, selected_key=key)
appearance.override_theme = picker.selected_theme
```

Refreshing swatches under the same key does not emit another selection
event. Update the controller in the same operation. Set
`appearance.override_theme = None` to return to the system appearance.
Calling `set_package(looks)` without options restores the full list and
selects the package default. A failed replacement leaves the picker intact.

## File format version 1

Basic themes use version 1. The development build also reads and writes
version 2 for material styles, version 3 for styles with reflections,
version 4 for shared button styles and version 5 for card lighting.
See [sharing and compatibility](custom-material-themes.md#sharing-and-compatibility)
for the fields each format accepts.

The top-level object has exactly these fields:

| Field | Meaning |
| --- | --- |
| `format` | Exactly `swirui.theme-package` |
| `format_version` | Integer `1`; independent of the package's own version |
| `name` | Nonempty display name, at most 120 characters |
| `version` | Nonempty package version label, at most 64 characters |
| `author` | Attribution string, at most 120 characters; use `""` if absent |
| `description` | Description string, at most 2048 characters; use `""` if absent |
| `default_theme` | A key present in `themes` |
| `themes` | Between 1 and 32 complete variant objects |

Variant keys start with a lowercase ASCII letter and contain only lowercase
letters, digits, `_` and `-`, with a maximum of 48 characters. Every variant has
`palette`, `font_family`, `monospace_family`, `control_radius`, `motion_duration`
and `reduced_motion`. Font family strings are nonempty and at most 256 characters.
Both numeric tokens are finite and non-negative; booleans are not numbers.
`reduced_motion` is a JSON boolean.

Every palette includes `canvas`, `surface`, `raised`, `hover`, `pressed`, `border`,
`focus`, `accent`, `accent_hover`, `accent_pressed`, `on_accent`, `text`, `muted`,
`disabled`, `disabled_text`, `selection`, `success`, `warning` and `error`.
Colors use encoded sRGB `#RRGGBB` or `#RRGGBBAA`. Alpha is retained; native shapes
receive linear RGB and native text receives encoded sRGB through the existing
theme APIs.

Files are limited to 256 KiB. Missing fields, unknown fields, duplicate JSON keys,
unsupported format versions, invalid Unicode and non-finite numbers are rejected.
Complete snapshots make appearance independent of future default-token changes.
See [Aurora](../examples/themes/aurora.swirui-theme.json) for an editable package.

## Shared button styles

Use **Save theme…** in [Gradient Studio](../examples/gradient_studio.py)
to try a design in another app. The file includes both appearances and
opens with the selected one. For example, load the
[Aurora button theme](../examples/themes/aurora-buttons.swirui-theme.json)
on a component that already contains buttons.

```python
from swirui import ThemePackage

package = ThemePackage.load("examples/themes/aurora-buttons.swirui-theme.json")
root.theme = package.default
```

Primary `Button` and `IconButton` controls inherit `Theme.button_style`.
Secondary and ghost buttons, chips and buttons with a local background
keep their own appearance. A local `fill_gradient` or `gloss` takes priority
independently. Set either to `None` to inherit that value again. Use
`ButtonStyle(gloss=.6)` to light the solid accent without adding a gradient.

One non-null button style selects at least format 4 for the entire package.
Each variant then contains the format 3 fields, including `surface_style`,
and a `button_style` that is null or an object with exactly four fields.

| Field | Value |
| --- | --- |
| `colors` | Empty array for a solid face, or 2–32 sRGB `#RRGGBB` or `#RRGGBBAA` strings |
| `offsets` | Null for even spacing, or one strictly increasing number in [0, 1] per color. Use null for a solid face. |
| `angle` | Finite clockwise degrees from left to right |
| `gloss` | Number in [0, 1], from flat to full reflection |

`ThemeTransition` blends the colors in premultiplied linear light, rotates
the gradient along the shortest arc and adjusts gloss. Gradients with
different stop counts share the union of their offsets when it fits
within 32 stops. For larger unions, the shorter gradient gains samples
from the other gradient's offsets, starting with the farthest from the
existing stops. The paired stops then move and blend together. Both
endpoints keep their exact original colors and positions. Either variant's
reduced motion setting makes the whole switch immediate.

Try the 18 and 19 stops in [Spectra](../examples/themes/spectra.swirui-theme.json)
with [Focus](../examples/aurora_focus.py). Select **Gradient**, switch
between `frost` and `solar`, and watch the two reflections change direction.

For sharp highlights, try [Facet](../examples/themes/facet.swirui-theme.json).
Its first pair of closely spaced stops uses offsets `0.202` and `0.2020005`.
Both display as 20.2% in Gradient Lab. Use the swatches below the rail to
edit each color separately. Saving preserves the full offsets.

The ordered wgpu renderer accounts for the area of each color inside a
physical pixel, including narrow strips and transparent edges. The same
rule applies to glossy buttons and clipped slider or progress tracks.
If a pair of offsets collapses to the same 32-bit float or the gap is too
small for reliable division, the renderer uses the portable path instead.

## Decorative colors

A status label sometimes needs to switch to black or white as a panel
changes brightness. Using that same ink for a glow or color ramp would
flash. `Theme.decorative_color(role)` returns linear paint that follows
the original blend, even if the transition reverses. The Focus ring and
toast accent stripes use it. Read from the current frame on each update.

```python
from swirui.rendering import GradientStop

def status_stops(theme):
    return (
        GradientStop(0, theme.decorative_color("warning")),
        GradientStop(1, theme.decorative_color("error")),
    )
```

Use `text_color()` for text and `surface_color()` for meaningful foreground
shapes that need the guarded palette. Outside an animation, decorative
paint matches `surface_color()`. The extra paint lives only in memory.
Saving a theme package retains the public palette and its existing format.

## Button label contrast

Use `button.gradient_label_contrast` to estimate the weakest contrast for
automatic text on the resting gradient. The renderer projects the label box
onto the gradient axis, checking its ends and every color stop in between.
It considers both normal and keyboard-focused geometry to keep the same ink
through an interaction. A change of font, translation, alignment or width
can change the result. With `text_align="auto"` the box spans the padded
content area. Set an explicit alignment to measure a short label.

This estimate excludes gloss, rounded-edge coverage and compositing with the
background. It returns `None` for disabled buttons, absent or translucent
gradients, explicit text colors and empty labels or content areas. Check
those cases against the actual background. Gradient Studio reports the
contrast across the stops. Gradient Lab reports the preview label's estimate.

```python
import swirui as ui
from swirui.rendering import Rect

style = ui.ButtonStyle(
    ("#3619E8", "#2D105A", "#FFF078", "#4FE8FE"),
    offsets=(0, .39, .60, 1), angle=15, gloss=.83,
)
button = ui.Button("Next color", bounds=Rect(0, 0, 320, 64), text_align="center",
                   fill_gradient=style.gradient, gloss=style.gloss, font_size=20)
ratio = button.gradient_label_contrast
if ratio is not None and ratio < 4.5:
    style = style.with_text_contrast()
    button.fill_gradient = style.gradient
```

`ButtonStyle.with_text_contrast(minimum=4.5)` returns an immutable style
whose opaque stops all meet the requested ratio with the same black or
white text. Ratios from 1 to 21 are accepted. An empty or translucent
gradient raises `ValueError`. The method checks both text colors and picks
the adjustment with the smaller sum of squared sRGB byte changes. It keeps
the stops that already work with that choice, along with offsets, angle
and gloss. If either text color already works everywhere, it returns the
original style.

In [Gradient Lab](../examples/gradient_lab.py), open
[Eclipse](../examples/themes/eclipse.swirui-theme.json) and select **Light mode**.
When the preview falls below 4.5, choose **Adjust** to change the entire
gradient for this variant in one undoable edit. **Save as…** writes the
result. The editor leaves the colors untouched until you choose to edit them.

## Card lighting

Use **Show card** in [Halo Lab](../examples/halo_lab.py) to see the glow
and shadow around an interactive card. **Save as…** creates dark and light
variants. **Open…** lets you edit just the default variant of an existing
package, preserving its other styles, variants and metadata. If that variant
has no lighting, the preview uses your current dial settings. **Reset**
returns to the built-in presets and starts a fresh package.

Apply a [saved design](../examples/themes/halo.swirui-theme.json) to a
whole panel, or change just its lighting in Python.

```python
from dataclasses import replace
import swirui as ui
from swirui.rendering import Rect

theme = ui.ThemePackage.load("examples/themes/halo.swirui-theme.json").default
panel = ui.Panel(bounds=Rect(0, 0, 640, 520), theme=theme)
card = ui.Card(bounds=Rect(160, 160, 320, 200))
panel.add(card)
light = ui.CardLighting(glow_color="#157FFF", shadow_color="#32FFD0", angle=315)
panel.theme = replace(theme, card_lighting=light)
```

`Card` inherits the shadow and halo independently. An explicit effect takes
priority. Use `show_shadow=False` at creation or set `card.shadow = None`
or `card.glow = None` later to omit an effect. On a `ThemeSurface`, lighting
replaces the material's elevation shadow and glow, preserving its depth and
reflection. Setting `enabled=False` suppresses both effects and keeps the
settings. Setting `card_lighting=None` restores the ordinary theme defaults.

Any variant with lighting selects format 5, even if disabled. Every variant
then includes all format 4 fields and `card_lighting`, either null or an
object with exactly these fields.

| Fields | Values |
| --- | --- |
| `glow_color`, `shadow_color` | Opaque sRGB `#RRGGBB` strings |
| `profile` | `"glow"` or `"bloom"` |
| `radius`, `offset` | 4–192 and 0–64 logical pixels respectively |
| `intensity` | Shared opacity from 0 to 1 |
| `angle` | Clockwise degrees from the right, 0 inclusive to 360 exclusive |
| `enabled` | Boolean |

`ThemeTransition` blends the colors in linear light and turns the shadow
along the shorter arc. Profiles switch at the end. Switching lighting on
or off fades its intensity. Reduced motion applies the target immediately.

## Edit a gradient

Run `python examples/gradient_lab.py` for the four-stop [Opal
theme](../examples/themes/opal.swirui-theme.json). You can also supply a
JSON path on the command line. Gradient Lab lists each variant with a
button gradient. If the default is a solid color, editing starts on the
first gradient. The original default, metadata, other variants and
surface settings stay intact. The usual light switch appears when the
editable keys are exactly `dark` and `light`. Try the four looks in
[`chroma.swirui-theme.json`](../examples/themes/chroma.swirui-theme.json).
Undo and redo histories are separate for each appearance. Save the current
draft with **Save as…** before opening another package. The **EN / PL**
selector changes the interface language independently of the theme.
See [live translations](languages.md) for a working example.

To use the control directly, give it a `ButtonStyle` containing 2–32 colors.
The rail always runs horizontally so each stop stays reachable as you
rotate the preview. Neighbors that would overlap appear as small markers.
The selected stop stays taller, and the full grab area stays active.
A change produces a new style with the original angle
and gloss. Here the button and editor share one theme scope.

```python
from dataclasses import replace
from swirui import Button, ButtonStyle, Component, FUTURE_DARK, GradientEditor
from swirui.rendering import Rect

style = ButtonStyle(("#62E7DD", "#94AEFF", "#FFACC8"), angle=24, gloss=.8)
root = Component(theme=replace(FUTURE_DARK, button_style=style))
rail = GradientEditor(
    style, bounds=Rect(24, 20, 400, 80), selected_index=1, show_swatches=True,
)
preview = Button("Continue", bounds=Rect(24, 114, 200, 50), text_align="center")

def update(event):
    root.theme = replace(root.theme, button_style=event.data["value"])

rail.on("changed", update)
root.add(rail, preview)
rail.selected_color = "#83DFFF"
rail.insert_stop(.74)
```

Read or set `value`, `selected_index`, `selected_color` and `selected_offset`.
Use `#RRGGBB` or `#RRGGBBAA`. Offsets must stay strictly ordered in [0, 1].
The `selection_changed` event reports the old and new indices as `old_index`
and `index`. Listen to `changed` as well when displaying the selected color,
since replacing a color can leave the index unchanged.

With `show_swatches=True`, each stop gets an equal share of the lower row.
Click a swatch to select its color without changing the gradient, even if
all the handles line up on one pixel. Drag on the upper rail to reposition a
stop. Pressing an editing key during a drag finishes that drag first, so
releasing the pointer later keeps your keyboard edit.

Allow at least 56 logical pixels in height and 8 in width per stop, or 82
in height to include a `value_tip` above the rail. In smaller spaces the
editor hides the extra row automatically. `rail.swatch_bounds(index)` returns
the clickable rectangle, or `None` when the swatches are hidden. The default
is a single rail.

| Key on the focused rail | Action |
| --- | --- |
| Up / Down | Select the previous / next stop, including overlapping handles |
| Home / End | Select the first / last stop |
| Left / Right | Move one percentage point without crossing a neighbor |
| Shift + Left / Right | Move 0.1 percentage points |
| Enter or Insert | Insert at the midpoint of the widest gap |
| Backspace or Delete | Remove the selected stop, keeping at least two |

`insert_stop(offset=None, color=None)` samples the existing gradient unless you
give it a color. Samples are rounded to sRGB bytes. It returns `False` for an
occupied offset or a full rail. `remove_stop()` returns `False` at two stops.

## Pick a color

`ColorPlane` edits two channels with a single drag. Move right for more
saturation or up for more brightness. The rainbow strip selects hue.
The second strip shows opacity over a checkerboard. Use `show_alpha=False`
to get opaque colors and six-digit HEX codes.

```python
import swirui as ui
from swirui.rendering import Color, Rect

plane = ui.ColorPlane(
    bounds=Rect(24, 20, 420, 168),
    value=Color.from_hex("#70D5F7D0"),
    drag_preview=True,
    accessible_name="Button color",
)
plane.on("color_changed", lambda event: print(event.data["hex_value"]))
panel = ui.Panel(bounds=Rect(0, 0, 468, 208), theme=ui.FUTURE_DARK)
panel.add(plane)
```

Mount the panel in your window. Use `plane.set_hex("#806BFF")` to set a
color from code. Both `plane.value` and the event's `value` use encoded
sRGB, like `ColorPicker`. For a linear shape fill, use
`Color.from_srgb_hex(plane.hex_value)`. Choosing a hue on gray keeps it
ready for the next increase in saturation. A change in two channels
emits a single event when the resulting color changes.

**Compare colors as you drag.** Set `drag_preview=True` on `ColorPlane`
to see the starting color on the left and the new one on the right.
The readout includes the current HEX code, with a checkerboard behind
translucent swatches. Taller panels also show the channels being edited.
If the readout would cover the handle or pointer, the picker moves it or
hides it. Release the pointer to dismiss it. The default is off.

![Comparing the original coral shadow with a cyan one in Halo Lab while adjusting hue](screenshots/color-drag-preview.png)

In both `ColorPlane` and `ColorPicker`, click anywhere on the track to
select a value directly. Hold Shift during a drag to adjust at one tenth
the usual speed. You can press or release Shift partway through a gesture
without moving the selection. This works on the two-dimensional field
and on the individual tracks, including opacity.

| Keys with the plane focused | Adjustment |
| --- | --- |
| Left / Right | Saturation by one percentage point |
| Down / Up | Brightness by one percentage point |
| Page Down / Page Up | Hue by one degree |
| Shift + Page Down / Page Up | Opacity by one percentage point when enabled |

[Gradient Lab](../examples/gradient_lab.py) connects the plane to a
`GradientEditor`. Choose **Angle and gloss** to adjust the finish or **Color
palette** to return to the plane. The example compares HEX values before
writing back to the picker so that rounding to bytes never moves the handle
during a drag. The ordered wgpu renderer evaluates the color at each pixel.
Affine scenes and older native builds use sampled tiles.

## Light a folded loop

`SilkLoop` is a decorative widget. It stays still until you change its
properties. It fits a square inside its bounds and lets clicks reach the
controls underneath. By default, the face follows the current theme's
decorative accent and the reverse uses a neighboring hue. Set either
`color` or `secondary` to a linear `Color` to override it. Assign `None`
to use the automatic color again.

```python
import swirui as ui
from swirui.rendering import Color, Rect

app = ui.App("Silk")
window = app.add_window(ui.Window(title="Silk", width=480, height=540))
clock = ui.AnimationController(app, window)
theme = ui.FUTURE_DARK.with_accent("#A37BFF")
panel = ui.Panel(bounds=Rect(0, 0, 480, 540), theme=theme,
                 background=theme.surface_color("canvas"))
loop = ui.SilkLoop(
    bounds=Rect(30, 12, 420, 420), animations=clock, twist=.78, phase=.125,
    secondary=Color.from_srgb_hex("#7BFFA3"),
)
turn = ui.Button("Turn", bounds=Rect(158, 456, 164, 48), text_align="center")
turn.on("click", lambda _: loop.turn_by(.25, duration=1.6))
panel.add(loop, turn)
ui.mount(window, panel)
try:
    app.run()
finally:
    clock.dispose()
```

Set `twist` from 0 to 1 to control how deeply the fabric folds. The
`phase` is measured in turns and wraps at 1. Assign it directly to scrub
the pose and stop an active turn. `turn_by(-.25)` moves backwards from
the current pose. Request a full turn with `turn_by(1)`. The loop settles
immediately when the theme requests reduced motion, its motion duration
is zero, or no animation controller is attached to the mounted window.

In [Chroma](../examples/chroma_mixer.py), try
`python examples/chroma_mixer.py --wheel --lang pl --accent A37BFF --phase .125 --twist .78`.
Choose `--harmony analogous`, `triadic` or `split-complementary` to set
the companion colors. To disable the animated transition, pass
`--reduced-motion`. A matching Windows wgpu backend shades both sides
and their shared crease directly at each pixel. Older backends and
rotated scenes use a sampled mesh with less detail.

## Choose colors on a wheel

Run `python examples/chroma_mixer.py --wheel` from this branch. Add
`--lang pl` to start in Polish. With `ColorWheel`, hue increases clockwise
from red at the top. Saturation increases from the center to the edge.
Dragging beyond the rim keeps full saturation. Returning to the gray center
remembers the previous hue. The lower tracks control brightness and optional
opacity. Set `show_alpha=False` for opaque theme accents.

| Keys with the wheel focused | Adjustment |
| --- | --- |
| Left / Right | Hue by one degree, wrapping at red |
| Down / Up | Saturation by one percentage point |
| Page Down / Page Up | Brightness by one percentage point |
| Shift + Page Down / Page Up | Opacity by one percentage point when enabled |

Hold Shift while dragging for fine control. Set `drag_preview=True` to
compare your starting and current colors. The preview avoids the pointer.
On Windows the ordered wgpu renderer evaluates hue and saturation per pixel.
Older backends and rotated scenes use sampled wedges.

```python
import swirui as ui
from swirui.rendering import Color, Rect

wheel = ui.ColorWheel(
    bounds=Rect(16, 16, 320, 400), value=Color.from_hex("#A37BFF"),
    harmony="triadic", show_alpha=False, drag_preview=True,
)
samples = [ui.ColorSwatch(color, bounds=Rect(16 + i * 168, 428, 152, 44))
           for i, color in enumerate(wheel.harmony_colors()[1:])]

def update_samples(event):
    colors = wheel.harmony_colors()[1:]
    for sample, color in zip(samples, colors, strict=True):
        sample.value = color

wheel.on("color_changed", update_samples)
```

Add the wheel and both swatches to a panel. `harmony_colors()` returns
encoded sRGB colors, starting with the selected color. Hue rotations
preserve saturation, brightness and opacity. At gray the samples coincide
and their guide circles disappear. Set `wheel.harmony = None` to hide the
guides. Changing the harmony leaves the current color unchanged.

| Scheme | Additional hues in return order |
| --- | --- |
| `analogous` | −30°, +30° |
| `triadic` | −120°, +120° |
| `split-complementary` | −150°, +150° |
| `complementary` | +180° |
| `square` | +90°, +180°, +270° |

Pass a scheme directly to `harmony_colors("square")` on a `ColorPicker`,
`ColorPlane` or `ColorWheel` to sample it without editing the selection.
Omitting the argument uses the wheel's current guides or a triad by default.

## Edit a color in a narrow panel

Set `stacked=True` to place full-width hue and opacity strips below the
color plane. The stacked layout leaves the color sample and HEX display
to your app. Change `plane.stacked` when the window resizes to move the
strips without replacing the picker or resetting its color.

![Halo Lab editing the shadow with a full-width color plane](screenshots/halo-colors.png)

Use a `ColorSwatch` button to preview a color. This panel lets you pick
either sample and edit it with the same control.

```python
import swirui as ui
from swirui.rendering import Rect

panel = ui.Panel(bounds=Rect(0, 0, 360, 320), theme=ui.FUTURE_DARK)
glow = ui.ColorSwatch("#7345FF", bounds=Rect(12, 12, 162, 44),
                      accessible_name="Glow color")
shadow = ui.ColorSwatch("#FF6379A0", bounds=Rect(186, 12, 162, 44),
                        accessible_name="Shadow color")
plane = ui.ColorPlane(bounds=Rect(12, 68, 336, 240), stacked=True, drag_preview=True)
panel.add(glow, shadow, plane)

def select(sample):
    glow.selected = sample is glow
    shadow.selected = sample is shadow
    plane.accessible_name = sample.accessible_name
    plane.value = sample.value

def edit(event):
    sample = glow if glow.selected else shadow
    sample.value = event.data["value"]

glow.on("click", lambda _: select(glow))
shadow.on("click", lambda _: select(shadow))
plane.on("color_changed", edit)
select(glow)
```

Mount `panel` in your window. Tab to either sample and press Enter or Space
to select it. The check mark follows `selected` independently of keyboard
focus. Narrow buttons show just the sample. A checkerboard shows through
translucent colors. The button exposes its HEX value to accessibility tools.

`sample.set_hex("#1580FF80")` sets a translucent color. Both `sample.value`
and `plane.value` use encoded sRGB. The swatch emits `color_changed` with
`old_value`, `value` and `hex_value`. For a shape fill, decode the HEX value
with `Color.from_srgb_hex(sample.hex_value)`. The [Halo Lab example](../examples/halo_lab.py)
also shows live HEX validation, color swapping and reversible edits.

## Try a package

With the native Windows build installed, from the repository root:

```console
python examples/workbench_gallery.py --theme-package examples/themes/aurora.swirui-theme.json
```

Use **Next appearance** to cycle the file's variants, starting with its default.
Without a package, Workbench uses Future Dark and Future Light. A malformed file
is reported before a native window opens.

Packages contain data only: no Python execution, remote resources, includes,
embedded font binaries, automatic downloads or global installation. Font family
names use the renderer's installed-font fallback. This feature does not introduce
file watching or a theme store. Versions 2 through 4 can carry an explicit `SurfaceStyle`.
To map a
package's light/dark pair to Windows preferences, use the separate
[ThemeController](system-appearance.md), optionally connected to the
[animation driver](theme-presets.md). Native qualification currently covers Windows/wgpu.
