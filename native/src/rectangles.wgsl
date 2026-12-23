struct FrameUniforms {
    viewport: vec2<f32>,
    padding: vec2<f32>,
};

struct RectInstance {
    rect: vec4<f32>,
    color: vec4<f32>,
    radii: vec4<f32>,
    clip: vec4<f32>,
    material: vec4<f32>, // outline, reflection, tilt XY or a tagged material
};

@group(0) @binding(0)
var<uniform> frame: FrameUniforms;

@group(0) @binding(1)
var<storage, read> rectangles: array<RectInstance>;

@group(0) @binding(2)
var<storage, read> palette: array<vec4<f32>>;

struct VertexOutput {
    @builtin(position) position: vec4<f32>,
    @location(0) color: vec4<f32>,
    @location(1) local: vec2<f32>,
    @location(2) size: vec2<f32>,
    @location(3) radii: vec4<f32>,
    @location(4) pixel: vec2<f32>,
    @location(5) clip: vec4<f32>,
    @location(6) @interpolate(flat) material: vec4<f32>,
};

@vertex
fn vs_main(
    @builtin(vertex_index) vertex_index: u32,
    @builtin(instance_index) instance_index: u32,
) -> VertexOutput {
    let corners = array<vec2<f32>, 6>(
        vec2<f32>(0.0, 0.0),
        vec2<f32>(1.0, 0.0),
        vec2<f32>(0.0, 1.0),
        vec2<f32>(0.0, 1.0),
        vec2<f32>(1.0, 0.0),
        vec2<f32>(1.0, 1.0),
    );

    let item = rectangles[instance_index];
    let local = corners[vertex_index] * item.rect.zw;
    let pixel = item.rect.xy + local;
    let ndc = vec2<f32>(
        (pixel.x / frame.viewport.x) * 2.0 - 1.0,
        1.0 - (pixel.y / frame.viewport.y) * 2.0,
    );

    var output: VertexOutput;
    output.position = vec4<f32>(ndc, 0.0, 1.0);
    output.color = item.color;
    output.local = local;
    output.size = item.rect.zw;
    output.radii = item.radii;
    output.pixel = pixel;
    output.clip = item.clip;
    output.material = item.material;
    return output;
}

fn selected_radius(local: vec2<f32>, size: vec2<f32>, radii: vec4<f32>) -> f32 {
    let left = local.x < size.x * 0.5;
    let top = local.y < size.y * 0.5;

    var radius: f32;
    if top {
        radius = select(radii.y, radii.x, left);
    } else {
        radius = select(radii.z, radii.w, left);
    }

    return clamp(radius, 0.0, min(size.x, size.y) * 0.5);
}

fn rounded_rect_distance(local: vec2<f32>, size: vec2<f32>, radii: vec4<f32>) -> f32 {
    let half_size = size * 0.5;
    let centered = local - half_size;
    let radius = selected_radius(local, size, radii);
    let q = abs(centered) - (half_size - vec2<f32>(radius));
    return min(max(q.x, q.y), 0.0) + length(max(q, vec2<f32>(0.0))) - radius;
}

// A pair of softbox reflections in panel coordinates. Use the same distance
// field as the mask so the narrow highlight follows the rounded lip, even on
// a borderless face. These terms only affect color, never coverage or opacity.
fn reflect_panel(input: VertexOutput, distance: f32) -> vec3<f32> {
    let uv = input.local / input.size;
    let tilt = input.material.zw;
    let center = 0.43 + 0.32 * tilt.y + 0.12 * tilt.x;
    let skew = 0.43 - 0.18 * tilt.x;
    let x = uv.x + skew * (uv.y - 0.5) - center;
    let light = 1.0 - smoothstep(0.02, 0.25, abs(x));
    let line = 1.0 - smoothstep(0.0, 0.032, abs(x - 0.16));
    let bounce = 1.0 - smoothstep(0.0, 0.30, abs(x - 0.74));
    let top = 1.0 - smoothstep(0.0, 0.62, uv.y);
    let rim = 1.0 - smoothstep(0.0, 0.032 * min(input.size.x, input.size.y), -distance);
    let specular = 0.62 * light + 0.15 * line + 0.35 * bounce;
    let glass = 0.11 * specular + 0.033 * top + rim * (0.044 + 0.075 * top);
    let outline = 0.08 + 0.16 * top + specular;
    let shine = select(glass, outline, input.material.x > 0.0);
    // A white face cannot get brighter. A soft falloff on either side of
    // the strip keeps it visible over pale tints without crushing dark ones.
    let luminance = dot(input.color.rgb, vec3<f32>(0.2126, 0.7152, 0.0722));
    let pale = smoothstep(0.30, 0.85, luminance);
    let shade = 0.18 * pale * (1.0 - light) * (1.0 - 0.66 * rim);
    let base = input.color.rgb * (1.0 - input.material.y * shade);
    return mix(base, vec3<f32>(1.0), input.material.y * shine);
}

