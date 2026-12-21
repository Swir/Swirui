//! Persistent render targets and GPU post-processing passes.
//!
//! The scene renderer writes into a sampleable offscreen texture before final
//! presentation. Post-processing passes keep their own ping-pong targets and GPU
//! pipelines alive across frames so enabling an effect does not allocate full-size
//! textures or rebuild pipelines every frame.

use wgpu::util::DeviceExt;

const MAX_BLUR_RADIUS_PIXELS: f32 = 512.0;
const BLUR_PAIRS: usize = 6;
const BLUR_PARAM_FLOATS: usize = 4 * (1 + BLUR_PAIRS);

pub(crate) struct OffscreenRenderTarget {
    _texture: wgpu::Texture,
    view: wgpu::TextureView,
    width: u32,
    height: u32,
    generation: u64,
    label: &'static str,
}

impl OffscreenRenderTarget {
    pub(crate) fn new(
        device: &wgpu::Device,
        format: wgpu::TextureFormat,
        width: u32,
        height: u32,
    ) -> Self {
        Self::new_labeled(
            device,
            format,
            width,
            height,
            "SwirUI persistent offscreen scene target",
        )
    }

    fn new_labeled(
        device: &wgpu::Device,
        format: wgpu::TextureFormat,
        width: u32,
        height: u32,
        label: &'static str,
    ) -> Self {
        let (texture, view) = create_target(device, format, width, height, label);
        Self {
            _texture: texture,
            view,
            width,
            height,
            generation: 1,
            label,
        }
    }

    pub(crate) fn resize(
        &mut self,
        device: &wgpu::Device,
        format: wgpu::TextureFormat,
        width: u32,
        height: u32,
    ) -> bool {
        if self.width == width && self.height == height {
            return false;
        }

        let (texture, view) = create_target(device, format, width, height, self.label);
        self._texture = texture;
        self.view = view;
        self.width = width;
        self.height = height;
        self.generation = self.generation.saturating_add(1);
        true
    }

    pub(crate) fn view(&self) -> &wgpu::TextureView {
        &self.view
    }

    pub(crate) fn texture(&self) -> &wgpu::Texture {
        &self._texture
    }

    pub(crate) const fn size(&self) -> (u32, u32) {
        (self.width, self.height)
    }

    pub(crate) const fn generation(&self) -> u64 {
        self.generation
    }
}

struct BlurLevel {
    // At full resolution we read the scene and write the persistent output.
    // At lower resolutions the vertical pass can overwrite the downsampled input.
    reduced: Option<OffscreenRenderTarget>,
    ping_target: OffscreenRenderTarget,
    horizontal_bind_group: wgpu::BindGroup,
    vertical_bind_group: wgpu::BindGroup,
    // Adjacent levels can be filtered in a single queue submission.
    horizontal_params: wgpu::Buffer,
    vertical_params: wgpu::Buffer,
}

#[derive(Clone, Copy)]
struct BlurRegion {
    left: u32,
    top: u32,
    right: u32,
    bottom: u32,
}

impl BlurRegion {
    fn new(
        (width, height): (u32, u32),
        backdrop: Option<[f32; 4]>,
        radius: f32,
        coarsest: usize,
    ) -> Self {
        let Some([x, y, w, h]) = backdrop else {
            return Self {
                left: 0,
                top: 0,
                right: width,
                bottom: height,
            };
        };
        // Keep the Gaussian support plus a conservative four coarse texels
        // for prefiltering, fractional samples, reconstruction and compositing.
        let margin = radius.ceil() as u32 + (4 << coarsest);
        Self {
            left: (x.floor() as u32).saturating_sub(margin),
            top: (y.floor() as u32).saturating_sub(margin),
            right: ((x + w).ceil() as u32).saturating_add(margin).min(width),
            bottom: ((y + h).ceil() as u32).saturating_add(margin).min(height),
        }
    }

    fn scissor(self, level: usize) -> [u32; 4] {
        // Round outwards without shifting the origin of the sampling grid.
        let scale = 1 << level;
        let x = self.left / scale;
        let y = self.top / scale;
        [
            x,
            y,
            self.right.div_ceil(scale) - x,
            self.bottom.div_ceil(scale) - y,
        ]
    }
}

