<!-- SWIR-README-STANDARD:v2 -->

<div align="center">

<img src="https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/assets/readme/hero.svg" width="100%" alt="SwirUI — native reactive GPU-first Python desktop UI framework">

# ⚡ SwirUI

### Native, reactive and GPU-first desktop UI framework for Python

**Python public API • Rust + wgpu native core • High-refresh desktop rendering**

![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-02050A?style=for-the-badge&logo=python&logoColor=62E5FF)
![Rust](https://img.shields.io/badge/Rust-Native%20Core-02050A?style=for-the-badge&logo=rust&logoColor=62E5FF)
![wgpu](https://img.shields.io/badge/wgpu-30.0.1-02050A?style=for-the-badge&logo=webgpu&logoColor=62E5FF)
![Windows](https://img.shields.io/badge/Windows-Win32%20GPU-02050A?style=for-the-badge&logo=windows11&logoColor=62E5FF)

[![CI](https://img.shields.io/github/actions/workflow/status/Swir/Swirui/ci.yml?branch=main&style=flat-square&label=CI&color=0088FF)](https://github.com/Swir/Swirui/actions/workflows/ci.yml)
![Status](https://img.shields.io/badge/status-Windows%20desktop%20beta-0088FF?style=flat-square)
[![PyPI](https://img.shields.io/pypi/v/swirui?include_prereleases&style=flat-square)](https://pypi.org/project/swirui/)
![Progress](https://img.shields.io/badge/project%20progress-68%25-0088FF?style=flat-square)

</div>

## 📸 Native Studio

On Windows x64 with 64-bit CPython 3.11–3.14 and a wgpu-compatible GPU,
install the native wheel and open the built-in Studio.

```powershell
python -m pip install --upgrade --only-binary=:all: swirui==0.2.0b8
python -m swirui studio
```

### In development · Studio overview

The development build opens with a full-width workspace. Try **Glass**, **Acrylic**
or **Solid** to edit a material, or choose one of six accents without leaving
the overview. **Edit theme** opens the custom HEX field. **Turn** rotates the
folded surface and honors the reduced-motion preference.

![SwirUI Studio overview with the material playground, activity chart and theme accents](docs/screenshots/studio-overview.png)

Press **F9** or select **Panels** to show the hierarchy, inspector and console.
Studio remembers this choice separately for each tool until you close the window.
Use **Ctrl+1** through **Ctrl+5** to switch tools. **Ctrl+K** opens commands and
**Escape** returns to the control you were editing. Select a point on the chart
to compare both readings at that time. The samples are generated demo data.

Try [the compact light appearance](docs/screenshots/studio-overview-light.png)
or run [the workbench example](examples/workbench_gallery.py) from a matching
development build. In your own app, keep both the editor and its tools mounted
when you hide the side panels.

```python
from swirui import DockPane, DockWorkspace, Input, TextArea
from swirui.rendering import Rect

area = Rect(0, 0, 900, 540)
notes = TextArea("Project notes", bounds=area)
title = Input("My project", bounds=area)
workspace = DockWorkspace([
    DockPane("title", "Project", title, dock="left", extent=220),
    DockPane("notes", "Notes", notes),
], bounds=area, center_only=True)

# In a button handler, restore the panel with the original field and value.
workspace.center_only = False
```

### Build your first themed window

Save [welcome.py](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/examples/welcome.py)
and run `python welcome.py --lang en`. Omit `--lang en` for Polish.
Pick a palette, turn the folded ribbon and switch to a light theme.
Open the project to try a three-item checklist. Switch languages or edit
the theme again and your progress stays in memory until you close the window.
Use **Reduce motion** or start with `--reduced-motion` for instant changes.

![Polish welcome example with a translucent settings card and a violet and cyan SilkLoop](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/studio-welcome.png)

Edit `COLORS` in the script to try your own pair of HEX colors. The first
sets the app accent and the front of the loop. The second colors the back
of the loop and the far end of the button gradient.

The wheel includes the library and the built-in Studio. For the other examples,
[download the beta 8 source](https://github.com/Swir/Swirui/archive/refs/tags/v0.2.0b8.zip),
extract the whole folder including `examples/themes` and run the commands
from the directory containing `examples`.

### Explore Studio and the controls

File and folder pickers follow your app’s theme. When a pane
narrows, you can still distinguish files ending in `Midnight.py` and
`Sunrise.py`. Press Enter to confirm the full path.
[See the native file pickers](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#read-long-paths-in-a-narrow-picker).

In beta 6, focus a color picker and paste a brand color such as `#945CE0B3`
with **Ctrl+V**. Press **Ctrl+C** to reuse the exact color and opacity in another
app. Short inspectors keep all four channels within reach.
[Try the Windows color picker](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#copy-and-paste-an-exact-accent-color).

![Dark and light material previews in Studio](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/studio-comparison.png)

In Studio 0.2, drag **Corners** to shape the buttons, fields
and material cards in your design. The tilted layers behind each card follow
the same corner radius. While dragging, you can move above or below the
slider and still fine-tune it horizontally. Select **Launch preview** to try the
dark and light versions side by side. Narrow the comparison window and the
two forms stack vertically, keeping the current field and selection. Both
versions follow changes to the material, accent and corners while the
comparison is open. Select **Disable form** in either pane to compare its
disabled field and button with the other appearance. Your draft stays in the
field when you turn editing back on. [Try the disabled palette](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#compare-disabled-form-colors).

In beta 3 the checkbox tick stays centered inside the keyboard focus ring. When you lock a checkbox, radio button or
switch, its indicator uses your theme’s disabled colors. Changing themes
keeps the selected value visible. [Compare locked settings in both appearances](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#compare-locked-settings).

Use the arrow keys to move focus and selection together within a radio
button group. [Try keyboard selection in the rendering preferences demo](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#choose-a-radio-option-with-the-arrow-keys).

In beta 4, checkbox, radio and switch captions wrap when
their row has room. Clicking any visible line activates the control.
Use `auto_height=True` in a layout to let the row grow as a form narrows.
[Try a resizable settings form](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#size-settings-rows-to-their-captions).

In beta 8, Space, Return and keypad Enter activate focused
buttons, checkboxes, radio buttons, switches and disclosure headers on macOS and X11.
If you press a button or switch and release outside it, the next click or
Space press works immediately. A parent can cancel activation by calling
`prevent_default()` during capture of `pointer_down` or `pointer_up`.

Project names and card headings now adjust their type size to the width of
each appearance pane. Use `Label(..., font_size=31, min_font_size=16)` for
the same behavior in your own app. [See a narrow preview with long names](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#fit-a-heading-to-its-panel).

In the Inspector, edit **Tilt X (°)** and **Tilt Y (°)**
to turn the layers behind a card while its controls stay in place.
Select **Save theme…** to write both appearances to one
JSON file. To try them outside
Studio, run `python -m swirui preview-theme studio-theme.json` from the
folder where you saved it. If your package contains more variants than are
on screen, select a variant name above a preview and type to find another.
In beta 5 the picker shows the accent color beside each variant. Narrow panes
and search results shorten long names in the middle, keeping endings such as
`midnight` and `daylight` visible when they fit. [Compare theme variants](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#compare-variants-with-long-names).
Your other preview and any draft text stay in place. After saving a new
color, font or material to the same JSON file, press **F5** in the preview
to see the change with your draft and text selection still in place.
[See a theme reload in the running preview](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#reload-your-theme-while-editing).
**Copy theme JSON** also exports to the clipboard.
The `SilkRibbon` behind each preview card now has a continuous satin fold.
Its highlight and shaded reverse follow your accent when you switch themes.
[Silk studio](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/silk_studio.py) lets you move the light
and see the result through glass.
Text fields in the preview and in your own apps support mouse drag selection.
Enter submits an `Input` or `PasswordInput`. In a `TextArea`, Enter starts
a new line at the caret or replaces the selection with a line break. Run
`python examples/text_inputs_demo.py` to try both.
On macOS, Command+A selects all text in the focused field or command query.
Use Command+C to copy, Command+X to cut and Command+V to paste. In Studio,
choose **Copy theme JSON** and paste both theme variants into your editor.
Custom Command shortcuts can read `event.data["event"].key_equivalent` in
a key-down handler. Option-generated characters still enter the field as text.
On Windows, Shift+click extends the selection from its original anchor.
Use Ctrl+Left or Ctrl+Right to move by word in a text field. Hold Shift to
select the same range, including across lines in a `TextArea`. Ctrl+Backspace
and Ctrl+Delete erase to the previous or next word boundary. In `CodeEditor`,
one Undo restores the edit and the original caret or selection.
In your own app, use `Button("Save", bounds=bounds, text_align="center")` to
center an action label. `IconButton` centers its glyph by default.
Tabbing through checkboxes, radio buttons and switches outlines the focused
control, even when its checked color matches the theme's focus color.
In beta 8, themed buttons and selected chips also have a
thin gap inside the focus ring. Move the pointer over a Neon Blue button and
press Tab to see where keyboard input will go, even when the hover and focus
colors match.
Press Space or Enter to activate the focused control on Windows, macOS or X11.
A form can reserve either key for its own shortcut by calling
`event.prevent_default()` in a capture handler for `key_down` or `key_up`.
Tab visits each radio group once. Shift+Tab
returns to its selected option. [Try the keyboard demo](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#choose-a-radio-option-with-the-arrow-keys).
In Studio **Settings**, press Space on a switch to see its track change color
as the thumb slides. Press it again mid-travel to reverse both smoothly. Your own
`Switch(..., animations=clock)` follows the theme’s motion duration and
reduced-motion setting. [Watch the native switch and try it in Python](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#animate-a-switch-thumb).

Tooltips display keyboard shortcuts on a second line and wrap longer hints
when their box has room. Hover over **Focus for help** in the component
gallery or Tab to it. Press Escape to hide the hint while keeping keyboard
focus and text selection. [See the tooltip and Python example](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#show-more-than-one-line-in-a-tooltip).
For image cards, set `image_position=Point(1, 0.5)` with `ImageFit.COVER`
to keep the right edge in view as the card narrows. Try the live crop slider
with `python examples/image_framing.py` from the 0.2 source checkout.
[Try the 0.2 Studio preview](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md).

In your own apps, Tab visits both ends of a `RangeSlider`. Arrow keys edit
the selected limit, and Shift+Tab goes back. A small arrow inside the
focus ring identifies the limit even where the handles meet. When both
handles meet, drag left to lower the minimum or right to raise the maximum.
You can grab the edge of a handle without changing its value. Clicking the
track beside it jumps to that position.
Both slider types include the exact maximum. With a 0–100 scale and a step
of 9, Right goes from 99 to 100 and Left returns to 99.
[Try the range controls](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#edit-a-range-with-the-keyboard).

**Preview a value.** Point at either end of a range to
highlight the handle that would move. Hover leaves the keyboard selection
alone. The small arrow in the focus ring still shows which limit the keys
control. While dragging, the highlight follows the handle you grabbed.

Pass a single-line formatter as `value_tip` to `Slider` or `RangeSlider`
to see the value above the handle. Try
[`python examples/range_progress_demo.py --tips --step 0.01`](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/range_progress_demo.py).

```python
from swirui import RangeSlider
from swirui.rendering import Rect

levels = RangeSlider(
    bounds=Rect(24, 36, 320, 66),
    minimum=-60, maximum=0, lower_value=-36, upper_value=-6, step=0.5,
    value_tip=lambda db: f"{db:g} dB",
)
```

The tip follows hover, dragging and keyboard adjustments. It uses the
theme's accent and text-on-accent colors. Controls at least 56 logical
pixels high and 32 wide reserve a 26-pixel row, keeping the track still
as the tip appears. Smaller controls keep their compact layout. Empty,
multiline and oversized readings stay hidden so a number never loses
its sign or unit. Set `value_tip = None` to reclaim the row.

**Design a theme palette.** Run
`python examples/chroma_mixer.py --wheel` or add `--lang pl` for Polish.
Choose a hue around the wheel, move inward for softer colors and adjust
brightness below. The smaller circles show matching colors. Click a
swatch to make it the active accent. Switch between HSV and RGB at any
time without losing the selection.

The folded satin preview uses the accent on its face and the first
companion color on its reverse. Drag **Twist** to change the fold, then
press **Turn** to see the light move. Add `--reduced-motion` to compare
poses instantly. Try your own colors and shape with
`python examples/chroma_mixer.py --wheel --accent 38D7FF --harmony split-complementary --twist .9`.

![Chroma showing violet and mint on a folded silk loop beside the HSV wheel](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/chroma-wheel.png)

```python
from swirui import ColorWheel, FUTURE_DARK
from swirui.rendering import Color, Rect

wheel = ColorWheel(
    bounds=Rect(24, 24, 320, 380), value=Color.from_hex("#A37BFF"),
    show_alpha=False, drag_preview=True, harmony="triadic",
)
accent, first, second = wheel.harmony_colors()
theme = FUTURE_DARK.with_accent(wheel.hex_value)
```

See [keyboard controls and five color harmonies](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#choose-colors-on-a-wheel).
Use [SilkLoop in your own window](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#light-a-folded-loop)
to follow an inherited theme or supply two colors. On Windows with the
matching wgpu extension, a loop uses one draw instance at the window's
pixel density and needs no image file.
You can translate a `SegmentedControl` in place by setting `labels` to
a sequence of the same length. Focus and selection stay put.

**Build a color mixer with vertical sliders.** Run
`python examples/chroma_mixer.py` or add `--lang pl` for Polish. Pick a
preset, then drag the red, green and blue handles. The preview uses the
same hex value you can pass to `FUTURE_DARK.with_accent("#A37BFF")`.

![Chroma showing a two-tone loop, three RGB faders and seven accent presets](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/chroma-mixer.png)

```python
from swirui import Slider
from swirui.rendering import LinearGradient, Rect

blue = Slider(
    bounds=Rect(24, 24, 72, 240), orientation="vertical",
    maximum=255, value=180, glass_thumb=True, accessible_name="Blue",
    fill_gradient=LinearGradient.from_srgb_hex("#30369C", "#77DDFF", angle=270),
    value_tip=lambda value: f"{value:g}",
)
```

Both `Slider` and `RangeSlider` default to `orientation="horizontal"`.
With `"vertical"`, the minimum sits at the bottom and the maximum at
the top. The value tip stays upright. Use a 270° gradient to run the
colors from bottom to top. Up increases the value and Down decreases it.
Tab visits each range handle. Changing orientation during a drag releases
the pointer and keeps the current values.

**Try glass handles.** Set `glass_thumb=True` on a `Slider`
or `RangeSlider`. The lens shows the theme accent or the color under that
handle on the full gradient. Changing either limit leaves the other handle's
color in place. Set `glass_thumb=False` to restore the default flat style.

Hold **Shift** while dragging either kind of handle to move at one tenth
speed. Release Shift to continue at normal speed from the same value.
Clicking the track still jumps directly to that point. The step size
determines which values you can select.

```python
from swirui import RangeSlider
from swirui.rendering import LinearGradient, Rect

interval = RangeSlider(
    bounds=Rect(24, 36, 360, 66), lower_value=20, upper_value=80, step=.1,
    glass_thumb=True, fill_gradient=LinearGradient.from_srgb_hex("#CC75FF", "#55E8FF"),
    thumb_names=("Start", "End"), value_tip=lambda value: f"{value:g}%",
)
```

Use `thumb_names` to label the two limits in the accessibility tree.
Try `python examples/range_progress_demo.py --tips --range-step 0.1 --lang pl`
for Polish labels and decimal commas. Omit `--lang pl` for English.

![The upper glass handle previews 80% while the lower handle retains keyboard focus](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/range-value-tip.png)

Give a `Slider` or `RangeSlider` a color scale with `fill_gradient`. When
someone narrows a selection from 20–80% to 40–60%, the color at 50% stays
the same. [See the running Python example](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#color-a-selected-range).

A magnetic button follows the pointer with a spring. Repeated mouse messages
at the same position let the motion finish smoothly. Try the glass preview
and switch its accent with a click. [Magnetic hover example](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#add-magnetic-hover-to-a-button).

**Aim a light with the mouse or keyboard.** Run
[`python examples/halo_lab.py`](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/halo_lab.py).
Drag the dot around the disk to turn the colored shadow. Choose **Glow**
or **Bloom**, then tune radius, intensity and offset. The preview scales
to fit the largest halo, so moving a slider keeps the disk still. Switch
between English and Polish with **EN / PL** or start in Polish with
`python examples/halo_lab.py --lang pl`.

![Halo Lab on Windows showing a violet glow and a coral shadow at 45 degrees](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/halo-lab.png)

**Make your own palette.** Select **Glow color** or **Shadow color**.
Drag in the color field or enter six HEX digits. Pick the other swatch to
edit both colors together. **Original** previews the pair you started
with. **Cancel** or Escape restores that pair. **Done** keeps both colors
in the selected preset for this session. **Reset** restores all presets
and the original lighting. Select **Python** to reuse your design in an app.
The generated code follows the dial even while the controls are hidden.

**Try the light on glass.** Choose **Show card** and move over the card
to see its reflection shift. Select **Rotate light 45°** to move the shadow.
**Save as…** writes a [theme with reusable lighting](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#card-lighting).
Open it in Focus to see how it works around a different shape. Both examples
accept a file path and `--lang pl`. Try the included Iris theme.

```sh
python examples/halo_lab.py examples/themes/halo.swirui-theme.json
python examples/aurora_focus.py examples/themes/halo.swirui-theme.json
```

![Halo Lab preview of Iris lighting on a glass card in Windows](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/halo-card.png)

**Fine-tune a color.** Hold Shift during a drag to move at one tenth
the normal speed. Press or release Shift without letting go of the handle.
The narrow swatch shows the color at the start of the drag. The wider
swatch and HEX code show the current color. Turn this on in your own app
with [`ColorPlane(drag_preview=True)`](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#pick-a-color).

Use [`ColorSwatch` with a stacked `ColorPlane`](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#edit-a-color-in-a-narrow-panel)
in your own editor. For a card with the default Iris lighting, start with
the following example.

```python
import swirui as ui
from swirui.rendering import Color, DropShadow, Glow, Point, Rect

rgb = Color.from_srgb_hex
card = ui.Card(
    bounds=Rect(200, 200, 248, 248), corner_radius=124,
    background=rgb("#07081A"), border_color=rgb("#C7C9FF"),
    shadow=DropShadow(color=rgb("#FF6379").with_alpha(.9),
                      offset=Point(22.63, 22.63), blur_radius=88.16, steps=24),
    glow=Glow(color=rgb("#7345FF").with_alpha(.9), blur_radius=152, spread=1, steps=32),
)
```

Set `card.glow` or `card.shadow` while the window is open. Assign `None`
to remove either effect. Use `show_shadow=False` to omit the default shadow
when creating a card. On the updated ordered wgpu path, a soft glow or
shadow uses one rectangle with a continuous fade. Bloom uses two. Older
native modules and scenes with affine transforms retain the sampled layers.

On compatible wgpu builds, dragging a dial or editing a color also skips
building the individual shadow layers, gradient bands and HSV tiles that
the GPU can draw directly. Inspecting `node.children` or walking the scene
with `scene.walk()` builds those portable layers on demand. To keep drag
handlers lightweight, read the control's value from its change event.

In Halo Lab, drag the color handle past a corner of the field and then
back in. Pointer capture stays active. Once the color and preview stop
changing, `ColorPlane` skips further scene rebuilds until the display
changes. You can still press Shift for fine adjustments outside the field.

The ordered wgpu renderer also draws separated labels and control
backgrounds in fewer passes. It keeps overlapping elements in paint order
and preserves the boundary where glass samples the scene behind it.

Use `ui.AngleDial(bounds=Rect(0, 0, 160, 160), value=45)` in your own app.
Its `changed` event reports `old_value` and `value` in whole degrees clockwise
from the right. Arrow keys move one degree and Page Up/Down move ten.
The dial wraps at 360°. Home and End jump to 0° and 359°.

**Design a gradient button.** Run
[`python examples/gradient_studio.py`](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/gradient_studio.py). Enter three
hex colors, move the middle stop and rotate the gradient. Drag **Gloss** to
see how the edges catch light. Press and hold Space on a focused button
to reverse the lighting. Choose **Python**
to get the code for your current design. **Edit** returns to the same settings.

![Gradient studio with editable hex colors and two live buttons over frosted glass](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/gradient-studio.png)

**Reopen a design and edit individual stops.** Run
[`python examples/gradient_lab.py`](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/gradient_lab.py).
Gradient Lab and the Focus timer start in English. Use **EN / PL** to
switch languages while editing or counting down. Add `--lang pl` to
either command to start in Polish.

Gradient Lab opens [Opal](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/themes/opal.swirui-theme.json), with four colors
over dark glass and a separate palette over light acrylic. Choose **Open
theme…** to load a Gradient Studio file. Click a color below the gradient
to select it without moving it, even when several stops share a pixel.
Drag the circle to change saturation and brightness together. The two strips set hue and
opacity. Choose **Angle and gloss** to adjust the lighting. **Undo** reverses
one whole drag, including a diagonal move across the color plane.
**Save as…** saves the complete package with its original default variant.

![Gradient Lab on Windows with Opal's saturation and brightness plane, hue and opacity strips and live preview](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/gradient-lab.png)

Use [`GradientEditor`](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#edit-a-gradient) in your own
window for 2–32 stops. Set `show_swatches=True` to add the same row of
colors to your editor. With keyboard focus on the rail, press Up or Down
to select a color, then Left or Right to move it. Hold Shift for fine steps.
For a standalone picker, add [`ColorPlane`](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#pick-a-color)
to any panel and listen for `color_changed`. The arrow keys move its circle.
Page Up and Page Down change the hue. Hold Shift with those keys for opacity.

**Use the design in another app.** In Gradient Studio, choose **Save theme…** to export dark
and light variants together. The current variant opens first. Try the
[saved Aurora design](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/themes/aurora-buttons.swirui-theme.json) with
`python examples/aurora_focus.py examples/themes/aurora-buttons.swirui-theme.json`.
Start the timer, then choose **Open theme…** to load your own file.
Edit and save it again in Studio, then choose **Refresh** in the timer.
The active duration and the Pause button pick up the new finish mid-session.

![A running focus timer with Aurora on its selected duration and pause button](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/gradient-theme-focus.png)

**Switch between your own themes.** Try [Chroma](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/themes/chroma.swirui-theme.json)
in beta 8. Choose **tide**, **ember**, **iris** or **pearl**
with the arrows next to the swatches. Edit one variant, save the package
and open it in Focus. You can change colors while the timer is running.

```sh
python examples/gradient_lab.py examples/themes/chroma.swirui-theme.json
python examples/aurora_focus.py examples/themes/chroma.swirui-theme.json
```

![Chroma in Gradient Lab with the tide variant selected and live swatches next to the name](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/chroma-gradient-lab.png)

Use [`ThemePicker`](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#switch-variants-in-your-app) for
up to 32 named variants. Left and Right step through them. Home and End
select the first and last. `ThemePackage.with_variant()` validates only
the edited theme during a color drag. Saving still checks the whole package.

In beta 8, open Focus with Chroma and switch from Pearl
to Tide. The timer keeps running as the ring changes color and the acrylic
light and grain fade into glass. Press an arrow key mid-transition to
change direction. Choose **EN** or **PL** in the footer, or start with
`--lang en` or `--lang pl`. For an embedded `FocusApp`, call
`enable_theme_motion()` to opt in. In your own app, use
[`ThemeController.override_theme`](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/system-appearance.md#preview-a-named-theme).

**Try Spectra in Focus.** Enable Gradient and switch between Frost and
Solar using the arrow keys. Watch the light move across the primary button
as its 18-stop icy gradient turns into a 19-stop sunset. Open the same file
in Gradient Lab to edit either look.

```console
python examples/aurora_focus.py examples/themes/spectra.swirui-theme.json
python examples/gradient_lab.py examples/themes/spectra.swirui-theme.json
```

For purely decorative shapes, [`theme.decorative_color("warning")`](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#decorative-colors)
keeps the original color blend while text contrast protection is active.

**Cut a sharp reflection into a button.** Open [Facet](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/themes/facet.swirui-theme.json)
in Gradient Lab. The third and fourth swatches sit almost on top of each
other at 20.2%. Pick either swatch to change just one side of the reflection.
Switch between Jade and Amber to see it lean in the opposite direction.

```console
python examples/gradient_lab.py examples/themes/facet.swirui-theme.json
python examples/aurora_focus.py examples/themes/facet.swirui-theme.json
```

![Facet in Gradient Lab with an amber glass card and sharp diagonal highlights on the buttons](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/facet-gradient-lab.png)

**Offer a language choice in your own app.** Connect [`SegmentedControl`
and `Translations`](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/languages.md) to update labels, validation messages
and accessible names together. The selector supports arrow keys, Home, End
and reduced motion. Each window can use its own language.

To style all primary buttons in a subtree, set `button_style` once.
This API and [theme package format 4](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#shared-button-styles)
are available in beta 8.

```python
from dataclasses import replace
from swirui import Button, ButtonStyle, Component, FUTURE_DARK
from swirui.rendering import Rect

aurora = ButtonStyle(("#53F1CD", "#61C8FF", "#BC95FF"),
                     offsets=(0, .45, 1), angle=18, gloss=.8)
root = Component(theme=replace(FUTURE_DARK, button_style=aurora))
root.add(Button("Continue", bounds=Rect(24, 24, 304, 58)))
```

For a single button, set the gradient and gloss directly.

```python
from swirui import Button
from swirui.rendering import LinearGradient, Rect

face = LinearGradient.from_srgb_hex(
    "#53F1CD", "#61C8FF", "#BC95FF", angle=18, offsets=(0, .45, 1),
)
button = Button("Continue", bounds=Rect(24, 24, 304, 58),
                text_align="center", font_size=20, corner_radius=14,
                fill_gradient=face, gloss=.8)
```

`from_srgb_hex` converts RRGGBB or RRGGBBAA swatches to linear light.
Omit `offsets` for even spacing. Angles run clockwise in the unit square
from left to right at 0° to top to bottom at 90°. Assign another gradient
to `button.fill_gradient` at runtime or set it to `None` to inherit the
theme's gradient, falling back to a solid face. Set `gloss=0` to turn off
inherited lighting, or `button.gloss = None` to follow the theme again.

Set `button.gloss` between `0` (flat, the default) and `1` (full reflection)
on a solid or gradient `Button` or `IconButton`. Light follows the rounded
edges, leaving the center clear for the label. The effect uses the ordered
wgpu renderer in beta 8. Older native modules, affine scenes and
gradients that need the portable path renderer keep their flat colors.

**Keep labels readable on two-tone buttons.** `Button`
and `IconButton` choose black or white using the part of an opaque gradient
behind the label. A bright edge can now frame white lettering on a dark
center. The color stays stable on focus, hover and press. An explicit
`foreground` wins. With translucent stops the usual text color applies.

Try `python examples/gradient_lab.py examples/themes/eclipse.swirui-theme.json`.
Switch between **EN** and **PL** to see how a longer label reaches farther
across the gradient. When the estimated contrast falls below 4.5, select
**Adjust** or **Popraw** to edit the active variant. **Undo** restores its
original colors. The [contrast guide](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md#button-label-contrast)
shows how to check a button or adjust a whole gradient in Python.

![Eclipse with a white label over the dark center of a violet and yellow button](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/gradient-eclipse.png)

Pass `animations=clock` with the window's `AnimationController` for smooth
gradient and reflection changes on hover and press. Reduced motion applies
the change immediately.
Explicit state colors such as `pressed_background` take precedence in that
state. A disabled button uses its solid disabled style.

Pass a `LinearGradient` to `ProgressBar(fill_gradient=...)`
to give the bar a fixed color scale. As the value rises, it reveals the
next color while each previous stop stays in place.
[See the gallery recording and Python example](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#give-a-progress-bar-a-color-scale).

`ProgressRing` also shows partial segments. At 99% you can still see a gap,
even on an eight-sided ring. The gap closes when the value reaches its maximum.
[See the native ring at 1% and 99%](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#show-the-last-percent-on-a-ring).

Use `ProgressRing(sweep_stops=scale.stops, ...)` to carry a slider or bar's
color scale clockwise around the ring. Dragging the slider reveals the same
violet, blue and mint in all three controls.
[Watch the example on Windows](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#share-a-color-scale-with-a-progress-ring).

**Try [Orbit](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/orbit.py).** Run `python examples/orbit.py`
with the matching native build, or add `--lang pl` for Polish. Drag the
handle around the ring or click the arc. Hold Shift while dragging the dial
or either horizontal slider for one tenth of the usual speed. The progress
slider and the dial share a color scale, so their handles match at every value.
Switch off **Smooth gradient** to see the color steps, or change **Track
opacity** to adjust the unfilled arc.

![Orbit showing a draggable gradient dial set to 78 percent with a matching color slider](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/orbit.png)

`RadialSlider` is a bounded input. Dragging clockwise past twelve stops at
the maximum, and reversing through twelve brings the value back down.
Use Tab to reach the dial, the arrows for one step, Page Up/Down for ten
and Home/End for the limits. As with `Slider`, the `changed` event includes
`old_value`, `value` and `input_event`. Programmatic changes may animate
when you provide an animation controller. Direct edits are immediate.

```python
from swirui import RadialSlider
from swirui.rendering import LinearGradient, Rect

scale = LinearGradient.from_srgb_hex("#88FFE3", "#4176FF", "#FF6FB1", "#88FFE3")
ring = RadialSlider(
    bounds=Rect(24, 24, 240, 240), value=78, step=.5, thickness=22,
    sweep_stops=scale.stops, track_opacity=.28, accessible_name="Volume",
)
ring.on("changed", lambda event: print(event.data["value"]))
```

With `smooth_sweep=True`, the new wgpu renderer samples colors by angle
from twelve o'clock. The `segments` setting still controls the shape.
Use the same first and last color for a seamless full turn. `RadialSlider`
defaults to smooth color. For a read-only indicator use `ProgressRing`,
which defaults to one color per segment. Older renderers, transformed paths and palettes
outside the supported 2–32 distinct GPU stop positions retain that look.
Set `ring.track_opacity` from `0` (invisible) to `1` (the theme's original
track opacity, also the default). Both settings can change at runtime.

**Try your own palette.** Run the [range demo](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/range_progress_demo.py)
with two to 32 hex colors (`RRGGBB` or `RRGGBBAA`). The demo spaces them evenly
across the slider, range, bar and ring. For unequal spacing, pass your own
`GradientStop` offsets to `LinearGradient`.

```sh
python examples/range_progress_demo.py --colors 260826 FF385F FFB530 --step 0.01
```

On Windows, the updated wgpu renderer smooths angled color boundaries on
buttons and on `Slider`, `RangeSlider` and `ProgressBar` tracks. A reflection
narrower than one pixel still contributes to its color. Dragging a handle
reveals more of the same gradient. This works with 2–32 stops and both
endpoints inside the unit square. Older renderers, affine scenes, axes
that are too short and stops that merge at GPU precision keep the portable
path rendering.

![Horizontal and diagonal gradients on three long Windows progress bars](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/gradient-tracks.png)

**Animated progress.** Give a bar and ring the same
`AnimationController` to animate both fills in one scene update per frame.
The value, `changed` event and accessibility information update immediately.
A new target starts from the visible fill. The theme sets the duration,
and reduced motion makes changes instant.

```python
import swirui as ui
from swirui.rendering import Rect

app = ui.App()
window = app.add_window(ui.Window(width=360, height=200))
clock = ui.AnimationController(app, window)
root = ui.Panel(bounds=Rect(0, 0, 360, 200), theme=ui.FUTURE_DARK)
bar = ui.ProgressBar(bounds=Rect(24, 28, 312, 8), animations=clock)
ring = ui.ProgressRing(bounds=Rect(24, 68, 96, 96), animations=clock)
percent = ui.Label(
    "0%", bounds=ring.bounds, font_size=20,
    text_align="center", vertical_align="center",
)
button = ui.Button("Toggle", bounds=Rect(164, 94, 172, 44))

def toggle(event):
    with ui.state_transaction():
        bar.value = ring.value = 0 if bar.value else 85
        percent.text = f"{ring.progress:.0%}"

button.on("click", toggle)
window.on("closed", lambda _: clock.dispose())
root.add(bar, ring, percent, button)
ui.mount(window, root)
app.run()
```

Use `bar.set_value(value, animate=False)` for continuous input such as a
drag. Without a controller, changes remain instant. Run
[`python examples/range_progress_demo.py --step 0.01`](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/range_progress_demo.py),
focus the top slider and press **Home** or **End**. Reverse direction mid-sweep,
drag the thumb, then try **Reduce motion**.

`Label` and `Text` can center a changing number inside a dial or line up a
column of values with `text_align="right"`. Horizontal choices are `auto`
(the default), `left`, `center` and `right`. Set `vertical_align` to `top`
(the default), `center` or `bottom` to position the line box. For a long
percentage, set `min_font_size` to fit the text before aligning it. Explicit
line breaks and text that still exceeds the available width keep the full
label box for wrapping and clipping.

![A centered 88.88% readout and a right-aligned interval on Windows](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/aligned-progress.png)

Disabled progress bars and rings keep showing how much work is complete.
Lock a slider and its selected interval stays visible. Enabling the controls
restores their color scale at the current value.
[Watch the Windows demo](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#keep-progress-visible-when-an-indicator-is-disabled).

![SwirUI Studio in dark appearance, captured without a cursor](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/studio-dark.png)

### Your signature, across the whole interface

In **Settings → Signature color**, try six swatches or enter your
own hex color. Accent, button states, focus and selection update together while
editing state and material choices stay intact. Compact settings scroll and
reveal keyboard-focused controls automatically.

Type an opaque hex color to preview
its fill and lettering on **Apply**. Press Enter to use it throughout Studio.
[Preview a signature color](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#preview-a-signature-color-before-applying-it).

![Studio live accent authoring, without a cursor](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/studio-appearance.png)

Use the same authoring API in your own applications:

```python
from dataclasses import replace
from swirui import NEON_BLUE, SurfaceStyle, ThemePackage

brand = replace(
    NEON_BLUE.with_accent("#7FE0BF"),
    control_radius=18,
    surface_style=SurfaceStyle(kind="glass", depth_layers=3, elevation=12),
)
# Assign to your existing root component: root.theme = brand
ThemePackage("My signature", {"night": brand}, "night").save("signature.json")
```

[Accent authoring](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/accent-authoring.md)
describes the generated roles and contrast boundaries. Studio keeps these settings
for the current session; use `ThemePackage` in your own code to save/share a theme.

### Focus timer with live themes

Run `python examples/aurora_focus.py` on Windows x64 with the native build
from PyPI. [Focus](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/aurora_focus.py) starts with the
[Laguna theme](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/themes/laguna.swirui-theme.json). Pick 5, 25 or 50
minutes and press **Start**. Switch on **Gradient** for a multicolor dial.
Its endpoints follow your theme accent and the colors stay in place as
time runs down. Tab and Space work on the controls.

![Focus timer showing 16 minutes and 34 seconds on Laguna glass](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/aurora-focus.png)

Use **Open theme…** to load your own JSON. After saving edits in Aurora,
press **Refresh** to reload the file without restarting the countdown or
losing your light or dark selection. If a file is incomplete, the previous
theme stays on screen. You can also pass the file on the command line.

```shell
python examples/aurora_focus.py "my theme.json"
python examples/aurora_focus.py --lang pl
```

The Windows renderer smooths both edges and the moving tip of a
`ProgressRing` in one GPU instance, including rings with `sweep_stops`.
Try `segments=128` for the dial above or `segments=8` for an octagon.
Focus uses smooth color and a dimmed track to distinguish the remaining time
even when the accent and the border have similar brightness. By default,
other rings sample colors at segment midpoints over a full turn.

### Aurora theme editor

Try [Studio światła](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/aurora_light_studio.py) with
`python examples/aurora_light_studio.py` on Windows x64. Compare three
lighting styles side by side. Turn on **Wspólny kolor** to compare them
with the same palette and illustration. Each card has its own glow slider.
Choose **Edytuj w Aurorze** to continue editing a copy in a separate
window. The original cards stay available for comparison. Moving a slider
updates just the active theme, without rebuilding both palettes and validating
a new package on every move.

![Three lighting styles in SwirUI on Windows](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/aurora-light-studio.png)

Choose **Otwórz motyw…** to try the three lights on your own JSON theme.
The illustration takes its color from the active accent. Adjust each slider,
switch between dark and light, then toggle **Pokaż oryginał** to compare
with the file. Turning it off restores your adjustments for each appearance.
**Galeria** brings back the built-in cards and their previous settings.

For imported themes, **Edytuj w Aurorze** applies the selected card's
border and glow to the **visible appearance only**. The other appearance
keeps its original settings. Open the editor while viewing the original
to skip the preset. The active appearance becomes the default for the copy.
You can save it to a new file from Aurora.

![Three previews using one custom accent and material](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/aurora-custom-light.png)

On Windows x64 with the native build installed, run
`python examples/aurora_theme_editor.py` to try the
[Polish-language editor](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/aurora_theme_editor.py).
Pick a swatch or enter a six-digit hex color. Switch between glass, acrylic
and solid finishes, then adjust the corner radius, depth and tint.
Move the pointer over the card to try parallax, or turn off **Animacje**
to keep the layers still.

Use **Tło** to try a material against the northern lights (**Zorza**),
sunrise on a lake (**Świt**) or fine ribbons of light (**Pryzmat**).
The ribbons make it easy to see how much detail comes through the glass.
The editor loads each extra background on first use and shares the texture
between windows. Every window keeps its own selection. **Świt** adjusts
the crop on wide and narrow screens to keep the sun in the frame.

![Aurora with a glass card at sunrise](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/aurora-theme-editor.png)

**Cofnij** and **Ponów** undo and redo design changes in the current
window. One drag, one preset or a reset each takes one step. Aurora
remembers up to 64 steps, including precise values for both appearances.
The name, unfinished HEX input and preview background stay in place.
Outside the text fields, use **Ctrl+Z** to undo and **Ctrl+Y** or
**Ctrl+Shift+Z** to redo. A new edit clears the redo history.

Open **Efekty 3D** to adjust tilt on both axes, spacing between layers,
shadow elevation, glow radius and background blur. Set **Głębia** above zero in
**Wygląd** to enable layer spacing. Glass and acrylic support
blur. **Mat** always looks opaque and remembers the previous translucent
tint for each appearance, even after saving and reopening the file.
Aurora fits each new window to the work area of the monitor it opens on.
If the primary monitor has less room, the editor can still use its preferred
1110 × 706 size on a larger display. On Windows the client area and GPU
surface use the window's actual display scale. Hiding and showing a window
preserves your manual resize.
Aurora and Studio światła now fit in a **600 × 280** logical client area.
For example, a 1280 × 680 work area at 200% scale leaves room for a
608 × 284 window and its frame. In short windows, the color swatches and
HEX field share one row, the sliders keep their full width and the studio
fades the glow behind its controls.

![Compact Studio światła on Windows](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/aurora-compact.png)

![Tilted lavender glass over the Pryzmat background](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/aurora-effects.png)

In **Światło**, try **Satyna** for a fine edge, **Łuna** for a soft halo
or **Neon** for a wide glow. Each preset sets the glow radius and strength
plus the border width and opacity in one update. Your material, color,
depth, reflection and acrylic grain stay intact. Selecting the active preset again
leaves both designs alone, even with separate editing switched off.
Adjust the sliders to customize the lighting.
Border width moves in quarter-pixel steps. With the current Windows
native build, the glass and acrylic border follows the rounded edge.
Changing its opacity leaves the translucent interior unchanged.
An **≈** beside an imported value means the handle shows the nearest
step. Aurora keeps the full precision of the original setting until you
edit it, even if both appearances put the handle at the same position.
Drag back to the starting tick before releasing to keep both original
values and your redo history. Screen readers get the same units and
approximation mark as the visible labels.
A solid finish can store zero blur. Switching it to glass or acrylic
uses 1 px when no positive blur was stored.

**Refleks** moves a soft highlight across the glass or acrylic as you tilt
the card. Try the [Laguna theme](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/themes/laguna.swirui-theme.json)
with the native build from this checkout.

```console
python examples/aurora_theme_editor.py examples/themes/laguna.swirui-theme.json
```

Choose **Światło** and press **Tło** twice for the view below. Adjust
**Refleks**, then move across the preview or change **Nachylenie Y** in
**Efekty 3D**. Tilt works even with zero depth layers. **Jasny wariant**
switches from dark glass to pale acrylic. **Mat** keeps the reflection
setting for when you switch back.

![Laguna glass with a directional reflection in Aurora on Windows](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/aurora-lighting.png)

In your own app, use `SurfaceStyle(kind="glass", reflection=0.75)` on a
`ThemeSurface`. See [pointer tracking and compatibility](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/custom-material-themes.md#directional-reflections)
for a working example. Reflection requires at least JSON format 3.
For format 2 readers, set **Refleks** to zero and remove any shared
button styles from every variant before saving a copy.

Use **Tab** and **Shift+Tab** to move between controls, **Space** to
apply a preset and the arrow keys to fine-tune a slider. Set the glow
radius above zero to enable its strength, or choose a preset. Choose
**Akryl** in **Wygląd** to adjust grain. SwirUI now draws wider glows
and shadows with up to 32 layers to soften visible bands.

Select **Zapisz motyw…** to save a JSON file with both appearances.
**Jasny wariant** chooses which one opens by default. Apply the saved
theme to a root component in your own app with
`root.theme = ThemePackage.load("aurora.json").default`.
Use a `ThemeSurface` for the card material and projected depth layers.
The preview backgrounds and history stay out of the theme file.
When your app uses `SurfaceInteraction`, updating the palette or material
during a hover keeps the animation on its original timeline. Changing
the motion duration or switching to reduced motion still takes effect
immediately.

**Otwórz…** opens an existing JSON theme in a separate window and leaves
your unfinished edits in place. If creating the new window, its GPU surface or
its interaction effects fails, Aurora keeps your existing draft and allows
you to retry. You can also
launch the editor with a file from the command line.

```console
python examples/aurora_theme_editor.py "my theme.json"
```

Turn on **Edytuj osobno** to design each appearance independently. For
example, give the dark card a glass finish and a violet glow, then switch
to **Jasny wariant** and try a solid card with motion turned off. Save both
in one file. Aurora automatically selects separate editing when you reopen
a pair with different material, shape, effect or motion settings.

Turn **Edytuj osobno** off to share subsequent adjustments. Changing the
corner radius updates both cards while leaving their other differences
intact. The color picker shares edits only while the two accents match.
If a file starts with two different accents, each stays independent.
**Przywróć** restores both designs and keeps the name you entered.

When you release **Animacje** with the pointer, SwirUI updates the switch,
the card and its pressed appearance together. Try the same action with
Space to compare the keyboard interaction. Hiding the window or losing
focus during a press cancels the gesture so a later release cannot
toggle the switch.

Aurora preserves custom palette roles when the accent stays unchanged,
along with fonts, author, version, description and any additional variants.
Both examples accept packages with styled `dark` and `light` variants,
one of them selected by default, opaque canvas and accent colors, and corner
radii up to 64 px. You can adjust tint from 0 to 100%, use up to eight depth
layers spaced 0–24 px apart and raise the shadow up to 64 px.
If a parent panel is hidden or disabled during a drag, both `Slider`
and `RangeSlider` release the pointer. Showing the panel again won't
resume the drag until you press again.
Use `ThemePackage.load(path)` directly for other package layouts.

To use the Windows file picker in your own app, call
`window.choose_open_file(extension="json")` on a running window.
It returns a path or `None` on cancellation. The app decides how to read it.

The [slider benchmark](https://github.com/Swir/Swirui/blob/v0.2.0b8/benchmarks/aurora_sliders.py) counts scene updates
and measures CPU time during a sweep across 100 tint values.

### Materials, depth and your own visual identity

Run [`python examples/silk_studio.py --accent 3CC9EE`](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/silk_studio.py)
from this checkout. Drag **Highlight position** or press **Sweep light**.
The color buttons and **Light theme** leave the highlight in place.

Turn on **Show lens** or start with `python examples/silk_studio.py --lens`.
Press **Sweep blur** to change the focus over two seconds. You can run both
sweeps together, reverse either by pressing its button again, or take over
one slider with the pointer or arrow keys. **Blur** moves in 0.1 increments
from 1 to 64 logical pixels. Switch **Acrylic** on and off to compare the
materials. Hiding the lens stops its sweep and retains the current radius.
**Reduce motion** finishes both sweeps and makes subsequent changes instant.

![Silk studio with an adjustable frosted glass lens over a blue satin fold](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/silk-studio.png)

In your app, set `ribbon.glint_position` to a number between 0 (upper edge)
and 1 (fold). The default is 0.27. This changes only the lighting on the front
face. The Windows wgpu renderer computes both faces and their smooth edges
per pixel. Older native builds and scenes with affine transforms keep the
portable path representation.

On Windows, `SurfaceStyle(kind="glass", blur_radius=28)`, acrylic and
whole-scene blur use the same wgpu filter. Broad blurs first combine adjacent
pixels at a lower resolution so thin details fade into one soft edge. The
renderer blends adjacent resolutions as the radius changes and reuses the
intermediate textures until the window is resized.

Open **Overview → Material library** and select Glass, Acrylic or Solid to try
that finish on the current project. Studio keeps your edits, accent and depth.
The folded ribbon takes its color from the active theme. The filled activity
chart uses bounded sample histories and supports selection and zoom.
In this checkout, the interactive cartesian charts zoom around the pointer.
One upward wheel notch zooms in by 25%. Smaller trackpad movements apply a fraction
of that step. Try it in `python examples/interactive_charts_demo.py`.

Both visuals are available in your own Python applications:

```python
from swirui import SilkRibbon, StreamingAreaChart, StreamingChartSeries, ChartPoint
from swirui.rendering import Rect

ribbon = SilkRibbon(bounds=Rect(20, 16, 480, 140))
ribbon.glint_position = 0.62
samples = StreamingChartSeries("load", "Load", [ChartPoint(0, "Start", 26)])
chart = StreamingAreaChart([samples], bounds=Rect(20, 172, 480, 220))
chart.append("load", ChartPoint(1, "Next", 41))
# Add ribbon and chart to your application's root panel.
```

Run `python examples/interactive_charts_demo.py` to try the interactive line
chart. Resize the window to change the plot area while keeping the selected
point and zoomed view.

For `CandlestickChart`, `set_points(...)` replaces the OHLC dataset and resets
selection and zoom when the data changes, just like replacing a cartesian series.
Passing identical points keeps the current interaction state.

The compact console leaves more room for your canvas. A centered material
preview keeps useful proportions at desktop and compact window sizes.

![SwirUI Studio material preview, captured without a cursor](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/studio-preview.png)

Adjust **Tint** and **Edge glow** in the preview to see the finish on the
current surface. Solid surfaces keep their opaque fill. On wide canvases the
three swatches show the accent at rest, on hover and when pressed.

Choose **Copy theme JSON** and paste the clipboard text into a UTF-8 file such
as `studio-theme.json`. The package contains both appearances, the current
material, depth, finish and motion preference. Apply it in your own program:

```python
from swirui import ThemePackage

package = ThemePackage.load("studio-theme.json")
root.theme = package.default  # root is your application's panel
# Switch appearance at runtime with root.theme = package.themes["light"].
```


Cards respond to hover, press and keyboard focus with animated shadow, accent
glow and a soft diagonal sheen; reduced-motion settings apply immediately.
Use `SurfaceInteraction` with your own `ThemeSurface` containers and authored
themes. The [material guide](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/custom-material-themes.md)
shows how to control glass, acrylic, depth and motion from Python.

In the 0.2 Studio preview, move the pointer across a card with depth layers.
The layers tilt toward the pointer while the field and button stay in place.
To give a card in your own app the same response, use
`SurfaceInteraction(animations, card, tilt_degrees=14)` after mounting it.
[See the native preview and Python example](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#tilt-a-material-with-the-pointer).

On Windows, moving the pointer onto the title bar lets the card settle and
dismisses hover-only tooltips. You can keep typing in the focused field.
[See the native gallery capture](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#leave-the-window-with-the-keyboard-selection-intact).

You can click and type in a field inside an `Expander`.
Arrow keys move the caret, and clicking the header folds the section.
[Try the editable section in the gallery](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#edit-a-field-inside-an-expander).

Calling `expander.collapse()` while editing inside
the section returns keyboard focus to its header and preserves the field's text
selection. Press Right to reopen the section, then Tab to return to its controls.
Replacing an open section's editor with `expander.set_content(new_editor)`
also returns focus to the header if the old editor had focus. Press Tab to
continue in the new editor.

In a development checkout, run `python examples/expander_accordion_demo.py` to
try a responsive accordion. Each description wraps to the window width and
the following headers move down to make room for it.

Fields in a `SplitView` follow the pointer as you resize the panes. Select
part of a filename and use the arrow keys to edit it. Focus the divider to
resize with the keyboard.
[Try the split-pane editor](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#edit-text-in-a-split-pane).

In the 0.2 checkout, run `python examples/appearance_gallery.py`, leave the
window idle, then switch between **Dark** and **Light**. The mint glass card
turns lilac. Its shadow deepens and its four backplates tilt and spread apart
while the field and button stay in place. You can use the same transition
between two glass styles in your own app.

### One workspace, two appearances

![SwirUI Studio in light appearance, captured without a cursor](https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/docs/screenshots/studio-light.png)

Charts, mini histories and decorative layers follow the active palette.
Switching themes retains chart selection, zoom and editing state; explicit
series colors remain yours. CPU/GPU and frame-budget values are **generated
demo data**, not device telemetry or a measured frame-rate claim.

These are actual Windows/wgpu client frames captured on AMD Radeon graphics,
without the OS cursor or window chrome. See the
[capture procedure](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/screenshots/README.md).

<img width="100%" src="https://raw.githubusercontent.com/Swir/Swir/main/assets/power-divider-v4.svg" alt="SWIR electric divider" />

## Project Status

<!-- SWIR-PYPI-PROGRESS:START -->
```text
SwirUI      [####################----------] 68.0%
Scope       12 / 12 layout groups verified
```
<!-- SWIR-PYPI-PROGRESS:END -->

> PyPI-safe text progress is the portable status view. The SVG below is an optional GitHub visual.

<img width="100%" src="https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/assets/readme/progress-card.svg" alt="SwirUI project progress: 68.0% — 0.5 Alpha Layout Engine complete; 12 of 12 layout groups verified">

**68% authoritative weighted project progress — 0.8 Beta Professional Widgets is complete at 13 / 13 groups; Media Engine is complete at 8 / 8 groups verified.**

- `0.1 Alpha — Foundation` ✅
- `0.2 Alpha — Native Window + First Renderer` ✅
- `0.3 Alpha — Visual Engine` ✅
- `0.4 Alpha — Core Widgets` ✅
- `0.5 Alpha — Layout Engine` ✅
- `0.6 Alpha — Reactive Runtime` ✅
- `0.7 Alpha — Animation Engine` ✅ `12 / 12`
- `0.8 Beta — Professional Widgets` ✅ `13 / 13`
- `Media Engine` ✅ `8 / 8`

The published 68% value preserves the verified weighting documented in `ROADMAP.md` through completed 0.5. Completed later milestone functionality is tracked by its canonical checklist until an explicit project-weighting extension is documented; later work is never double-counted or used to invent project progress.

**0.2.0b8 is the Windows desktop beta**, for building your own Python programs
with SwirUI controls, materials and custom themes. See the
[release page](https://github.com/Swir/Swirui/releases/tag/v0.2.0b8) for publication
status and qualification evidence.
Beta scope and release readiness are separate from full roadmap completion;
public APIs may still change before 1.0.

## Overview

SwirUI is being built as a complete Python desktop application framework rather than a visual skin over Tkinter, Qt or another widget toolkit. Python stays the public developer API while Rust, wgpu and PyO3 own performance-critical native rendering work.

The Windows renderer uses a persistent per-window wgpu context and retained SceneGraph. Linux/X11 and macOS/Cocoa already provide real native window and input backends. GPU presentation on Linux/macOS and Wayland support remain future work and are not claimed as complete.

The completed 0.5 layout layer provides content-aware intrinsic measurement, min/max constraints, responsive compact/desktop/ultrawide policies, adaptive navigation, dynamic typography, DPI-stable logical spacing and revision-aware layout caching. The completed 0.6 runtime adds computed state, async/persistent state, dynamic dependency tracking, batched transactions, reactive properties, bindings, observable collections, retained component lifecycle hooks and transaction-scoped minimal-update scheduling. The completed 0.7 animation layer adds elapsed-time tweens, analytical spring motion, inertial decay, serial/parallel composition, cancellation/chaining, hover/press/focus animation, blur/glow transitions, magnetic and particle effects, retained page/shared-element transitions, fade/slide/scale/rotate transforms, retained reveal/flip/morph transitions and window-scoped frame driving.

## Highlights

| Area | Current verified capability |
|---|---|
| Native windows | Direct Win32, X11 and Cocoa/AppKit backends without Tkinter, Qt or SDL |
| GPU renderer | Persistent Rust/wgpu renderer context on Windows with retained scene submission |
| Shapes | Anti-aliased rounded rectangles plus convex/concave `Path2D` geometry |
| Text | Persistent shaped Unicode text through glyphon/cosmic-text, including arbitrary-affine retained presentation through cached native rasters |
| Images | Content-addressed RGBA GPU cache with aliases, telemetry and safe lifetime management |
| Composition | Hierarchical clipping, cumulative opacity, exact affine convex clipping and painter-order retained composition |
| HiDPI | Logical-DIP public geometry with physical-pixel native/GPU conversion |
| Displays | Multi-monitor mapping, refresh discovery and 60/120/144+ Hz display-aware pacing |
| Visual Engine | Gradients, shadows, glow, bloom, depth, parallax, reflections and adaptive lighting |
| Materials | Native backdrop blur, `FrostedGlass` and `Acrylic` with deterministic grain |
| Post-processing | Persistent scene blur, affine RGBA color filters and validated custom WGSL effects |
| Custom shaders | Bounded Python `CustomShaderEffect` API, native Naga validation, persistent GPU pass and bounded pipeline reuse |
| Core widgets | Retained Text/Label, Button/IconButton, text inputs, toggles, Slider/RangeSlider, progress, surfaces, ScrollView, Accordion, SplitView, Modal/Dialog and Toast/Notification |
| Layout engine | Row/Column, Stack/Grid/Wrap, DockPanel/Flow/Overlay, ConstraintLayout, intrinsic sizing, min/max constraints and optimized retained reflow |
| Responsive UI | Logical-DIP breakpoints, compact/desktop/ultrawide variants, adaptive navigation and `DynamicTypography` |
| Reactive runtime | `State`, `ComputedState`, `AsyncState`, `PersistentState`, dependency tracking, transactions, bindings, observable collections and retained lifecycle hooks |
| Animation runtime | Elapsed-time `Tween`, analytical spring/decay, serial/parallel composition, interaction/effect/particle helpers, page/shared-element transitions, fade/slide/scale/rotate and retained reveal/flip/morph transitions |
| Performance | Adaptive visual-quality profiles plus retained effect/GPU caches and layout-preparation revision caching |
| Accessibility | Semantic roles/tree, keyboard focus routing, keyboard-only traversal, checked state, numeric value/range and dialog/alert semantics |

## Quick Start

### Windows desktop beta — 0.2.0b8

This beta targets **Windows x64 with 64-bit CPython 3.11–3.14**. Its native wheel
includes the Rust/wgpu core, so users do not need Rust or a repository checkout.
Install the pinned beta from PyPI in a fresh environment:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install --only-binary=:all: swirui==0.2.0b8
.venv\Scripts\python -m swirui doctor
.venv\Scripts\python -m swirui demo
.venv\Scripts\python -m swirui studio
```

The packaged gallery lets you switch dark/light appearance, glass/acrylic/solid
materials and perspective layers while preserving your edits. It resizes down
to an 800 × 600 logical client area. `python -m swirui demo --smoke-test` opens,
renders and closes the gallery, reporting the actual adapter/backend.

The explicit version selects this prerelease. On supported Windows/Python,
pip selects the native ABI3 wheel automatically. A compatible graphics driver
is still required; `doctor` checks installation and `demo --smoke-test` checks rendering.
The portable wheel supports Python models and tooling; it does not provide
equivalent GPU desktop rendering on Linux/macOS. See the
[beta scope and limitations](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/beta.md) before adopting this prerelease.

### Your first program

Save this as `my_app.py` and run `.venv\Scripts\python my_app.py`.
Your application owns its behavior; the controls inherit SwirUI's visual theme.

```python
from swirui import NEON_BLUE, App, Button, Input, Label, Panel, Window, mount
from swirui.rendering import Rect, WgpuRenderer

app = App("My first SwirUI app", renderer=WgpuRenderer())
window = Window(title="Made with SwirUI", width=640, height=400,
                min_width=640, min_height=400)
root = Panel(bounds=Rect(0, 0, 640, 400), theme=NEON_BLUE)
name = Input(bounds=Rect(32, 88, 320, 44), placeholder="Your name")
message = Label("Your idea. Your Python. Your style.", bounds=Rect(32, 32, 560, 32))
button = Button("Say hello", bounds=Rect(32, 156, 180, 44))
button.on("click", lambda _: setattr(message, "text", f"Hello, {name.value or 'world'}!"))
root.add(message, name, button)
window.on("resized", lambda _: setattr(root, "bounds", Rect(0, 0, window.width, window.height)))
mount(window, root)
app.add_window(window)
try:
    app.run()
finally:
    app.stop()
```

Choose another built-in preset, replace palette/font tokens, or distribute your
own JSON theme package. For glass, acrylic and decorative depth, see
[custom material themes](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/custom-material-themes.md).
These perspective layers are visual decoration, not a general-purpose 3D viewport.

### Customize the visual system

Core controls accept an explicit, immutable `Theme`. Share one theme across a
window or use independent themes for different windows. Semantic swatches keep
surfaces, text, focus rings and button states consistent; explicit widget color,
font and radius arguments still take precedence.

```python
from dataclasses import replace
from swirui import Button, ButtonVariant, Input, Palette, Theme
from swirui.rendering import Rect

theme = Theme(palette=replace(Palette(), accent="#82DEED"))
save = Button("Save changes", bounds=Rect(24, 80, 180, 44),
              theme=theme, variant=ButtonVariant.PRIMARY)
name = Input(bounds=Rect(24, 24, 280, 44), placeholder="Project name", theme=theme)
```

Supported controls include buttons, text inputs, labels, checkboxes, radio
buttons, switches, sliders, panels/cards, progress indicators, badges/chips,
tooltips, expanders, split panes, dialogs and notifications. Components inherit the nearest
ancestor theme unless they set their own `theme`. Assigning `None` restores
inheritance; `effective_theme` reports the resolved value. Explicit color, font
and radius overrides continue to win. Unthemed trees retain their legacy defaults.

```python
from swirui import FUTURE_DARK, FUTURE_LIGHT, Button, Panel
from swirui.rendering import Rect

root = Panel(bounds=Rect(0, 0, 600, 400), theme=FUTURE_DARK)
root.add(Button("Save", bounds=Rect(24, 24, 160, 44)))
root.theme = FUTURE_LIGHT
```

Runtime changes update the same controls in a single retained transaction;
text, selection, focus, values and editor undo history remain intact. Children
added or moved later resolve their new scope automatically. Custom components
can override `on_theme_changed(previous, current)`; widget subclasses should
call `super().on_theme_changed(...)` to retain built-in style bindings.
Custom appearances can be shared as versioned JSON `ThemePackage` files with
multiple variants, complete palettes and tokens. Load with `ThemePackage.load(path)`
and assign `root.theme = package.default` or `package.themes["day"]`. The
[theme-package guide](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-packages.md) covers authoring, validation and
atomic saves. Try Aurora with
`python examples/workbench_gallery.py --theme-package examples/themes/aurora.swirui-theme.json`.
`ThemeController(window)` follows the Windows application color preference and
supports explicit system/light/dark choices, custom theme pairs and an explicit
fallback on unsupported backends. It preserves local scopes and editing state;
see [system appearance](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/system-appearance.md) and run
`python examples/appearance_gallery.py` for a native preview.
Connect an `AnimationController` to opt into appearance transitions. Nine built-in
presets include Neon Blue, Neon Green, Matrix, Cyberpunk, OLED, Minimal and
Professional alongside Future Dark/Light. Try `python examples/theme_gallery.py`;
see [presets and motion](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/theme-presets.md) for reduced motion and interpolation
behavior. Linux/macOS synchronization remains unimplemented. Direct theme assignment
continues to apply immediately.

### Build your own appearance

Your application can define its own palette, typography, materials and depth.
`SurfaceStyle` adds glass/acrylic, shadow, accent glow and decorative perspective
layers; `ThemeSurface` inherits them while its child controls remain editable.

```python
from dataclasses import replace
from swirui import NEON_BLUE, SurfaceStyle, ThemePackage, ThemeSurface
from swirui.rendering import Rect

my_theme = replace(
    NEON_BLUE,
    palette=replace(NEON_BLUE.palette, accent="#85F5E3"),
    surface_style=SurfaceStyle(
        kind="glass", blur_radius=28, elevation=14,
        glow_radius=20, depth_layers=3, tilt_y=-12,
    ),
)
surface = ThemeSurface(bounds=Rect(40, 40, 420, 260), theme=my_theme)
ThemePackage("My appearance", {"main": my_theme}, "main").save("my-theme.json")
```

Try `python examples/custom_theme_gallery.py` or load
[Ocean Studio](https://github.com/Swir/Swirui/blob/v0.2.0b8/examples/themes/ocean-studio.swirui-theme.json).
In the development gallery, use the arrow keys in the material picker to compare
Glass, Acrylic and Solid. Toggle **Dark appearance** to see the same material in
daylight. The selected material and the name you enter stay in place down to 400 × 560.
Use **Save theme…** to export all three materials in the active palette. In your
app, apply the selected material with `panel.theme = ThemePackage.load(path).default`.
[Compare the dark and light previews](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/custom-material-themes.md#sharing-and-compatibility).
The [custom-material guide](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/custom-material-themes.md) covers local overrides,
portable sharing and rendering limits. Perspective layers provide a dimensional
UI treatment; a full 3D model viewport remains on the roadmap.

### Release preparation

The [release workflow](https://github.com/Swir/Swirui/blob/v0.2.0b8/.github/workflows/publish-pypi.yml) qualifies candidate
packages and publishes only for a matching GitHub Release after its checks pass.
It validates versions, tests the installed Windows native wheel, checks identical
Python sources across distributions and uses PyPI Trusted Publishing.
See [release instructions](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/releasing.md). The matching release page records actual qualification and publication
results. A passing candidate check alone is not a publication.

Notification colors use `accent`, `success`, `warning` and `error` palette roles.
An unauthored `GlassCard` material follows the inherited surface, border and
radius tokens; supplying or assigning a `FrostedGlass` material preserves that
explicit material across theme changes. Transparent scroll containers propagate
their scope without adding an opaque background. Advanced professional and media
widgets are not all theme-aware yet. `NavigationRail`/`Sidebar`, `Tabs`,
`ListView`/`TreeView` and the public layered `DataGrid` now follow runtime palettes,
fonts and radius tokens, with bounded keyboard-focus outlines. Theme changes
preserve active pages, hidden-page content, expansion, multi-selection, filters,
sorting, scrolling and cell-edit buffers. Explicit style overrides retain priority.
In beta 6, short tab captions share spare width with longer
ones as a window narrows. The focus outline and click area follow each visible
header. [Try the resizable palette notebook](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#keep-long-tab-captions-readable).
Tab headers handle arrows/Home/End only while the header owns keyboard focus;
page controls and nested tabs keep their own navigation keys.
Press Ctrl+Page Down or Ctrl+Page Up
from a page control to change tabs. When you return to a text field, its draft,
caret and selection are still there. [Try the palette notebook](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#switch-tabs-while-editing).
In beta 8, `Tabs.set_tabs()` can rename or reorder the
active tab during a text selection. Reuse its key and content component to
keep the drag and keyboard focus in place. Closing the active tab selects the
next available tab to its right, or the preceding one if no tab to its right is available.
`Toolbar`, `MenuBar`, `Ribbon`, `ContextMenu` and `CommandPalette` also inherit
runtime colors, fonts and radii, with focus outlines. Keyboard navigation reveals
overflow commands within bounded scene viewports; palette `max_visible_rows`
limits the result viewport, not searchable/navigable results. Only visible rows
(including partially clipped boundary rows) are compiled. Query text retains spaces
during typing. Each search word can match the command label or its shortcut,
in any order and regardless of case. Call `palette.set_items(commands)` to
refresh the results for the current query when your command library changes. Command navigation
respects child focus and prevented defaults. Wide popups show shortcuts in a
separate column. In narrow popups the shortcut sits below the command name if
the row has room for two lines. Short command strips place shortcuts beside labels.
Context menus and palettes support fractional wheel/trackpad motion, scrollbar
track clicks and captured thumb dragging. You can release the thumb outside the
popup to finish scrolling. `scroll_by(delta)` and `scroll_offset`
use logical pixels. Scrolling preserves the active command; keyboard navigation
reveals it again. Calling `menu.open_at(x, y)` also brings the active command
back into view. Reopening a hidden palette with `palette.visible = True`
reveals the selected result for the current query. In both command popups,
Up and Down select a result, Enter runs it and Escape closes the popup on
Windows, macOS (Cocoa) and Linux (X11). Unconsumed wheel motion can bubble
to enclosing scroll surfaces.
In beta 6, Page Down and Page Up move the highlight by a
page of results. Enter invokes the highlighted command. [Try paging through
a library of themes](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#page-through-a-theme-library).
The palette reuses the `Input` editing model: Left/Right, Shift selection,
Backspace/Delete, Ctrl+A/C/X/V, `caret_index`, `selected_text` and `select()` work
on the query. Home/End retain result navigation; Ctrl+Home/End moves to query
boundaries and Shift+Home/End extends selection. Clipboard failures emit
`clipboard_error` without losing selected text. Pasted line breaks/tabs become
word separators. Theme changes preserve query, caret, selection and scroll position.

After building and installing the native wheel from this checkout, run
`python examples/swirui_studio.py` for the native visual playground. Switch
between Future Dark and Future Light, change accent, card title, corner radius
and glass depth, or replay the finite animation.
`python examples/core_gallery.py` opens an interactive core-control gallery:
adjust progress, select a chip, collapse text input, resize a split pane, explore
status colors, focus a tooltip and open a dialog while switching modes. Both
examples are demonstrations, not the planned visual application editor.
Once keyboard focus enters a `Modal`/`Dialog`, Tab and Shift+Tab wrap through
available content instead of reaching controls behind it. The application still
chooses initial focus when opening and restores focus when dismissing; the gallery
demonstrates both steps. Controls that consume Tab themselves retain that behavior.
In beta 8, custom keyboard handlers can use `PlatformEvent.is_tab`
to recognize Tab across platforms, including when a Mac letter key shares its numeric code.
Mac text fields accept names such as `Clockwork` without moving the caret or
submitting mid-word. Return submits a single-line field and starts a new line in notes.

In beta 8, `window.can_focus(control)` checks whether a saved
control still belongs to the window and can receive keyboard focus.
Pointer coordinates inside modal content follow its dialog-local coordinate space,
including nested dialogs and pointer capture; the original logical window event
remains available as `event.data["window_event"]` on routed pointer events.
`python examples/workspace_gallery.py` demonstrates the professional controls with
a filterable/editable sample portfolio, 2,000 virtualized assets, a retained file
tree and synchronized sidebar/tab navigation. Ctrl+K opens a modal command palette
with page navigation, theme switching and asset bookmarks. Escape or Ctrl+K
returns to the previous control with its text selection.
When editing a project name, Ctrl+K keeps the cell draft while you use the palette.
Press Enter back in the grid to save the name or Escape to discard the draft.
Custom dialogs can use `window.focus_component(dialog, preserve_edit=True)` when
temporarily moving focus away from a DataGrid editor.
Enter on a page or asset bookmark moves focus to that destination so you can
continue with the arrow keys. Sample data stays local in memory.

In lists and expanded trees, Home and End select the first and last enabled rows.
In beta 8, type the start of a row's name to select it and bring
it into view. Repeat the first letter to cycle through matches. After a one-second
pause, typing starts a new search. Tree searches skip children of collapsed folders.
Page Up and Page Down skip disabled rows and stop at the nearest selectable edge.
In an open tree folder, Right selects the first enabled direct child. Left
collapses an open folder or moves to the nearest enabled parent.
Clicking a disabled folder's arrow preserves its expansion and the current selection.
Hold Shift in a multi-select list or tree to extend the selection.
When you refresh a list with `set_items()` or a tree with `set_nodes()`, selected
rows keep their stable keys across reordering. If a selected row disappears or
becomes disabled, `selection_changed` reports the remaining selection once.
In beta 8, scroll over the asset list or file tree with the mouse
wheel or trackpad to browse without changing the selection. Inside a `ScrollView`,
scrolling continues in the surrounding panel when you reach the first or last row.
Narrow lists can show an asset's name and type on two lines within the same row.
[See the compact list example](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#fit-asset-names-in-a-narrow-list).
This interactive showcase is not the future visual application editor.

In beta 8, Backspace corrections in `DataGrid`
and `Inspector` reach your application as clean text or a parsed number.
In the workspace table, a focus outline follows the active cell as you move
with the arrow keys. Select a project name and press F2 or Enter to edit it.
On read-only cells such as **Team**, both keys leave the active cell and row data
in place. With only a row selected, either key opens its first editable column.
You can scroll away from a draft and back to continue typing. Press Enter to save
it before clicking a header to sort or resize a column.
Saving one cell in a multi-row selection keeps the other selected rows, even
when sorting moves the edited row or a filter hides it.
Inside a `sort_changed` handler, `selected_rows` and `selected_indices` already
reflect the new sort order. The handler can read or change that selection.
Run `python examples/property_grid_demo.py` and click the **Opacity** value
(`0.86`), press Backspace, type `5`, then press Enter to commit `0.85`.
In `PropertyGrid` and `Inspector`, clicking an active value again keeps the draft.
When refreshing properties with `set_items()`, reuse their keys so unsaved text
follows its row through a reorder. A new backing value replaces that row's draft.

In a short `Sidebar` or `NavigationRail`, Home, End and the arrow keys bring
the selected page into view. Use the wheel or drag the scrollbar to browse
other pages while keeping the current page open. Click a row to switch pages.

`python examples/text_editing_gallery.py` opens Compose, an editable notes/code
showcase with an idea-completion popup and live light/dark appearance switching.
To try minimap scrolling in the source examples, paste a long file into
the Code pane. Grab the highlighted viewport to scroll from your current
line, or click elsewhere on the minimap to jump there. You can release over
Notes. The editor stays at the release position and keeps your text selection.
In beta 5, Page Up and Page Down move through multiline notes.
Hold Shift to select a passage by the page. [Try it in Compose](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#page-through-a-text-area).
You can also click straight into a prefilled note and replace a word on the
visible line. [Try the handoff form](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#edit-a-prefilled-note-on-the-first-click).
`CodeEditor` inherits its gutter, current-line, minimap and syntax colors; partial
`syntax_colors` overrides remain fixed while other token colors follow the theme.
Selected code uses the input foreground so syntax colors do not reduce selection
contrast. `Theme(monospace_family="Consolas")` changes editor typography independently
of the normal `font_family`; an explicit editor font still takes precedence.
`Autocomplete` inherits popup surfaces, selection colors, font and radius without
re-running its provider or changing its query, selected suggestion or input selection.
Static `items` have priority. If they fill `max_suggestions`, the field skips the
provider. Otherwise it reads provider results until the popup is full or it has
examined 1024 provider entries. A generator lets your app produce results on demand.
In beta 8, **Shift+Tab** returns to the previous
control and keeps your typed query. **Tab** or **Enter** accepts a highlighted
suggestion. Click a popup row to accept it with the mouse, or drag off the row
before releasing to keep your draft. When results change, the highlight follows
the same suggestion. If it disappears, **Tab** keeps your text and moves focus.
[Try it in Compose](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#keep-a-partial-autocomplete-query).

`FilePicker` and `FolderPicker`
inherit your application’s theme. Switching appearance keeps the current
directory, selected entry and scroll position. [Try both pickers in a light theme](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#theme-the-file-and-folder-pickers).

In beta 8, small trackpad movements scroll the file and folder
lists by a fraction of a row. In a surrounding `ScrollView`, continuing a gesture
past the list's edge scrolls the surrounding view by the remaining distance.

In beta 8, press **Backspace** in either picker
to go up one level with the folder you just left selected and in view.
[Try keyboard folder navigation](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#return-to-the-folder-you-just-left).

`python examples/picker_gallery.py` opens Details, a synchronized calendar/date/time
and color-picker showcase. All four controls inherit palettes, fonts, radius and
keyboard-focus styling. Explicit `font_family` values remain fixed across theme changes.
In beta 8, `Calendar` centers dates beneath their
weekday headings even in a 196-DIP sidebar. The header shortens long month names
and moves the year to a second line when space is tight.
[See the compact calendar in both appearances](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#fit-a-calendar-in-a-sidebar).
Short `DatePicker` and `TimePicker` controls can share a toolbar row. At 32 DIP
high, values and segment names sit side by side. [See the compact date and time fields](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#fit-date-and-time-in-a-toolbar).

In beta 8, the time picker starts at `10:30:58` with
five-minute and two-second steps. Tab to the time picker, press Right to
select seconds, then Up to reach `10:35:00`. Down returns to `10:30:58`.
ColorPicker values, HSV channels and HEX are encoded sRGB; preview and track shapes
convert to the renderer's linear RGB, preserving alpha. In beta 6,
you can choose a hue while the swatch is gray, then raise saturation to apply it.
[Try the neutral color controls](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#choose-a-hue-while-the-swatch-is-gray).
Short color pickers can also show the four channels in two columns, keeping
opacity within reach. [Try the compact ink inspector](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#edit-opacity-in-a-short-inspector).
On Windows, focus a picker and press Ctrl+V to apply an exact HEX value,
or Ctrl+C to copy the current color with its opacity. [Try a brand color](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#copy-and-paste-an-exact-accent-color).
In this checkout, macOS uses Command+V and Command+C. X11 uses Ctrl+V and Ctrl+C
with the clipboard provider supplied to the window. Use Up and Down to select a
channel, then Left and Right to adjust it before copying the color.

In beta 8, a short bar marks the channel that the
arrow keys adjust. Click a channel name or its numeric readout to select it
without changing the color. Its caption stays readable even when your accent matches the
picker surface. [See the active channel in Palette notebook](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/development-0.2.md#find-the-active-color-channel).
Checkerboards show transparency,
and grabbing a channel handle keeps its exact value until you move it. You can
drag outside the control and release there.

`python examples/workbench_gallery.py` combines a docked code editor, notes, inspector
and local command console. PropertyGrid/Inspector and DockWorkspace inherit normal
fonts and palettes; Terminal uses `monospace_family`. Theme switches retain unfinished
property edits, pane contents, command drafts and history. Terminal scrollback stores
ANSI foreground identities so old output can adapt to light/dark surfaces. Its 16
supported foreground codes can be overridden with `ansi_colors={31: Color(...)}`;
these colors use encoded sRGB, like text. DockWorkspace itself accepts Left/Right
and Home/End to activate panes when it has keyboard focus. The example interprets
only `help`, `status` and `clear` in Python and never executes shell commands.
In beta 8, click inside **Console**, type `status`
and press Enter to see the Workbench reply. Press ↑ to recall the command and ↓
to return to your unfinished input. [See the console after a command](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/screenshots/workbench-console-input.png).
When handling a typed character, Backspace or Delete in a terminal `changed` listener,
read `terminal.caret_index` for the new insertion position and `event.data["input_event"]`
for the key or text event that caused the edit.

The current native core preserves painter order between interleaved primitive
types in ordinary scenes, including glass boundaries. Older native wheels and
affine-transform scenes use the established renderer path. The diagnostic
native context's `read_scene_rgba()` returns the offscreen RGBA scene before final
whole-frame post-processing; it is not a desktop screenshot API.

### Text editing geometry (this checkout)

With the current native wgpu core, `Input`, `PasswordInput` and command queries
use the renderer's font discovery and cosmic-text shaping for caret positions,
selection spans and pointer placement. Long lines scroll in pixels inside a
content clip; the complete string is preserved so scrolling does not reshape
kerning or ligatures. Geometry is measured at the current physical font size
and converted back to logical coordinates. Password geometry receives only
mask characters. A control retains only its latest layout; color-only theme
changes and moving the caret do not trigger another shaping pass.

`TextArea` and `CodeEditor` also use shaped per-line carets, selection and clicks.
Each logical line stays intact inside the content clip; long lines scroll
horizontally to the caret instead of wrapping independently of editing geometry.
Up/Down and code-editor PageUp/PageDown preserve the desired visual column
across short lines. The multiline cache is bounded to 128 entries and 65,536
source characters, while document line indexing is reused until the value changes.
There is no soft-wrap editing mode yet.

The current native core accepts `SceneNode.text_spans` as ordered, disjoint
`(start, end, Color)` ranges using Python character indexes. Code highlighting
colors complete shaped lines instead of drawing additional copies of tokens;
GPU text, cached affine rasterization and effect copies preserve these colors.
At most 4096 spans per scene node and 512 visible editor spans per frame are used.
Older cores retain legacy editor overlays and reject explicitly supplied rich
text nodes. Run `python examples/text_editing_gallery.py` for editable notes and code.

On Windows with beta 8, typing a supplementary
Unicode character such as 🌍 inserts one Python character. In the Compose
example, insert 🌍 inside the title string, then use Ctrl+Z and Ctrl+Y to
undo and redo that edit. [See the native Windows capture](https://github.com/Swir/Swirui/blob/v0.2.0b8/docs/screenshots/compose-unicode-input.png).

Headless, portable and older native cores retain deterministic estimated widths.
This is not complete IME,
grapheme-aware keyboard navigation or bidirectional cursor-affinity support.
The native single-line geometry API bounds each request to 1 MiB of UTF-8,
a 1024-byte font-family name and a physical font size of at most 16384 pixels.

### Text clipboard (this checkout)

In `Input`, `PasswordInput`, `TextArea`, `Autocomplete` and `CodeEditor`,
use Ctrl+C, Ctrl+X and Ctrl+V on Windows or Command+C, Command+X and Command+V
on macOS. These shortcuts use the owning window's clipboard. Copy and cut are
disabled for password fields. Read-only controls permit copy, and a failed cut
leaves the text and selection intact. Paste respects maximum length, preserves
multiline indentation and participates in the code editor's undo history.

Applications can call `window.get_clipboard_text()` and
`window.set_clipboard_text(text)` directly. A missing native provider or a busy
clipboard raises `ClipboardError`; control shortcuts report a `clipboard_error`
event with `operation` and `error` instead of interrupting the UI loop.

For headless tests, supply `Window(clipboard=MemoryClipboard())` with
`MemoryClipboard` imported from `swirui`. Each instance stores text in memory.
On Linux, pass a clipboard provider to the window. The macOS integration test
exchanges text with AppKit on a private named pasteboard. The opt-in Windows
clipboard test uses `SWIRUI_TEST_CLIPBOARD=1` and replaces the clipboard contents
with known test text.

### Python development environment

```powershell
git clone https://github.com/Swir/Swirui.git
cd Swirui
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Run the native-window demo:

```powershell
python examples/native_window_demo.py
```

Try the retained widgets, layout engine, reactive runtime and animation foundation:

```powershell
python examples/core_widgets_demo.py
python examples/layout_row_column_demo.py
python examples/layout_advanced_demo.py
python examples/responsive_layout_demo.py
python examples/adaptive_navigation_demo.py
python examples/dynamic_typography_demo.py
python examples/reactive_runtime_demo.py
python examples/async_persistent_state_demo.py
python examples/component_lifecycle_demo.py
python examples/animation_timing_demo.py
python examples/physics_animation_demo.py
python examples/page_transition_demo.py
python examples/shared_element_transition_demo.py
python examples/transform_animation_demo.py
python examples/advanced_transform_animation_demo.py
python examples/rotate_transition_demo.py
```

### Windows GPU development

The verified wgpu presentation path currently targets Windows. Build the PyO3 extension into the active environment:

```powershell
python -m pip install maturin==1.15.0
cd native
maturin develop --release
cd ..
python examples/gpu_rectangles_demo.py
```

Try the custom-shader runtime after building the native extension:

```powershell
python examples/gpu_custom_shader_demo.py
```

## Requirements & Compatibility

| Area | Status |
|---|---|
| Python | 3.11, 3.12, 3.13 and 3.14 are tested in CI |
| Windows | Native Win32 backend + verified Rust/wgpu presentation path |
| Linux | Native X11 window/input backend verified under Xvfb |
| macOS | Native Cocoa/AppKit window/input backend with Retina logical geometry |
| Wayland | Planned |
| Linux/macOS GPU presentation | Planned; not yet claimed |
| Native GPU build | Stable Rust toolchain + Maturin + PyO3 ABI3 |

## Usage

### Foundation API

```python
from swirui import App, AppConfig, Component, State, Window

counter = State(0)
app = App(name="SwirUI Demo", config=AppConfig(target_fps=120))
window = Window(title="Future starts here", width=1100, height=720)
root = Component("dashboard")
window.set_root(root)
app.add_window(window)
counter.subscribe(lambda value: print("Counter:", value))
counter.set(1)
app.run()
```

On Windows, `window.minimized` tracks whether the native window is minimized.
SwirUI keeps its last logical size and pauses rendering that window until it is
restored. Other windows continue rendering. Subscribe with
`window.on("minimized_changed", callback)` and read `event.data["minimized"]`
in the callback. This API is available in beta 8.

When a window is restored, or shown again after `window.hide()`, its
`AnimationController` resumes from the last visible animation sample. The first
`frame_rendered` event after the pause has `frame_delta=None`. The next frame
reports the elapsed time since presentation resumed.

### Reactive runtime

```python
from swirui import State, computed, state_transaction

price = State(12.0)
quantity = State(2)
discount = State(0.0)
subtotal = computed(lambda: price.value * quantity.value)
total = computed(lambda: subtotal.value * (1.0 - discount.value))

total.subscribe(lambda value: print(f"Total: {value:.2f}"), immediate=True)
with state_transaction():
    price.set(15.0)
    quantity.set(3)
    discount.set(0.10)
```

Computed dependencies are discovered from reads performed by the computation. Nested transactions coalesce notifications and dependency-ordered computed recomputation at the outer boundary. `bind()` and `bind_bidirectional()` return disposable binding handles, observable collections publish immutable/defensive snapshots, `AsyncState` models asynchronous loading/error/value transitions and `PersistentState` provides schema-versioned atomic JSON persistence.

### Animation timing and physics

```python
from swirui import AnimationParallel, SpringAnimation, State, Tween, ease_in_out_cubic

position = State(0.0)
opacity = State(0.0)
intro = AnimationParallel(
    SpringAnimation(0.0, 320.0, position.set, stiffness=180.0, damping=22.0),
    Tween(0.0, 1.0, 0.35, opacity.set, easing=ease_in_out_cubic),
).start()

intro.advance(1.0 / 120.0)
```

Animation primitives consume elapsed seconds rather than frame counts. Spring and inertial-decay sampling use closed-form equations, so samples at the same elapsed time remain deterministic across different frame partitions. Completion, cancellation, serial chaining and parallel composition preserve unused frame time where applicable. Page, shared-element and retained transform transitions use the same frame clock while applying visual-only retained-scene movement/scaling/rotation, so authored layout geometry remains stable.

### Retained layout example

```python
from swirui import Button, CrossAxisAlignment, Insets, Row, Window, mount
from swirui.rendering import Rect

window = Window(title="Layout", width=720, height=360)
row = Row(
    bounds=Rect(0, 0, 1, 1),
    fill_viewport=True,
    padding=Insets.symmetric(horizontal=32, vertical=120),
    spacing=16,
    cross_alignment=CrossAxisAlignment.STRETCH,
)
row.add(
    Button("Primary", bounds=Rect(0, 0, 160, 48)).set_layout_grow(1),
    Button("Secondary", bounds=Rect(0, 0, 160, 48)).set_layout_grow(2),
)
mount(window, row)
```

Layout geometry remains in logical DIPs. The retained layout pass runs before child SceneGraph compilation, so arranged bounds are used by rendering and hit testing without recreating the native GPU context.

### Radial chart values

`PieChart` and `DonutChart` accept non-negative values with a finite, strictly
positive total, including very small positive measurements. If the sum would
overflow, scale the values to a smaller unit before creating or replacing the
series. An invalid replacement leaves the current series unchanged.

### Bounded custom WGSL effect

```python
from swirui.rendering import CustomShaderEffect, WgpuRenderer

source = """
fn swirui_effect(
    color: vec4<f32>,
    uv: vec2<f32>,
    params: vec4<f32>,
) -> vec4<f32> {
    let gain = 1.0 + params.x;
    return vec4<f32>(color.rgb * gain, color.a);
}
"""

effect = CustomShaderEffect(source, parameters=(0.15, 0.0, 0.0, 0.0))
renderer = WgpuRenderer(custom_shader=effect)
```

## GPU and Runtime Examples

From the examples folder’s parent directory, try a timeline with a custom accent. It inherits
the parent panel’s theme and keeps the selected event when you switch themes.

```shell
python examples/timeline_demo.py --orientation horizontal --theme light --accent "#087967"
```

For a compact vertical history with the time beside each event name, run
`python examples/timeline_demo.py --item-extent 36`.

```text
examples/reactive_runtime_demo.py
examples/async_persistent_state_demo.py
examples/component_lifecycle_demo.py
examples/animation_timing_demo.py
examples/physics_animation_demo.py
examples/page_transition_demo.py
examples/shared_element_transition_demo.py
examples/transform_animation_demo.py
examples/advanced_transform_animation_demo.py
examples/rotate_transition_demo.py
examples/core_widgets_demo.py
examples/core_toggles_demo.py
examples/range_progress_demo.py
examples/orbit.py
examples/chroma_mixer.py
examples/core_surfaces_demo.py
examples/core_scroll_view_demo.py
examples/expander_accordion_demo.py
examples/core_split_view_demo.py
examples/core_overlays_demo.py
examples/layout_row_column_demo.py
examples/layout_panels_demo.py
examples/layout_advanced_demo.py
examples/responsive_layout_demo.py
examples/adaptive_navigation_demo.py
examples/dynamic_typography_demo.py
examples/gpu_rectangles_demo.py
examples/gpu_text_demo.py
examples/gpu_image_demo.py
examples/gpu_paths_demo.py
examples/gpu_gradients_demo.py
examples/gpu_mesh_gradients_demo.py
examples/gpu_depth_demo.py
examples/gpu_reflections_demo.py
examples/gpu_dynamic_effects_demo.py
examples/gpu_bloom_demo.py
examples/gpu_noise_demo.py
examples/gpu_adaptive_lighting_demo.py
examples/gpu_scene_blur_demo.py
examples/gpu_backdrop_blur_demo.py
examples/gpu_glass_materials_demo.py
examples/gpu_color_filters_demo.py
examples/gpu_custom_shader_demo.py
examples/gpu_native_effect_frame_cache_demo.py
examples/adaptive_quality_demo.py
examples/high_refresh_demo.py
```

### Advanced chart data updates

With a single explicit domain endpoint, `ScatterChart` and `HeatmapChart`
require the automatic endpoint to form a non-inverted range. Construction or
`set_series(...)` / `set_cells(...)` raises `ValueError` for an inverted range;
a rejected replacement leaves the previous data intact. Two explicit endpoints
continue to allow values outside the configured range.

## Technology & Architecture

```text
Python Application API
        │
        ├── App / Window / Component / State / ComputedState
        ├── retained widgets + complete 0.5 layout API
        ├── responsive layout / adaptive navigation / dynamic typography
        ├── async/persistent state + bindings / observable collections
        ├── retained lifecycle + minimal-update scheduling
        ├── elapsed-time animation + retained page/shared-element/transform/rotate transitions
        ├── routed input + accessibility semantics
        └── runtime configuration + adaptive visual quality
        │
SwirUI Runtime
        │
        ├── reactive dependency tracking + batched transactions
        ├── intrinsic measure → arrange + min/max constraints
        ├── animation sequencing / parallel composition / frame controller
        ├── compact / desktop / ultrawide logical-DIP policies
        ├── revision-aware retained layout invalidation cache
        ├── Win32 / X11 / Cocoa native backends
        ├── logical DIP ↔ physical pixel boundary
        ├── retained RenderTree / SceneGraph
        └── display-aware frame scheduler
        │
Renderer Layer
        │
        ├── persistent Windows wgpu context
        ├── rectangles / paths / shaped text / images
        ├── exact affine geometry/image clipping + cached affine shaped-text rasters
        ├── blur / backdrop / glass / acrylic
        ├── gradients / depth / lighting / bloom / color filters
        ├── validated custom WGSL post-processing
        └── retained GPU/effect/pipeline caches
        │
Native Core
        │
        └── Rust 2024 + wgpu 30 + PyO3 ABI3
```

## Testing & Quality

Every significant runtime change is expected to preserve the existing quality gates:

- Ruff and strict Mypy
- pytest on Python 3.11–3.14
- deterministic weighted progress-SVG verification against `ROADMAP.md`
- retained-runtime performance budgets with JSON reports
- `cargo check` and `cargo test`
- Maturin / PyO3 native build
- real Linux/X11 and macOS/Cocoa native-window smoke tests
- real Win32 + wgpu smoke tests
- integrated 0.2 native renderer/runtime gate
- HiDPI, multi-monitor, presentation-policy, text, image, path, effects and cache coverage
- retained widget interaction, accessibility and real Win32 input/rendering coverage
- intrinsic measurement, responsive reflow, adaptive navigation, dynamic typography and DPI-aware spacing coverage
- reactive-runtime tests for dependencies, batching, computed chains, bindings, observable collections, async/persistent state, lifecycle and minimal-update scheduling
- animation tests for frame-partition-independent timing, analytical spring/decay, cancellation, serial/parallel composition, page/shared-element transitions and retained reveal/flip/morph/rotate transforms
- real Win32 + wgpu retained transition coverage with persistent per-window context reuse, including arbitrary-affine shaped text
- real custom-WGSL validation and persistent-runtime smoke coverage

SwirUI does not claim performance superiority over other frameworks without reproducible measurements.

## Roadmap

The authoritative plan and its single roadmap progress graphic are in **[ROADMAP.md](https://github.com/Swir/Swirui/blob/v0.2.0b8/ROADMAP.md)**.

**0.8 Beta — Professional Widgets is complete at 13 / 13 groups, and Media Engine is complete at 8 / 8 groups verified.** The Media Engine credit includes the merged Image/SVG/GIF, Lottie, VideoPlayer, AudioPlayer, CameraView, Microphone input, Waveform and Spectrum visualizer qualification chains. The project-wide weighted percentage intentionally remains 68% until the documented weighting model is explicitly extended. The named 0.8 roadmap milestone and the separately scoped `0.2.0b8` Windows desktop beta do not imply completion of the full roadmap. Markdown closeout remains tracked separately in PR #189.

## Releases

**SwirUI v0.2.0b8** is the Windows desktop beta. Each release is built and tested by GitHub Actions before PyPI Trusted Publishing. The payload contains a Windows x64 ABI3 native wheel, a portable Python wheel and a source archive. The release notes record actual qualification and publication results.

- PyPI: **[swirui 0.2.0b8](https://pypi.org/project/swirui/0.2.0b8/)**
- GitHub prerelease: **[v0.2.0b8](https://github.com/Swir/Swirui/releases/tag/v0.2.0b8)**
- Development history: **[CHANGELOG.md](https://github.com/Swir/Swirui/blob/v0.2.0b8/CHANGELOG.md)**
- Full roadmap: **[ROADMAP.md](https://github.com/Swir/Swirui/blob/v0.2.0b8/ROADMAP.md)**
- CI status: **[GitHub Actions](https://github.com/Swir/Swirui/actions)**

## Repository Structure

```text
Swirui/
├── .github/workflows/      # Python, Rust and native-platform CI
├── assets/                 # SwirUI icon, README artwork and generated progress SVGs
├── benchmarks/             # reproducible performance budgets
├── docs/                   # architecture documentation
├── examples/               # native/runtime/GPU examples
├── native/                 # Rust + wgpu + PyO3 core
├── src/swirui/             # public Python framework and renderer bridge
├── tests/                  # automated unit/integration/native smoke tests
├── tools/                  # deterministic repository maintenance generators/checks
├── CHANGELOG.md
├── CONTRIBUTING.md
├── ROADMAP.md
└── pyproject.toml
```

## 🔎 Search Keywords

`python desktop gui` • `python gpu ui` • `native python ui framework` • `python reactive ui` • `python async state` • `python persistent state` • `python animation framework` • `python spring animation` • `python physics animation` • `python retained widgets` • `python layout engine` • `python responsive layout` • `wgpu python renderer` • `rust pyo3 gui` • `win32 python gui` • `high refresh rate ui` • `hidpi desktop ui` • `gpu text rendering` • `custom wgsl effects` • `multi monitor python ui`

<img width="100%" src="https://raw.githubusercontent.com/Swir/Swir/main/assets/power-divider-v4.svg" alt="SWIR electric divider" />

<div align="center">

<img src="https://raw.githubusercontent.com/Swir/Swirui/v0.2.0b8/assets/swirui-icon.svg" width="76" alt="SwirUI icon">

### `BUILD • TEST • RENDER • EVOLVE`

⭐ **If SwirUI is useful or interesting, consider leaving a star.**

[**← SWIR profile**](https://github.com/Swir) · [**All projects →**](https://github.com/Swir?tab=repositories)

</div>