// The ring already filters coverage at the tip and at twelve o'clock.
// Sample the ramp inside the arc. Keeping this loop separate
// avoids inlining the full 2D track filter into every ring sample on DX12.
fn sweep_color(base: u32, count: u32, t: f32) -> vec4<f32> {
    let end = base + 2u * count;
    for (var i = base + 2u; i < end; i += 2u) {
        let right = palette[i].x;
        if t <= right {
            let left = palette[i - 2u].x;
            let fraction = saturate((t - left) / (right - left));
            return mix(palette[i - 1u], palette[i + 1u], fraction);
        }
    }
    return palette[end - 1u];
}

// A ring shares one instance with the rectangle batch. The low byte of
// material.z is the polygon side count. The next byte is the optional
// number of continuous stops. Older faceted palettes leave it at zero.
fn progress_ring(input: VertexOutput) -> vec4<f32> {
    let tau = 6.28318530718;
    let p = input.local - 0.5 * input.size;
    let r = length(p);
    let radius = 0.5 * min(input.size.x, input.size.y);
    let inner = radius * (1.0 - input.material.x);
    let progress = input.material.y;
    let packed = u32(input.material.z);
    let sides = packed & 255u;
    let stops = packed >> 8u;
    let step = tau / f32(sides);
    let apothem = cos(0.5 * step);
    if r > radius + 0.5 || r < inner * apothem - 0.5 {
        return vec4<f32>(0.0);
    }

    // Signed distance to the two parallel chords of the current facet.
    // Filter only true boundaries, so adjacent wedges never leave cracks.
    var angle = 0.0;
    if r > 0.0 {
        angle = atan2(p.x, -p.y);
        if angle < 0.0 { angle += tau; }
    }
    let projection = r * cos((fract(angle / step) - 0.5) * step);
    let outer_mask = saturate(radius * apothem - projection + 0.5);
    let hole = select(0.0, saturate(inner * apothem - projection + 0.5), inner > 0.0);
    let coverage = max(outer_mask - hole, 0.0);

    // Filter the clockwise sweep across twelve o'clock. Limit the transition
    // to the actual length of very short arcs and of the final unfilled gap.
    var amount = progress;
    if progress > 0.0 && progress < 1.0 && r * tau >= 1.0 {
        let half_arc = 0.5 * tau * progress;
        let delta = abs(angle - half_arc);
        let edge = r * (half_arc - min(delta, tau - delta));
        amount = clamp(saturate(edge + 0.5), 1.0 - r * tau * (1.0 - progress), r * tau * progress);
    }
    // Interpolate premultiplied colors, then return straight alpha for blending.
    let track = input.color;
    var fill = input.radii;
    if input.material.w < -2.0 && amount > 0.0 {
        // Angles are measured from twelve o'clock, independent of progress.
        // The flat material lane gives the first RGBA entry for this ring.
        let base = u32(-2.0 - input.material.w);
        if stops == 0u {
            let segment = min(u32(angle / step), sides - 1u);
            fill = palette[base + segment];
        } else if p.y < 0.0 && abs(p.x) < 0.5 && r >= 1.0 {
            // At twelve o'clock a pixel may contain both ends of the
            // sweep. Clip each part to the actual arc before sampling it.
            // An incomplete turn must not leak the final color at its start.
            let tail = clamp(0.5 - p.x - (1.0 - progress) * tau * r, 0.0, amount);
            let first = associated(palette[base + 1u]);
            let last = associated(palette[base + 2u * stops - 1u]);
            let ink = mix(first, last, tail / amount);
            fill = vec4<f32>(ink.rgb / max(ink.a, 0.000001), ink.a);
        } else {
            fill = sweep_color(base, stops, min(angle / tau, progress));
        }
    }
    let alpha = mix(track.a, fill.a, amount);
    let rgb = mix(track.rgb * track.a, fill.rgb * fill.a, amount);
    return vec4<f32>(rgb / max(alpha, 0.000001), alpha * coverage);
}

