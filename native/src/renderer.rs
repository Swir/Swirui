#[cfg(target_os = "windows")]
use crate::color_filter::{validate_color_matrix, ColorMatrixFilter};
#[cfg(target_os = "windows")]
use crate::custom_effect::{validate_custom_shader_parameters, CustomShaderPass};
use crate::image::ImageInstance;
#[cfg(target_os = "windows")]
use crate::image::ImageSystem;
use crate::postprocess::validate_blur_radius;
#[cfg(target_os = "windows")]
use crate::postprocess::{BackdropCompositor, OffscreenRenderTarget, SeparableBlur};
#[cfg(target_os = "windows")]
use crate::shape::ShapeSystem;
use crate::shape::ShapeVertex;
use crate::text::TextInstance;
#[cfg(target_os = "windows")]
use crate::text::TextSystem;
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;

#[cfg(target_os = "windows")]
use raw_window_handle::{RawWindowHandle, Win32WindowHandle, WindowsDisplayHandle};
#[cfg(target_os = "windows")]
use std::num::NonZeroIsize;
#[cfg(target_os = "windows")]
use wgpu::util::DeviceExt;

type RectangleInstance = Vec<f32>;
type BackdropRegion = Vec<f32>;
type EffectCacheCounts = (usize, usize, usize, usize, usize);
const LEGACY_RECTANGLE_INSTANCE_FLOATS: usize = 12;
const RECTANGLE_INSTANCE_FLOATS: usize = 16;
const OUTLINED_RECTANGLE_INSTANCE_FLOATS: usize = RECTANGLE_INSTANCE_FLOATS + 1;
// A ribbon carries accent and raised RGBA, clip, opacity and glint position.
const SILK_INSTANCE_FLOATS: usize = RECTANGLE_INSTANCE_FLOATS + 2;
const SILK_TAG: f32 = 1.5; // Above reflection tilt and below the first track tag.
// A ring uses the two color lanes for track and fill, followed by the common
// clip, relative thickness, progress and facet count. The GPU stride is unchanged.
const RING_INSTANCE_FLOATS: usize = RECTANGLE_INSTANCE_FLOATS + 3;
const RING_TAG: f32 = -2.0; // Outside the legal range of reflection tilt.
// Input only. A continuous sweep appends this tag to the ring header and
// uses the same offset/RGBA stop layout as a gradient track.
const SWEEP_RING_TAG: f32 = -2.0;
const REFLECTIVE_RECTANGLE_INSTANCE_FLOATS: usize = RECTANGLE_INSTANCE_FLOATS + 4;
// Two straight RGBA colors and clip, then [opacity, phase, twist, tag].
const SILK_LOOP_TAG: f32 = 1.625;
// A soft shadow/glow uses the same full record, with [blur, 0, 0, tag].
const SOFT_EFFECT_TAG: f32 = 1.75; // Between silk and the first track tag.
// Fields carry opacity, kind, grid columns, grid rows and a required tag.
const COLOR_FIELD_INSTANCE_FLOATS: usize = RECTANGLE_INSTANCE_FLOATS + 5;
const COLOR_FIELD_TAG: f32 = 1.25; // Between reflection tilt and silk.
const CHECKERBOARD_KIND: f32 = 5.0;
const COLOR_WHEEL_KIND: f32 = 6.0;
// Tracks reuse the color lane for normalized axis endpoints. Each stop adds
// an offset lane followed by straight RGBA, after the ordinary instance header.
const TRACK_HEADER_FLOATS: usize = RECTANGLE_INSTANCE_FLOATS + 4;
const TRACK_STOP_FLOATS: usize = 8;
const TRACK_TAG: f32 = 2.0;
// Input only. Both materials use TRACK_TAG + palette offset on the GPU.
const GLOSS_TRACK_TAG: f32 = 3.0;
// RectInstance in rectangles.wgsl uses five 16-byte lanes, including material settings.
const RECTANGLE_GPU_STRIDE: usize = 5 * std::mem::size_of::<[f32; 4]>();
const COLOR_STRIDE: usize = std::mem::size_of::<[f32; 4]>();
const COLORS_PER_RECORD: usize = RECTANGLE_GPU_STRIDE / COLOR_STRIDE;
const BACKDROP_REGION_FLOATS: usize = 9;
const INITIAL_RECTANGLE_CAPACITY: usize = 16;
const UNBOUNDED_CLIP: [f32; 4] = [-1.0e9, -1.0e9, 1.0e9, 1.0e9];

#[cfg(target_os = "windows")]
struct PersistentGpuContext {
    _instance: wgpu::Instance,
    surface: wgpu::Surface<'static>,
    device: wgpu::Device,
    queue: wgpu::Queue,
    config: wgpu::SurfaceConfiguration,
    offscreen_target: OffscreenRenderTarget,
    postprocess_blur: Option<SeparableBlur>,
    postprocess_blur_radius: f32,
    color_filter: Option<ColorMatrixFilter>,
    color_filter_enabled: bool,
    color_filter_uses_blur: bool,
    custom_shader: Option<CustomShaderPass>,
    custom_shader_enabled: bool,
    custom_shader_source_dirty: bool,
    backdrop_compositor: Option<BackdropCompositor>,
    effect_cache_token: Option<u64>,
    effect_cache_background: Option<[f64; 4]>,
    effect_cache_counts: Option<EffectCacheCounts>,
    effect_cache_hits: u64,
    effect_cache_misses: u64,
    present_blitter: wgpu::util::TextureBlitter,
    frame_buffer: wgpu::Buffer,
    bind_group_layout: wgpu::BindGroupLayout,
    pipeline: wgpu::RenderPipeline,
    rectangle_buffer: wgpu::Buffer,
    rectangle_bind_group: wgpu::BindGroup,
    rectangle_capacity: usize,
    text_system: TextSystem,
    image_system: ImageSystem,
    shape_system: ShapeSystem,
    adapter_name: String,
    graphics_backend: String,
}

#[cfg(target_os = "windows")]
impl PersistentGpuContext {
    fn new(hwnd: isize, width: u32, height: u32) -> PyResult<Self> {
        Self::new_configured(hwnd, width, height, "auto_vsync", 1)
    }