pub(crate) struct SeparableBlur {
    levels: Vec<BlurLevel>,
    output_target: OffscreenRenderTarget,
    sampler: wgpu::Sampler,
    bind_group_layout: wgpu::BindGroupLayout,
    pipeline: wgpu::RenderPipeline,
    downsample: wgpu::RenderPipeline,
    upsample: wgpu::RenderPipeline,
    blend_upsample: wgpu::RenderPipeline,
}

impl SeparableBlur {
    pub(crate) fn new(
        device: &wgpu::Device,
        format: wgpu::TextureFormat,
        width: u32,
        height: u32,
        source_view: &wgpu::TextureView,
    ) -> Self {
        let output_target = OffscreenRenderTarget::new_labeled(
            device,
            format,
            width,
            height,
            "SwirUI persistent blur output target",
        );
        let sampler = device.create_sampler(&wgpu::SamplerDescriptor {
            label: Some("SwirUI post-process linear sampler"),
            mag_filter: wgpu::FilterMode::Linear,
            min_filter: wgpu::FilterMode::Linear,
            ..Default::default()
        });
        let bind_group_layout = device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
            label: Some("SwirUI separable blur bind group layout"),
            entries: &[
                wgpu::BindGroupLayoutEntry {
                    binding: 0,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Texture {
                        sample_type: wgpu::TextureSampleType::Float { filterable: true },
                        view_dimension: wgpu::TextureViewDimension::D2,
                        multisampled: false,
                    },
                    count: None,
                },
                wgpu::BindGroupLayoutEntry {
                    binding: 1,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Sampler(wgpu::SamplerBindingType::Filtering),
                    count: None,
                },
                wgpu::BindGroupLayoutEntry {
                    binding: 2,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Buffer {
                        ty: wgpu::BufferBindingType::Uniform,
                        has_dynamic_offset: false,
                        min_binding_size: None,
                    },
                    count: None,
                },
            ],
        });
        let pipeline_layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
            label: Some("SwirUI separable blur pipeline layout"),
            bind_group_layouts: &[Some(&bind_group_layout)],
            immediate_size: 0,
        });
        let shader = device.create_shader_module(wgpu::ShaderModuleDescriptor {
            label: Some("SwirUI separable Gaussian blur shader"),
            source: wgpu::ShaderSource::Wgsl(include_str!("postprocess_blur.wgsl").into()),
        });
        let make_pipeline = |entry, blend| {
            device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
                label: Some(entry),
                layout: Some(&pipeline_layout),
                vertex: wgpu::VertexState {
                    module: &shader,
                    entry_point: Some("vs_main"),
                    compilation_options: wgpu::PipelineCompilationOptions::default(),
                    buffers: &[],
                },
                primitive: wgpu::PrimitiveState::default(),
                depth_stencil: None,
                multisample: wgpu::MultisampleState::default(),
                fragment: Some(wgpu::FragmentState {
                    module: &shader,
                    entry_point: Some(entry),
                    compilation_options: wgpu::PipelineCompilationOptions::default(),
                    targets: &[Some(wgpu::ColorTargetState {
                        format,
                        blend,
                        write_mask: wgpu::ColorWrites::ALL,
                    })],
                }),
                multiview_mask: None,
                cache: None,
            })
        };
        let mix = wgpu::BlendComponent {
            src_factor: wgpu::BlendFactor::Constant,
            dst_factor: wgpu::BlendFactor::OneMinusConstant,
            operation: wgpu::BlendOperation::Add,
        };
        let mut blur = Self {
            levels: Vec::new(),
            output_target,
            sampler,
            bind_group_layout,
            pipeline: make_pipeline("fs_main", None),
            downsample: make_pipeline("fs_downsample", None),
            upsample: make_pipeline("fs_upsample", None),
            blend_upsample: make_pipeline(
                "fs_upsample",
                Some(wgpu::BlendState {
                    color: mix,
                    alpha: mix,
                }),
            ),
        };
        blur.add_level(device, (width, height), Some(source_view));
        blur
    }

    fn add_level(
        &mut self,
        device: &wgpu::Device,
        (width, height): (u32, u32),
        scene: Option<&wgpu::TextureView>,
    ) {
        let target = |label| {
            OffscreenRenderTarget::new_labeled(
                device,
                self.output_target.texture().format(),
                width,
                height,
                label,
            )
        };
        let ping_target = target("SwirUI persistent blur ping target");
        let reduced = scene
            .is_none()
            .then(|| target("SwirUI reduced blur target"));
        let source = scene
            .or_else(|| reduced.as_ref().map(OffscreenRenderTarget::view))
            .expect("each blur level reads the scene or a reduced target");
        let horizontal_params = create_blur_params_buffer(device, "horizontal");
        let vertical_params = create_blur_params_buffer(device, "vertical");
        let horizontal_bind_group = create_blur_bind_group(
            device,
            &self.bind_group_layout,
            source,
            &self.sampler,
            &horizontal_params,
            "SwirUI horizontal blur bind group",
        );
        let vertical_bind_group = create_blur_bind_group(
            device,
            &self.bind_group_layout,
            ping_target.view(),
            &self.sampler,
            &vertical_params,
            "SwirUI vertical blur bind group",
        );
        self.levels.push(BlurLevel {
            reduced,
            ping_target,
            horizontal_bind_group,
            vertical_bind_group,
            horizontal_params,
            vertical_params,
        });
    }

    pub(crate) fn resize(
        &mut self,
        device: &wgpu::Device,
        format: wgpu::TextureFormat,
        width: u32,
        height: u32,
        source_view: &wgpu::TextureView,
    ) -> bool {
        if !self.output_target.resize(device, format, width, height) {
            return false;
        }
        self.levels.clear();
        self.add_level(device, (width, height), Some(source_view));
        true
    }

    pub(crate) fn encode(
        &mut self,
        device: &wgpu::Device,
        queue: &wgpu::Queue,
        encoder: &mut wgpu::CommandEncoder,
        radius_pixels: f32,
        backdrop: Option<[f32; 4]>,
    ) -> &wgpu::TextureView {
        let mut size = self.output_target.size();
        let (depth, mix) = blur_plan(radius_pixels);
        let coarsest = depth + usize::from(mix > 0.0);
        let region = BlurRegion::new(size, backdrop, radius_pixels, coarsest);
        if region.left >= region.right || region.top >= region.bottom {
            return self.output_target.view();
        }
        // Prefilter before either vertical pass overwrites its reduced input.
        for index in 0..coarsest {
            size = (size.0.div_ceil(2), size.1.div_ceil(2));
            if self.levels.len() == index + 1 {
                self.add_level(device, size, None);
            }
            Self::encode_pass(
                &self.downsample,
                encoder,
                self.levels[index + 1]
                    .reduced
                    .as_ref()
                    .expect("reduced level")
                    .view(),
                &self.levels[index].horizontal_bind_group,
                "SwirUI blur prefilter",
                region.scissor(index + 1),
                None,
            );
        }

        let mut overlay = None;
        for index in (depth..=coarsest).rev() {
            let level = &self.levels[index];
            let mut params = blur_params(radius_pixels, index);
            queue.write_buffer(&level.horizontal_params, 0, &floats_to_bytes(&params));
            params[0] = 1.0; // Vertical axis, same kernel.
            queue.write_buffer(&level.vertical_params, 0, &floats_to_bytes(&params));
            Self::encode_pass(
                &self.pipeline,
                encoder,
                level.ping_target.view(),
                &level.horizontal_bind_group,
                "SwirUI horizontal blur pass",
                region.scissor(index),
                None,
            );
            Self::encode_pass(
                &self.pipeline,
                encoder,
                level.reduced.as_ref().unwrap_or(&self.output_target).view(),
                &level.vertical_bind_group,
                "SwirUI vertical blur pass",
                region.scissor(index),
                if index == 0 { overlay } else { None },
            );
            if index > depth {
                // The horizontal binding now reads the completed coarser image.
                overlay = Some((&self.blend_upsample, &level.horizontal_bind_group, mix));
            } else if index > 0 {
                Self::encode_pass(
                    &self.upsample,
                    encoder,
                    self.output_target.view(),
                    &level.horizontal_bind_group,
                    "SwirUI blur reconstruction",
                    region.scissor(0),
                    overlay,
                );
            }
        }
        self.output_target.view()
    }

    pub(crate) const fn size(&self) -> (u32, u32) {
        self.output_target.size()
    }

    pub(crate) const fn generation(&self) -> u64 {
        self.output_target.generation()
    }

    fn encode_pass(
        pipeline: &wgpu::RenderPipeline,
        encoder: &mut wgpu::CommandEncoder,
        target: &wgpu::TextureView,
        bind_group: &wgpu::BindGroup,
        label: &'static str,
        [x, y, width, height]: [u32; 4],
        overlay: Option<(&wgpu::RenderPipeline, &wgpu::BindGroup, f32)>,
    ) {
        let mut pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
            label: Some(label),
            color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                view: target,
                depth_slice: None,
                resolve_target: None,
                ops: wgpu::Operations {
                    load: wgpu::LoadOp::Clear(wgpu::Color::TRANSPARENT),
                    store: wgpu::StoreOp::Store,
                },
            })],
            depth_stencil_attachment: None,
            timestamp_writes: None,
            occlusion_query_set: None,
            multiview_mask: None,
        });
        pass.set_scissor_rect(x, y, width, height);
        pass.set_pipeline(pipeline);
        pass.set_bind_group(0, bind_group, &[]);
        pass.draw(0..3, 0..1);
        if let Some((blend, coarse, mix)) = overlay {
            // Blend in the final full-resolution pass, with no third render target.
            let t = f64::from(mix);
            pass.set_pipeline(blend);
            pass.set_blend_constant(wgpu::Color {
                r: t,
                g: t,
                b: t,
                a: t,
            });
            pass.set_bind_group(0, coarse, &[]);
            pass.draw(0..3, 0..1);
        }
    }
}