// Project a square pixel onto the gradient axis. In units of its longer
// projection the footprint has width 1 + skew, with two linear shoulders
// of width skew and a flat middle. For an axis-aligned ramp it is a box.
fn pixel_density(x: f32, skew: f32) -> f32 {
    if skew == 0.0 { return 1.0; }
    if x < skew { return x / skew; }
    if x <= 1.0 { return 1.0; }
    return saturate(1.0 - (x - 1.0) / skew);
}

fn associated(c: vec4<f32>) -> vec4<f32> {
    return vec4<f32>(c.rgb * c.a, c.a);
}

// Integrate one visible part of a stop interval. Keep straight RGBA
// interpolation inside the ramp, but average premultiplied light across
// the pixel. Simpson's rule is exact here: RGB * alpha * density is cubic
// at most between the two shoulders and on each shoulder.
fn gradient_area(
    lo: f32, hi: f32, first: vec4<f32>, last: vec4<f32>, skew: f32,
) -> vec4<f32> {
    var area = vec4<f32>(0.0);
    var x = lo;
    var a = first;
    var w = pixel_density(lo, skew);
    for (var part = 0u; part < 3u; part++) {
        var y = hi;
        if x < skew {
            y = min(hi, skew);
        } else if x < 1.0 {
            y = min(hi, 1.0);
        }
        let v = pixel_density(y, skew);
        let b = mix(first, last, (y - lo) / (hi - lo));
        let mid = associated((a + b) * 0.5);
        area += (y - x) / 6.0 * (w * associated(a) + 2.0 * (w + v) * mid + v * associated(b));
        if y >= hi { break; }
        x = y;
        a = b;
        w = v;
    }
    return area;
}

// Only pixels that straddle a stop need integration. Start at the first
// intersected segment and include the constant tails outside the ramp.
fn filtered_track(base: u32, end: u32, t: f32, unit: f32, skew: f32) -> vec4<f32> {
    let span = 1.0 + skew;
    let radius = 0.5 * span;
    var offset = palette[base].x;
    var color = palette[base + 1u];
    var lo = clamp((offset - t) / unit + radius, 0.0, span);
    var sum = vec4<f32>(0.0);
    if lo > 0.0 {
        sum = gradient_area(0.0, lo, color, color, skew);
    }
    for (var i = base + 2u; i < end; i += 2u) {
        let next = palette[i].x;
        let other = palette[i + 1u];
        let hi = clamp((next - t) / unit + radius, 0.0, span);
        if hi > lo {
            let range = next - offset;
            let start = saturate(((t - offset) - unit * radius) / range);
            let finish = saturate(((t - offset) + unit * radius) / range);
            sum += gradient_area(lo, hi, mix(color, other, start), mix(color, other, finish), skew);
            lo = hi;
        }
        if hi >= span { break; }
        offset = next;
        color = other;
    }
    if lo < span {
        sum += gradient_area(lo, span, color, color, skew);
    }
    return vec4<f32>(sum.rgb / max(sum.a, 0.000001), saturate(sum.a));
}