    fn new_configured(
        hwnd: isize,
        width: u32,
        height: u32,
        presentation_mode: &str,
        maximum_frame_latency: u32,
    ) -> PyResult<Self> {
        validate_dimensions(width, height)?;
        validate_frame_latency(maximum_frame_latency)?;
        let present_mode = parse_present_mode(presentation_mode)?;

        let instance = wgpu::Instance::new(wgpu::InstanceDescriptor::new_without_display_handle());
        let surface = create_win32_surface(&instance, hwnd)?;
        let adapter = request_present_adapter(&instance, &surface)?;
        let info = adapter.get_info();
        let (device, queue) = pollster::block_on(adapter.request_device(&wgpu::DeviceDescriptor {
            label: Some("SwirUI persistent GPU device"),
            ..Default::default()
        }))
        .map_err(|error| PyRuntimeError::new_err(format!("GPU device creation failed: {error}")))?;

        let mut config = surface
            .get_default_config(&adapter, width, height)
            .ok_or_else(|| {
                PyRuntimeError::new_err("The selected GPU cannot configure this surface.")
            })?;
        config.present_mode = present_mode;
        config.desired_maximum_frame_latency = maximum_frame_latency;
        surface.configure(&device, &config);

        let offscreen_target = OffscreenRenderTarget::new(&device, config.format, width, height);
        let present_blitter = wgpu::util::TextureBlitter::new(&device, config.format);
        let frame_uniforms = floats_to_bytes(&[width as f32, height as f32, 0.0, 0.0]);
        let frame_buffer = device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
            label: Some("SwirUI persistent frame uniforms"),
            contents: &frame_uniforms,
            usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
        });

        let bind_group_layout = device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
            label: Some("SwirUI rectangle bind group layout"),
            entries: &[
                wgpu::BindGroupLayoutEntry {
                    binding: 0,
                    visibility: wgpu::ShaderStages::VERTEX,
                    ty: wgpu::BindingType::Buffer {
                        ty: wgpu::BufferBindingType::Uniform,
                        has_dynamic_offset: false,
                        min_binding_size: None,
                    },
                    count: None,
                },
                wgpu::BindGroupLayoutEntry {
                    binding: 1,
                    visibility: wgpu::ShaderStages::VERTEX,
                    ty: wgpu::BindingType::Buffer {
                        ty: wgpu::BufferBindingType::Storage { read_only: true },
                        has_dynamic_offset: false,
                        min_binding_size: None,
                    },
                    count: None,
                },
                // A second read-only view of the same allocation. Palette entries
                // follow all drawable records and are addressed as RGBA vectors.
                wgpu::BindGroupLayoutEntry {
                    binding: 2,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Buffer {
                        ty: wgpu::BufferBindingType::Storage { read_only: true },
                        has_dynamic_offset: false,
                        min_binding_size: None,
                    },
                    count: None,
                },
            ],
        });
        let pipeline_layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
            label: Some("SwirUI rectangle pipeline layout"),
            bind_group_layouts: &[Some(&bind_group_layout)],
            immediate_size: 0,
        });
        let shader = device.create_shader_module(wgpu::ShaderModuleDescriptor {
            label: Some("SwirUI rounded rectangle shader"),
            source: wgpu::ShaderSource::Wgsl(include_str!("rectangles.wgsl").into()),
        });
        let pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label: Some("SwirUI persistent rounded rectangle pipeline"),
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
                    format: config.format,
                    blend: Some(wgpu::BlendState::ALPHA_BLENDING),
                    write_mask: wgpu::ColorWrites::ALL,
                })],
            }),
            multiview_mask: None,
            cache: None,
        });
        let rectangle_capacity = INITIAL_RECTANGLE_CAPACITY;
        let rectangle_buffer = create_rectangle_buffer(&device, rectangle_capacity);
        let rectangle_bind_group = create_rectangle_bind_group(
            &device,
            &bind_group_layout,
            &frame_buffer,
            &rectangle_buffer,
        );
        let text_system = TextSystem::new(&device, &queue, config.format, width, height);
        let image_system = ImageSystem::new(&device, config.format);
        let shape_system = ShapeSystem::new(&device, config.format, &frame_buffer);

        Ok(Self {
            _instance: instance,
            surface,
            device,
            queue,
            config,
            offscreen_target,
            postprocess_blur: None,
            postprocess_blur_radius: 0.0,
            color_filter: None,
            color_filter_enabled: false,
            color_filter_uses_blur: false,
            custom_shader: None,
            custom_shader_enabled: false,
            custom_shader_source_dirty: false,
            backdrop_compositor: None,
            effect_cache_token: None,
            effect_cache_background: None,
            effect_cache_counts: None,
            effect_cache_hits: 0,
            effect_cache_misses: 0,
            present_blitter,
            frame_buffer,
            bind_group_layout,
            pipeline,
            rectangle_buffer,
            rectangle_bind_group,
            rectangle_capacity,
            text_system,
            image_system,
            shape_system,
            adapter_name: info.name,
            graphics_backend: info.backend.to_string(),
        })
    }

    fn resize(&mut self, width: u32, height: u32) -> PyResult<()> {
        validate_dimensions(width, height)?;
        self.config.width = width;
        self.config.height = height;
        self.surface.configure(&self.device, &self.config);
        let offscreen_resized =
            self.offscreen_target
                .resize(&self.device, self.config.format, width, height);
        if offscreen_resized {
            if let Some(blur) = &mut self.postprocess_blur {
                if blur.resize(
                    &self.device,
                    self.config.format,
                    width,
                    height,
                    self.offscreen_target.view(),
                ) {
                    self.backdrop_compositor = None;
                }
            }
            if let Some(filter) = &mut self.color_filter {
                filter.resize(
                    &self.device,
                    self.config.format,
                    width,
                    height,
                    self.offscreen_target.view(),
                );
                self.color_filter_uses_blur = false;
            }
            if let Some(effect) = &mut self.custom_shader {
                effect.resize(
                    &self.device,
                    self.config.format,
                    width,
                    height,
                    self.offscreen_target.view(),
                );
                self.custom_shader_source_dirty = true;
            }
            self.invalidate_effect_cache();
        }
        let frame_uniforms = floats_to_bytes(&[width as f32, height as f32, 0.0, 0.0]);
        self.queue
            .write_buffer(&self.frame_buffer, 0, &frame_uniforms);
        self.text_system.resize(&self.queue, width, height);
        Ok(())
    }

    fn configure_presentation(
        &mut self,
        presentation_mode: &str,
        maximum_frame_latency: u32,
    ) -> PyResult<()> {
        validate_frame_latency(maximum_frame_latency)?;
        self.config.present_mode = parse_present_mode(presentation_mode)?;
        self.config.desired_maximum_frame_latency = maximum_frame_latency;
        self.surface.configure(&self.device, &self.config);
        Ok(())
    }

    fn set_postprocess_blur_radius(&mut self, radius_pixels: f32) -> PyResult<()> {
        validate_blur_radius(radius_pixels).map_err(PyValueError::new_err)?;
        if self.postprocess_blur_radius == radius_pixels {
            return Ok(());
        }
        self.ensure_blur_pipeline();
        self.postprocess_blur_radius = radius_pixels;
        self.custom_shader_source_dirty = true;
        Ok(())
    }

    fn ensure_blur_pipeline(&mut self) {
        if self.postprocess_blur.is_none() {
            self.postprocess_blur = Some(SeparableBlur::new(
                &self.device,
                self.config.format,
                self.config.width,
                self.config.height,
                self.offscreen_target.view(),
            ));
        }
    }

    fn set_color_filter(&mut self, values: &[f32]) -> PyResult<()> {
        validate_color_matrix(values).map_err(PyValueError::new_err)?;
        if let Some(filter) = &mut self.color_filter {
            filter.set_matrix(&self.queue, values);
            filter.rebind_source(&self.device, self.offscreen_target.view());
        } else {
            self.color_filter = Some(ColorMatrixFilter::new(
                &self.device,
                &self.queue,
                self.config.format,
                self.config.width,
                self.config.height,
                self.offscreen_target.view(),
                values,
            ));
        }
        self.color_filter_enabled = true;
        self.color_filter_uses_blur = false;
        self.custom_shader_source_dirty = true;
        Ok(())
    }

    fn clear_color_filter(&mut self) {
        if self.color_filter_enabled {
            self.color_filter_enabled = false;
            self.custom_shader_source_dirty = true;
        }
    }

    fn set_custom_shader(&mut self, source: &str, parameters: &[f32]) -> PyResult<()> {
        validate_custom_shader_parameters(parameters).map_err(PyValueError::new_err)?;
        if let Some(effect) = &mut self.custom_shader {
            effect
                .set_shader(&self.device, self.config.format, source)
                .map_err(PyValueError::new_err)?;
            effect
                .set_parameters(&self.queue, parameters)
                .map_err(PyValueError::new_err)?;
        } else {
            self.custom_shader = Some(
                CustomShaderPass::new(
                    &self.device,
                    &self.queue,
                    self.config.format,
                    self.config.width,
                    self.config.height,
                    self.offscreen_target.view(),
                    source,
                    parameters,
                )
                .map_err(PyValueError::new_err)?,
            );
        }
        self.custom_shader_enabled = true;
        self.custom_shader_source_dirty = true;
        Ok(())
    }

    fn clear_custom_shader(&mut self) {
        self.custom_shader_enabled = false;
    }

    fn register_image_rgba(
        &mut self,
        resource_id: String,
        width: u32,
        height: u32,
        rgba: &[u8],
    ) -> PyResult<()> {
        self.image_system.register_rgba(
            &self.device,
            &self.queue,
            resource_id,
            width,
            height,
            rgba,
        )?;
        self.invalidate_effect_cache();
        Ok(())
    }

    fn unregister_image(&mut self, resource_id: &str) -> bool {
        let removed = self.image_system.unregister(resource_id);
        if removed {
            self.invalidate_effect_cache();
        }
        removed
    }

    fn clear(&mut self, red: f64, green: f64, blue: f64, alpha: f64) -> PyResult<()> {
        validate_color(red, green, blue, alpha)?;
        self.invalidate_effect_cache();
        let frame = acquire_surface_texture(&self.surface)?;
        let view = frame
            .texture
            .create_view(&wgpu::TextureViewDescriptor::default());
        let mut encoder = self
            .device
            .create_command_encoder(&wgpu::CommandEncoderDescriptor {
                label: Some("SwirUI persistent clear encoder"),
            });
        {
            let _render_pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                label: Some("SwirUI persistent offscreen clear pass"),
                color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                    view: self.offscreen_target.view(),
                    depth_slice: None,
                    resolve_target: None,
                    ops: wgpu::Operations {
                        load: wgpu::LoadOp::Clear(wgpu::Color {
                            r: red,
                            g: green,
                            b: blue,
                            a: alpha,
                        }),
                        store: wgpu::StoreOp::Store,
                    },
                })],
                depth_stencil_attachment: None,
                timestamp_writes: None,
                occlusion_query_set: None,
                multiview_mask: None,
            });
        }
        let presentation_source = self.encode_postprocess(&mut encoder);
        self.present_blitter
            .copy(&self.device, &mut encoder, &presentation_source, &view);
        self.queue.submit([encoder.finish()]);
        self.queue.present(frame);
        Ok(())
    }

    fn draw_rectangles(
        &mut self,
        rectangles: &[RectangleInstance],
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<usize> {
        let (rectangle_count, _text_count, _image_count, _shape_count) = self
            .draw_scene_with_paths(
                rectangles,
                &[],
                &[],
                &[],
                background_red,
                background_green,
                background_blue,
                background_alpha,
            )?;
        Ok(rectangle_count)
    }

    fn draw_scene(
        &mut self,
        rectangles: &[RectangleInstance],
        texts: &[TextInstance],
        images: &[ImageInstance],
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<(usize, usize, usize)> {
        let (rectangle_count, text_count, image_count, _shape_count) = self.draw_scene_with_paths(
            rectangles,
            texts,
            images,
            &[],
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )?;
        Ok((rectangle_count, text_count, image_count))
    }

    fn draw_scene_with_paths(
        &mut self,
        rectangles: &[RectangleInstance],
        texts: &[TextInstance],
        images: &[ImageInstance],
        shapes: &[ShapeVertex],
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<(usize, usize, usize, usize)> {
        validate_color(
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )?;
        self.invalidate_effect_cache();
        if !rectangles.is_empty() {
            let records = validate_rectangles(rectangles)?;
            self.ensure_rectangle_capacity(records)?;
            let rectangle_data = rectangle_bytes(rectangles);
            self.queue
                .write_buffer(&self.rectangle_buffer, 0, &rectangle_data);
        }
        if rectangles.is_empty() && texts.is_empty() && images.is_empty() && shapes.is_empty() {
            self.clear(
                background_red,
                background_green,
                background_blue,
                background_alpha,
            )?;
            return Ok((0, 0, 0, 0));
        }
        if !texts.is_empty() {
            self.text_system.prepare(&self.device, &self.queue, texts)?;
        }
        let images_prepared = self.image_system.prepare_vertices(
            &self.device,
            &self.queue,
            images,
            self.config.width,
            self.config.height,
        )?;
        let shapes_prepared =
            self.shape_system
                .prepare_vertices(&self.device, &self.queue, shapes)?;

        let frame = acquire_surface_texture(&self.surface)?;
        let view = frame
            .texture
            .create_view(&wgpu::TextureViewDescriptor::default());
        let mut encoder = self
            .device
            .create_command_encoder(&wgpu::CommandEncoderDescriptor {
                label: Some("SwirUI persistent scene encoder"),
            });
        {
            let mut render_pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                label: Some("SwirUI persistent offscreen scene pass"),
                color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                    view: self.offscreen_target.view(),
                    depth_slice: None,
                    resolve_target: None,
                    ops: wgpu::Operations {
                        load: wgpu::LoadOp::Clear(wgpu::Color {
                            r: background_red,
                            g: background_green,
                            b: background_blue,
                            a: background_alpha,
                        }),
                        store: wgpu::StoreOp::Store,
                    },
                })],
                depth_stencil_attachment: None,
                timestamp_writes: None,
                occlusion_query_set: None,
                multiview_mask: None,
            });

            if !rectangles.is_empty() {
                render_pass.set_pipeline(&self.pipeline);
                render_pass.set_bind_group(0, &self.rectangle_bind_group, &[]);
                render_pass.draw(0..6, 0..rectangles.len() as u32);
            }
            if shapes_prepared {
                self.shape_system.render(&mut render_pass, shapes.len())?;
            }
            if images_prepared {
                self.image_system.render(&mut render_pass, images)?;
            }
            if !texts.is_empty() {
                self.text_system.render(&mut render_pass)?;
            }
        }

        let presentation_source = self.encode_postprocess(&mut encoder);
        self.present_blitter
            .copy(&self.device, &mut encoder, &presentation_source, &view);
        self.queue.submit([encoder.finish()]);
        self.queue.present(frame);
        if !texts.is_empty() {
            self.text_system.trim();
        }
        Ok((
            rectangles.len(),
            texts.len(),
            images.len(),
            shapes.len() / 3,
        ))
    }

    fn draw_scene_with_backdrops(
        &mut self,
        rectangle_segments: &[Vec<RectangleInstance>],
        text_segments: &[Vec<TextInstance>],
        image_segments: &[Vec<ImageInstance>],
        shape_segments: &[Vec<ShapeVertex>],
        backdrops: &[BackdropRegion],
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<EffectCacheCounts> {
        self.draw_scene_with_backdrops_impl(
            rectangle_segments,
            text_segments,
            image_segments,
            shape_segments,
            backdrops,
            None,
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )
    }

    fn draw_scene_with_backdrops_cached(
        &mut self,
        rectangle_segments: &[Vec<RectangleInstance>],
        text_segments: &[Vec<TextInstance>],
        image_segments: &[Vec<ImageInstance>],
        shape_segments: &[Vec<ShapeVertex>],
        backdrops: &[BackdropRegion],
        effect_cache_token: u64,
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<EffectCacheCounts> {
        self.draw_scene_with_backdrops_impl(
            rectangle_segments,
            text_segments,
            image_segments,
            shape_segments,
            backdrops,
            Some(effect_cache_token),
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )
    }

    #[allow(clippy::too_many_arguments)]
    fn draw_scene_with_backdrops_impl(
        &mut self,
        rectangle_segments: &[Vec<RectangleInstance>],
        text_segments: &[Vec<TextInstance>],
        image_segments: &[Vec<ImageInstance>],
        shape_segments: &[Vec<ShapeVertex>],
        backdrops: &[BackdropRegion],
        effect_cache_token: Option<u64>,
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<EffectCacheCounts> {
        let boundaries: Vec<_> = backdrops.iter().cloned().map(Some).collect();
        validate_backdrop_segments(
            rectangle_segments,
            text_segments,
            image_segments,
            shape_segments,
            backdrops,
        )?;
        self.draw_scene_ordered_impl(
            rectangle_segments,
            text_segments,
            image_segments,
            shape_segments,
            &boundaries,
            effect_cache_token,
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )
    }

    #[allow(clippy::too_many_arguments)]
    fn draw_scene_ordered_impl(
        &mut self,
        rectangle_segments: &[Vec<RectangleInstance>],
        text_segments: &[Vec<TextInstance>],
        image_segments: &[Vec<ImageInstance>],
        shape_segments: &[Vec<ShapeVertex>],
        backdrops: &[Option<BackdropRegion>],
        effect_cache_token: Option<u64>,
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<EffectCacheCounts> {
        validate_color(
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )?;
        validate_ordered_segments(
            rectangle_segments,
            text_segments,
            image_segments,
            shape_segments,
            backdrops,
        )?;

        let background = [
            background_red,
            background_green,
            background_blue,
            background_alpha,
        ];
        if let Some(token) = effect_cache_token {
            if self.effect_cache_token == Some(token)
                && self.effect_cache_background == Some(background)
            {
                if let Some(counts) = self.effect_cache_counts {
                    self.present_offscreen()?;
                    self.effect_cache_hits = self.effect_cache_hits.saturating_add(1);
                    return Ok(counts);
                }
            }
            self.effect_cache_misses = self.effect_cache_misses.saturating_add(1);
        } else {
            self.invalidate_effect_cache();
        }

        let frame = acquire_surface_texture(&self.surface)?;
        let view = frame
            .texture
            .create_view(&wgpu::TextureViewDescriptor::default());
        let clear_color = wgpu::Color {
            r: background_red,
            g: background_green,
            b: background_blue,
            a: background_alpha,
        };
        let mut rectangle_count = 0;
        let mut text_count = 0;
        let mut image_count = 0;
        let mut shape_count = 0;

        for segment_index in 0..rectangle_segments.len() {
            let counts = self.draw_segment_to_offscreen(
                &rectangle_segments[segment_index],
                &text_segments[segment_index],
                &image_segments[segment_index],
                &shape_segments[segment_index],
                (segment_index == 0).then_some(clear_color),
            )?;
            rectangle_count += counts.0;
            text_count += counts.1;
            image_count += counts.2;
            shape_count += counts.3;

            if let Some(Some(backdrop)) = backdrops.get(segment_index) {
                self.composite_backdrop(backdrop)?;
            }
        }

        let mut encoder = self
            .device
            .create_command_encoder(&wgpu::CommandEncoderDescriptor {
                label: Some("SwirUI backdrop presentation encoder"),
            });
        let presentation_source = self.encode_postprocess(&mut encoder);
        self.present_blitter
            .copy(&self.device, &mut encoder, &presentation_source, &view);
        self.queue.submit([encoder.finish()]);
        self.queue.present(frame);

        let counts = (
            rectangle_count,
            text_count,
            image_count,
            shape_count,
            backdrops.iter().filter(|region| region.is_some()).count(),
        );
        if let Some(token) = effect_cache_token {
            self.effect_cache_token = Some(token);
            self.effect_cache_background = Some(background);
            self.effect_cache_counts = Some(counts);
        }
        Ok(counts)
    }

    // Diagnostic readback of the composited scene before final full-frame effects.
    fn read_scene_rgba(&self) -> PyResult<(u32, u32, Vec<u8>)> {
        let (width, height) = self.offscreen_target.size();
        if u64::from(width) * u64::from(height) > 16_777_216 {
            return Err(PyValueError::new_err(
                "Scene readback is limited to 16 megapixels.",
            ));
        }
        let bgra = match self.config.format {
            wgpu::TextureFormat::Bgra8Unorm | wgpu::TextureFormat::Bgra8UnormSrgb => true,
            wgpu::TextureFormat::Rgba8Unorm | wgpu::TextureFormat::Rgba8UnormSrgb => false,
            _ => {
                return Err(PyRuntimeError::new_err(
                    "Scene readback requires an RGBA8/BGRA8 target.",
                ))
            }
        };
        let row_bytes = width * 4;
        let padded = row_bytes.div_ceil(wgpu::COPY_BYTES_PER_ROW_ALIGNMENT)
            * wgpu::COPY_BYTES_PER_ROW_ALIGNMENT;
        let buffer = self.device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("SwirUI diagnostic readback"),
            size: u64::from(padded) * u64::from(height),
            usage: wgpu::BufferUsages::COPY_DST | wgpu::BufferUsages::MAP_READ,
            mapped_at_creation: false,
        });
        let mut encoder = self
            .device
            .create_command_encoder(&wgpu::CommandEncoderDescriptor {
                label: Some("SwirUI diagnostic readback encoder"),
            });
        encoder.copy_texture_to_buffer(
            wgpu::TexelCopyTextureInfo {
                texture: self.offscreen_target.texture(),
                mip_level: 0,
                origin: wgpu::Origin3d::ZERO,
                aspect: wgpu::TextureAspect::All,
            },
            wgpu::TexelCopyBufferInfo {
                buffer: &buffer,
                layout: wgpu::TexelCopyBufferLayout {
                    offset: 0,
                    bytes_per_row: Some(padded),
                    rows_per_image: Some(height),
                },
            },
            wgpu::Extent3d {
                width,
                height,
                depth_or_array_layers: 1,
            },
        );
        let submission = self.queue.submit([encoder.finish()]);
        let slice = buffer.slice(..);
        let (sender, receiver) = std::sync::mpsc::channel();
        slice.map_async(wgpu::MapMode::Read, move |result| {
            let _ = sender.send(result);
        });
        self.device
            .poll(wgpu::PollType::Wait {
                submission_index: Some(submission),
                timeout: Some(std::time::Duration::from_secs(10)),
            })
            .map_err(|error| {
                PyRuntimeError::new_err(format!("Scene readback poll failed: {error}"))
            })?;
        receiver
            .recv_timeout(std::time::Duration::from_secs(1))
            .map_err(|error| {
                PyRuntimeError::new_err(format!("Scene readback callback failed: {error}"))
            })?
            .map_err(|error| {
                PyRuntimeError::new_err(format!("Scene readback mapping failed: {error}"))
            })?;
        let mapped = slice.get_mapped_range().map_err(|error| {
            PyRuntimeError::new_err(format!("Scene readback range failed: {error}"))
        })?;
        let mut pixels = Vec::with_capacity((row_bytes * height) as usize);
        for row in mapped.chunks_exact(padded as usize) {
            pixels.extend_from_slice(&row[..row_bytes as usize]);
        }
        drop(mapped);
        buffer.unmap();
        if bgra {
            for pixel in pixels.chunks_exact_mut(4) {
                pixel.swap(0, 2);
            }
        }
        Ok((width, height, pixels))
    }

    fn draw_segment_to_offscreen(
        &mut self,
        rectangles: &[RectangleInstance],
        texts: &[TextInstance],
        images: &[ImageInstance],
        shapes: &[ShapeVertex],
        clear_color: Option<wgpu::Color>,
    ) -> PyResult<(usize, usize, usize, usize)> {
        if !rectangles.is_empty() {
            let records = validate_rectangles(rectangles)?;
            self.ensure_rectangle_capacity(records)?;
            self.queue
                .write_buffer(&self.rectangle_buffer, 0, &rectangle_bytes(rectangles));
        }
        if !texts.is_empty() {
            self.text_system.prepare(&self.device, &self.queue, texts)?;
        }
        let images_prepared = self.image_system.prepare_vertices(
            &self.device,
            &self.queue,
            images,
            self.config.width,
            self.config.height,
        )?;
        let shapes_prepared =
            self.shape_system
                .prepare_vertices(&self.device, &self.queue, shapes)?;

        let mut encoder = self
            .device
            .create_command_encoder(&wgpu::CommandEncoderDescriptor {
                label: Some("SwirUI backdrop scene segment encoder"),
            });
        {
            let load = match clear_color {
                Some(color) => wgpu::LoadOp::Clear(color),
                None => wgpu::LoadOp::Load,
            };
            let mut render_pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                label: Some("SwirUI backdrop scene segment pass"),
                color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                    view: self.offscreen_target.view(),
                    depth_slice: None,
                    resolve_target: None,
                    ops: wgpu::Operations {
                        load,
                        store: wgpu::StoreOp::Store,
                    },
                })],
                depth_stencil_attachment: None,
                timestamp_writes: None,
                occlusion_query_set: None,
                multiview_mask: None,
            });

            if !rectangles.is_empty() {
                render_pass.set_pipeline(&self.pipeline);
                render_pass.set_bind_group(0, &self.rectangle_bind_group, &[]);
                render_pass.draw(0..6, 0..rectangles.len() as u32);
            }
            if shapes_prepared {
                self.shape_system.render(&mut render_pass, shapes.len())?;
            }
            if images_prepared {
                self.image_system.render(&mut render_pass, images)?;
            }
            if !texts.is_empty() {
                self.text_system.render(&mut render_pass)?;
            }
        }
        self.queue.submit([encoder.finish()]);
        if !texts.is_empty() {
            self.text_system.trim();
        }
        Ok((
            rectangles.len(),
            texts.len(),
            images.len(),
            shapes.len() / 3,
        ))
    }

    fn composite_backdrop(&mut self, backdrop: &BackdropRegion) -> PyResult<()> {
        validate_backdrop_region(backdrop)?;
        self.ensure_blur_pipeline();
        let mut encoder = self
            .device
            .create_command_encoder(&wgpu::CommandEncoderDescriptor {
                label: Some("SwirUI backdrop blur encoder"),
            });
        let blurred_view = self
            .postprocess_blur
            .as_mut()
            .expect("blur pipeline must exist")
            .encode(
                &self.device,
                &self.queue,
                &mut encoder,
                backdrop[4],
                Some([backdrop[0], backdrop[1], backdrop[2], backdrop[3]]),
            );
        if self.backdrop_compositor.is_none() {
            self.backdrop_compositor = Some(BackdropCompositor::new(
                &self.device,
                self.config.format,
                blurred_view,
            ));
        }
        self.backdrop_compositor
            .as_ref()
            .expect("backdrop compositor must exist")
            .encode(
                &self.queue,
                &mut encoder,
                self.offscreen_target.view(),
                (self.config.width, self.config.height),
                (backdrop[0], backdrop[1]),
                (backdrop[2], backdrop[3]),
                [backdrop[5], backdrop[6], backdrop[7], backdrop[8]],
            );
        self.queue.submit([encoder.finish()]);
        Ok(())
    }

    fn present_offscreen(&mut self) -> PyResult<()> {
        let frame = acquire_surface_texture(&self.surface)?;
        let view = frame
            .texture
            .create_view(&wgpu::TextureViewDescriptor::default());
        let mut encoder = self
            .device
            .create_command_encoder(&wgpu::CommandEncoderDescriptor {
                label: Some("SwirUI retained effect-cache presentation encoder"),
            });
        let presentation_source = self.encode_postprocess(&mut encoder);
        self.present_blitter
            .copy(&self.device, &mut encoder, &presentation_source, &view);
        self.queue.submit([encoder.finish()]);
        self.queue.present(frame);
        Ok(())
    }

    fn invalidate_effect_cache(&mut self) {
        self.effect_cache_token = None;
        self.effect_cache_background = None;
        self.effect_cache_counts = None;
    }

    fn reset_effect_cache_stats(&mut self) {
        self.effect_cache_hits = 0;
        self.effect_cache_misses = 0;
    }

    fn encode_postprocess(&mut self, encoder: &mut wgpu::CommandEncoder) -> wgpu::TextureView {
        let blur_enabled = self.postprocess_blur_radius > 0.0 && self.postprocess_blur.is_some();
        let mut source = if blur_enabled {
            self.postprocess_blur
                .as_mut()
                .expect("blur pipeline must exist")
                .encode(
                    &self.device,
                    &self.queue,
                    encoder,
                    self.postprocess_blur_radius,
                    None,
                )
                .clone()
        } else {
            self.offscreen_target.view().clone()
        };

        if self.color_filter_enabled {
            let filter = self.color_filter.as_mut().expect("color filter must exist");
            if self.color_filter_uses_blur != blur_enabled {
                filter.rebind_source(&self.device, &source);
                self.color_filter_uses_blur = blur_enabled;
            }
            source = filter.encode(encoder).clone();
        }

        if self.custom_shader_enabled {
            let effect = self
                .custom_shader
                .as_mut()
                .expect("custom shader must exist");
            if self.custom_shader_source_dirty {
                effect.rebind_source(&self.device, &source);
                self.custom_shader_source_dirty = false;
            }
            source = effect.encode(encoder).clone();
        }

        source
    }

    fn ensure_rectangle_capacity(&mut self, required: usize) -> PyResult<()> {
        let capacity = next_rectangle_capacity(self.rectangle_capacity, required)?;
        if capacity == self.rectangle_capacity {
            return Ok(());
        }
        let limits = self.device.limits();
        let bytes = limits
            .max_buffer_size
            .min(limits.max_storage_buffer_binding_size);
        let capacity = capacity.min((bytes / RECTANGLE_GPU_STRIDE as u64) as usize);
        if capacity < required {
            return Err(PyValueError::new_err(
                "Rectangle batch exceeds GPU storage limits.",
            ));
        }
        let buffer = create_rectangle_buffer(&self.device, capacity);
        let bind_group = create_rectangle_bind_group(
            &self.device,
            &self.bind_group_layout,
            &self.frame_buffer,
            &buffer,
        );
        self.rectangle_buffer = buffer;
        self.rectangle_bind_group = bind_group;
        self.rectangle_capacity = capacity;
        Ok(())
    }
}