pub(crate) struct BackdropCompositor {
    sampler: wgpu::Sampler,
    bind_group_layout: wgpu::BindGroupLayout,
    pipeline: wgpu::RenderPipeline,
    params: wgpu::Buffer,
    bind_group: wgpu::BindGroup,
}

impl BackdropCompositor {
    pub(crate) fn new(
        device: &wgpu::Device,
        format: wgpu::TextureFormat,
        source_view: &wgpu::TextureView,
    ) -> Self {
        let sampler = device.create_sampler(&wgpu::SamplerDescriptor {
            label: Some("SwirUI backdrop blur linear sampler"),
            mag_filter: wgpu::FilterMode::Linear,
            min_filter: wgpu::FilterMode::Linear,
            ..Default::default()
        });
        let bind_group_layout = device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
            label: Some("SwirUI backdrop compositor bind group layout"),
            entries: &[
                wgpu::BindGroupLayoutEntry {
                    binding: 0,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Texture {
                        sample_type: wgpu::TextureSampleType::Float { filterable: true },
                        view_dimension: wgpu::TextureViewDimension::D2,
                        multisampled: false,
                    },
                    count: None,
                },
                wgpu::BindGroupLayoutEntry {
                    binding: 1,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Sampler(wgpu::SamplerBindingType::Filtering),
                    count: None,
                },
                wgpu::BindGroupLayoutEntry {
                    binding: 2,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Buffer {
                        ty: wgpu::BufferBindingType::Uniform,
                        has_dynamic_offset: false,
                        min_binding_size: None,
                    },
                    count: None,
                },
            ],
        });
        let pipeline_layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
            label: Some("SwirUI backdrop compositor pipeline layout"),
            bind_group_layouts: &[Some(&bind_group_layout)],
            immediate_size: 0,
        });
        let shader = device.create_shader_module(wgpu::ShaderModuleDescriptor {
            label: Some("SwirUI rounded backdrop compositor shader"),
            source: wgpu::ShaderSource::Wgsl(include_str!("backdrop_blur.wgsl").into()),
        });
        let pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label: Some("SwirUI persistent backdrop compositor pipeline"),
            layout: Some(&pipeline_layout),
            vertex: wgpu::VertexState {
                module: &shader,
                entry_point: Some("vs_main"),
                compilation_options: wgpu::PipelineCompilationOptions::default(),
                buffers: &[],
            },
            primitive: wgpu::PrimitiveState::default(),
            depth_stencil: None,
            multisample: wgpu::MultisampleState::default(),
            fragment: Some(wgpu::FragmentState {
                module: &shader,
                entry_point: Some("fs_main"),
                compilation_options: wgpu::PipelineCompilationOptions::default(),
                targets: &[Some(wgpu::ColorTargetState {
                    format,
                    blend: Some(wgpu::BlendState::ALPHA_BLENDING),
                    write_mask: wgpu::ColorWrites::ALL,
                })],
            }),
            multiview_mask: None,
            cache: None,
        });
        let params = device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
            label: Some("SwirUI backdrop compositor parameters"),
            contents: &floats_to_bytes(&[0.0; 12]),
            usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
        });
        let bind_group =
            create_backdrop_bind_group(device, &bind_group_layout, source_view, &sampler, &params);
        Self {
            sampler,
            bind_group_layout,
            pipeline,
            params,
            bind_group,
        }
    }

    pub(crate) fn rebind_source(&mut self, device: &wgpu::Device, source_view: &wgpu::TextureView) {
        self.bind_group = create_backdrop_bind_group(
            device,
            &self.bind_group_layout,
            source_view,
            &self.sampler,
            &self.params,
        );
    }

    pub(crate) fn encode(
        &self,
        queue: &wgpu::Queue,
        encoder: &mut wgpu::CommandEncoder,
        target: &wgpu::TextureView,
        viewport: (u32, u32),
        origin: (f32, f32),
        size: (f32, f32),
        radii: [f32; 4],
    ) {
        let values = backdrop_params(viewport, origin, size, radii);
        queue.write_buffer(&self.params, 0, &floats_to_bytes(&values));
        let mut pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
            label: Some("SwirUI rounded backdrop composite pass"),
            color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                view: target,
                depth_slice: None,
                resolve_target: None,
                ops: wgpu::Operations {
                    load: wgpu::LoadOp::Load,
                    store: wgpu::StoreOp::Store,
                },
            })],
            depth_stencil_attachment: None,
            timestamp_writes: None,
            occlusion_query_set: None,
            multiview_mask: None,
        });
        pass.set_pipeline(&self.pipeline);
        pass.set_bind_group(0, &self.bind_group, &[]);
        pass.draw(0..3, 0..1);
    }
}

