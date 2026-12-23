//! Native GPU core entry point for SwirUI.
//!
//! Python remains the public developer API. Renderer implementation details live
//! in dedicated modules so the native core can grow without turning this file
//! into a monolithic backend.

#[cfg_attr(not(target_os = "windows"), allow(dead_code))]
mod affine;
mod audio;
#[cfg(target_os = "windows")]
mod audio_output;
mod camera;
#[cfg(target_os = "windows")]
mod camera_capture;
#[cfg_attr(not(target_os = "windows"), allow(dead_code))]
mod color_filter;
#[cfg_attr(not(target_os = "windows"), allow(dead_code))]
mod custom_effect;
mod image;
mod media;
mod microphone;
#[cfg(target_os = "windows")]
mod microphone_capture;
#[cfg_attr(not(target_os = "windows"), allow(dead_code))]
mod postprocess;
mod renderer;
mod shader_validation;
mod shape;
mod spectrum;
mod text;
mod text_layout;
mod video;
mod waveform;

use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use renderer::{clear_win32_surface, draw_rectangles_win32_surface};

#[cfg(target_os = "windows")]
use audio_output::PyAudioOutput;
#[cfg(target_os = "windows")]
use camera_capture::PyCameraCapture;
#[cfg(target_os = "windows")]
use microphone_capture::PyMicrophoneCapture;
#[cfg(target_os = "windows")]
use renderer::PyWin32GpuRenderer;

#[pyfunction]
fn core_version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

#[pyfunction]
fn enabled_backends() -> Vec<&'static str> {
    backend_names(wgpu::Instance::enabled_backend_features())
}

#[pyfunction]
fn probe_adapter() -> PyResult<(String, String)> {
    let instance = wgpu::Instance::new(wgpu::InstanceDescriptor::new_without_display_handle());
    let adapter = pollster::block_on(instance.request_adapter(&wgpu::RequestAdapterOptions {
        power_preference: wgpu::PowerPreference::HighPerformance,
        force_fallback_adapter: false,
        compatible_surface: None,
        apply_limit_buckets: false,
    }))
    .map_err(|error| PyRuntimeError::new_err(format!("No usable GPU adapter: {error}")))?;
    let info = adapter.get_info();
    Ok((info.name, info.backend.to_string()))
}

#[pyfunction]
fn validate_custom_shader_wgsl(source: &str) -> PyResult<()> {
    shader_validation::validate_custom_shader_wgsl(source).map_err(PyValueError::new_err)
}

#[pyfunction]
fn validate_affine_transform(values: Vec<f32>) -> PyResult<()> {
    affine::Affine2D::try_from_slice(&values)
        .map(|_| ())
        .map_err(PyValueError::new_err)
}

#[pyfunction]
#[pyo3(signature = (content, width, height, font_size, red, green, blue, alpha, family, spans=None))]
fn rasterize_text_rgba(
    content: &str,
    width: u32,
    height: u32,
    font_size: f32,
    red: f32,
    green: f32,
    blue: f32,
    alpha: f32,
    family: &str,
    spans: Option<Vec<text::TextColorSpan>>,
) -> PyResult<Vec<u8>> {
    text::rasterize_text_rgba(
        content, width, height, font_size, red, green, blue, alpha, family, spans.as_deref().unwrap_or(&[]),
    )
}

#[pyfunction]
fn decode_image_rgba(data: Vec<u8>) -> PyResult<(u32, u32, Vec<u8>)> {
    media::decode_image_rgba(&data).map_err(PyValueError::new_err)
}

#[pyfunction]
fn decode_gif_rgba_frames(data: Vec<u8>) -> PyResult<Vec<media::DecodedFrame>> {
    media::decode_gif_rgba_frames(&data).map_err(PyValueError::new_err)
}

#[pyfunction]
#[pyo3(signature = (data, width=None, height=None))]
fn decode_svg_rgba(
    data: Vec<u8>,
    width: Option<u32>,
    height: Option<u32>,
) -> PyResult<(u32, u32, Vec<u8>)> {
    media::decode_svg_rgba(&data, width, height).map_err(PyValueError::new_err)
}

