# Studio in SwirUI 0.2 beta

Install the Windows beta with `python -m pip install --upgrade swirui==0.2.0b8`,
then run `python -m swirui studio`. The standalone scripts under `examples/`
are in the [matching source checkout](https://github.com/Swir/Swirui/tree/v0.2.0b8/examples).
In **Overview → Material library**, choose a
material, then select **Launch preview**.

The preview opens the same form in dark and light appearances. Both use the
themes exported by **Save theme…**, so you can inspect the finish, focus ring and
button states your app will inherit. Tab to a project name, type a new name
and press Enter or select **Apply name**. Both halves update together. Your
Studio project keeps its original name.

Leave the comparison open while you work in Studio. Changing the accent,
material, depth, tint, glow, corners or headline updates both panes together.
For example, choose **Rose** in **Settings → Signature color**, then move
**Corners** in the preview. Your sample text and its selection survive both
edits. Select **Launch preview** again when you want to restore the sample to
the current project name. Closing the comparison leaves Studio open.

![A rose satin ribbon folding behind dark and light glass cards with rounded corners](screenshots/studio-comparison.png)

The ribbon behind each card has two faces. A narrow highlight follows the
fold into a shaded reverse. To use it in your own window, add a `SilkRibbon`
to a themed panel before adding the controls you want in front. Changing the
panel's accent recolors the ribbon and reuses its existing geometry.

This 960 × 460 capture is a direct readback of the Windows wgpu frame on AMD
Radeon graphics with DX12. To reproduce it from the same checkout, run
`python tools/capture_studio.py --pane comparison --accent "#FF7ADE" --corner-radius 24 --output studio-comparison.png`.
The OS cursor is outside the captured frame.

Narrow the comparison to less than 640 logical pixels to see the first
appearance above the second. Both forms stay editable down to a 320 × 390
window. In a short pane the project field shares a row with **Apply name**.
Widen the window again to return to the side-by-side view. A field you
were editing keeps keyboard focus, its draft text and its selection.
The same layout works with saved packages opened by `preview-theme`.

![Mint glass cards in a 400 × 540 Windows preview, with the dark form above the light form](screenshots/studio-comparison-compact.png)

To reproduce this Windows/wgpu capture without a cursor, run
`python tools/capture_studio.py --pane comparison --comparison-size 400 540 --accent "#7FE0BF" --corner-radius 18 --output studio-comparison-compact.png`.

The **Apply name** buttons center their captions using the width of the shaped
text. You can use the same alignment for buttons in your app.

```python
from swirui import Button, IconButton
from swirui.rendering import Rect

save = Button("Save project", bounds=Rect(24, 20, 176, 44), text_align="center")
favorite = IconButton("★", bounds=Rect(212, 20, 44, 44), accessible_name="Favorite")
```

Set `save.text_align` to `"left"`, `"center"` or `"right"` to position the
caption inside the button's padding. The default `"auto"` on regular buttons
uses the renderer's paragraph alignment. Icon buttons default to `"center"`.

## Fit a calendar in a sidebar

In the development checkout after beta 7, a 196-DIP calendar gives each weekday
a 28-DIP column. Day numbers and weekday captions are centered using the active
font. Two-digit dates use the available column width as the panel narrows.
The header measures the month and year in that font. For example, September 2026
can shorten to **Sep 2026** and then to **Sep** above **2026**. Clicking the
title keeps the current month. Use the arrows at either side to browse.

```python
from datetime import date

from swirui import Calendar
from swirui.rendering import Rect

calendar = Calendar(bounds=Rect(12, 12, 196, 246), selected_date=date(2026, 10, 28))
```

Add the calendar to a themed panel to inherit its font and palette. Both calendars
below show Wednesday, October 28 selected in a native Windows/wgpu frame.

![October 2026 at 196 DIP in dark and light themes, with 28 centered under Wed](screenshots/compact-calendar.png)

## Fit date and time in a toolbar

In the development checkout, set the height of a `DatePicker` or `TimePicker`
below 48 DIP to place values and segment names on one line. As the width
decreases, names shorten to units such as **YR** or **MIN**. When only the
numbers fit, the accessibility tree still exposes each segment's full name.

```python
from datetime import date, time

from swirui import DatePicker, TimePicker
from swirui.rendering import Rect

day = DatePicker(bounds=Rect(32, 574, 214, 32), value=date(2026, 10, 16))
clock = TimePicker(bounds=Rect(254, 574, 214, 32), value=time(10, 30), show_seconds=True)
```

Click the upper half of a segment to increase it or the lower half to decrease
it. With keyboard focus, use Left and Right to choose the segment and Up and
Down to change it. The two rows below show the same fields in dark and light
appearance in the Details gallery on Windows.

![A 32-DIP toolbar with date and time fields in dark and light appearances](screenshots/compact-date-time.png)

## Theme the file and folder pickers

From the beta 7 source checkout, run `python examples/file_picker_demo.py`.
Select a file and a folder, then click **Light theme**. The header, selected
row and confirmation button take their colors from the new palette. Tab back
to either list to see the keyboard focus outline. Your selection and scroll
position stay in place. Folder and document icons distinguish directories
from files. The **Open** button uses the disabled palette while a directory
is selected in the file picker.

![The light file picker highlights theme.py, and the folder picker highlights rendering](screenshots/file-pickers-light.png)

Set one theme on the parent to style both controls. You can also pass a
`theme` to an individual picker. An explicit `font_family` stays in effect
when the surrounding theme changes.

```python
from swirui import FUTURE_DARK, FUTURE_LIGHT, FilePicker, FolderPicker, Panel
from swirui.rendering import Rect

root = Panel(bounds=Rect(0, 0, 960, 420), theme=FUTURE_DARK)
files = FilePicker(bounds=Rect(20, 20, 450, 380), directory=".")
folders = FolderPicker(bounds=Rect(490, 20, 450, 380), directory=".")
root.add(files, folders)
root.theme = FUTURE_LIGHT.with_accent("#126D58")
```

### Read long paths in a narrow picker

Narrow either pane of the file picker demo. Long names shorten in the middle
so the current directory, distinctive endings and file extensions stay visible
when they fit. Widen the pane to see the full names again. Pressing Enter on
a file returns the original `Path`. The accessibility tree also keeps the
full names.

![The two dark pickers show Approved palettes and distinguish Midnight.py from Sunrise.py in a 700-pixel window](screenshots/compact-picker-paths.png)

### Return to the folder you just left

In the development checkout after beta 7, run `python examples/file_picker_demo.py`.
Focus either list, select a folder and press **Enter** to open it. Press
**Backspace** to go up one level. The picker selects the folder you just left
and scrolls it into view. Press **Enter** to reopen it or use the arrow keys
to choose a neighboring folder. The same behavior applies to `navigate_parent()`
in your own app.

![The right picker has returned to Design library with Winter collection selected, while the left picker shows the files inside Winter collection](screenshots/picker-parent-selection.png)

## Preview a signature color before applying it

In beta 7, open **Settings → Signature color**
and type `#592B9E`. The **Apply** button turns violet and its caption turns
white. Hover the button to inspect the hover color. The active Settings tab
and the rest of Studio still show your current accent.

![A violet Apply button with white text beside the HEX field, while the active Settings tab keeps its cyan accent](screenshots/studio-accent-draft.png)

Press Enter in the field or click **Apply** to commit. You can also switch
between light and dark appearances while editing. Incomplete values and
translucent colors disable **Apply** until the field contains an opaque color.
**Reset** restores the current appearance's default accent.

To reproduce this Windows/wgpu capture, run
`python tools/capture_studio.py --pane settings --width 1152 --height 780 --draft-accent "#592B9E" --output studio-accent-draft.png`.

## Compare variants with long names

In beta 5, the saved-theme preview fits each
variant label to its pane. Narrow the window to stack the two appearances.
Keys with a common prefix keep their distinguishing ending when it fits.
The picker arrow stays visible. Widen the window to see the full keys again.

![A narrow Pressroom preview with midnight and daylight visible at the ends of the two variant buttons](screenshots/compact-variant-names.png)

The following Python snippet writes the package used in the preview.

```python
from swirui import FUTURE_DARK, FUTURE_LIGHT, ThemePackage

prefix = "pressroom-proof-production-coastal-"
themes = {
    prefix + "midnight": FUTURE_DARK.with_accent("#76DCC7"),
    prefix + "daylight": FUTURE_LIGHT.with_accent("#386350"),
    prefix + "copper": FUTURE_DARK.with_accent("#E2A37F"),
}
ThemePackage("Pressroom", themes, prefix + "midnight").save("pressroom.json")
```

Open the two variants from the folder containing the saved package.

```shell
python -m swirui preview-theme pressroom.json --variant pressroom-proof-production-coastal-midnight --variant pressroom-proof-production-coastal-daylight
```

At 360 × 500 logical pixels, click either variant button, type `copper` and
press Enter. The project-name draft stays in its pane. Searches and accessible
names use the full variant key.

Each result shows its saved accent color. With a larger library you can compare
finishes before choosing one. The active variant is marked **Current**.

![The native Pressroom picker shows six accent colors and fitted variant names in a 360-pixel-wide preview](screenshots/theme-variant-swatches.png)

### Page through a theme library

In beta 6, press Page Down or Page Up to move
the highlight by the number of whole rows in the results area. Type a query
to page through matching finishes. Enter applies the highlighted finish.
To try it with the nine built-in themes, save a package:

```python
from swirui import THEME_PRESETS, ThemePackage

ThemePackage("Appearance library", THEME_PRESETS, "future_dark").save("library.json")
```

Run `python -m swirui preview-theme library.json --variant future_dark`,
open the variant chooser and press Page Down. With six rows visible, the
highlight moves from `future_dark` to `oled`. Page Up takes you back.

![The Windows theme picker after Page Down, with oled highlighted and the current future_dark finish still visible above the dialog](screenshots/command-page-navigation.png)

Applications using `CommandPalette` or `ContextMenu` get the same keys.
Paging skips disabled commands and stops at either end of the list.

### Read commands in a narrow popup

The screenshots show the four commands from `examples/context_commands_demo.py`
in 140-DIP-wide popups with the default row heights. Each shortcut sits below
its command name. Widening the popup to 280 DIPs puts the shortcuts back in
a column on the right. For compact rows shorter than 34 DIPs, the name uses
the available line and the shortcut remains in the accessibility description.

| Context menu with the dark theme | Command palette with the light theme |
| --- | --- |
| ![Dark context menu with Ctrl+O below Open workspace](screenshots/compact-command-menu.png) | ![Light command palette with four command names and their shortcuts](screenshots/compact-command-palette.png) |

Run `python examples/context_commands_demo.py`. In either window, Escape
closes the popup and focuses its launcher. Enter reopens it. In the menu,
press End to select **Export image**. Scroll back to the first row, close the
menu and reopen it. **Export image** is visible again.

![A two-row context menu reopened with Export image selected beneath Toggle Grid](screenshots/command-menu-reopen.png)

A palette also reveals the active result when you show it again. In this
two-row view, typing `ctrl` matches all four shortcuts. After reopening,
Enter runs **Export image** and you can still edit the selected query text.

![Reopened palette showing the query ctrl and the highlighted Export image command](screenshots/command-palette-reopen.png)

## Keep long tab captions readable

Run `python examples/responsive_tabs.py` from the beta 6 source checkout.
At a window width of 372 logical pixels, **Accent color adjustments**
uses spare space beside **Brand** and **Notes**. Its full caption stays
visible at the original font size. Widen the window and the three headers
return to equal widths once every caption fits.

![A narrow native Palette notebook window shows the complete Accent color adjustments tab above its mint color picker](screenshots/responsive-tab-captions.png)

Open **Notes**, type a draft and return to the color editor by clicking its
left edge. Drag the hue control to change the notebook’s accent. Your note
is still there when you switch back. The same sizing applies to `Tabs` in
your own app. If every tab needs more room, captions can still be clipped.

### Switch tabs while editing

From the beta 7 source checkout, run `python examples/responsive_tabs.py`.
Open **Notes**, type a draft and select a word. Press **Ctrl+Page Up** to see
the accent color, then **Ctrl+Page Down** to return. Focus lands on the active
tab header. Press **Tab** to return to the note with its selection and caret
in place.

![The Notes tab in the Windows palette notebook shows “sidebar” still selected in a draft](screenshots/notebook-keyboard-tabs.png)

The same shortcuts work in your own `Tabs`. They wrap around at both ends,
skip disabled tabs and operate the innermost tab strip. Page Up and Page
Down on their own still page through a multiline field. A child control can
handle a shortcut itself by calling `event.prevent_default()`.

In the development checkout, try the same sequence with the keyboard in
**Accent color adjustments**. Press Tab from the header to focus the hue
control. Right increases the hue by one degree and Page Up increases it by
ten. Ctrl+Page Down opens **Notes** and preserves the edited accent.

In the development checkout, reuse a page's content component when updating
its `TabItem` with `tabs.set_tabs(...)`. Keeping the same key and component
lets your app rename or reorder the active tab while someone is editing or
dragging to select text. A new component under the same key replaces the page.
When you remove or disable the active tab, the next available tab to its right
becomes active. If none remain to its right, the preceding available tab takes
its place. The search follows the old tab order even if the update also moves
pages. If all previous pages are gone or disabled, the first enabled new tab
becomes active.

### Choose a hue while the swatch is gray

In beta 6, open the palette notebook and click
the **Saturation** track. Press Home to make the swatch gray. Press Up to focus
**Hue**, then Home and 24 presses of Page Up to reach 240°. The handle and
the saturation gradient show blue while the swatch stays `#DADADA`.

![A gray swatch with Hue at 240 degrees and a gray-to-blue Saturation track](screenshots/neutral-hue.png)

Press Down to return to **Saturation** and Page Up six times. At 60% the
accent becomes `#5757DA`, including the active tab underline. A black swatch
also remembers its saturation when you raise **Value** again.

![The same hue at 60 percent saturation, with the blue swatch and matching tab underline](screenshots/restored-saturation.png)

In an application, `color_changed` fires when the output RGBA color changes.
Assigning gray through `picker.value` or `picker.set_hex()` preserves the
chosen hue. Assigning black preserves both hue and saturation.

### Find the active color channel

From the development checkout after beta 7, run `python examples/responsive_tabs.py`
on Windows. Copy `#15171F`, click the HEX readout in **Accent color adjustments**
and press Ctrl+V. This sets the accent to the same color as the dark picker surface.
Press Down or click **Saturation** to select that channel. You can also click
its numeric readout. The swatch keeps its current color while the short bar
moves to the selected channel. Left and Right then adjust that channel.
Click the colored track to set its value directly. To fine-tune an existing
color, grab the handle and drag. Pressing and releasing on the handle without
moving leaves the exact HEX value intact.

![The dark Palette notebook with accent #15171F and a bright bar beside Saturation](screenshots/notebook-active-channel.png)

On an opaque picker surface, the active caption uses your accent when its
contrast ratio reaches 4.5:1. Otherwise it tries the theme's text color and
then black or white. Translucent picker surfaces use the theme's text color.
The swatch and HEX readout keep the exact color you chose.

### Edit opacity in a short inspector

Run `python examples/color_picker_demo.py` from the beta 6 source checkout.
Resize the window to 420 × 252 logical pixels. The picker puts
**Hue** and **Saturation** on the first row, **Value** and **Alpha** on the
second. Click halfway along **Alpha** to set opacity to 50%. The swatch shows
the checkerboard through the ink, and the HEX readout becomes `#CA795D80`.

![The native ink inspector shows all four color tracks and a translucent copper swatch at 50 percent opacity](screenshots/compact-color-inspector.png)

Make the window taller. The tracks return to one column, and **Alpha** keeps
keyboard focus within the picker. Press End to make the ink opaque. A
`ColorPicker` in your own panel uses the same layout when a single stack
is too tall and there is room for two tracks of at least 128 logical pixels
each. With `show_alpha=False`, the second row contains only **Value**.

### Copy and paste an exact accent color

On Windows, run `python examples/color_picker_demo.py` from the beta 6 source
checkout. Copy `#945CE0B3`, click the picker's HEX readout to give
it focus, and press Ctrl+V. The swatch turns violet at 70% opacity. Adjust
any channel and press Ctrl+C to copy the updated color into a theme or another app.

![The Windows ink inspector shows the pasted violet color, its full HEX value and the Alpha track at 70 percent](screenshots/paste-hex-color.png)

Paste accepts six RGB digits or eight RGBA digits, with an optional leading
`#` and surrounding whitespace. Six digits select full opacity. Pickers
configured with `show_alpha=False` use and copy only RGB. Other clipboard
text leaves the current color in place. A valid change goes through the
usual `color_changed` event.

## Fit asset names in a narrow list

In the development checkout after beta 7, a `ListItem` can show its secondary
text underneath its name when a panel gets narrow. Give the row enough height
for both lines. This 248-DIP panel uses the same row height as the Workspace
asset library.

```python
from swirui import ListItem, ListView
from swirui.rendering import Rect

assets = ListView(
    [ListItem("horizon-004", "Horizon — visual exploration 004", "Illustration")],
    bounds=Rect(0, 0, 248, 184),
    item_height=46,
)
```

![Four asset rows in the dark and light Workspace themes, with the names and their numbers above the asset types](screenshots/compact-asset-list.png)

Widen the panel to return to two columns. The rows keep their height, selection
and scroll position. In a row too short for two lines and too narrow for a
readable second column, the name gets the available width. The full secondary
text is still available in the accessibility description.

## Fit a heading to its panel

In Studio, enter **Pracownia Światła Północy** as the project name and
**Powierzchnie ze szkła i satyny** as the Inspector headline. Open **Launch
preview** and narrow the window to 680 × 460. Both appearances keep the full
headings on one line. Widen the preview and the type returns to its authored
size. Saved packages opened by `preview-theme` use the same fitting behavior.

![The dark and light previews show both complete Polish headings in two narrow panels](screenshots/comparison-fitted-titles.png)

At 320 × 390 the panes stack. The decorative ribbon begins below the project
name so its highlight leaves the letters readable in both appearances.

![The complete project name sits above the ribbon in each stacked appearance](screenshots/comparison-fitted-titles-stacked.png)

To use it in a Python app, set a minimum size on a label.

```python
from swirui import Label
from swirui.rendering import Rect

heading = Label("Pracownia Światła Północy", bounds=Rect(20, 20, 300, 48),
                font_size=31, min_font_size=16)
```

The label measures the full line with the window’s font and display scale.
It keeps the preferred size when it fits and tries smaller whole-DIP sizes
down to the minimum. If the text still exceeds the available space, ordinary
wrapping and clipping apply at the minimum. An explicit line break keeps the
authored size. The label text and accessible name stay intact.

To reproduce this cursor-free Windows/wgpu screenshot from the checkout, run
`python tools/capture_studio.py --pane comparison --comparison-size 680 460 --comparison-text "Pracownia Światła Północy" "Powierzchnie ze szkła i satyny" --accent "#86DCD4" --corner-radius 18 --output comparison-fitted-titles.png`.
Use `--comparison-size 320 390` for the stacked view.

## Compare disabled form colors

Select **Disable form** in one pane to see the disabled background and text
on the project field and **Apply name** button. The other pane stays editable.
You can check both panes to compare disabled colors across variants. From the
field, press Tab twice and then Space. Press Space again to resume editing.
Your draft stays in the field. The same checkbox works in Studio’s live
comparison and in `python -m swirui preview-theme`.

![Field notes in dark and light themes, with each form switching independently between enabled and disabled](screenshots/preview-disabled-forms.png)

Set the colors in your own theme when you author a package.

```python
from dataclasses import replace
from swirui import FUTURE_DARK

ink = replace(FUTURE_DARK, palette=replace(
    FUTURE_DARK.palette, disabled="#382F40", disabled_text="#CDB6CF"
))
```

Themed `Input`, `PasswordInput` and `TextArea` use `disabled_text` for both
entered text and placeholders while disabled. An explicit `foreground` or
`placeholder_color` on a field takes precedence for the text it controls.

### Check a box in both appearances

In beta 3, select **Disable form** in both
panes. The tick stays centered in the accent square and scales down when the
keyboard focus outline takes up part of the face. Press Space to clear it.

![Two checked boxes in the Studio comparison, with the light appearance showing the focus outline](screenshots/checkbox-checkmarks.png)

The marks use the theme’s `on_accent` color and are drawn as vector paths.
For a locked setting in your own app, set `checkbox.enabled = False`. Its
checkmark then uses `disabled_text` on the `disabled` surface. You can read
or update `checkbox.checked` while the control is locked.

### Compare locked settings

From the matching source checkout, run `python examples/core_toggles_demo.py`.
Choose **Ultra**, enable **Renderer telemetry**, then select **Lock settings**.
Switch to **Light appearance** while the settings are locked. The selected
radio dot, checkbox tick and switch thumb follow the new palette. Unlock
the controls to edit them again.

![Rendering preferences in dark and light appearances, showing a locked Ultra selection and a locked Balanced selection with high refresh off](screenshots/locked-toggle-palettes.png)

In your own app, set `radio.enabled = switch.enabled = False`. The radio dot
and the switch thumb use the theme’s `disabled_text` against `disabled`.
The thumb stays on the left for off and on the right for on. Updating
`checked` in code also updates the indicator while locked. The five frames
above come directly from the Windows/wgpu demo on AMD Radeon graphics.

### Choose a radio option with the arrow keys

In the same demo, press Tab to focus **Balanced**. Down selects **Ultra**
and moves the focus ring with the dot. Down again wraps to **Balanced**.
Up and Left go backward. Down and Right go forward.

On Linux/X11 with Num Lock off, the keypad arrows also select a quality
option. Turn Num Lock on and the same keys leave the selection in place.

When the group is inside a `ScrollView`, the arrow keys bring the selected
option into view. In the compact panel below, Down selects **Ultra** and
scrolls just far enough to show its full focus indicator. Up brings
**Balanced** back into view.

![Ultra selected in a short scrollable Render quality panel on Windows](screenshots/radio-arrow-scroll.png)

In beta 4, each group is one Tab stop.
Press Tab from either quality option to reach **Renderer telemetry**.
Shift+Tab returns to the checked option. If no available option is checked,
focus lands on the first available option and leaves the value unchanged.
The group occupies the position of its first available member in the form.
If a dialog is open, the same behavior applies within its focus boundary.

![Tab moves from the selected quality to telemetry, Shift+Tab returns to it, and Down changes the quality](screenshots/radio-keyboard.png)

In a Python form, add the radio buttons to the same parent with the same
`group` name. Arrows follow their child order and skip hidden, disabled and
non-focusable options. Listen for the existing `changed` event to apply the
selection. The recording shows the native Windows demo operated by keyboard.

### Wrap a setting label

From the beta 4 source checkout, run
`python examples/core_toggles_demo.py --detailed`. The checkbox, radio buttons
and switch wrap their captions next to the indicators. The Ultra option uses
an explicit line break. Click the second line of
**Record frame timings for performance reports** to change that setting.

![Rendering preferences with four two-line settings beside their indicators](screenshots/wrapped-toggle-labels.png)

Give the control room for each line. With the default 16-DIP font, two lines
need 40 DIPs of height. The text block stays vertically centered when it fits.
Widening the control lets the caption return to one centered line. You can
also insert a line break yourself.

```python
from swirui import Checkbox
from swirui.rendering import Rect

archive = Checkbox("Archive completed exports", bounds=Rect(20, 30, 184, 60))
archive.text = "Archive exports\nafter upload"
```

### Size settings rows to their captions

Run `python examples/responsive_export_settings.py` from the beta 4 source
checkout. Narrow the window and click the last line of the copyright option.
When you widen it again, the row shrinks and the checkbox keeps its focus and
selection. The controls below it move with the row.

![Export preferences in a 336-DIP window, with the copyright option checked and focused across three lines](screenshots/export-settings-compact.png)

[View the same form at 592 DIPs with its selection intact](screenshots/export-settings-wide.png).

In a managed layout, pass `auto_height=True` to a `Checkbox`, `RadioButton`
or `Switch`. The authored height is its preferred minimum. The available
space and layout constraints still apply. A fixed-size row remains the
default. Set `control.auto_height` to change the behavior at runtime.

```python
from swirui import Checkbox, Column, CrossAxisAlignment
from swirui.rendering import Rect

form = Column(bounds=Rect(20, 20, 220, 200), spacing=12,
              cross_alignment=CrossAxisAlignment.STRETCH)
form.add(Checkbox("Include copyright and contact information in the image metadata",
                  bounds=Rect(0, 0, 0, 30), auto_height=True))
```

## Add magnetic hover to a button

Run `python examples/magnetic_interaction_demo.py`. Move along the edges of
the button and watch it follow your pointer. Click **Use mint** to change
the accent on the button, glass and ribbon together. Moving onto the glass
lets the button spring back into place.

![An iris button follows the pointer to the right, switches to mint, follows left and returns to center](screenshots/magnetic-hover.png)

Attach the effect to a mounted button in your own window.

```python
from swirui import AnimationController, MagneticInteraction, MagneticInteractionSpec

motion = AnimationController(app, window)
hover = MagneticInteraction(motion, button, spec=MagneticInteractionSpec(max_offset=14))
try:
    app.run()
finally:
    hover.dispose()
    motion.dispose()
```

`max_offset` sets the pull in logical pixels. The button keeps its layout
space while its visible face and hit area travel together. Repeated mouse
events at the same spot follow the same motion as a single event. Moving to
a new spot starts the next spring at the button’s current position.

## Frame images in your own app

Run `python examples/image_framing.py` from the checkout. The left pane shows
the whole source image. Drag **Horizontal position** under the square crop
or focus the slider and use the arrow keys to pan across the same source.

![The source contains both Studio appearances. The square crop displays the right-hand light appearance.](screenshots/image-position.png)

After registering a decoded image with your renderer, choose which edge a
card keeps when its aspect ratio changes.

```python
from swirui.rendering import Point, Rect
from swirui.widgets import Image, ImageFit

asset.register_frame(renderer, "cover")
cover = Image("cover", pixel_width=asset.width, pixel_height=asset.height,
              bounds=Rect(0, 0, 256, 256), fit=ImageFit.COVER,
              image_position=Point(1, 0.5))
root.add(cover)
cover.image_position = Point(0.25, 0.5)
```

The two coordinates run from 0 (left or top) to 1 (right or bottom).
Both default to 0.5. With `COVER` they control the crop. With `CONTAIN`
they position the whole image within the spare space. `NONE` aligns the
image at its intrinsic size and `FILL` spans the entire frame. Changing the
position reuses the existing GPU texture. The same property works on
`CameraView`, `VideoPlayer` and `Lottie`.

## Shape your controls

The **Corners** slider below the preview sets the radius of themed buttons,
inputs and material cards in logical pixels. Drag from 0 for square corners
to 24 for a rounded finish. Keep the mouse button down and move above or
below the track. Moving horizontally still adjusts the corners. On Windows
you can drag beyond the window edge and release there. Your app's `Slider`
and `RangeSlider` use the same gesture. Grab either edge of a handle and its
value stays put until you move it. Click the track beside the handle to
jump directly to a value. A range drag keeps the handle you started with,
even when you move across the other handle.

With keyboard focus on the slider, the arrow keys
change the value by one. Home and End jump to the two extremes.

In the Inspector, set **Depth layers** to 6 to see the stack behind the card.
Click the value beside **Tilt X (°)**, press Delete to clear it, type `-24`
and press Enter. Set **Tilt Y (°)** to `32` the same way. X tilts the top
and bottom edges and Y tilts the sides. Each accepts whole degrees from
−35 to 35. The form stays in place while both appearances update.

![Glass preview with six rounded layers tilted behind the card and both Inspector angles visible](screenshots/studio-tilt.png)

To reproduce this cursor-free Windows/wgpu frame, run
`python tools/capture_studio.py --pane preview --width 1440 --height 900 --accent "#67DCCA" --corner-radius 18 --depth-layers 6 --layer-tilt -24 32 --output studio-tilt.png`.

**Save theme…** writes both angles to `surface_style.tilt_x` and
`surface_style.tilt_y` in each variant. A `ThemeSurface` in your Python app
uses those angles and the theme's corner radius when it draws the layers.
Set **Depth layers** to 0 to hide the stack and raise it again to reuse the
same angles.

Both exported appearances carry the same `control_radius`. In your app,
assign `ThemePackage.load("studio-theme.json").default` to the root panel's
`theme` after saving the JSON from Studio. Controls with a locally specified
radius keep their own shape.

Tab to **Enable motion** in the preview. A thin outline follows the switch
and a line in the theme's canvas color separates it from the track. This
keeps focus visible when the switch is already on. Your app's `Checkbox`,
`RadioButton` and `Switch` inherit the same treatment from their theme.
Press Space to activate the focused control, then Tab to move on.

![Mint glass card with the corner radius set to 24 and keyboard focus on the checked Enable motion switch](screenshots/studio-corners.png)

To reproduce this cursor-free native capture, run
`python tools/capture_studio.py --pane preview --width 1440 --height 900 --accent "#7FE0BF" --corner-radius 24 --focus-motion --output studio-corners.png`.

### Tilt a material with the pointer

In Studio, choose **Glass**, set **Depth layers** to 6 in the Inspector and
leave **Enable motion** on. Move the pointer from the top left to the bottom
right of the card. Watch the layers below the bottom edge and along the right
side. The diagonal highlight follows the rounded face. You can keep typing in
the project field as the layers move.

![Six mint glass layers tilt as the pointer crosses the Studio form, with the project field focused](screenshots/studio-pointer-tilt.png)

These 24 cursor-free frames show a crop of the native Studio preview on
Windows with AMD Radeon graphics and DX12. In your own app, bind the effect
after mounting a card whose material has depth layers.

```python
from swirui import AnimationController, SurfaceInteraction

animations = AnimationController(app, window)
interaction = SurfaceInteraction(animations, card, tilt_degrees=14)
```

`tilt_degrees` accepts 0 to 35 and defaults to 0. The center of the card uses
the angles in its `SurfaceStyle`. Moving toward an edge adds tilt along that
axis, up to a total of 35 degrees in either direction. Leaving the card brings
the layers back to their authored angles. Keyboard focus still highlights
the card, and a theme with `reduced_motion=True` keeps the layers at rest.

### Leave the window with the keyboard selection intact

Run `python examples/core_gallery.py` on Windows. Select a word in the text
field, then hover over **Focus for help**. The tooltip describes **Open dialog**
and shows the Escape shortcut on its second line. Move the pointer onto the
title bar or press Escape. The hint closes and the word stays selected.
Leave the button and hover over it again to bring the hint back.

![The hint appears on hover in dark and light themes. In the final two frames Escape hides it while Focus for help keeps its keyboard outline.](screenshots/gallery-pointer-exit.png)

The six frames are cursor-free crops of the Windows DX12 render target.
In your own window, the hovered control receives `pointer_leave`. Use
`window.on("pointer_exit", callback)` to react when the pointer leaves the
client area. The exit event carries no coordinates. A control with pointer
capture continues receiving drag events through button release.

If a layout change moves the hovered control away from the pointer or
another control covers it, the original control receives `pointer_leave`
even when the mouse stays still. Its keyboard focus is preserved.

In `examples/interaction_animation_demo.py`, hold the left mouse button
to see the pressed opacity. A right or middle click keeps the hover
appearance. If the left button is held, its pressed appearance lasts
until the left button is released or the pointer leaves the control.
To try the same effect from the keyboard, move the pointer away from
the button, press Tab to focus it, then hold Space or Enter. The button
uses its configured `pressed_opacity` while held. Releasing the key
activates the button once and restores its focused appearance.
To cancel that press, hold Ctrl, Alt or Meta while releasing the same
activation key. Focus stays on the control, ready for the next action.
While Space or Enter is held, you can move the mouse off the control
or click it with the left button. Releasing the key performs the
action once while the control has focus.

In the development checkout, open `python examples/responsive_export_settings.py`
and Tab to the copyright option. On macOS or X11, Space, Return and keypad Enter
change the focused option on release. On a US Mac keyboard, pressing W or U
leaves the setting untouched.

### Show more than one line in a tooltip

Give the tooltip a box tall enough for your hint. Insert a line break before
a keyboard shortcut, or let the renderer wrap the sentence at the available
width. A short hint stays vertically centered. Hovering over the target or
tabbing to it opens the same tooltip.

```python
from swirui import Input, Panel, Tooltip
from swirui.rendering import Rect

panel = Panel(bounds=Rect(0, 0, 360, 160))
name = Input("Field notes", bounds=Rect(20, 16, 280, 40), accessible_name="Project name")
help_text = Tooltip("Enter a project name.\nPress Ctrl+A to select the whole name.",
                    target=name, bounds=Rect(20, 64, 280, 64))
panel.add(name, help_text)
```

The text uses the tooltip’s font, display scale and horizontal padding.
When the box can hold two lines, the vertical padding contracts if needed
to show both. Longer hints use the available height and clip at the boundary.

### Dismiss a hint with Escape

Tab to **Focus for help**, then press Escape. The hint disappears and the
button keeps its focus outline. Tab moves on to **Open dialog**. Shift+Tab
returns to **Focus for help** and shows its hint again.

A plain Escape dismisses visible tooltips in the current window, including
a hover hint while you are editing another field. Inside a modal dialog,
one press hides its hint. Release Escape and press it again to dismiss the
dialog if it supports that shortcut. Holding the key keeps the dialog open.

## Edit a field inside an expander

Run `python examples/core_gallery.py` and click the text field under
**Workspace details**. Press End and type ` and drafts`, including the space.
Left and Right move the caret while the section stays open. Click the header
to collapse it, then press Right on that header to see your edited text again.

![A focused field is edited, collapsed and reopened with its text intact on Windows](screenshots/gallery-expander-input.png)

In your app, use an `Input`, a button or another `Expander` as section
content. Space activates a focused button. When the header itself has focus,
Space or Enter toggles the section, Left collapses it, and Right opens it.

## Edit text in a split pane

Run `python examples/core_split_view_demo.py`. In the right pane, drag
across `main` in `main.py` and type `draft`. Left and Right now move the
caret within `draft.py`. Click the divider, press Right three times to widen
the project pane, then select `draft` at its new position.

You can also drag the divider, move below the panes and release there. The
final horizontal pointer position sets the pane width, within the configured
limits. In a vertical split, the release height sets the pane height.

![The filename changes from main.py to draft.py, then the divider moves and the new filename stem is selected](screenshots/split-pane-editor.png)

With the divider focused, Home sets the first pane to its minimum size
and End sets it to its maximum (20% and 75% in this example). For panes
stacked vertically, use Up and Down to move the divider one step.
[View the project pane at 75% on Windows.](screenshots/split-divider-end.png)

If the split is wider or taller than its scroll panel, tabbing to the
divider brings it into view. The panel follows the divider as you resize
with the keyboard. Pressing End again at the maximum keeps the view steady.
[See the focused divider in a 520-DIP-wide panel.](screenshots/split-scroll-focus.png)

Place controls relative to the top-left corner of their pane. A nested
`SplitView` uses the same convention. A control that captures the pointer
continues to receive positions relative to its own pane when the pointer
crosses the divider. In a routed handler, `event.data["window_event"]`
still gives you the original logical window coordinates.

## Edit a range with the keyboard

Run `python examples/range_progress_demo.py` and press Tab to focus the
progress slider. Press Tab again for the lower limit of **Allowed range** and
once more for the upper limit. Press Left to move the upper limit from 80%
to 75%. Tab continues to the next control, and Shift+Tab retraces the stops.
The same sequence works inside a modal dialog.

For a larger adjustment, Page Up and Page Down move the focused handle by
ten steps. In the default example, Page Up takes the progress slider from
42% to 52%. The bar and ring follow the new value.

![The range from 20 to 75 percent with keyboard focus on the upper handle](screenshots/range-keyboard.png)

In a narrow scroll panel, Tab and Shift+Tab bring the selected handle into
view. The panel also follows the handle when you change its value with the
keyboard. Here the range from the example is inside a 285 DIP panel. Tabbing
to the upper limit reveals its focus ring and keeps the range at 20–80%.

![Upper handle at 80 percent, fully visible at the right edge of a narrow scroll panel](screenshots/range-thumb-scroll.png)

The arrow inside the focused handle points left for the lower limit and right
for the upper limit, including when both have the same value. Changing focus
preserves both numbers. The `changed` event fires when a value changes.
In the accessibility tree, each limit exposes its current value, allowed bounds
and focus state.

### Reach the last value on a stepped slider

Run `python examples/range_progress_demo.py --step 9`. Press Tab to focus the
progress slider, then End to reach 100%. Press Left twice to visit 99% and
90%. Press Right twice to walk back to 100%. Page Up and Page Down move ten
stops at a time, so Page Down from 100% lands on 18%.

![Keyboard input moves the slider from 90% to 99%, then 100%, and back to 99%](screenshots/slider-last-step.png)

`Slider` and both handles of `RangeSlider` include the minimum and maximum
even when the final step is shorter. This works with fractional steps and
negative minima. Dragging or assigning a value in Python selects the nearest
stop. For this scale, 99.4 selects 99 and 99.6 selects 100.

### Reopen a collapsed range by dragging

Drag either handle until the two values meet, then release. Grab the shared
handle anywhere across its face. Drag left to lower the start of the range or
right to raise the end. The first movement that changes the stepped value
selects the handle for the rest of the drag. If you reverse past the other
handle, the two meet again. Release to choose a new direction.

![A range collapsed at 50 percent opens left to 20–50 and then right to 50–80](screenshots/range-drag.png)

These 33 frames come from the same 700 × 420 Windows/wgpu demo window.

### Color a selected range

Use one `LinearGradient` for a slider, a range selector and a progress bar
when the same color should mean the same percentage across controls.
The two handles reveal the colors between their values. In the recording,
the selection narrows from 20–80% to 40–60%. The midpoint keeps its blue.

![The progress slider moves from 42% to 72%, then the two handles narrow the colored interval](screenshots/range-color-scale.png)

```python
from swirui import RangeSlider
from swirui.rendering import Color, LinearGradient, Rect

scale = LinearGradient.two_color(Color.from_hex("#9234ED"), Color.from_hex("#14D789"))
exposure = RangeSlider(bounds=Rect(24, 60, 360, 44), lower_value=20, upper_value=80,
                       fill_gradient=scale, accessible_name="Exposure range")
```

Assign a new gradient to `exposure.fill_gradient` to update it live, or assign
`None` to use the current theme accent. Disabled controls use the theme's
disabled color. To reproduce the four frames in the Windows demo, press Tab,
Page Up three times, Tab, Right four times, Tab, then Left four times.

## Give a progress bar a color scale

In `python examples/core_gallery.py`, focus the slider beneath **Progress,
with purpose**. Press Home, then Page Up to advance ten percentage points
at a time. The bar reveals lilac first, then blue and mint. At 80%, the
first half still has the colors you saw at 50%.

![The Windows gallery shows the same color scale at 20, 50, 80 and 100 percent](screenshots/gallery-progress-gradient.png)

These four cursor-free frames come from the Windows DX12 renderer. To give
your own bar a two-color scale, pass a `LinearGradient` when you create it.

```python
from swirui import ProgressBar
from swirui.rendering import Color, LinearGradient, Rect

progress = ProgressBar(
    bounds=Rect(24, 60, 300, 16),
    value=50,
    fill_gradient=LinearGradient.two_color(
        Color.from_hex("#A38BFF"), Color.from_hex("#82E7B8")
    ),
)
```

Stops are positioned across the full track, from `minimum` to `maximum`.
Use a multi-stop `LinearGradient` for intermediate colors, or assign a new
one to `progress.fill_gradient` while the app is running. Assign `None` to
use the current theme accent again. A disabled bar uses the theme's disabled color.

### Show the last percent on a ring

In the same gallery, focus the slider and press End, then Left. At 99% a
gap is still visible just before twelve o’clock. Press Right to close it.
Press Home, then Right to see the first 1% appear on the other side.

![Six native gallery frames showing the progress ring at 0%, 1%, 2%, 98%, 99% and 100%](screenshots/gallery-ring-sweep.png)

In your own app, set `ProgressRing.value` directly. For example,
`ProgressRing(bounds=Rect(24, 24, 120, 120), value=99, segments=8)`
has a faceted outline and a one-percent gap. Choose more segments for a
rounder outline. Values between vertices advance the arc in either case.
Custom `minimum` and `maximum` values map onto the same full turn.
The recording shows the default 48 segments on Windows/DX12.

### Share a color scale with a progress ring

Run `python examples/range_progress_demo.py --step 4`, Tab to the progress
slider and use Left or Right. The bar and ring show the same value. Violet
starts at twelve o’clock, blue passes through the bottom and mint finishes
the turn. Lowering and raising the value reveals the same colors again.

![A violet, blue and mint progress ring shrinks and grows in step with the slider and bar](screenshots/ring-color-scale.png)

This 700 × 420 recording follows the keyboard-controlled example on Windows.
All 50 frames come from the AMD Radeon / DX12 render target, without a cursor.

```python
from swirui import ProgressBar, ProgressRing
from swirui.rendering import Color, GradientStop, LinearGradient, Point, Rect

scale = LinearGradient(Point(0, .5), Point(1, .5), (
    GradientStop(0, Color.from_hex("#9234ED")),
    GradientStop(.48, Color.from_hex("#187BD8")),
    GradientStop(1, Color.from_hex("#14D789")),
))
bar = ProgressBar(bounds=Rect(24, 82, 240, 8), value=80, fill_gradient=scale)
ring = ProgressRing(bounds=Rect(288, 28, 108, 108), value=80,
                    thickness=9, segments=64, sweep_stops=scale.stops)
```

Each segment samples its midpoint on the full turn, even when only part of
that segment is visible. Use up to 128 segments for a smoother sweep or
choose fewer for distinct color bands. Assign new stops to recolor a mounted
ring, or set `ring.sweep_stops = None` to follow the theme accent again.

### Keep progress visible when an indicator is disabled

Run `python examples/range_progress_demo.py` from the matching source
checkout. Select **Disable indicators** and
move the top slider. The bar and ring still show the current percentage.
Clear the checkbox to restore their gradient at that value.

Select **Lock sliders** to keep the single value and the allowed range visible
while editing is disabled. Clear it to restore both gradients.

![The bar and ring show 42% and 75% while disabled. The locked sliders retain their 75% value and 20–80% interval.](screenshots/disabled-progress.png)

In your own app, set `bar.enabled = ring.enabled = False`. The completed
portion uses the theme’s `disabled_text` color and the remaining track uses
`disabled`. Updating `value` moves the boundary even within a single ring
segment. Set `slider.enabled = interval.enabled = False` to lock the sliders.
Their selected track uses a muted shade of the thumb color. The six frames
above were captured directly from the running Windows/wgpu demo.

## Animate a switch thumb

In Studio **Settings**, focus **Show Studio notifications** and press Space.
The setting takes effect as soon as you toggle it. The thumb eases to the
opposite end of the track. Toggle again during travel and it goes back
from its current position. **Reduce appearance motion** makes the switches
snap into place, including one already moving.

In beta 3, the track fades with the moving
thumb. Press Space halfway through a slide to reverse both the movement and
the fade from the frame you see. The setting takes effect on the keypress.

![The notifications switch slides off and on as its track fades between mint and slate](screenshots/appearance-switch-motion.png)

The recording shows **Keep notifications on** in
`python examples/appearance_gallery.py`. Each trip takes 160 ms with this
theme. The 21 cursor-free Windows/wgpu frames play at quarter speed with a
pause at each end.

```python
from swirui import AnimationController, Switch
from swirui.rendering import Rect

clock = AnimationController(app, window)
notifications = Switch("Notifications", bounds=Rect(24, 40, 220, 40),
                       checked=True, animations=clock)
root.add(notifications)
try:
    app.run()
finally:
    clock.dispose()
```

Share one controller among switches in the same window. Set
`motion_duration` on their theme to choose the time for a full trip in
seconds. A shorter return trip takes proportionally less time. The
`changed` event and accessible checked state update once per toggle.
Omit `animations` for immediate movement.

The fade uses the theme’s track colors for the current focus, hover or
pressed state. With opaque colors, the moving thumb uses whichever of
`text` and `on_accent` has higher contrast against the track. With translucent
colors, the thumb blends its two authored colors and their opacity.

## Animate a theme switch

To try an animated theme switch in a running app, launch
`python examples/appearance_gallery.py`. Select **Dark**, pause for a few
seconds, then select **Light**. Watch the background and buttons change
together. Look just below the workspace card as its four glass backplates
tilt and spread apart and the shadow deepens. The field and button stay in
place. The card on the right keeps its own dark theme. You can type a
workspace name before switching and continue editing it afterward.

![The mint glass workspace turns lilac and its layers fan out while the right card stays dark](screenshots/gallery-theme-fade.png)

The animation shows nine cursor-free frames read from the Windows/wgpu
renderer, sampled on a controlled clock and played at quarter speed.

In your app, pass the window's `AnimationController` to `ThemeController`
to enable these transitions. Each new animation starts timing when you play
it, including when another animation is already running. A theme with
`reduced_motion=True` switches immediately.

```python
from swirui import AnimationController, ThemeController, ThemeMode

animations = AnimationController(app, window)
appearance = ThemeController(window, mode=ThemeMode.DARK, animations=animations)

def use_light(_event):
    appearance.mode = ThemeMode.LIGHT

light_button.on("click", use_light)
```

## Try a saved theme

In the preview toolbar, select **Save theme…** and choose a folder and filename
in the Windows dialog. The file includes both appearances and opens in the
appearance you selected in Studio. **Copy theme JSON** puts the same package
on the clipboard.

From the folder containing your saved file, run
`python -m swirui preview-theme studio-theme.json` using your SwirUI
environment. Substitute your filename if you renamed the package.
The window opens with the package default first, followed by the
first other variant in file order. A single variant fills the window. Try
typing a new project name or tabbing between controls. Sample edits stay in
the preview window.

When a package has additional variants, the name above each form is a button.
Select it to search the package. Type part of a variant key, then press Enter
or click a result. The other pane keeps its appearance, and both fields keep
their drafts and selections. Escape returns to the variant button. To try this
with the bundled material library, run the following from the checkout.

```sh
python -m swirui preview-theme examples/themes/ocean-studio.swirui-theme.json --variant glass
```

![Glass, acrylic and solid variants in the native Ocean Studio search dialog](screenshots/saved-variant-search.png)

The same command works with packages created in Python. This example pairs a
light surface with a green glass variant and its own typeface.

```python
from dataclasses import replace
from swirui import MATRIX, MINIMAL, SurfaceStyle, ThemePackage

paper = MINIMAL.with_accent("#346C57")
ink = replace(MATRIX, surface_style=SurfaceStyle(kind="glass", depth_layers=3, elevation=10))
ThemePackage("Field notes", {"paper": paper, "ink": ink}, "paper").save("field-notes.json")
```

```sh
python -m swirui preview-theme field-notes.json
python -m swirui preview-theme field-notes.json --list-variants
python -m swirui preview-theme field-notes.json --variant ink
python -m swirui preview-theme field-notes.json --variant ink --variant paper
```

Listing the variant keys works without a graphics backend.
The first command opens the window below. In the paper variant, drag across
the word **notes** in the project name field. The highlight follows the
rendered letters. Release the mouse to keep the selection, or Shift+click to
extend it. The same gesture works in your own `Input` and `TextArea` controls,
including read-only fields. You can drag across lines in a `TextArea`.

To select **notes** with the keyboard, focus the project name, press Ctrl+End,
then Ctrl+Shift+Left. Type a replacement to change just that word. Ctrl+Left
and Ctrl+Right move between the starts of words and punctuation groups.
Letters, digits and underscores stay together in names such as `theme_02`.
In a `TextArea` or `CodeEditor`, Ctrl+Home and Ctrl+End jump to the start
and end of the document. Hold Shift with either shortcut to extend a selection.

To remove a word, use Ctrl+Backspace or Ctrl+Delete. Try Ctrl+Delete at the
start of **Field notes** to remove **Field** and its following space. From the
end of the same name, Ctrl+Backspace removes **notes**. With text selected,
either shortcut deletes just the selection. In a multiline field the deleted
range can include a line break and indentation. In a `CodeEditor`, Ctrl+Z
restores the text and caret or selection in one step.

![The word notes selected in the paper variant beside the ink variant, captured without a cursor on Windows using AMD Radeon graphics and DX12](screenshots/saved-theme-preview.png)

### Page through a text area

From the matching source checkout, run `python examples/text_editing_gallery.py`.
In **Notes**, press Shift+Page Down to select the next screenful of text.
Shift+Page Up contracts the selection back to its anchor. Without Shift, either
key moves the caret by the number of full rows that fit the field. The caret
keeps its horizontal position when the destination line is long enough.

The same shortcuts work in an editable or read-only `TextArea`. Tab out of
Notes and the passage stays in view. Click a visible line to resume there.

In the same example, Tab from **Notes** into **Code**. Tab indents code and
Shift+Tab removes indentation. To leave the editor, press Escape, release it,
then press Tab for **Ideas** or Shift+Tab for **Notes**. When you return to
**Code**, Tab indents again. A read-only `CodeEditor` lets you move directly
to either neighboring control with Tab or Shift+Tab.
Inside a dialog, Escape then Tab stays within the dialog. Press Escape twice
to dismiss a dialog that supports Escape while editing code.

![A passage selected in Compose Notes with Shift+Page Down, ending just before the first color suggestion](screenshots/compose-page-selection.png)

### Scroll a list of controls with the keyboard

Run `python examples/core_scroll_view_demo.py` and click the empty space
beside a button. Down and Up scroll one step. Page Down and Page Up move
by a viewport with a little overlap so you can follow the list. Use End
to reach the last item and Home to return to the first.

Tab through the buttons to reach **Retained GPU item 10**. The viewport
scrolls just far enough to show each focused button. Shift+Tab brings
earlier buttons back into view as you move up the list.

![The tenth button fully visible at the bottom of the ScrollView after keyboard traversal on Windows](screenshots/scroll-tab-focus.png)

You can also place this list inside a shorter `ScrollView`. The outer
panel measures the list's frame and stops at its bottom edge. Focus the
list itself and press End to reach item 10. Scrolling through the list
keeps the outer panel's scroll range stable.

![Items 8 through 10 visible after pressing End in each of the nested scroll views](screenshots/nested-scroll-end.png)

### Keep a partial autocomplete query

From the development checkout after beta 7, run `python examples/text_editing_gallery.py`.
In **Find an idea…**, type `Des` and press **Down** to highlight **Design a
calmer canvas**. Press **Shift+Tab** to return to the code editor. The popup
closes and the field keeps `Des`. Focus the field again and press **Down**,
then **Tab** or **Enter**, to accept the full suggestion.

With the field empty, press **Down** to highlight **Build a new workspace**,
then type `D`. The list shows **Design a calmer canvas** with no selection.
Press **Tab** to reach the appearance button with `D` still in the field.
If a provider reorders its results, the highlight follows the exact text you chose.

![Compose on Windows after Shift+Tab, with Des in the ideas field and keyboard focus on the code editor](screenshots/compose-autocomplete-backtab.png)

You can also press a suggestion anywhere across its row. Releasing the left mouse
button on the same suggestion inserts it and keeps focus in the field. Drag outside
the row before releasing to keep your draft.

![Pressing the second suggestion in Compose with the dark and light themes](screenshots/compose-autocomplete-click.png)

### Undo an indentation change in the code editor

In the same gallery, select just `violet` in the **Code** pane. Press Tab
to indent its line, then Ctrl+Z. Only `violet` is selected again, so typing
`indigo` replaces just that color. Ctrl+Z also restores the caret or selection
after Shift+Tab. If your `CodeEditor` sets `max_length`, a selected block
must have room for every new indent before Tab changes the source.

### Edit a prefilled note on the first click

Run `python examples/text_inputs_demo.py` from the development checkout.
On macOS, type `vV` in **Display name**. Both characters stay in the field.
Press Tab to reach **Password** and Shift+Tab to return to the name.
Try typing `Clockwork` in **Display name**. Use the arrow keys and Delete to
edit it, then press Return to submit. In **Notes**, Return and keypad Enter
insert a line break at the caret.

On Linux/X11, enter `coverpng` in **Display name**, move the caret before
the `p`, and type a period to make `cover.png`. Return submits the name.
In **Notes**, either Return or keypad Enter starts a new line.

In **Project handoff**, drag across **ivory** on the third line of the notes
and type a replacement. You can start this edit while another field has
focus. The first click uses the row and character that were visible when
you pressed the mouse, including on an empty line. Shift+click extends the
selection from the existing anchor.

![The word ivory selected in the third line of the handoff notes, with the first line still in place](screenshots/handoff-first-selection.png)

### Reload your theme while editing

Keep the preview window open. Save another version of the same JSON file
from Studio, your editor or `ThemePackage.save()`, then press **F5** in the
preview. Both panes pick up their saved colors, fonts, corners and materials.
The form you are editing keeps its draft, keyboard focus and text selection.

![The same selected word in a dark and light comparison before and after reloading two glass variants](screenshots/theme-reload.png)

The two frames show the same Windows/wgpu window. The refreshed package
changes the accents to mint and terracotta and adds five tilted glass layers.
The word **workbench** stays selected.

The preview keeps each visible variant that still exists. If one is removed,
its pane uses the package default or the next available variant. A package
with a single variant fills the window. A preview opened with one explicit
`--variant` stays in one pane even if the file gains more variants.

If a save is incomplete or the file is missing, the last valid preview stays
on screen. The title shows **F5 to retry** and the terminal shows the reason.
Save the corrected file and press **F5** again.

## Keep the selected timeline event in view

Run `python examples/timeline_demo.py` from the development checkout.
Select **Merge** and shorten the window. The timeline keeps that event in
view as the number of visible rows changes. Click **Verify** in the
smaller window to select it.

Focus the timeline with Tab and use **Page Down** or **Page Up** to move by the
number of whole events that fit in the window. For example, when two rows fit,
Page Down moves from **Idea** to **Verify**. Paging skips disabled events and
stops at the first or last available event. On a horizontal timeline the page
size follows the available width.

Use the wheel or a trackpad over the timeline to browse other events.
The selection stays on the same event until you choose another one.
Click a visible row to select it. On a horizontal timeline, scroll
sideways or use Shift+wheel. When the timeline reaches its edge, the
surrounding scroll panel takes up the remaining movement.

When your app refreshes the history with `timeline.set_items(events)`, reuse
each event's `TimelineItem.key`. If earlier entries arrive while someone is
browsing with the wheel, the first visible event stays in place. If that event
was removed, the timeline keeps the next surviving visible event in position
as far as the new scroll limits allow.

![Verify selected between Build and Merge after scrolling the Windows timeline](screenshots/timeline-compact.png)

For a dense event list, use `Timeline(..., item_extent=36)`. Short rows place
the timestamp beside the title when both have room. Taller rows stack the
labels and show the description when it fits. The accessibility tree retains
the full title, timestamp and description at every row size.

```shell
python examples/timeline_demo.py --item-extent 36 --accent "#76D9BE"
```

![Four short rows with event names on the left, times on the right and Verify selected](screenshots/timeline-dense.png)

To see the same events from left to right, run the demo with a light background
and a teal marker. The line connects the first and last markers. Use the Left
and Right arrow keys to move along it.

```shell
python examples/timeline_demo.py --orientation horizontal --theme light --accent "#087967"
```

In your app, set the parent panel's `theme` to update the timeline's rows,
markers, text and keyboard focus outline together. Changing the theme keeps
the selected event in place. To give one timeline its own appearance, pass
`theme=` to `Timeline`. An explicit `font_family=` keeps your chosen typeface
when the theme changes.

![Horizontal Windows timeline connecting Idea, Build, Verify and Merge, with Verify selected in teal](screenshots/timeline-light.png)