pub(crate) fn validate_blur_radius(radius_pixels: f32) -> Result<(), &'static str> {
    if !radius_pixels.is_finite() {
        return Err("post-process blur radius must be finite");
    }
    if !(0.0..=MAX_BLUR_RADIUS_PIXELS).contains(&radius_pixels) {
        return Err("post-process blur radius must be between 0 and 512 physical pixels");
    }
    Ok(())
}

/// Use the last quarter of the kernel's range to ease into the next resolution.
/// At the boundary the old level contributes nothing and can be skipped entirely.
fn blur_plan(mut radius: f32) -> (usize, f32) {
    let limit = (2 * BLUR_PAIRS) as f32;
    let mut depth = 0;
    while radius >= limit {
        radius *= 0.5;
        depth += 1;
    }
    let t = (4.0 * radius / limit - 3.0).max(0.0);
    (depth, t * t * (3.0 - 2.0 * t))
}

fn blur_params(radius: f32, depth: usize) -> [f32; BLUR_PARAM_FLOATS] {
    let reduction = (1_u32 << depth) as f32;
    let radius = radius / reduction;
    let sigma = 0.5 * radius.max(1.0);
    let weight = |x: f32| {
        // Fade the last texel in continuously when animating a fractional radius.
        (-0.5 * (x / sigma).powi(2)).exp() * (radius + 1.0 - x).clamp(0.0, 1.0)
    };
    let mut params = [0.0; BLUR_PARAM_FLOATS];
    params[1] = reduction;
    let mut total = 1.0;
    let mut count = 0;
    for (i, pair) in params[4..].chunks_exact_mut(4).enumerate() {
        let x = (2 * i + 1) as f32;
        let a = weight(x);
        let b = weight(x + 1.0);
        if a + b == 0.0 {
            break;
        }
        // Linear interpolation at the weighted midpoint exactly combines neighbors.
        pair[0] = x + b / (a + b);
        pair[1] = a + b;
        total += 2.0 * pair[1];
        count += 1;
    }
    params[2] = total.recip();
    params[3] = count as f32;
    for pair in params[4..].chunks_exact_mut(4) {
        pair[1] /= total;
    }
    params
}