// The instance spans the full track. Clipping reveals a portion of the same
// gradient as either endpoint moves. Derive the footprint from physical
// size, since derivatives are unavailable after the nonuniform clip.
fn track_gradient(input: VertexOutput) -> vec4<f32> {
    let uv = input.local / input.size;
    let axis = input.color.zw - input.color.xy;
    let length_squared = dot(axis, axis);
    let t = dot(uv - input.color.xy, axis) / length_squared;
    let projection = abs(axis / input.size) / length_squared;
    let unit = max(max(projection.x, projection.y), 1e-30);
    let ratio = min(projection.x, projection.y) / unit;
    // A shoulder narrower than float precision at the far edge collapses.
    let skew = select(ratio, 0.0, ratio < 0.000001);
    let extent = 0.5 * (1.0 + skew) * unit;
    let base = u32(input.material.w - 2.0);
    let end = base + 2u * u32(input.material.z);
    var offset = palette[base].x;
    var color = palette[base + 1u];
    if t - offset <= -extent { return color; }
    for (var i = base + 2u; i < end; i += 2u) {
        let next = palette[i].x;
        if t - next < extent {
            if t - offset >= extent && t - next <= -extent {
                let other = palette[i + 1u];
                let fraction = saturate((t - offset) / (next - offset));
                let center = mix(color, other, fraction);
                if color.a == other.a || center.a <= 0.0 { return center; }
                // Inside one interval a center sample is exact for linear
                // channels. The product RGB * alpha also needs the variance
                // of the ramp parameter across a unit square.
                let slope = projection / (next - offset);
                let variance = dot(slope, slope) / 12.0;
                let delta = other - color;
                let correction = delta.rgb * delta.a * (variance / center.a);
                return vec4<f32>(center.rgb + correction, center.a);
            }
            return filtered_track(i - 2u, end, t, unit, skew);
        }
        offset = next;
        color = palette[i + 1u];
    }
    return color;
}

// Shade a rounded bevel in the same coordinate system as the coverage mask.
// An inward press reverses the lip lighting. Only the perimeter catches the
// reflection, so the area behind a centered label retains its original ramp.
fn button_gloss(input: VertexOutput, distance: f32, color: vec3<f32>) -> vec3<f32> {
    let uv = input.local / input.size;
    let height = min(input.size.x, input.size.y);
    let depth = max(-distance, 0.0) / height;
    let bevel = 1.0 - smoothstep(0.0, 0.245, depth);
    let lip = 1.0 - smoothstep(0.0, 0.045, depth);
    let light = input.material.y;
    let press = max(-light, 0.0);
    let top = mix(1.0 - uv.y, uv.y, press);
    let facing = smoothstep(0.1, 0.9, top);
    let x = uv.x + 0.42 * (1.0 - top) - (0.24 + 0.36 * light);
    let glint = 1.0 - smoothstep(0.0, 0.29, abs(x));
    let reflection = 0.085 + 0.15 * glint + 0.045 * max(light, 0.0);
    let shine = facing * (bevel * reflection + lip * (0.35 + 0.24 * glint));
    let shade = (1.0 - facing) * (0.39 * bevel + 0.20 * lip);
    let shaded = color * (1.0 - shade);
    let enamel = mix(shaded, vec3<f32>(1.0), shine);
    return mix(color, enamel, input.material.x);
}