#[cfg(target_os = "windows")]
#[pyclass(name = "Win32GpuRenderer", unsendable)]
pub(crate) struct PyWin32GpuRenderer {
    context: PersistentGpuContext,
}

#[cfg(target_os = "windows")]
#[pymethods]
impl PyWin32GpuRenderer {
    #[new]
    #[pyo3(signature = (
        hwnd,
        width,
        height,
        presentation_mode="auto_vsync",
        maximum_frame_latency=1
    ))]
    fn new(
        hwnd: isize,
        width: u32,
        height: u32,
        presentation_mode: &str,
        maximum_frame_latency: u32,
    ) -> PyResult<Self> {
        Ok(Self {
            context: PersistentGpuContext::new_configured(
                hwnd,
                width,
                height,
                presentation_mode,
                maximum_frame_latency,
            )?,
        })
    }

    #[getter]
    fn adapter_name(&self) -> &str {
        &self.context.adapter_name
    }

    #[getter]
    fn graphics_backend(&self) -> &str {
        &self.context.graphics_backend
    }

    #[getter]
    fn width(&self) -> u32 {
        self.context.config.width
    }

    #[getter]
    fn height(&self) -> u32 {
        self.context.config.height
    }

    #[getter]
    fn presentation_mode(&self) -> &'static str {
        present_mode_name(self.context.config.present_mode)
    }

    #[getter]
    fn maximum_frame_latency(&self) -> u32 {
        self.context.config.desired_maximum_frame_latency
    }

    #[getter]
    fn rectangle_capacity(&self) -> usize {
        self.context.rectangle_capacity
    }

    #[getter]
    fn image_vertex_capacity(&self) -> usize {
        self.context.image_system.vertex_capacity()
    }

    #[getter]
    fn shape_vertex_capacity(&self) -> usize {
        self.context.shape_system.vertex_capacity()
    }

    #[getter]
    fn image_resource_count(&self) -> usize {
        self.context.image_system.resource_count()
    }

    #[getter]
    fn offscreen_size(&self) -> (u32, u32) {
        self.context.offscreen_target.size()
    }

    #[getter]
    fn offscreen_generation(&self) -> u64 {
        self.context.offscreen_target.generation()
    }

    #[getter]
    fn postprocess_blur_radius(&self) -> f32 {
        self.context.postprocess_blur_radius
    }

    #[getter]
    fn blur_target_size(&self) -> Option<(u32, u32)> {
        self.context
            .postprocess_blur
            .as_ref()
            .map(SeparableBlur::size)
    }

    #[getter]
    fn blur_generation(&self) -> Option<u64> {
        self.context
            .postprocess_blur
            .as_ref()
            .map(SeparableBlur::generation)
    }

    #[getter]
    fn color_filter_enabled(&self) -> bool {
        self.context.color_filter_enabled
    }

    #[getter]
    fn color_filter_target_size(&self) -> Option<(u32, u32)> {
        self.context
            .color_filter
            .as_ref()
            .map(ColorMatrixFilter::size)
    }

    #[getter]
    fn color_filter_generation(&self) -> Option<u64> {
        self.context
            .color_filter
            .as_ref()
            .map(ColorMatrixFilter::generation)
    }

    #[getter]
    fn custom_shader_enabled(&self) -> bool {
        self.context.custom_shader_enabled
    }

    #[getter]
    fn custom_shader_target_size(&self) -> Option<(u32, u32)> {
        self.context
            .custom_shader
            .as_ref()
            .map(CustomShaderPass::size)
    }

    #[getter]
    fn custom_shader_generation(&self) -> Option<u64> {
        self.context
            .custom_shader
            .as_ref()
            .map(CustomShaderPass::generation)
    }

    #[getter]
    fn custom_shader_pipeline_generation(&self) -> Option<u64> {
        self.context
            .custom_shader
            .as_ref()
            .map(CustomShaderPass::pipeline_generation)
    }

    #[getter]
    fn backdrop_pipeline_ready(&self) -> bool {
        self.context.backdrop_compositor.is_some()
    }

    #[getter]
    fn effect_cache_ready(&self) -> bool {
        self.context.effect_cache_token.is_some() && self.context.effect_cache_counts.is_some()
    }

    #[getter]
    fn effect_cache_hits(&self) -> u64 {
        self.context.effect_cache_hits
    }

    #[getter]
    fn effect_cache_misses(&self) -> u64 {
        self.context.effect_cache_misses
    }

    fn image_resource_size(&self, resource_id: &str) -> Option<(u32, u32)> {
        self.context.image_system.resource_size(resource_id)
    }

    fn resize(&mut self, width: u32, height: u32) -> PyResult<()> {
        self.context.resize(width, height)
    }

    fn configure_presentation(
        &mut self,
        presentation_mode: &str,
        maximum_frame_latency: u32,
    ) -> PyResult<()> {
        self.context
            .configure_presentation(presentation_mode, maximum_frame_latency)
    }

    fn set_postprocess_blur_radius(&mut self, radius_pixels: f32) -> PyResult<()> {
        self.context.set_postprocess_blur_radius(radius_pixels)
    }

    fn set_color_filter(&mut self, values: Vec<f32>) -> PyResult<()> {
        self.context.set_color_filter(&values)
    }

    fn clear_color_filter(&mut self) {
        self.context.clear_color_filter();
    }

    fn set_custom_shader(&mut self, source: &str, parameters: Vec<f32>) -> PyResult<()> {
        self.context.set_custom_shader(source, &parameters)
    }

    fn clear_custom_shader(&mut self) {
        self.context.clear_custom_shader();
    }

    fn clear_effect_cache(&mut self) {
        self.context.invalidate_effect_cache();
    }

    fn reset_effect_cache_stats(&mut self) {
        self.context.reset_effect_cache_stats();
    }

    fn register_image_rgba(
        &mut self,
        resource_id: String,
        width: u32,
        height: u32,
        rgba: Vec<u8>,
    ) -> PyResult<()> {
        self.context
            .register_image_rgba(resource_id, width, height, &rgba)
    }

    fn unregister_image(&mut self, resource_id: &str) -> bool {
        self.context.unregister_image(resource_id)
    }

    #[pyo3(signature = (red=0.027, green=0.043, blue=0.078, alpha=1.0))]
    fn clear(&mut self, red: f64, green: f64, blue: f64, alpha: f64) -> PyResult<()> {
        self.context.clear(red, green, blue, alpha)
    }

    #[pyo3(signature = (
        rectangles,
        background_red=0.027,
        background_green=0.043,
        background_blue=0.078,
        background_alpha=1.0
    ))]
    fn draw_rectangles(
        &mut self,
        rectangles: Vec<RectangleInstance>,
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<usize> {
        self.context.draw_rectangles(
            &rectangles,
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )
    }

    #[pyo3(signature = (
        rectangles,
        texts,
        images,
        background_red=0.027,
        background_green=0.043,
        background_blue=0.078,
        background_alpha=1.0
    ))]
    fn draw_scene(
        &mut self,
        rectangles: Vec<RectangleInstance>,
        texts: Vec<TextInstance>,
        images: Vec<ImageInstance>,
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<(usize, usize, usize)> {
        self.context.draw_scene(
            &rectangles,
            &texts,
            &images,
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )
    }

    #[pyo3(signature = (
        rectangles,
        texts,
        images,
        shapes,
        background_red=0.027,
        background_green=0.043,
        background_blue=0.078,
        background_alpha=1.0
    ))]
    fn draw_scene_with_paths(
        &mut self,
        rectangles: Vec<RectangleInstance>,
        texts: Vec<TextInstance>,
        images: Vec<ImageInstance>,
        shapes: Vec<ShapeVertex>,
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<(usize, usize, usize, usize)> {
        self.context.draw_scene_with_paths(
            &rectangles,
            &texts,
            &images,
            &shapes,
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )
    }

    #[pyo3(signature = (
        rectangle_segments,
        text_segments,
        image_segments,
        shape_segments,
        backdrops,
        background_red=0.027,
        background_green=0.043,
        background_blue=0.078,
        background_alpha=1.0
    ))]
    fn draw_scene_with_backdrops(
        &mut self,
        rectangle_segments: Vec<Vec<RectangleInstance>>,
        text_segments: Vec<Vec<TextInstance>>,
        image_segments: Vec<Vec<ImageInstance>>,
        shape_segments: Vec<Vec<ShapeVertex>>,
        backdrops: Vec<BackdropRegion>,
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<EffectCacheCounts> {
        self.context.draw_scene_with_backdrops(
            &rectangle_segments,
            &text_segments,
            &image_segments,
            &shape_segments,
            &backdrops,
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )
    }

    /// Read composited scene pixels before final scene blur/color/custom effects.
    fn read_scene_rgba(&self) -> PyResult<(u32, u32, Vec<u8>)> {
        self.context.read_scene_rgba()
    }

    #[pyo3(signature = (
        rectangle_segments, text_segments, image_segments, shape_segments,
        boundaries, effect_cache_token, background_red=0.027,
        background_green=0.043, background_blue=0.078, background_alpha=1.0
    ))]
    fn draw_scene_ordered_cached(
        &mut self,
        rectangle_segments: Vec<Vec<RectangleInstance>>,
        text_segments: Vec<Vec<TextInstance>>,
        image_segments: Vec<Vec<ImageInstance>>,
        shape_segments: Vec<Vec<ShapeVertex>>,
        boundaries: Vec<Option<BackdropRegion>>,
        effect_cache_token: u64,
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<EffectCacheCounts> {
        self.context.draw_scene_ordered_impl(
            &rectangle_segments,
            &text_segments,
            &image_segments,
            &shape_segments,
            &boundaries,
            Some(effect_cache_token),
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )
    }

    #[pyo3(signature = (
        rectangle_segments,
        text_segments,
        image_segments,
        shape_segments,
        backdrops,
        effect_cache_token,
        background_red=0.027,
        background_green=0.043,
        background_blue=0.078,
        background_alpha=1.0
    ))]
    fn draw_scene_with_backdrops_cached(
        &mut self,
        rectangle_segments: Vec<Vec<RectangleInstance>>,
        text_segments: Vec<Vec<TextInstance>>,
        image_segments: Vec<Vec<ImageInstance>>,
        shape_segments: Vec<Vec<ShapeVertex>>,
        backdrops: Vec<BackdropRegion>,
        effect_cache_token: u64,
        background_red: f64,
        background_green: f64,
        background_blue: f64,
        background_alpha: f64,
    ) -> PyResult<EffectCacheCounts> {
        self.context.draw_scene_with_backdrops_cached(
            &rectangle_segments,
            &text_segments,
            &image_segments,
            &shape_segments,
            &backdrops,
            effect_cache_token,
            background_red,
            background_green,
            background_blue,
            background_alpha,
        )
    }
}