fn backdrop_params(
    viewport: (u32, u32),
    origin: (f32, f32),
    size: (f32, f32),
    radii: [f32; 4],
) -> [f32; 12] {
    [
        viewport.0.max(1) as f32,
        viewport.1.max(1) as f32,
        origin.0,
        origin.1,
        size.0,
        size.1,
        0.0,
        0.0,
        radii[0],
        radii[1],
        radii[2],
        radii[3],
    ]
}

fn create_target(
    device: &wgpu::Device,
    format: wgpu::TextureFormat,
    width: u32,
    height: u32,
    label: &'static str,
) -> (wgpu::Texture, wgpu::TextureView) {
    let texture = device.create_texture(&wgpu::TextureDescriptor {
        label: Some(label),
        size: wgpu::Extent3d {
            width,
            height,
            depth_or_array_layers: 1,
        },
        mip_level_count: 1,
        sample_count: 1,
        dimension: wgpu::TextureDimension::D2,
        format,
        usage: wgpu::TextureUsages::RENDER_ATTACHMENT
            | wgpu::TextureUsages::TEXTURE_BINDING
            | wgpu::TextureUsages::COPY_SRC,
        view_formats: &[],
    });
    let view = texture.create_view(&wgpu::TextureViewDescriptor::default());
    (texture, view)
}