// Match SilkRibbon's normalized weave, evaluating the two satin faces at the
// pixel center. Analytic slopes keep the edge filter about one physical pixel
// wide even on steep curves, without taking derivatives in non-uniform flow.
fn silk_ribbon(input: VertexOutput) -> vec4<f32> {
    let pi = 3.14159265359;
    let u = saturate(input.local.x / input.size.x);
    let bend = 2.0 * pi * (u + 0.06);
    let twist = 2.0 * pi * (u - 0.09);
    let s = max(sin(pi * u), 0.00001);
    let center = 0.51 + 0.25 * sin(bend) - 0.11 * (u - 0.5);
    let bulge = 0.20 * pow(s, 0.72);
    let half_width = 0.012 + bulge;
    let t = 0.89 * sin(twist);
    let edges = (vec3<f32>(center) + half_width * vec3<f32>(-1.0, t, 1.0)) * input.size.y;
    let d = vec3<f32>(input.local.y) - edges;
    let dc = 0.5 * pi * cos(bend) - 0.11;
    let dh = 0.72 * pi * bulge * cos(pi * u) / s;
    let fold = dh * t + half_width * 1.78 * pi * cos(twist);
    let slopes = (vec3<f32>(dc) + vec3<f32>(-dh, fold, dh)) * (input.size.y / input.size.x);
    let aa = 0.75 * sqrt(vec3<f32>(1.0) + slopes * slopes);
    let mask = smoothstep(-aa, aa, d);
    let coverage = mask.x * (1.0 - mask.z);
    if coverage == 0.0 {
        return vec4<f32>(0.0);
    }

    let accent = input.color;
    let shadow = mix(mix(accent, vec4<f32>(0.0, 0.0, 0.0, 1.0), 0.72), input.radii, 0.20);
    let glint = mix(accent, vec4<f32>(1.0), 0.76);
    let front_v = saturate(d.x / max(edges.y - edges.x, 0.00001));
    let back_v = saturate(d.y / max(edges.z - edges.y, 0.00001));
    let light = (front_v - input.material.y) / 0.23;
    let face = mix(shadow, accent, 0.95 - 0.60 * front_v);
    let front = mix(face, glint, exp(-light * light));
    let back = mix(shadow, accent, 0.08 + 0.64 * pow(back_v, 1.6));
    // The fold is a shared boundary. Blend the two faces once, then apply
    // inherited opacity so translucent silk has neither a gap nor a dark seam.
    let alpha = mix(front.a, back.a, mask.y);
    let rgb = mix(front.rgb * front.a, back.rgb * back.a, mask.y);
    return vec4<f32>(rgb / max(alpha, 0.000001), alpha * coverage * input.material.x);
}

// Polar cross section of a folded loop. The three radial curves share
// their endpoints with the portable mesh in widgets/silk_loop.py. Angular
// slopes convert radial distances to physical pixels even in steep folds.
fn silk_loop(input: VertexOutput) -> vec4<f32> {
    let p = 2.0 * (input.local / input.size) - vec2<f32>(1.0);
    let r = length(p);
    if r == 0.0 {
        return vec4<f32>(0.0);
    }
    let a = atan2(p.y, p.x);
    let phase = 6.28318530718 * input.material.y;
    let twist = input.material.z;
    let waves = vec4<f32>(3.0 * a + phase + 2.7, 3.0 * a - phase + 0.85,
                          2.0 * a + phase - 0.42, 2.0 * a - phase);
    let amplitude = vec4<f32>(0.031 + 0.066 * twist, 0.043 + 0.078 * twist, 0.043, 0.02);
    let c = cos(waves) * amplitude;
    let s = sin(waves) * amplitude;
    let ends = vec2<f32>(0.338, 0.855) + c.xy + s.zw;
    let slopes = -3.0 * s.xy + 2.0 * c.zw;
    let roll = 3.0 * a + phase - 0.68;
    let depth = 0.135 + 0.245 * twist;
    let t = 0.445 + depth * sin(roll);
    let fold = mix(ends.x, ends.y, t);
    let df = mix(slopes.x, slopes.y, t) + 3.0 * depth * cos(roll) * (ends.y - ends.x);
    let edges = vec3<f32>(ends.x, fold, ends.y);
    let tangent = vec3<f32>(slopes.x, df, slopes.y) / edges;
    let delta = vec3<f32>(r) - edges;
    let px = delta * (0.5 * min(input.size.x, input.size.y))
             * inverseSqrt(vec3<f32>(1.0) + tangent * tangent);
    let masks = smoothstep(vec3<f32>(-0.75), vec3<f32>(0.75), px);
    let coverage = masks.x * (1.0 - masks.z);
    if coverage == 0.0 {
        return vec4<f32>(0.0);
    }

    // The reverse sits in the shadow of the front lip. Broad satin
    // highlights travel across the two faces in opposite directions.
    let u = saturate(vec2<f32>(-delta.y, delta.y) / vec2<f32>(fold - ends.x, ends.y - fold));
    let shine = 0.5 + 0.5 * cos(a + 1.96 - phase);
    let bend = sin(roll - 0.87);
    let ridge = vec2<f32>(0.40 - 0.27 * bend, 0.54 + 0.26 * bend);
    let spread = vec2<f32>(0.29, 0.30) + 0.12 * sin(roll);
    let d = (u - ridge) / spread;
    let soft = exp(-d * d);
    let strip = exp(-17.0 * d * d);
    let edge = exp(-14.0 * (1.0 - u));
    let pigment = vec2<f32>(0.006, 0.011) + vec2<f32>(0.14, 0.24) * u
                 + soft * vec2<f32>(0.72, 1.14) + edge * vec2<f32>(0.28, 0.38);
    let reflection = (0.15 * soft * soft + 0.71 * strip + 0.31 * edge)
                     * vec2<f32>(0.77 - 0.70 * shine, 0.04 + 0.96 * shine);
    let facing = masks.y;
    let tint = mix(0.62 + 0.36 * bend, 0.08 - 0.08 * bend, facing);
    let first = input.color;
    let second = input.radii;
    let alpha = mix(first.a, second.a, tint);
    let mixed = mix(first.rgb * first.a, second.rgb * second.a, tint) / max(alpha, 0.000001);
    let shade = mix(pigment.x, pigment.y, facing);
    let glint = mix(reflection.x, reflection.y, facing);
    // Preserve a narrow grazing reflection on the exposed silhouette.
    let rim = 1.0 - smoothstep(0.0, 2.25, min(px.x, -px.z));
    let crease = 1.0 - smoothstep(0.0, 1.35, abs(px.y));
    let highlights = glint + (0.03 + 0.28 * shine) * (rim + crease);
    let rgb = mix(mixed * shade, vec3<f32>(0.88, 0.97, 1.0), saturate(highlights));
    return vec4<f32>(saturate(rgb), alpha * coverage * input.material.x);
}

