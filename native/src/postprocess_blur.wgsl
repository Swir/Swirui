struct BlurParams {
    vertical: f32,
    reduction: f32,
    center: f32,
    pair_count: f32,
    // xy = distance and combined weight of two neighboring texels.
    pairs: array<vec4<f32>, 6>,
}

@group(0) @binding(0)
var source_texture: texture_2d<f32>;

@group(0) @binding(1)
var source_sampler: sampler;

@group(0) @binding(2)
var<uniform> params: BlurParams;

struct VertexOutput {
    @builtin(position) position: vec4<f32>,
    @location(0) uv: vec2<f32>,
}

@vertex
fn vs_main(@builtin(vertex_index) vertex_index: u32) -> VertexOutput {
    var positions = array<vec2<f32>, 3>(
        vec2<f32>(-1.0, -3.0),
        vec2<f32>(-1.0, 1.0),
        vec2<f32>(3.0, 1.0),
    );
    var uvs = array<vec2<f32>, 3>(
        vec2<f32>(0.0, 2.0),
        vec2<f32>(0.0, 0.0),
        vec2<f32>(2.0, 0.0),
    );

    var output: VertexOutput;
    output.position = vec4<f32>(positions[vertex_index], 0.0, 1.0);
    output.uv = uvs[vertex_index];
    return output;
}

fn sample_at(uv: vec2<f32>) -> vec4<f32> {
    return textureSampleLevel(source_texture, source_sampler, uv, 0.0);
}

@fragment
fn fs_downsample(input: VertexOutput) -> @location(0) vec4<f32> {
    // A fixed 2:1 grid keeps odd-sized targets in phase. Bilinear reads at
    // ±0.75 yield the symmetric [1, 3, 3, 1] / 8 filter on each axis.
    let texel = vec2<f32>(1.0) / vec2<f32>(textureDimensions(source_texture));
    let uv = input.position.xy * 2.0 * texel;
    let d = 0.75 * texel;
    let cross = vec2<f32>(d.x, -d.y);
    return 0.25 * (sample_at(uv + d) + sample_at(uv - d)
                 + sample_at(uv + cross) + sample_at(uv - cross));
}

@fragment
fn fs_main(input: VertexOutput) -> @location(0) vec4<f32> {
    let axis = vec2<f32>(1.0 - params.vertical, params.vertical);
    let direction = axis / vec2<f32>(textureDimensions(source_texture));
    var color = sample_at(input.uv) * params.center;
    for (var i = 0u; i < u32(params.pair_count); i++) {
        let pair = params.pairs[i];
        let offset = direction * pair.x;
        color += (sample_at(input.uv + offset) + sample_at(input.uv - offset)) * pair.y;
    }
    return color;
}

@fragment
fn fs_upsample(input: VertexOutput) -> @location(0) vec4<f32> {
    let padded_size = params.reduction * vec2<f32>(textureDimensions(source_texture));
    return sample_at(input.position.xy / padded_size);
}