fn create_blur_params_buffer(device: &wgpu::Device, axis: &str) -> wgpu::Buffer {
    device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
        label: Some(&format!("SwirUI {axis} blur parameters")),
        contents: &floats_to_bytes(&[0.0; BLUR_PARAM_FLOATS]),
        usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
    })
}

fn create_blur_bind_group(
    device: &wgpu::Device,
    layout: &wgpu::BindGroupLayout,
    source_view: &wgpu::TextureView,
    sampler: &wgpu::Sampler,
    params: &wgpu::Buffer,
    label: &'static str,
) -> wgpu::BindGroup {
    device.create_bind_group(&wgpu::BindGroupDescriptor {
        label: Some(label),
        layout,
        entries: &[
            wgpu::BindGroupEntry {
                binding: 0,
                resource: wgpu::BindingResource::TextureView(source_view),
            },
            wgpu::BindGroupEntry {
                binding: 1,
                resource: wgpu::BindingResource::Sampler(sampler),
            },
            wgpu::BindGroupEntry {
                binding: 2,
                resource: params.as_entire_binding(),
            },
        ],
    })
}

fn create_backdrop_bind_group(
    device: &wgpu::Device,
    layout: &wgpu::BindGroupLayout,
    source_view: &wgpu::TextureView,
    sampler: &wgpu::Sampler,
    params: &wgpu::Buffer,
) -> wgpu::BindGroup {
    device.create_bind_group(&wgpu::BindGroupDescriptor {
        label: Some("SwirUI backdrop compositor bind group"),
        layout,
        entries: &[
            wgpu::BindGroupEntry {
                binding: 0,
                resource: wgpu::BindingResource::TextureView(source_view),
            },
            wgpu::BindGroupEntry {
                binding: 1,
                resource: wgpu::BindingResource::Sampler(sampler),
            },
            wgpu::BindGroupEntry {
                binding: 2,
                resource: params.as_entire_binding(),
            },
        ],
    })
}