#[cfg(target_os = "windows")]
#[pyfunction]
#[pyo3(signature = (hwnd, width, height, red=0.027, green=0.043, blue=0.078, alpha=1.0))]
pub(crate) fn clear_win32_surface(
    hwnd: isize,
    width: u32,
    height: u32,
    red: f64,
    green: f64,
    blue: f64,
    alpha: f64,
) -> PyResult<(String, String)> {
    let mut context = PersistentGpuContext::new(hwnd, width, height)?;
    context.clear(red, green, blue, alpha)?;
    Ok((context.adapter_name, context.graphics_backend))
}

#[cfg(target_os = "windows")]
#[pyfunction]
#[pyo3(signature = (
    hwnd,
    width,
    height,
    rectangles,
    background_red=0.027,
    background_green=0.043,
    background_blue=0.078,
    background_alpha=1.0
))]
pub(crate) fn draw_rectangles_win32_surface(
    hwnd: isize,
    width: u32,
    height: u32,
    rectangles: Vec<RectangleInstance>,
    background_red: f64,
    background_green: f64,
    background_blue: f64,
    background_alpha: f64,
) -> PyResult<(String, String, usize)> {
    let mut context = PersistentGpuContext::new(hwnd, width, height)?;
    let count = context.draw_rectangles(
        &rectangles,
        background_red,
        background_green,
        background_blue,
        background_alpha,
    )?;
    Ok((context.adapter_name, context.graphics_backend, count))
}

#[cfg(not(target_os = "windows"))]
#[pyfunction]
#[pyo3(signature = (hwnd, width, height, red=0.027, green=0.043, blue=0.078, alpha=1.0))]
pub(crate) fn clear_win32_surface(
    hwnd: isize,
    width: u32,
    height: u32,
    red: f64,
    green: f64,
    blue: f64,
    alpha: f64,
) -> PyResult<(String, String)> {
    let _ = (hwnd, width, height, red, green, blue, alpha);
    Err(PyRuntimeError::new_err(
        "clear_win32_surface is only available on Windows.",
    ))
}

#[cfg(not(target_os = "windows"))]
#[pyfunction]
#[pyo3(signature = (
    hwnd,
    width,
    height,
    rectangles,
    background_red=0.027,
    background_green=0.043,
    background_blue=0.078,
    background_alpha=1.0
))]
pub(crate) fn draw_rectangles_win32_surface(
    hwnd: isize,
    width: u32,
    height: u32,
    rectangles: Vec<RectangleInstance>,
    background_red: f64,
    background_green: f64,
    background_blue: f64,
    background_alpha: f64,
) -> PyResult<(String, String, usize)> {
    let _ = (
        hwnd,
        width,
        height,
        rectangles,
        background_red,
        background_green,
        background_blue,
        background_alpha,
    );
    Err(PyRuntimeError::new_err(
        "draw_rectangles_win32_surface is only available on Windows.",
    ))
}

fn validate_dimensions(width: u32, height: u32) -> PyResult<()> {
    if width == 0 || height == 0 {
        return Err(PyValueError::new_err(
            "GPU surface dimensions must be greater than zero.",
        ));
    }
    Ok(())
}

fn validate_color(red: f64, green: f64, blue: f64, alpha: f64) -> PyResult<()> {
    if [red, green, blue, alpha]
        .into_iter()
        .any(|channel| !(0.0..=1.0).contains(&channel))
    {
        return Err(PyValueError::new_err(
            "GPU clear color channels must be between 0.0 and 1.0.",
        ));
    }
    Ok(())
}

fn validate_frame_latency(maximum_frame_latency: u32) -> PyResult<()> {
    if maximum_frame_latency == 0 {
        return Err(PyValueError::new_err(
            "maximum_frame_latency must be greater than zero.",
        ));
    }
    Ok(())
}

fn parse_present_mode(mode: &str) -> PyResult<wgpu::PresentMode> {
    match mode {
        "auto_vsync" => Ok(wgpu::PresentMode::AutoVsync),
        "auto_no_vsync" => Ok(wgpu::PresentMode::AutoNoVsync),
        _ => Err(PyValueError::new_err(
            "presentation_mode must be 'auto_vsync' or 'auto_no_vsync'.",
        )),
    }
}

fn present_mode_name(mode: wgpu::PresentMode) -> &'static str {
    match mode {
        wgpu::PresentMode::AutoVsync => "auto_vsync",
        wgpu::PresentMode::AutoNoVsync => "auto_no_vsync",
        wgpu::PresentMode::Fifo => "fifo",
        wgpu::PresentMode::FifoRelaxed => "fifo_relaxed",
        wgpu::PresentMode::Immediate => "immediate",
        wgpu::PresentMode::Mailbox => "mailbox",
    }
}

// Legacy ring palettes use 19 + 4*n floats. Tracks and continuous sweeps
// use 20 + 8*n. Validation and both upload passes must agree on the split.
fn rectangle_palette_start(len: usize) -> Option<usize> {
    if (RING_INSTANCE_FLOATS + 4 * 8..=RING_INSTANCE_FLOATS + 4 * 128).contains(&len)
        && (len - RING_INSTANCE_FLOATS).is_multiple_of(4)
    {
        return Some(RING_INSTANCE_FLOATS);
    }
    let tail = len.checked_sub(TRACK_HEADER_FLOATS)?;
    (tail.is_multiple_of(TRACK_STOP_FLOATS) && (2..=32).contains(&(tail / TRACK_STOP_FLOATS)))
        .then_some(TRACK_HEADER_FLOATS)
}

