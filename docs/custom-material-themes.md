# Create your own dimensional appearance

Applications are not restricted to the built-in presets. A `Theme` can carry a
custom palette, fonts, radius, motion and an immutable `SurfaceStyle`.
`ThemeSurface` inherits that style and applies it around ordinary child controls.

```python
from dataclasses import replace
from swirui import NEON_BLUE, SurfaceStyle, ThemePackage, ThemeSurface, Input
from swirui.rendering import Rect

my_theme = replace(
    NEON_BLUE,
    palette=replace(NEON_BLUE.palette, accent="#85F5E3"),
    control_radius=20,
    surface_style=SurfaceStyle(
        kind="glass", blur_radius=28, tint_opacity=0.66,
        elevation=14, glow_radius=20, depth_layers=3, depth_spacing=12,
        tilt_x=10, tilt_y=-12,
    ),
)
panel = ThemeSurface(bounds=Rect(40, 40, 420, 260), theme=my_theme)
panel.add(Input("My application", bounds=Rect(64, 90, 360, 44)))

package = ThemePackage("My appearance", {"main": my_theme}, "main")
package.save("my-appearance.swirui-theme.json")
restored = ThemePackage.load("my-appearance.swirui-theme.json")
panel.theme = restored.default
```

Use `kind="solid"`, `"glass"` or `"acrylic"`. Surface tint and border follow the
theme; glow and perspective planes follow its accent. A local `style=` override
has priority over the inherited theme; assigning `panel.style = None` restores
inheritance. Existing `Card` and `GlassCard` APIs retain their behavior.

Depth is made from projected decorative planes, shadows and glow. Foreground
controls keep normal geometry and hit testing. This is a dimensional UI material,
not a 3D model viewport, a transformed interactive subtree or physically based
rendering. The existing lower-level `PerspectivePlane`, `Parallax`,
`FrostedGlass` and `Acrylic` APIs remain available for custom scene authoring.

Geometry and sampling are bounded: at most eight planes, 96 grain samples,
64-DIP blur/glow and 35-degree backplate tilt. Invalid and non-finite values fail
before rendering. Zero-size surfaces produce an empty group; tiny positive
surfaces clamp border width. Decoration does not capture input.

In the 0.2 development version, switching between two themes with an explicit
style of the same kind animates blur, tint, border, elevation, glow, reflection, depth
spacing and tilt alongside the palette. The number of layers and grain samples
changes on the final frame. Switching material kinds, adding a style or
removing one also applies the new style on the final frame. A reduced-motion
theme applies all settings immediately. You can try both glass variants in
`python examples/appearance_gallery.py`.

Check text contrast on translucent glass against the backdrop your app will use.

## Directional reflections

With the development Windows build, set `SurfaceStyle.reflection` between
`0.0` and `1.0` for glass or acrylic. Zero keeps the original appearance.
The native renderer shades the existing tint and rim in a single rectangle
batch. It draws a soft highlight and a narrow secondary streak. On pale
surfaces, the surrounding tint darkens slightly so the highlight stays
visible. This is a stylized lighting effect. It samples no desktop content.

`tilt_x` and `tilt_y` steer the reflection. To have it follow the pointer,
set `tilt_degrees` on the interaction binding below. This also works with
`depth_layers=0`. Reduced motion holds the reflection at the authored angles.
A solid material remembers the setting but shows no reflection. A native
module without `supports_material_reflections` still draws the base material.

## Animated material feedback

Since 0.1.0b2, `SurfaceInteraction` adds a shadow lift, accent glow, border emphasis
and soft diagonal sheen to an ordinary `ThemeSurface`. It follows hover, primary
button press and keyboard focus within the surface. Child geometry, edited values
and explicit `SurfaceStyle` objects remain unchanged. It does not animate the
layout or turn the child controls into projected 3D objects.