fn floats_to_bytes(values: &[f32]) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(std::mem::size_of_val(values));
    for value in values {
        bytes.extend_from_slice(&value.to_ne_bytes());
    }
    bytes
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn validates_physical_blur_radius_budget() {
        assert!(validate_blur_radius(0.0).is_ok());
        assert!(validate_blur_radius(64.0).is_ok());
        assert!(validate_blur_radius(320.0).is_ok());
        assert!(validate_blur_radius(512.0).is_ok());
        assert!(validate_blur_radius(-0.01).is_err());
        assert!(validate_blur_radius(512.01).is_err());
        assert!(validate_blur_radius(f32::NAN).is_err());
        assert!(validate_blur_radius(f32::INFINITY).is_err());
    }

    #[test]
    fn blur_shader_validates_and_matches_the_uniform_size() {
        use naga::valid::{Capabilities, ValidationFlags, Validator};

        let module = naga::front::wgsl::parse_str(include_str!("postprocess_blur.wgsl")).unwrap();
        Validator::new(ValidationFlags::all(), Capabilities::empty())
            .validate(&module)
            .unwrap();
        let (_, params) = module
            .global_variables
            .iter()
            .find(|(_, var)| var.name.as_deref() == Some("params"))
            .unwrap();
        let naga::TypeInner::Struct { span, .. } = &module.types[params.ty].inner else {
            panic!("expected a blur uniform struct");
        };
        assert_eq!(*span as usize, size_of::<[f32; BLUR_PARAM_FLOATS]>());
    }

    #[test]
    fn blur_pairs_cover_every_texel_with_normalized_symmetric_weights() {
        for radius in [0.0, 0.25, 1.0, 2.5, 7.75, 11.0, 12.0] {
            let params = blur_params(radius, 0);
            assert_eq!(params[0..2], [0.0, 1.0]);
            let mut total = params[2];
            let mut previous = total;
            for (i, pair) in params[4..].chunks_exact(4).enumerate() {
                let start = (2 * i + 1) as f32;
                if start > radius.ceil() {
                    assert_eq!(pair[1], 0.0);
                    continue;
                }
                let fraction = pair[0] - start;
                let a = (1.0 - fraction) * pair[1];
                let b = fraction * pair[1];
                assert!(previous >= a && a > 0.0 && a >= b);
                assert_eq!(b > 0.0, start < radius);
                previous = b;
                total += 2.0 * (a + b);
            }
            assert!((total - 1.0).abs() < 1e-6);
            assert_eq!(params[3], (radius / 2.0).ceil());
        }
    }

    #[test]
    fn blur_preserves_physical_radius_with_a_bounded_number_of_samples() {
        for (radius, depth) in [
            (1.0, 0),
            (12.0, 1),
            (12.25, 1),
            (24.0, 2),
            (64.0, 3),
            (512.0, 6),
        ] {
            assert_eq!(blur_plan(radius), (depth, 0.0));
            let params = blur_params(radius, depth);
            assert_eq!(params[1], (1_u32 << depth) as f32);
            assert_eq!(params[3], (radius / params[1] / 2.0).ceil());
            assert!(params[3] <= BLUR_PAIRS as f32);
        }
    }

    #[test]
    fn blur_region_includes_filter_support_and_rounds_outwards_on_odd_levels() {
        let region = BlurRegion::new((501, 247), Some([79.8, 180.5, 120.6, 60.0]), 10.5, 1);
        assert_eq!(region.scissor(0), [60, 161, 160, 86]);
        assert_eq!(region.scissor(1), [30, 80, 80, 44]);
        let clipped = BlurRegion::new((501, 247), Some([-10.0, -5.0, 50.0, 40.0]), 8.0, 0);
        assert_eq!(clipped.scissor(0), [0, 0, 52, 47]);
        let entire = BlurRegion::new((501, 247), None, 48.0, 3);
        assert_eq!(entire.scissor(3), [0, 0, 63, 31]);
    }

    #[test]
    fn blur_crossfades_only_adjacent_levels_without_a_step_at_the_boundary() {
        for depth in 0..6 {
            let scale = (1_u32 << depth) as f32;
            assert_eq!(blur_plan(9.0 * scale), (depth, 0.0));
            assert_eq!(blur_plan(10.5 * scale), (depth, 0.5));
            let (fine, weight) = blur_plan(11.999 * scale);
            assert_eq!(fine, depth);
            assert!((0.99999..=1.0).contains(&weight));
            assert_eq!(blur_plan(12.0 * scale), (depth + 1, 0.0));
        }
    }

    #[test]
    fn backdrop_uniform_layout_keeps_wgsl_alignment_padding() {
        let values = backdrop_params(
            (800, 600),
            (20.0, 30.0),
            (200.0, 120.0),
            [8.0, 10.0, 12.0, 14.0],
        );
        assert_eq!(values[0..6], [800.0, 600.0, 20.0, 30.0, 200.0, 120.0]);
        assert_eq!(values[6..8], [0.0, 0.0]);
        assert_eq!(values[8..12], [8.0, 10.0, 12.0, 14.0]);
    }
}