fn validate_gradient_track(rectangle: &[f32]) -> PyResult<()> {
    let dx = rectangle[6] - rectangle[4];
    let dy = rectangle[7] - rectangle[5];
    // A zero or subnormal squared length cannot be a reliable GPU divisor.
    if dx * dx + dy * dy < f32::MIN_POSITIVE {
        return Err(PyValueError::new_err(
            "Gradient track endpoints must define a nonzero axis.",
        ));
    }
    let stop_count = (rectangle.len() - TRACK_HEADER_FLOATS) / TRACK_STOP_FLOATS;
    let valid_material = match rectangle[19] {
        TRACK_TAG => rectangle[16] == 0.0 && rectangle[17] == 0.0,
        GLOSS_TRACK_TAG => {
            rectangle[16] > 0.0 && rectangle[16] <= 1.0 && (-1.0..=1.0).contains(&rectangle[17])
        }
        _ => false,
    };
    if !valid_material || rectangle[18] != stop_count as f32 {
        return Err(PyValueError::new_err(
            "Invalid gradient track header or stop count.",
        ));
    }
    validate_gradient_stops(rectangle)
}

fn validate_gradient_stops(rectangle: &[f32]) -> PyResult<()> {
    let sweep = rectangle[19] == SWEEP_RING_TAG;
    let mut previous = -1.0;
    for stop in rectangle[TRACK_HEADER_FLOATS..].chunks_exact(TRACK_STOP_FLOATS) {
        if stop[0] <= previous
            || (sweep && stop[0] - previous < f32::MIN_POSITIVE)
            || stop[1..4] != [0.0; 3]
            || stop.iter().any(|c| !(0.0..=1.0).contains(c))
        {
            return Err(PyValueError::new_err(
                "Gradients require increasing normalized offsets, zero padding and normalized RGBA.",
            ));
        }
        previous = stop[0];
    }
    Ok(())
}

fn valid_uv_extent(rect: &[f32]) -> bool {
    // The shader divides local coordinates by both extents. Subnormal divisors
    // can flush to zero on the GPU.
    rect[2].is_normal()
        && rect[3].is_normal()
        && (rect[0] + rect[2]).is_finite()
        && (rect[1] + rect[3]).is_finite()
}

fn validate_color_field(field: &[f32]) -> PyResult<()> {
    if !valid_uv_extent(field) {
        return Err(PyValueError::new_err("Invalid color field extent."));
    }
    let valid = match field[17] {
        0.0 | 1.0 | 2.0 | 3.0 | 4.0 | COLOR_WHEEL_KIND => {
            field[7] == 1.0 && field[8..12] == [0.0; 4] && field[18..20] == [0.0; 2]
        }
        CHECKERBOARD_KIND => field[18..20]
            .iter()
            .all(|n| (1.0..=256.0).contains(n) && n.fract() == 0.0),
        _ => false,
    };
    if !valid || !(0.0..=1.0).contains(&field[16]) || field[20] != COLOR_FIELD_TAG {
        return Err(PyValueError::new_err(
            "Invalid color field tag, opacity, HSV parameters or checkerboard grid.",
        ));
    }
    Ok(())
}

// Return the storage requirement in records. The draw count always excludes palettes.
fn validate_rectangles(rectangles: &[RectangleInstance]) -> PyResult<usize> {
    if rectangles.is_empty() {
        return Err(PyValueError::new_err(
            "At least one rectangle is required for GPU submission.",
        ));
    }

    let mut colors = 0usize;
    for rectangle in rectangles {
        let palette_start = rectangle_palette_start(rectangle.len());
        if palette_start.is_none()
            && !matches!(
                rectangle.len(),
                LEGACY_RECTANGLE_INSTANCE_FLOATS
                    | RECTANGLE_INSTANCE_FLOATS
                    | OUTLINED_RECTANGLE_INSTANCE_FLOATS
                    | SILK_INSTANCE_FLOATS
                    | RING_INSTANCE_FLOATS
                    | REFLECTIVE_RECTANGLE_INSTANCE_FLOATS
                    | COLOR_FIELD_INSTANCE_FLOATS
            )
        {
            return Err(PyValueError::new_err(format!(
                "Expected {LEGACY_RECTANGLE_INSTANCE_FLOATS} legacy floats, \
                 {RECTANGLE_INSTANCE_FLOATS} with clipping, \
                 {OUTLINED_RECTANGLE_INSTANCE_FLOATS} with an outline, \
                 {SILK_INSTANCE_FLOATS} for a silk ribbon, \
                 {REFLECTIVE_RECTANGLE_INSTANCE_FLOATS} with reflection, silk loop or soft falloff, \
                 {COLOR_FIELD_INSTANCE_FLOATS} for a color field, \
                 {TRACK_HEADER_FLOATS} plus 2 to 32 track or ring gradient stops, or \
                 {RING_INSTANCE_FLOATS} for a ring plus optional RGBA colors."
            )));
        }
        if !rectangle.iter().copied().all(f32::is_finite) {
            return Err(PyValueError::new_err(
                "Rectangle geometry, colors, corner radii, clip bounds and material settings must be finite.",
            ));
        }
        if rectangle[2] <= 0.0 || rectangle[3] <= 0.0 {
            return Err(PyValueError::new_err(
                "Rectangle width and height must be greater than zero.",
            ));
        }
        let sweep = palette_start == Some(TRACK_HEADER_FLOATS) && rectangle[19] == SWEEP_RING_TAG;
        let ring = sweep
            || palette_start == Some(RING_INSTANCE_FLOATS)
            || rectangle.len() == RING_INSTANCE_FLOATS;
        let ribbon = rectangle.len() == SILK_INSTANCE_FLOATS;
        let field = rectangle.len() == COLOR_FIELD_INSTANCE_FLOATS;
        let silk_loop = rectangle.len() == REFLECTIVE_RECTANGLE_INSTANCE_FLOATS
            && rectangle[19] == SILK_LOOP_TAG;
        let two_colors = ring || ribbon || field || silk_loop;
        let color_end = if two_colors { 12 } else { 8 };
        if rectangle[4..color_end]
            .iter()
            .any(|channel| !(0.0..=1.0).contains(channel))
        {
            return Err(PyValueError::new_err(
                "Rectangle color channels and track endpoints must be between 0.0 and 1.0.",
            ));
        }
        if !two_colors && rectangle[8..12].iter().any(|radius| *radius < 0.0) {
            return Err(PyValueError::new_err(
                "Rectangle corner radii cannot be negative.",
            ));
        }
        if rectangle.len() >= RECTANGLE_INSTANCE_FLOATS
            && (rectangle[14] <= rectangle[12] || rectangle[15] <= rectangle[13])
        {
            return Err(PyValueError::new_err(
                "Rectangle clip bounds must have positive width and height.",
            ));
        }
        if field {
            validate_color_field(rectangle)?;
            continue;
        }
        if silk_loop {
            if !valid_uv_extent(rectangle)
                || rectangle[16..19].iter().any(|v| !(0.0..=1.0).contains(v))
            {
                return Err(PyValueError::new_err(
                    "Invalid silk loop extent, opacity, phase or twist.",
                ));
            }
            continue;
        }
        if ribbon {
            if rectangle[RECTANGLE_INSTANCE_FLOATS..]
                .iter()
                .any(|value| !(0.0..=1.0).contains(value))
            {
                return Err(PyValueError::new_err(
                    "Ribbon opacity and glint position must be between 0.0 and 1.0.",
                ));
            }
            continue;
        }
        if palette_start == Some(TRACK_HEADER_FLOATS) && !sweep {
            validate_gradient_track(rectangle)?;
            colors += (rectangle.len() - TRACK_HEADER_FLOATS) / 4;
            continue;
        }
        if ring {
            if !(0.0..=1.0).contains(&rectangle[16])
                || rectangle[16] == 0.0
                || !(0.0..=1.0).contains(&rectangle[17])
                || !(8.0..=128.0).contains(&rectangle[18])
                || rectangle[18].fract() != 0.0
            {
                return Err(PyValueError::new_err(
                    "Invalid relative thickness, progress or segment count for ring.",
                ));
            }
            if sweep {
                validate_gradient_stops(rectangle)?;
                colors += (rectangle.len() - TRACK_HEADER_FLOATS) / 4;
            } else if palette_start.is_some() {
                let sides = rectangle[18] as usize;
                let palette = &rectangle[RING_INSTANCE_FLOATS..];
                if palette.len() != 4 * sides || palette.iter().any(|c| !(0.0..=1.0).contains(c)) {
                    return Err(PyValueError::new_err(
                        "A ring gradient requires one normalized RGBA color per segment.",
                    ));
                }
                colors += sides;
            }
            continue;
        }
        if rectangle.len() == REFLECTIVE_RECTANGLE_INSTANCE_FLOATS
            && rectangle[19] == SOFT_EFFECT_TAG
        {
            // The physical blur is a GPU divisor. It can reach the midpoint
            // of the shorter side because no inner outline is constructed.
            let blur = rectangle[16];
            if !blur.is_normal()
                || blur <= 0.0
                || blur > rectangle[2].min(rectangle[3]) * 0.5
                || rectangle[17..19] != [0.0; 2]
            {
                return Err(PyValueError::new_err(
                    "Soft effects require a positive normal blur up to half the shorter side and zero padding.",
                ));
            }
            continue;
        }
        if let Some(&width) = rectangle.get(RECTANGLE_INSTANCE_FLOATS)
            && (width < 0.0 || width * 2.0 >= rectangle[2].min(rectangle[3]))
        {
            return Err(PyValueError::new_err(
                "Rectangle outline width must be non-negative and less than half the shorter side.",
            ));
        }
        if rectangle.len() == REFLECTIVE_RECTANGLE_INSTANCE_FLOATS
            && (!(0.0..=1.0).contains(&rectangle[17])
                || !(-1.0..=1.0).contains(&rectangle[18])
                || !(-1.0..=1.0).contains(&rectangle[19]))
        {
            return Err(PyValueError::new_err(
                "Reflection strength must be in [0, 1] and normalized tilt in [-1, 1].",
            ));
        }
    }
    let records = rectangles.len() + colors.div_ceil(COLORS_PER_RECORD);
    // Both signed tags encode exact integer offsets in a flat f32 lane.
    if records > ((1 << 24) - 2) / COLORS_PER_RECORD {
        return Err(PyValueError::new_err(
            "Rectangle batch exceeds palette address space.",
        ));
    }
    Ok(records)
}

fn validate_backdrop_region(backdrop: &BackdropRegion) -> PyResult<()> {
    if backdrop.len() != BACKDROP_REGION_FLOATS {
        return Err(PyValueError::new_err(format!(
            "Backdrop regions require exactly {BACKDROP_REGION_FLOATS} floats."
        )));
    }
    if !backdrop.iter().copied().all(f32::is_finite) {
        return Err(PyValueError::new_err(
            "Backdrop bounds, blur radius and corner radii must be finite.",
        ));
    }
    if backdrop[2] <= 0.0 || backdrop[3] <= 0.0 {
        return Err(PyValueError::new_err(
            "Backdrop width and height must be greater than zero.",
        ));
    }
    if backdrop[4] <= 0.0 {
        return Err(PyValueError::new_err(
            "Backdrop blur radius must be greater than zero.",
        ));
    }
    validate_blur_radius(backdrop[4]).map_err(PyValueError::new_err)?;
    if backdrop[5..9].iter().any(|radius| *radius < 0.0) {
        return Err(PyValueError::new_err(
            "Backdrop corner radii cannot be negative.",
        ));
    }
    Ok(())
}

fn validate_ordered_segments(
    rectangle_segments: &[Vec<RectangleInstance>],
    text_segments: &[Vec<TextInstance>],
    image_segments: &[Vec<ImageInstance>],
    shape_segments: &[Vec<ShapeVertex>],
    boundaries: &[Option<BackdropRegion>],
) -> PyResult<()> {
    let count = rectangle_segments.len();
    if count == 0 || count > 16_384 {
        return Err(PyValueError::new_err(
            "Ordered scenes require 1..16384 segments.",
        ));
    }
    if text_segments.len() != count
        || image_segments.len() != count
        || shape_segments.len() != count
        || boundaries.len() != count - 1
    {
        return Err(PyValueError::new_err(
            "Ordered scene segment lengths do not match.",
        ));
    }
    for boundary in boundaries.iter().flatten() {
        validate_backdrop_region(boundary)?;
    }
    Ok(())
}

fn validate_backdrop_segments(
    rectangle_segments: &[Vec<RectangleInstance>],
    text_segments: &[Vec<TextInstance>],
    image_segments: &[Vec<ImageInstance>],
    shape_segments: &[Vec<ShapeVertex>],
    backdrops: &[BackdropRegion],
) -> PyResult<()> {
    let segment_count = rectangle_segments.len();
    if segment_count == 0 {
        return Err(PyValueError::new_err(
            "Backdrop rendering requires at least one scene segment.",
        ));
    }
    if text_segments.len() != segment_count
        || image_segments.len() != segment_count
        || shape_segments.len() != segment_count
    {
        return Err(PyValueError::new_err(
            "All backdrop primitive segment lists must have identical lengths.",
        ));
    }
    if segment_count != backdrops.len() + 1 {
        return Err(PyValueError::new_err(
            "Backdrop rendering requires exactly one more scene segment than backdrop boundary.",
        ));
    }
    for backdrop in backdrops {
        validate_backdrop_region(backdrop)?;
    }
    Ok(())
}