// Color pickers edit encoded sRGB. Convert only the final sample to linear
// RGB for the render target. Checker colors arrive in linear RGBA already.
fn color_field(input: VertexOutput) -> vec4<f32> {
    let uv = saturate(input.local / input.size);
    let kind = u32(input.material.y);
    var alpha = input.material.x;
    var hsv = input.color.rgb;
    switch kind {
        case 0u: { hsv = vec3<f32>(hsv.x, uv.x, 1.0 - uv.y); }
        case 1u: { hsv = vec3<f32>(uv.x, 1.0, 1.0); }
        case 2u: { hsv.y = uv.x; }
        case 3u: { hsv.z = uv.x; }
        case 4u: { alpha *= uv.x; }
        case 6u: {
            // Red at twelve o'clock. Clockwise angle selects hue, distance
            // selects saturation. The center has no angle and is achromatic.
            let p = uv - vec2<f32>(0.5);
            let r = length(p);
            if r > 0.0 {
                hsv.x = atan2(p.x, -p.y) / 6.28318530718;
            }
            hsv.y = saturate(2.0 * r);
            // One physical pixel of coverage at the rim, independent of DPI.
            alpha *= saturate((0.5 - r) * min(input.size.x, input.size.y) + 0.5);
        }
        default: {
            // Each dimension is stored minus one so a 256 x 256 grid fits.
            let grid = u32(input.material.z);
            let counts = vec2<u32>(grid & 255u, grid >> 8u) + vec2<u32>(1u);
            let cell = min(vec2<u32>(uv * vec2<f32>(counts)), counts - vec2<u32>(1u));
            let color = select(input.color, input.radii, ((cell.x + cell.y) & 1u) != 0u);
            return vec4<f32>(color.rgb, color.a * alpha);
        }
    }
    let phase = fract(vec3<f32>(hsv.x) + vec3<f32>(0.0, 2.0 / 3.0, 1.0 / 3.0));
    let hue = saturate(abs(phase * 6.0 - vec3<f32>(3.0)) - vec3<f32>(1.0));
    let srgb = hsv.z * mix(vec3<f32>(1.0), hue, hsv.y);
    let high = pow((srgb + vec3<f32>(0.055)) / 1.055, vec3<f32>(2.4));
    let linear_rgb = select(high, srgb / 12.92, srgb <= vec3<f32>(0.04045));
    return vec4<f32>(linear_rgb, alpha);
}