#[pyfunction]
fn parse_lottie_metadata(data: Vec<u8>) -> PyResult<media::LottieMetadata> {
    media::parse_lottie_metadata(&data).map_err(PyValueError::new_err)
}

#[pyfunction]
#[pyo3(signature = (data, frame, width=None, height=None))]
fn render_lottie_frame_rgba(
    data: Vec<u8>,
    frame: f64,
    width: Option<u32>,
    height: Option<u32>,
) -> PyResult<(u32, u32, Vec<u8>)> {
    media::render_lottie_frame_rgba(&data, frame, width, height).map_err(PyValueError::new_err)
}

#[pyfunction]
fn validate_video_rgba_frames(
    width: u32,
    height: u32,
    frame_rate: f64,
    frames: Vec<Vec<u8>>,
) -> PyResult<video::VideoMetadata> {
    video::validate_video_rgba_frames(width, height, frame_rate, &frames)
        .map_err(PyValueError::new_err)
}

#[pyfunction]
#[pyo3(signature = (elapsed_ms, frame_rate, frame_count, loop_video=true))]
fn video_frame_index(
    elapsed_ms: f64,
    frame_rate: f64,
    frame_count: usize,
    loop_video: bool,
) -> PyResult<usize> {
    video::video_frame_index(elapsed_ms, frame_rate, frame_count, loop_video)
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn validate_audio_pcm16(
    sample_rate: u32,
    channels: u16,
    pcm16: Vec<u8>,
) -> PyResult<audio::AudioMetadata> {
    audio::validate_audio_pcm16(sample_rate, channels, &pcm16).map_err(PyValueError::new_err)
}

#[pyfunction]
#[pyo3(signature = (elapsed_ms, sample_rate, frame_count, loop_audio=true))]
fn audio_frame_index(
    elapsed_ms: f64,
    sample_rate: u32,
    frame_count: usize,
    loop_audio: bool,
) -> PyResult<usize> {
    audio::audio_frame_index(elapsed_ms, sample_rate, frame_count, loop_audio)
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn native_audio_output_supported() -> bool {
    cfg!(target_os = "windows")
}

#[pyfunction]
fn validate_camera_rgba_frame(
    width: u32,
    height: u32,
    frame: Vec<u8>,
) -> PyResult<camera::CameraFrameMetadata> {
    camera::validate_camera_rgba_frame(width, height, &frame).map_err(PyValueError::new_err)
}

#[pyfunction]
fn native_camera_capture_supported() -> bool {
    cfg!(target_os = "windows")
}

#[pyfunction]
fn list_camera_devices() -> PyResult<Vec<(u32, String, String)>> {
    #[cfg(target_os = "windows")]
    {
        camera_capture::list_camera_devices()
    }
    #[cfg(not(target_os = "windows"))]
    {
        Ok(Vec::new())
    }
}

#[pyfunction]
fn validate_microphone_pcm16(
    sample_rate: u32,
    channels: u16,
    pcm16: Vec<u8>,
) -> PyResult<microphone::MicrophoneChunkMetadata> {
    microphone::validate_microphone_pcm16(sample_rate, channels, &pcm16)
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn native_microphone_input_supported() -> bool {
    cfg!(target_os = "windows")
}

#[pyfunction]
fn list_microphone_devices() -> PyResult<Vec<(u32, String, bool)>> {
    #[cfg(target_os = "windows")]
    {
        microphone_capture::list_microphone_devices()
    }
    #[cfg(not(target_os = "windows"))]
    {
        Ok(Vec::new())
    }
}

#[pyfunction]
fn waveform_envelope_pcm16(
    channels: u16,
    pcm16: Vec<u8>,
    bucket_count: usize,
) -> PyResult<Vec<waveform::WaveformBucket>> {
    waveform::waveform_envelope_pcm16(channels, &pcm16, bucket_count)
        .map_err(PyValueError::new_err)
}

#[pyfunction]
fn spectrum_magnitudes_pcm16(
    channels: u16,
    pcm16: Vec<u8>,
    bin_count: usize,
) -> PyResult<Vec<f32>> {
    spectrum::spectrum_magnitudes_pcm16(channels, &pcm16, bin_count)
        .map_err(PyValueError::new_err)
}

fn backend_names(backends: wgpu::Backends) -> Vec<&'static str> {
    let candidates = [
        (wgpu::Backends::DX12, "dx12"),
        (wgpu::Backends::VULKAN, "vulkan"),
        (wgpu::Backends::METAL, "metal"),
        (wgpu::Backends::GL, "gl"),
        (wgpu::Backends::BROWSER_WEBGPU, "browser-webgpu"),
    ];

    candidates
        .into_iter()
        .filter_map(|(backend, name)| backends.contains(backend).then_some(name))
        .collect()
}

#[pymodule]
fn _swirui_native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<text_layout::PyTextShaper>()?;
    module.add("supports_text_color_spans", true)?;
    module.add("supports_material_borders", true)?;
    module.add("supports_material_reflections", true)?;
    module.add("supports_progress_rings", true)?;
    module.add("supports_gradient_progress_rings", true)?;
    module.add("supports_continuous_ring_sweeps", true)?;
    module.add("supports_gradient_tracks", true)?;
    module.add("supports_button_gloss", true)?;
    module.add("supports_silk_ribbons", true)?;
    module.add("supports_silk_loop", true)?;
    module.add("supports_color_fields", true)?;
    module.add("supports_color_wheel", true)?;
    module.add("supports_soft_effects", true)?;
    module.add_function(wrap_pyfunction!(core_version, module)?)?;
    module.add_function(wrap_pyfunction!(enabled_backends, module)?)?;
    module.add_function(wrap_pyfunction!(probe_adapter, module)?)?;
    module.add_function(wrap_pyfunction!(validate_custom_shader_wgsl, module)?)?;
    module.add_function(wrap_pyfunction!(validate_affine_transform, module)?)?;
    module.add_function(wrap_pyfunction!(rasterize_text_rgba, module)?)?;
    module.add_function(wrap_pyfunction!(decode_image_rgba, module)?)?;
    module.add_function(wrap_pyfunction!(decode_gif_rgba_frames, module)?)?;
    module.add_function(wrap_pyfunction!(decode_svg_rgba, module)?)?;
    module.add_function(wrap_pyfunction!(parse_lottie_metadata, module)?)?;
    module.add_function(wrap_pyfunction!(render_lottie_frame_rgba, module)?)?;
    module.add_function(wrap_pyfunction!(validate_video_rgba_frames, module)?)?;
    module.add_function(wrap_pyfunction!(video_frame_index, module)?)?;
    module.add_function(wrap_pyfunction!(validate_audio_pcm16, module)?)?;
    module.add_function(wrap_pyfunction!(audio_frame_index, module)?)?;
    module.add_function(wrap_pyfunction!(native_audio_output_supported, module)?)?;
    module.add_function(wrap_pyfunction!(validate_camera_rgba_frame, module)?)?;
    module.add_function(wrap_pyfunction!(native_camera_capture_supported, module)?)?;
    module.add_function(wrap_pyfunction!(list_camera_devices, module)?)?;
    module.add_function(wrap_pyfunction!(validate_microphone_pcm16, module)?)?;
    module.add_function(wrap_pyfunction!(native_microphone_input_supported, module)?)?;
    module.add_function(wrap_pyfunction!(list_microphone_devices, module)?)?;
    module.add_function(wrap_pyfunction!(waveform_envelope_pcm16, module)?)?;
    module.add_function(wrap_pyfunction!(spectrum_magnitudes_pcm16, module)?)?;
    module.add_function(wrap_pyfunction!(clear_win32_surface, module)?)?;
    module.add_function(wrap_pyfunction!(draw_rectangles_win32_surface, module)?)?;
    #[cfg(target_os = "windows")]
    module.add_class::<PyAudioOutput>()?;
    #[cfg(target_os = "windows")]
    module.add_class::<PyCameraCapture>()?;
    #[cfg(target_os = "windows")]
    module.add_class::<PyMicrophoneCapture>()?;
    #[cfg(target_os = "windows")]
    module.add_class::<PyWin32GpuRenderer>()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reports_at_least_one_compiled_backend() {
        assert!(!enabled_backends().is_empty());
    }
}