```python
from swirui import (
    AnimationController, App, Button, NEON_BLUE, SurfaceInteraction,
    SurfaceStyle, ThemeSurface, Window, mount,
)
from swirui.rendering import Rect, WgpuRenderer

app = App(renderer=WgpuRenderer())
window = app.add_window(Window(title="My material UI", width=560, height=360))
surface = ThemeSurface(
    bounds=Rect(60, 50, 440, 240), theme=NEON_BLUE,
    style=SurfaceStyle(kind="glass", depth_layers=2, elevation=10, reflection=0.75),
)
surface.add(Button("Create something", bounds=Rect(100, 140, 260, 48)))
mount(window, surface)
clock = AnimationController(app, window)
feedback = SurfaceInteraction(clock, surface, tilt_degrees=12)  # Bind after mounting.
try:
    app.run()
finally:
    feedback.dispose()
    clock.dispose()
    app.stop()
```

The binding uses the window's existing animation clock and hit-test paths, so
decorations never intercept a child's click. It enables hit testing only on the
container's own bounds. There is at most one active tween per binding, including
rapid direction changes. `Theme.motion_duration` controls timing; setting inherited
`reduced_motion=True` immediately completes the feedback without a moving transition.
Palette and material changes still follow the live theme. Effects stop when idle.

Bind only once per surface and to the window where it is mounted. `dispose()` is
idempotent and restores its ordinary appearance/input policy. Unmounting the
surface or closing the window disposes it automatically; bind again after remounting.
The binding is runtime state and is not serialized into a theme package.

## Sharing and compatibility

The writer chooses the oldest format that preserves the entire package.

| Contents | JSON format | Fields |
| --- | --- | --- |
| No material, button or lighting styles | 1 | Original theme fields |
| Surface styles only, all reflections zero | 2 | Each variant includes `surface_style` as an object or null |
| Surface styles only, any nonzero reflection | 3 | Every non-null surface style also includes `reflection` |
| Any [button style](theme-packages.md#shared-button-styles), no card lighting | 4 | Format 3 fields plus `button_style` as an object or null in every variant |
| Any [card lighting](theme-packages.md#card-lighting) | 5 | Format 4 fields plus `card_lighting` as an object or null in every variant |

The current reader accepts all five formats and rejects unknown or missing
fields and unsupported values. Older readers reject newer formats. To share
with a format 2 reader, remove card lighting and button styles and reset reflection to zero on every surface before saving
a copy. Packages store data only. Opening one runs no code or shader imports.

Run `python examples/custom_theme_gallery.py` on Windows with the native package
installed. Call `make_package()` for the dark Ocean Studio palette or pass
your own `Theme` to `make_package(base)` to reuse its glass, acrylic and solid
materials. The companion `examples/themes/ocean-studio.swirui-theme.json`
contains the dark package.

In the development checkout, resize the gallery down to 400 × 560 logical pixels.
Below 800 logical pixels wide, the material notes move beneath the preview.
Press Tab to focus the selected material. Use Left or Right to compare Glass,
Acrylic and Solid. Tab moves on to the name field, and Shift+Tab returns to the
selected material. From the name field, press Tab and then Space on **Dark
appearance** to switch the palette. This keeps your material, text and keyboard
focus in place.

To use the preview in your own app, enter a theme name and choose **Save
theme…**. Pick a JSON file in the Windows dialog. The file contains Glass,
Acrylic and Solid in the active palette, with the selected material as the
default. Cancelling leaves your edits in place. Use `ThemePackage.load()` to
open the file in your app.

```python
from swirui import ThemePackage

theme = ThemePackage.load("ocean-studio.json")
panel.theme = theme.default
# Switch to another material from the same file.
panel.theme = theme.themes["glass"]
```

Both previews below show Acrylic at 400 × 560. The light preview shows the
confirmation after saving the theme named Bałtyk.

| Dark appearance | Light appearance |
| --- | --- |
| ![Dark Acrylic preview with the theme name and Save theme button](screenshots/ocean-studio-compact.png) | ![Light Acrylic preview confirming that Bałtyk was saved with Acrylic as the default](screenshots/ocean-studio-light.png) |