// Integral of the retained exp(-2.5*x*x) layer weights from x to 1, normalized
// by their total. Factor out both endpoints and fit the remainder at five
// Chebyshev nodes in x*x. Maximum absolute error is below 0.000012.
fn gaussian_tail(depth: f32) -> f32 {
    let x = 1.0 - depth;
    let z = x * x;
    let p = 0.83048952 + z * (-0.69322979 + z * (0.43521032
            + z * (-0.18958952 + z * 0.04201484)));
    return depth * (1.0 - x * (1.0 + x) * p);
}

fn soft_effect(input: VertexOutput, distance: f32, aa: f32) -> vec4<f32> {
    let blur = input.material.x;
    if distance <= -max(blur, aa) {
        return input.color;
    }
    let weight = gaussian_tail(clamp(-distance, 0.0, blur) / blur);
    // Accumulate transmittance, preserving straight RGB. Keep pow defined
    // even for an opaque center sampled right at the transparent edge.
    let peak = input.color.a;
    let alpha = 1.0 - pow(max(1.0 - peak, 0.000001), weight);
    // A halo narrower than a pixel converges to the ordinary antialiased edge.
    let edge = 1.0 - smoothstep(-aa, aa, distance);
    return vec4<f32>(input.color.rgb, mix(peak * edge, alpha, smoothstep(0.0, aa, blur)));
}

@fragment
fn fs_main(input: VertexOutput) -> @location(0) vec4<f32> {
    let distance = rounded_rect_distance(input.local, input.size, input.radii);
    // Filled rectangles only need the outer distance. Compute both derivatives
    // in uniform control flow, before clipping can discard a quad neighbour.
    let ring = input.material.w <= -2.0;
    let field = input.material.w == 1.25;
    let silk = input.material.w == 1.5;
    let loop_material = input.material.w == 1.625;
    let soft = input.material.w == 1.75;
    let track = input.material.w >= 2.0;
    let width = select(input.material.x, 0.0, ring || field || silk || loop_material || soft || track);
    var inner_distance = 0.0;
    if width > 0.0 {
        let inset = vec2<f32>(width);
        let inner_radii = max(input.radii - vec4<f32>(width), vec4<f32>(0.0));
        inner_distance = rounded_rect_distance(
            input.local - inset, input.size - 2.0 * inset, inner_radii,
        );
    }
    let aa = max(fwidth(vec2<f32>(distance, inner_distance)), vec2<f32>(0.75));

    if input.pixel.x < input.clip.x || input.pixel.y < input.clip.y ||
       input.pixel.x >= input.clip.z || input.pixel.y >= input.clip.w {
        discard;
    }

    if ring {
        return progress_ring(input);
    }
    if field {
        return color_field(input);
    }
    if silk {
        return silk_ribbon(input);
    }
    if loop_material {
        return silk_loop(input);
    }
    if soft {
        return soft_effect(input, distance, aa.x);
    }
    var coverage = 1.0 - smoothstep(-aa.x, aa.x, distance);
    if track {
        let fill = track_gradient(input);
        if input.material.x > 0.0 && coverage > 0.0 {
            let rgb = button_gloss(input, distance, fill.rgb);
            return vec4<f32>(rgb, fill.a * coverage);
        }
        return vec4<f32>(fill.rgb, fill.a * coverage);
    }
    if width > 0.0 {
        let inner_coverage = 1.0 - smoothstep(-aa.y, aa.y, inner_distance);
        coverage = max(coverage - inner_coverage, 0.0);
    }
    var color = input.color.rgb;
    if input.material.y > 0.0 && coverage > 0.0 {
        color = reflect_panel(input, distance);
    }
    return vec4<f32>(color, input.color.a * coverage);
}