fn next_rectangle_capacity(current: usize, required: usize) -> PyResult<usize> {
    if required <= current {
        return Ok(current);
    }
    required
        .checked_next_power_of_two()
        .ok_or_else(|| PyValueError::new_err("Rectangle batch is too large for GPU buffering."))
}

#[cfg(target_os = "windows")]
fn create_rectangle_buffer(device: &wgpu::Device, capacity: usize) -> wgpu::Buffer {
    let size = capacity.max(1).saturating_mul(RECTANGLE_GPU_STRIDE) as u64;
    device.create_buffer(&wgpu::BufferDescriptor {
        label: Some("SwirUI reusable rectangle instances"),
        size,
        usage: wgpu::BufferUsages::STORAGE | wgpu::BufferUsages::COPY_DST,
        mapped_at_creation: false,
    })
}

#[cfg(target_os = "windows")]
fn create_rectangle_bind_group(
    device: &wgpu::Device,
    layout: &wgpu::BindGroupLayout,
    frame_buffer: &wgpu::Buffer,
    rectangle_buffer: &wgpu::Buffer,
) -> wgpu::BindGroup {
    device.create_bind_group(&wgpu::BindGroupDescriptor {
        label: Some("SwirUI persistent rectangle bind group"),
        layout,
        entries: &[
            wgpu::BindGroupEntry {
                binding: 0,
                resource: frame_buffer.as_entire_binding(),
            },
            wgpu::BindGroupEntry {
                binding: 1,
                resource: rectangle_buffer.as_entire_binding(),
            },
            wgpu::BindGroupEntry {
                binding: 2,
                resource: rectangle_buffer.as_entire_binding(),
            },
        ],
    })
}

#[cfg(target_os = "windows")]
fn floats_to_bytes(values: &[f32]) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(std::mem::size_of_val(values));
    for value in values {
        bytes.extend_from_slice(&value.to_ne_bytes());
    }
    bytes
}

#[cfg(any(target_os = "windows", test))]
fn rectangle_bytes(rectangles: &[RectangleInstance]) -> Vec<u8> {
    let mut bytes = Vec::with_capacity(rectangles.len() * RECTANGLE_GPU_STRIDE);
    let first_color = rectangles.len() * COLORS_PER_RECORD;
    let mut color_offset = first_color;
    for rectangle in rectangles {
        let end = bytes.len() + RECTANGLE_GPU_STRIDE;
        let palette_start = rectangle_palette_start(rectangle.len());
        let field = rectangle.len() == COLOR_FIELD_INSTANCE_FLOATS;
        let sweep = palette_start == Some(TRACK_HEADER_FLOATS) && rectangle[19] == SWEEP_RING_TAG;
        let header = if field || sweep {
            &rectangle[..18]
        } else if palette_start.is_some() {
            // Palette formats write the GPU offset tag in the final float.
            &rectangle[..TRACK_HEADER_FLOATS - 1]
        } else {
            rectangle.as_slice()
        };
        for value in header {
            bytes.extend_from_slice(&value.to_ne_bytes());
        }
        if let Some(start) = palette_start {
            if sweep {
                // The low byte retains the facet count. The high byte stores
                // the number of stops, zero for a legacy ring.
                let count = (rectangle.len() - start) / TRACK_STOP_FLOATS;
                let packed = rectangle[18] + 256.0 * count as f32;
                bytes.extend_from_slice(&packed.to_ne_bytes());
            }
            let tag = if start == TRACK_HEADER_FLOATS && !sweep {
                TRACK_TAG + color_offset as f32
            } else {
                RING_TAG - color_offset as f32
            };
            color_offset += (rectangle.len() - start) / 4;
            bytes.extend_from_slice(&tag.to_ne_bytes());
        } else if field {
            // Store the two zero-based grid dimensions as one exact 16-bit
            // integer in material.z. Fields never need palette storage.
            let grid = if rectangle[17] == CHECKERBOARD_KIND {
                (rectangle[18] - 1.0) + 256.0 * (rectangle[19] - 1.0)
            } else {
                0.0
            };
            bytes.extend_from_slice(&grid.to_ne_bytes());
            bytes.extend_from_slice(&COLOR_FIELD_TAG.to_ne_bytes());
        } else if rectangle.len() == RING_INSTANCE_FLOATS {
            bytes.extend_from_slice(&RING_TAG.to_ne_bytes());
        } else if rectangle.len() == SILK_INSTANCE_FLOATS {
            bytes.extend_from_slice(&0.0f32.to_ne_bytes());
            bytes.extend_from_slice(&SILK_TAG.to_ne_bytes());
        } else if rectangle.len() == LEGACY_RECTANGLE_INSTANCE_FLOATS {
            for value in UNBOUNDED_CLIP {
                bytes.extend_from_slice(&value.to_ne_bytes());
            }
        }
        // Missing outline widths and reflection settings are zero for older clients.
        bytes.resize(end, 0);
    }
    if color_offset > first_color {
        bytes.reserve_exact((color_offset - first_color) * COLOR_STRIDE);
        for rectangle in rectangles {
            if let Some(start) = rectangle_palette_start(rectangle.len()) {
                for value in &rectangle[start..] {
                    bytes.extend_from_slice(&value.to_ne_bytes());
                }
            }
        }
    }
    bytes
}

#[cfg(target_os = "windows")]
fn request_present_adapter(
    instance: &wgpu::Instance,
    surface: &wgpu::Surface<'_>,
) -> PyResult<wgpu::Adapter> {
    let primary = pollster::block_on(instance.request_adapter(&wgpu::RequestAdapterOptions {
        power_preference: wgpu::PowerPreference::HighPerformance,
        force_fallback_adapter: false,
        compatible_surface: Some(surface),
        apply_limit_buckets: false,
    }));
    if let Ok(adapter) = primary {
        return Ok(adapter);
    }

    pollster::block_on(instance.request_adapter(&wgpu::RequestAdapterOptions {
        power_preference: wgpu::PowerPreference::LowPower,
        force_fallback_adapter: true,
        compatible_surface: Some(surface),
        apply_limit_buckets: false,
    }))
    .map_err(|error| {
        PyRuntimeError::new_err(format!(
            "No hardware or fallback GPU can present to this HWND: {error}"
        ))
    })
}

#[cfg(target_os = "windows")]
#[allow(unsafe_code)]
fn create_win32_surface(
    instance: &wgpu::Instance,
    hwnd: isize,
) -> PyResult<wgpu::Surface<'static>> {
    let hwnd = NonZeroIsize::new(hwnd)
        .ok_or_else(|| PyValueError::new_err("A non-zero Win32 HWND is required."))?;
    let handle = Win32WindowHandle::new(hwnd);
    let target = wgpu::SurfaceTargetUnsafe::RawHandle {
        raw_display_handle: Some(WindowsDisplayHandle::new().into()),
        raw_window_handle: RawWindowHandle::Win32(handle),
    };

    unsafe { instance.create_surface_unsafe(target) }
        .map_err(|error| PyRuntimeError::new_err(format!("wgpu surface creation failed: {error}")))
}

