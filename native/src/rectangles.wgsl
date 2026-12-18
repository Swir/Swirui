struct FrameUniforms {
    viewport: vec2<f32>,
    padding: vec2<f32>,
};

struct RectInstance {
    rect: vec4<f32>,
    color: vec4<f32>,
    radii: vec4<f32>,
    clip: vec4<f32>,
    material: vec4<f32>, // outline in pixels, reflection strength, normalized tilt X and Y
};

@group(0) @binding(0)
var<uniform> frame: FrameUniforms;

@group(0) @binding(1)
var<storage, read> rectangles: array<RectInstance>;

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

@fragment
fn fs_main(input: VertexOutput) -> @location(0) vec4<f32> {
    let distance = rounded_rect_distance(input.local, input.size, input.radii);
    // Filled rectangles only need the outer distance. Compute both derivatives
    // in uniform control flow, before clipping can discard a quad neighbour.
    let width = input.material.x;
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

    var coverage = 1.0 - smoothstep(-aa.x, aa.x, distance);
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