#[cfg(target_os = "windows")]
fn acquire_surface_texture(surface: &wgpu::Surface<'_>) -> PyResult<wgpu::SurfaceTexture> {
    match surface.get_current_texture() {
        wgpu::CurrentSurfaceTexture::Success(frame)
        | wgpu::CurrentSurfaceTexture::Suboptimal(frame) => Ok(frame),
        wgpu::CurrentSurfaceTexture::Timeout => Err(PyRuntimeError::new_err(
            "Timed out while acquiring a GPU frame.",
        )),
        wgpu::CurrentSurfaceTexture::Occluded => Err(PyRuntimeError::new_err(
            "The SwirUI GPU surface is occluded.",
        )),
        wgpu::CurrentSurfaceTexture::Outdated => Err(PyRuntimeError::new_err(
            "The SwirUI GPU surface is outdated.",
        )),
        wgpu::CurrentSurfaceTexture::Lost => {
            Err(PyRuntimeError::new_err("The SwirUI GPU surface was lost."))
        }
        wgpu::CurrentSurfaceTexture::Validation => Err(PyRuntimeError::new_err(
            "The SwirUI GPU surface failed validation.",
        )),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn valid_rectangle() -> RectangleInstance {
        vec![
            20.0, 30.0, 100.0, 50.0, 0.0, 0.5, 1.0, 1.0, 12.0, 18.0, 22.0, 8.0,
        ]
    }

    fn clipped_rectangle() -> RectangleInstance {
        vec![
            20.0, 30.0, 100.0, 50.0, 0.0, 0.5, 1.0, 1.0, 12.0, 18.0, 22.0, 8.0, 30.0, 35.0, 90.0,
            70.0,
        ]
    }

    fn valid_backdrop() -> BackdropRegion {
        vec![80.0, 60.0, 320.0, 180.0, 18.0, 16.0, 16.0, 16.0, 16.0]
    }

    #[test]
    fn rejects_zero_surface_size() {
        assert!(validate_dimensions(0, 100).is_err());
        assert!(validate_dimensions(100, 0).is_err());
    }

    #[test]
    fn rejects_invalid_clear_color() {
        assert!(validate_color(0.0, 0.5, 1.0, 1.0).is_ok());
        assert!(validate_color(-0.1, 0.5, 1.0, 1.0).is_err());
        assert!(validate_color(0.0, 0.5, 1.1, 1.0).is_err());
    }

    #[test]
    fn validates_presentation_configuration() {
        assert_eq!(
            parse_present_mode("auto_vsync").unwrap(),
            wgpu::PresentMode::AutoVsync
        );
        assert_eq!(
            parse_present_mode("auto_no_vsync").unwrap(),
            wgpu::PresentMode::AutoNoVsync
        );
        assert!(parse_present_mode("immediate").is_err());
        assert!(validate_frame_latency(1).is_ok());
        assert!(validate_frame_latency(2).is_ok());
        assert!(validate_frame_latency(0).is_err());
    }

    #[test]
    fn validates_rounded_rectangle_instances() {
        assert!(validate_rectangles(&[valid_rectangle()]).is_ok());
        assert!(validate_rectangles(&[clipped_rectangle()]).is_ok());
        assert!(validate_rectangles(&[]).is_err());

        let mut wrong_length = valid_rectangle();
        wrong_length.pop();
        assert!(validate_rectangles(&[wrong_length]).is_err());

        let mut zero_width = valid_rectangle();
        zero_width[2] = 0.0;
        assert!(validate_rectangles(&[zero_width]).is_err());

        let mut invalid_color = valid_rectangle();
        invalid_color[5] = 1.5;
        assert!(validate_rectangles(&[invalid_color]).is_err());

        let mut negative_radius = valid_rectangle();
        negative_radius[8] = -1.0;
        assert!(validate_rectangles(&[negative_radius]).is_err());

        let mut invalid_clip = clipped_rectangle();
        invalid_clip[14] = invalid_clip[12];
        assert!(validate_rectangles(&[invalid_clip]).is_err());
    }

    #[test]
    fn validates_outline_width_and_clip_for_both_orientations() {
        for (width, height) in [(100.0, 50.0), (50.0, 100.0)] {
            let mut rect = clipped_rectangle();
            rect[2] = width;
            rect[3] = height;
            for outline in [0.0, 0.125, 24.999] {
                let mut valid = rect.clone();
                valid.push(outline);
                assert!(validate_rectangles(&[valid]).is_ok());
            }
            for outline in [-0.125, 25.0, 30.0, f32::NAN, f32::INFINITY] {
                let mut invalid = rect.clone();
                invalid.push(outline);
                assert!(validate_rectangles(&[invalid]).is_err());
            }
        }
        let mut invalid_clip = clipped_rectangle();
        invalid_clip[15] = invalid_clip[13];
        invalid_clip.push(1.0);
        assert!(validate_rectangles(&[invalid_clip]).is_err());
        // An 18-float ribbon requires a second RGBA color in place of these radii.
        let mut extra = clipped_rectangle();
        extra.extend_from_slice(&[1.0, 0.0]);
        assert!(validate_rectangles(&[extra]).is_err());
    }

    #[test]
    fn validates_reflection_strength_and_normalized_tilt() {
        for settings in [[0.0, 0.0, -1.0, 1.0], [1.5, 1.0, 1.0, -1.0]] {
            let mut rect = clipped_rectangle();
            rect.extend(settings);
            validate_rectangles(&[rect]).unwrap();
        }
        for settings in [
            [0.0, -0.01, 0.0, 0.0],
            [0.0, 1.01, 0.0, 0.0],
            [1.0, 0.5, 1.01, 0.0],
            [1.0, 0.5, 0.0, -1.01],
            [1.0, 0.5, f32::NAN, 0.0],
            [1.0, f32::INFINITY, 0.0, 0.0],
        ] {
            let mut rect = clipped_rectangle();
            rect.extend(settings);
            assert!(validate_rectangles(&[rect]).is_err());
        }
    }

    #[test]
    fn soft_effects_keep_the_full_record_and_neighboring_palette_offsets() {
        let mut halo = clipped_rectangle();
        halo[7] = 0.375;
        halo.extend([25.0, 0.0, 0.0, SOFT_EFFECT_TAG]);
        let batch = [gradient_track(2), halo, gradient_track(3)];
        assert_eq!(validate_rectangles(&batch).unwrap(), 5);
        let bytes = rectangle_bytes(&batch);
        assert_eq!(bytes.len(), 5 * RECTANGLE_GPU_STRIDE);
        let read = |i: usize| f32::from_ne_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
        assert_eq!(read(19), TRACK_TAG + 15.0);
        for (i, value) in batch[1].iter().enumerate() {
            assert_eq!(read(20 + i), *value);
        }
        assert_eq!(read(59), TRACK_TAG + 19.0);
    }

    #[test]
    fn soft_effects_require_an_exact_tag_normal_blur_and_zero_padding() {
        for (width, height) in [(100.0, 50.0), (50.0, 100.0)] {
            let mut effect = clipped_rectangle();
            effect[2] = width;
            effect[3] = height;
            effect.extend([1.0, 0.0, 0.0, SOFT_EFFECT_TAG]);
            for blur in [f32::MIN_POSITIVE, 0.125, 25.0] {
                effect[16] = blur;
                assert_eq!(
                    validate_rectangles(std::slice::from_ref(&effect)).unwrap(),
                    1
                );
            }
            effect[16] = 1.0;
            for (index, value) in [
                (7, 1.1),
                (8, -1.0),
                (14, effect[12]),
                (16, 0.0),
                (16, -0.5),
                (16, f32::from_bits(1)),
                (16, f32::NAN),
                (16, 25.01),
                (17, 0.25),
                (18, -0.25),
                (19, SILK_TAG),
                (19, SOFT_EFFECT_TAG.next_up()),
                (19, TRACK_TAG),
            ] {
                let mut bad = effect.clone();
                bad[index] = value;
                assert!(validate_rectangles(&[bad]).is_err());
            }
        }
    }

    #[test]
    fn silk_ribbon_uses_one_record_and_keeps_track_palette_offsets() {
        let mut ribbon = clipped_rectangle();
        ribbon[8..12].copy_from_slice(&[0.1, 0.6, 0.2, 0.25]);
        ribbon.extend([0.875, 0.27]);
        let batch = [gradient_track(2), ribbon, gradient_track(3)];
        assert_eq!(validate_rectangles(&batch).unwrap(), 5);
        let bytes = rectangle_bytes(&batch);
        assert_eq!(bytes.len(), 5 * RECTANGLE_GPU_STRIDE);
        let read = |i: usize| f32::from_ne_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
        assert_eq!(read(19), TRACK_TAG + 15.0);
        for (i, value) in batch[1].iter().enumerate() {
            assert_eq!(read(20 + i), *value);
        }
        assert_eq!(read(38), 0.0);
        assert_eq!(read(39), SILK_TAG);
        assert_eq!(read(59), TRACK_TAG + 19.0);
    }

    #[test]
    fn silk_ribbon_validates_both_colors_opacity_glint_and_clip() {
        let mut ribbon = clipped_rectangle();
        ribbon[8..12].copy_from_slice(&[0.0, 0.0, 1.0, 1.0]);
        ribbon[3] = 1.0;
        for settings in [[0.0, 1.0], [1.0, 0.0]] {
            let mut valid = ribbon.clone();
            valid.extend(settings);
            assert_eq!(validate_rectangles(&[valid]).unwrap(), 1);
        }
        ribbon.extend([0.7, 0.25]);
        for index in (4..12).chain(16..18) {
            for value in [-0.01, 1.01, f32::NAN] {
                let mut invalid = ribbon.clone();
                invalid[index] = value;
                assert!(validate_rectangles(&[invalid]).is_err());
            }
        }
        ribbon[14] = ribbon[12];
        assert!(validate_rectangles(&[ribbon]).is_err());
    }

    fn silk_loop() -> RectangleInstance {
        let mut face = clipped_rectangle();
        face[7..12].copy_from_slice(&[0.75, 0.2, 0.3, 0.8, 0.4]);
        face.extend([0.8, 0.125, 0.625, SILK_LOOP_TAG]);
        face
    }

    #[test]
    fn silk_loop_keeps_both_colors_and_uses_no_palette_space() {
        let batch = [gradient_track(2), silk_loop(), gradient_track(3)];
        assert_eq!(validate_rectangles(&batch).unwrap(), 5);
        let bytes = rectangle_bytes(&batch);
        assert_eq!(bytes.len(), 5 * RECTANGLE_GPU_STRIDE);
        let read = |i: usize| f32::from_ne_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
        assert_eq!(read(19), TRACK_TAG + 15.0);
        for (i, value) in batch[1].iter().enumerate() {
            assert_eq!(read(20 + i), *value);
        }
        assert_eq!(read(59), TRACK_TAG + 19.0);
    }

    #[test]
    fn silk_loop_validates_tag_extent_clip_colors_and_normalized_settings() {
        let mut face = silk_loop();
        face[3] = 1.0; // Opacity is independent of outline width.
        for edge in [0.0, 1.0] {
            face[16..19].fill(edge);
            assert_eq!(validate_rectangles(std::slice::from_ref(&face)).unwrap(), 1);
        }
        for index in (4..12).chain(16..19) {
            for value in [-0.01, 1.01, f32::NAN, f32::INFINITY] {
                let mut invalid = silk_loop();
                invalid[index] = value;
                assert!(validate_rectangles(&[invalid]).is_err());
            }
        }
        for (index, value) in [
            (2, f32::from_bits(1)),
            (3, f32::from_bits(1)),
            (14, face[12]),
            (15, face[13]),
            (19, SILK_LOOP_TAG.next_up()),
            (19, SILK_TAG),
            (19, SOFT_EFFECT_TAG),
            (19, TRACK_TAG),
        ] {
            let mut invalid = silk_loop();
            invalid[index] = value;
            assert!(validate_rectangles(&[invalid]).is_err());
        }
        face[0] = f32::MAX;
        face[2] = f32::MAX;
        assert!(validate_rectangles(&[face]).is_err());
    }

    fn color_field(kind: f32) -> RectangleInstance {
        let mut field = clipped_rectangle();
        field[8..12].fill(0.0);
        field.extend([0.75, kind, 0.0, 0.0, COLOR_FIELD_TAG]);
        if kind == CHECKERBOARD_KIND {
            field[7..12].copy_from_slice(&[0.25, 0.9, 0.8, 0.7, 0.6]);
            field[18..20].copy_from_slice(&[256.0, 3.0]);
        }
        field
    }

    #[test]
    fn color_fields_share_the_stride_without_consuming_palette_entries() {
        let mut batch = vec![gradient_track(2)];
        batch.extend((0..=5).map(|kind| color_field(kind as f32)));
        batch.push(gradient_track(3));
        assert_eq!(validate_rectangles(&batch).unwrap(), 10);
        let bytes = rectangle_bytes(&batch);
        assert_eq!(bytes.len(), 10 * RECTANGLE_GPU_STRIDE);
        let read = |i: usize| f32::from_ne_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
        assert_eq!(read(19), TRACK_TAG + 40.0);
        for (index, field) in batch[1..7].iter().enumerate() {
            let start = 20 * (index + 1);
            for (i, value) in field[..18].iter().enumerate() {
                assert_eq!(read(start + i), *value);
            }
            assert_eq!(read(start + 18), if index == 5 { 767.0 } else { 0.0 });
            assert_eq!(read(start + 19), COLOR_FIELD_TAG);
        }
        assert_eq!(read(159), TRACK_TAG + 44.0);
    }

    #[test]
    fn color_fields_reject_invalid_extents_clip_colors_kinds_and_tags() {
        let field = color_field(0.0);
        for (index, value) in [
            (2, 0.0),
            (3, f32::from_bits(1)),
            (4, -0.01),
            (5, f32::NAN),
            (6, 1.01),
            (7, 0.5),
            (11, 0.1),
            (14, field[12]),
            (16, -0.01),
            (16, 1.01),
            (17, -1.0),
            (17, 1.5),
            (17, 7.0),
            (18, 1.0),
            (19, 1.0),
            (20, SILK_TAG),
            (20, TRACK_TAG),
        ] {
            let mut bad = field.clone();
            bad[index] = value;
            assert!(validate_rectangles(&[bad]).is_err());
        }
        let mut extra = field;
        extra.push(0.0);
        assert!(validate_rectangles(&[extra]).is_err());
    }

    #[test]
    fn color_wheel_uses_one_hsv_record_without_a_checkerboard_or_palette() {
        let mut field = color_field(COLOR_WHEEL_KIND);
        field[3] = field[2];
        let batch = std::slice::from_ref(&field);
        assert_eq!(validate_rectangles(batch).unwrap(), 1);
        let bytes = rectangle_bytes(batch);
        assert_eq!(bytes.len(), RECTANGLE_GPU_STRIDE);
        for (i, expected) in field.iter().take(20).enumerate() {
            let value = f32::from_ne_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
            assert_eq!(value, if i == 19 { COLOR_FIELD_TAG } else { *expected });
        }
        for (index, value) in [(6, 1.01), (7, 0.5), (8, 0.2), (18, 2.0), (19, 3.0)] {
            let mut bad = field.clone();
            bad[index] = value;
            assert!(validate_rectangles(&[bad]).is_err());
        }
    }

    #[test]
    fn checkerboard_requires_two_normalized_colors_and_exact_grid_counts() {
        let mut field = color_field(CHECKERBOARD_KIND);
        for index in 4..12 {
            let mut bad = field.clone();
            bad[index] = 1.01;
            assert!(validate_rectangles(&[bad]).is_err());
        }
        for index in 18..20 {
            for value in [0.0, 0.5, 1.5, 257.0, f32::INFINITY] {
                let mut bad = field.clone();
                bad[index] = value;
                assert!(validate_rectangles(&[bad]).is_err());
            }
        }
        for (count, expected) in [(1.0, 0.0), (256.0, 65535.0)] {
            field[18..20].fill(count);
            let batch = std::slice::from_ref(&field);
            assert_eq!(validate_rectangles(batch).unwrap(), 1);
            let bytes = rectangle_bytes(batch);
            assert_eq!(
                f32::from_ne_bytes(bytes[72..76].try_into().unwrap()),
                expected
            );
        }
    }

    #[test]
    fn ring_payload_uses_one_record_and_preserves_neighboring_materials() {
        let mut ring = clipped_rectangle();
        ring[8..12].copy_from_slice(&[1.0, 0.25, 0.5, 0.75]);
        ring.extend([0.2, 0.625, 128.0]);
        let batch = [valid_rectangle(), ring.clone(), clipped_rectangle()];
        validate_rectangles(&batch).unwrap();
        let bytes = rectangle_bytes(&batch);
        assert_eq!(bytes.len(), 3 * RECTANGLE_GPU_STRIDE);
        let tag = 2 * RECTANGLE_GPU_STRIDE - 4;
        assert_eq!(&bytes[tag..tag + 4], &RING_TAG.to_ne_bytes());
        assert_eq!(&bytes[tag + 4..], &rectangle_bytes(&batch[2..]));
        for (index, value) in [
            (8, -0.01),
            (11, 1.5),
            (16, 0.0),
            (16, 1.1),
            (17, -0.1),
            (17, 1.1),
            (18, 7.0),
            (18, 8.5),
            (18, 129.0),
            (18, f32::NAN),
        ] {
            let mut invalid = ring.clone();
            invalid[index] = value;
            assert!(validate_rectangles(&[invalid]).is_err());
        }
    }

    #[test]
    fn gradient_ring_offsets_skip_all_headers_and_preserve_neighbor_palettes() {
        let mut a = clipped_rectangle();
        a[8..12].copy_from_slice(&[0.0, 0.1, 0.2, 1.0]);
        a.extend([0.3, 0.75, 8.0]);
        let mut b = a.clone();
        b[18] = 128.0;
        a.extend([1.0, 0.0, 0.0, 0.5].repeat(8));
        b.extend([0.0, 0.0, 1.0, 1.0].repeat(128));
        let batch = [a.clone(), valid_rectangle(), b, clipped_rectangle()];
        let slots = validate_rectangles(&batch).unwrap();
        assert_eq!(slots, 4 + 136usize.div_ceil(COLORS_PER_RECORD));
        let bytes = rectangle_bytes(&batch);
        assert_eq!(bytes.len(), 4 * RECTANGLE_GPU_STRIDE + 136 * COLOR_STRIDE);
        let read = |i: usize| f32::from_ne_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
        assert_eq!(read(19), RING_TAG - 20.0);
        assert_eq!(read(59), RING_TAG - 28.0);
        assert_eq!(read(80), 1.0);
        assert_eq!(read(111), 0.5);
        assert_eq!(read(112), 0.0);
        assert_eq!(read(114), 1.0);
        for (index, value) in [(18, 9.0), (19, 1.1), (50, -0.01), (21, f32::NAN)] {
            let mut bad = a.clone();
            bad[index] = value;
            assert!(validate_rectangles(&[bad]).is_err());
        }
        a.push(0.0);
        assert!(validate_rectangles(&[a]).is_err());
    }

    #[test]
    fn gradient_tracks_share_palette_storage_with_rings_and_regular_rectangles() {
        let a = gradient_track(2);
        let b = gradient_track(32);
        let mut ring = clipped_rectangle();
        ring[8..12].copy_from_slice(&[0.0, 0.0, 1.0, 1.0]);
        ring.extend([0.3, 0.75, 8.0]);
        ring.extend([1.0, 0.0, 0.0, 0.5].repeat(8));
        let batch = [a, ring, valid_rectangle(), b];
        let slots = validate_rectangles(&batch).unwrap();
        let lanes: usize = 2 * 2 + 8 + 2 * 32;
        assert_eq!(slots, 4 + lanes.div_ceil(COLORS_PER_RECORD));
        let bytes = rectangle_bytes(&batch);
        assert_eq!(bytes.len(), 4 * RECTANGLE_GPU_STRIDE + lanes * COLOR_STRIDE);
        let read = |i: usize| f32::from_ne_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
        assert_eq!(read(18), 2.0);
        assert_eq!(read(19), TRACK_TAG + 20.0);
        assert_eq!(read(39), RING_TAG - 24.0);
        assert_eq!(read(59), 0.0);
        assert_eq!(read(78), 32.0);
        assert_eq!(read(79), TRACK_TAG + 32.0);
        let expected = batch[0][TRACK_HEADER_FLOATS..]
            .iter()
            .chain(&batch[1][RING_INSTANCE_FLOATS..])
            .chain(&batch[3][TRACK_HEADER_FLOATS..]);
        for (i, value) in expected.enumerate() {
            assert_eq!(read(80 + i), *value);
        }
    }

    fn gradient_track(count: usize) -> RectangleInstance {
        let mut track = clipped_rectangle();
        track[4..8].copy_from_slice(&[0.0, 0.5, 1.0, 0.5]);
        track.extend([0.0, 0.0, count as f32, TRACK_TAG]);
        for i in 0..count {
            let offset = i as f32 / (count - 1).max(1) as f32;
            track.extend([offset, 0.0, 0.0, 0.0, 1.0, offset, 0.25, 0.5]);
        }
        track
    }

    fn continuous_ring(sides: f32, stops: usize) -> RectangleInstance {
        let mut ring = gradient_track(stops);
        // Two arbitrary colors, including a track that would be a zero-length axis.
        ring[4..12].copy_from_slice(&[0.1, 0.5, 0.1, 0.5, 0.8, 0.6, 0.2, 1.0]);
        ring[16..20].copy_from_slice(&[0.2, 0.625, sides, SWEEP_RING_TAG]);
        ring
    }

    #[test]
    fn continuous_ring_packs_geometry_independently_of_stop_count() {
        let mut legacy = continuous_ring(8.0, 2);
        legacy.truncate(RING_INSTANCE_FLOATS);
        legacy.extend([1.0, 0.0, 0.0, 0.5].repeat(8));
        let batch = [
            gradient_track(2),
            continuous_ring(8.0, 32),
            legacy,
            continuous_ring(128.0, 2),
            gradient_track(3),
        ];
        let lanes: usize = 4 + 64 + 8 + 4 + 6;
        let slots = validate_rectangles(&batch).unwrap();
        assert_eq!(slots, 5 + lanes.div_ceil(COLORS_PER_RECORD));
        let bytes = rectangle_bytes(&batch);
        assert_eq!(bytes.len(), 5 * RECTANGLE_GPU_STRIDE + lanes * COLOR_STRIDE);
        let read = |i: usize| f32::from_ne_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
        assert_eq!(read(19), TRACK_TAG + 25.0);
        assert_eq!(read(38), 8.0 + 256.0 * 32.0);
        assert_eq!(read(39), RING_TAG - 29.0);
        assert_eq!(read(58), 8.0);
        assert_eq!(read(59), RING_TAG - 93.0);
        assert_eq!(read(78), 128.0 + 256.0 * 2.0);
        assert_eq!(read(79), RING_TAG - 101.0);
        assert_eq!(read(99), TRACK_TAG + 105.0);
        let mut tail = 100;
        for (i, rectangle) in batch.iter().enumerate() {
            for (j, &value) in rectangle[..18].iter().enumerate() {
                assert_eq!(read(i * 20 + j), value);
            }
            let start = if i == 2 { 19 } else { 20 };
            for &value in &rectangle[start..] {
                assert_eq!(read(tail), value);
                tail += 1;
            }
        }
    }

    #[test]
    fn continuous_ring_rejects_malformed_headers_and_stops() {
        for n in [1, 33] {
            assert!(validate_rectangles(&[continuous_ring(8.0, n)]).is_err());
        }
        let mut ring = continuous_ring(8.0, 4);
        for (index, value) in [
            (4, 1.01),
            (10, 1.1),
            (16, 0.0),
            (17, -0.1),
            (18, 7.0),
            (18, 128.5),
            (18, 63.5),
            (19, 4.0),
            (21, 1.0),
            (28, 0.0),
            (28, f32::from_bits(1)),
            (36, 0.1),
            (44, 1.01),
            (50, f32::NAN),
            (51, -0.2),
        ] {
            let mut bad = ring.clone();
            bad[index] = value;
            assert!(validate_rectangles(&[bad]).is_err());
        }
        // A one-float truncation has the length of a legacy eight-color
        // palette. The negative sweep marker cannot be an RGBA channel.
        ring.pop();
        assert!(validate_rectangles(&[ring]).is_err());
    }

    #[test]
    fn glossy_buttons_share_track_offsets_and_preserve_light() {
        let mut face = gradient_track(3);
        face[16..20].copy_from_slice(&[0.75, -0.5, 3.0, GLOSS_TRACK_TAG]);
        let batch = [gradient_track(2), face, gradient_track(2)];
        let lanes: usize = 4 + 6 + 4;
        assert_eq!(
            validate_rectangles(&batch).unwrap(),
            3 + lanes.div_ceil(COLORS_PER_RECORD)
        );
        let bytes = rectangle_bytes(&batch);
        let read = |i: usize| f32::from_ne_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
        assert_eq!(read(19), TRACK_TAG + 15.0);
        assert_eq!(read(36), 0.75);
        assert_eq!(read(37), -0.5);
        assert_eq!(read(38), 3.0);
        assert_eq!(read(39), TRACK_TAG + 19.0);
        assert_eq!(read(59), TRACK_TAG + 25.0);
        let palette = batch.iter().flat_map(|item| &item[TRACK_HEADER_FLOATS..]);
        for (i, value) in palette.enumerate() {
            assert_eq!(read(60 + i), *value);
        }
    }

    #[test]
    fn glossy_buttons_require_positive_gloss_and_signed_unit_light() {
        let mut face = gradient_track(2);
        face[16..20].copy_from_slice(&[1.0, 1.0, 2.0, GLOSS_TRACK_TAG]);
        for light in [-1.0, 0.0, 1.0] {
            face[17] = light;
            validate_rectangles(std::slice::from_ref(&face)).unwrap();
        }
        for (index, value) in [
            (16, -0.01),
            (16, 0.0),
            (16, 1.01),
            (16, f32::NAN),
            (17, -1.01),
            (17, 1.01),
            (17, f32::INFINITY),
            (18, 3.0),
            (19, TRACK_TAG),
            (19, GLOSS_TRACK_TAG + 1.0),
        ] {
            let mut bad = face.clone();
            bad[index] = value;
            assert!(validate_rectangles(&[bad]).is_err());
        }
    }

    #[test]
    fn gradient_tracks_reject_bad_axes_headers_and_stops() {
        for n in [1, 33] {
            assert!(validate_rectangles(&[gradient_track(n)]).is_err());
        }
        let mut track = gradient_track(4);
        validate_rectangles(&[track.clone()]).unwrap();
        for (index, value) in [
            (4, -0.01),
            (6, 0.0),
            (8, -1.0),
            (16, 1.0),
            (17, 0.1),
            (18, 3.0),
            (18, 4.5),
            (19, RING_TAG),
            (20, -0.01),
            (21, 0.1),
            (28, 0.0),
            (36, 0.2),
            (44, 1.1),
            (50, f32::NAN),
            (51, 1.01),
        ] {
            let mut bad = track.clone();
            bad[index] = value;
            assert!(validate_rectangles(&[bad]).is_err());
        }
        // Truncating a 52-float track gives the length of an eight-sided ring.
        track.pop();
        assert!(validate_rectangles(&[track]).is_err());
    }

    #[test]
    fn mixed_rectangles_preserve_clip_color_radii_and_outline_bits() {
        let mut outlined = clipped_rectangle();
        outlined[0] = -3.75;
        outlined[7] = 0.3125;
        outlined.push(f32::from_bits(0x3f80_0001));
        let mut filled = clipped_rectangle();
        filled.push(0.0);
        let mut reflective = clipped_rectangle();
        reflective.extend([1.25, 0.625, -0.3, 0.5]);
        let batch = [
            valid_rectangle(),
            outlined,
            reflective,
            clipped_rectangle(),
            filled,
        ];
        validate_rectangles(&batch).unwrap();
        let packed = rectangle_bytes(&batch);
        assert_eq!(packed.len(), batch.len() * 80);
        for (rect, record) in batch.iter().zip(packed.chunks_exact(80)) {
            let mut expected = rect.clone();
            if rect.len() == 12 {
                expected.extend_from_slice(&UNBOUNDED_CLIP);
            }
            expected.resize(20, 0.0);
            for (value, bytes) in expected.iter().zip(record.chunks_exact(4)) {
                assert_eq!(bytes, value.to_ne_bytes());
            }
        }
    }

    #[test]
    fn rectangle_shader_validates_and_matches_the_upload_stride() {
        use naga::valid::{Capabilities, ValidationFlags, Validator};

        let module = naga::front::wgsl::parse_str(include_str!("rectangles.wgsl")).unwrap();
        Validator::new(ValidationFlags::all(), Capabilities::empty())
            .validate(&module)
            .unwrap();
        let (_, buffer) = module
            .global_variables
            .iter()
            .find(|(_, var)| var.name.as_deref() == Some("rectangles"))
            .unwrap();
        let naga::TypeInner::Array { stride, .. } = &module.types[buffer.ty].inner else {
            panic!("expected a storage array for rectangles");
        };
        assert_eq!(*stride as usize, RECTANGLE_GPU_STRIDE);
    }

    #[test]
    fn validates_backdrop_segment_contract() {
        let rectangles = vec![vec![valid_rectangle()], Vec::new()];
        let texts: Vec<Vec<TextInstance>> = vec![Vec::new(), Vec::new()];
        let images: Vec<Vec<ImageInstance>> = vec![Vec::new(), Vec::new()];
        let shapes: Vec<Vec<ShapeVertex>> = vec![Vec::new(), Vec::new()];
        assert!(validate_backdrop_segments(
            &rectangles,
            &texts,
            &images,
            &shapes,
            &[valid_backdrop()]
        )
        .is_ok());
        assert!(validate_backdrop_segments(
            &rectangles,
            &texts[..1],
            &images,
            &shapes,
            &[valid_backdrop()]
        )
        .is_err());
        assert!(validate_backdrop_segments(&rectangles, &texts, &images, &shapes, &[]).is_err());

        let mut invalid = valid_backdrop();
        invalid[4] = 0.0;
        assert!(validate_backdrop_region(&invalid).is_err());
    }

    #[test]
    fn ordered_segments_allow_plain_boundaries_without_blur() {
        let rectangles = vec![vec![valid_rectangle()], Vec::new(), Vec::new()];
        let texts = vec![Vec::new(), Vec::new(), Vec::new()];
        let images = vec![Vec::new(), Vec::new(), Vec::new()];
        let shapes = vec![Vec::new(), Vec::new(), Vec::new()];
        assert!(validate_ordered_segments(
            &rectangles,
            &texts,
            &images,
            &shapes,
            &[None, Some(valid_backdrop())]
        )
        .is_ok());
        assert!(validate_ordered_segments(&rectangles, &texts, &images, &shapes, &[None]).is_err());
        let mut invalid = valid_backdrop();
        invalid[4] = 0.0;
        assert!(validate_ordered_segments(
            &rectangles,
            &texts,
            &images,
            &shapes,
            &[None, Some(invalid)]
        )
        .is_err());
    }

    #[test]
    fn rectangle_buffer_capacity_grows_geometrically_and_never_shrinks() {
        assert_eq!(
            next_rectangle_capacity(INITIAL_RECTANGLE_CAPACITY, 1).unwrap(),
            16
        );
        assert_eq!(
            next_rectangle_capacity(INITIAL_RECTANGLE_CAPACITY, 16).unwrap(),
            16
        );
        assert_eq!(
            next_rectangle_capacity(INITIAL_RECTANGLE_CAPACITY, 17).unwrap(),
            32
        );
        assert_eq!(next_rectangle_capacity(32, 33).unwrap(), 64);
        assert_eq!(next_rectangle_capacity(64, 2).unwrap(), 64);
    }
}
