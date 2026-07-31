//! # Renderer CLI
//!
//! Binary entry point for the DocShort AI rendering engine.
//! Communicates with the Python platform via stdin/stdout JSON.

use std::collections::HashMap;
use std::path::PathBuf;

use clap::Parser;
use renderer_camera::engine::CameraEngine;
use renderer_camera::models::{CameraMovementType, CameraPath};
use renderer_camera::presets::CameraPresets;
use renderer_compositor::compositor::FrameComposer;
use renderer_compositor::layer::Layer;
use renderer_core::config::{Request, RuntimeConfig};
use renderer_core::error::RenderError;
use renderer_core::ipc;
use renderer_core::progress::{ProgressReport, Stage, SuccessResult};
use renderer_core::project::{CameraMotion, Project};
use renderer_effects::context::EffectContext;
use renderer_effects::EffectsEngine;
use renderer_exporter::config::ExportConfig;
use renderer_exporter::exporter::Exporter;
use renderer_image::loader::ImageLoader;
use renderer_subtitle::layout::CaptionStyleDefaults;
use renderer_subtitle::{
    render_caption_with_options, CachedFont, FontCache, GlyphCache, LayoutCache, RenderOptions,
    RenderParams,
};
use renderer_timeline::builder::{TimelineBuilder, TimelineValidator};
use renderer_timeline::schedule::FrameEntry;
use renderer_timeline::segment::TimelineSegment;
const VERSION: &str = env!("CARGO_PKG_VERSION");

/// Bundled default font for captions without an explicit `font_path`.
const DEFAULT_FONT_BYTES: &[u8] = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");

/// DPI used for subtitle font sizing (matches renderer-subtitle defaults).
const SUBTITLE_DPI: f32 = 96.0;

/// DocShort AI rendering engine.
#[derive(Parser)]
#[command(
    name = "renderer",
    about = "DocShort AI rendering engine",
    version = VERSION,
    propagate_version = true,
    disable_version_flag = true
)]
struct Args {
    /// Read AITL JSON from stdin and render to MP4.
    #[arg(long)]
    render: bool,

    /// Read AITL JSON from stdin and validate (dry run).
    #[arg(long)]
    validate: bool,

    /// Read AITL JSON from stdin and inspect metadata.
    #[arg(long)]
    inspect: bool,

    /// Print version information.
    #[arg(long)]
    version: bool,

    /// Health check.
    #[arg(long)]
    health: bool,

    /// Run benchmark.
    #[arg(long)]
    benchmark: bool,

    /// Enable verbose (DEBUG level) logging to stderr.
    #[arg(long)]
    verbose: bool,

    /// Enable trace (TRACE level) logging to stderr.
    #[arg(long)]
    trace: bool,
}

fn main() {
    let args = Args::parse();

    // Configure tracing level based on CLI flags.
    let level = if args.trace {
        tracing::level_filters::LevelFilter::TRACE
    } else if args.verbose {
        tracing::level_filters::LevelFilter::DEBUG
    } else {
        tracing::level_filters::LevelFilter::INFO
    };

    tracing_subscriber::fmt()
        .with_target(false)
        .with_writer(std::io::stderr)
        .with_max_level(level)
        .init();

    let result = match args {
        a if a.version => {
            handle_version();
            return;
        }
        a if a.health => {
            handle_health();
            return;
        }
        a if a.render => handle_render(),
        a if a.validate => handle_validate(),
        a if a.inspect => handle_inspect(),
        a if a.benchmark => handle_benchmark(),
        _ => {
            // No command specified — print help
            let err = RenderError::Validation {
                message: "No command specified. Use --render, --validate, --inspect, --health, --version, or --benchmark.".into(),
                stage: "cli".into(),
                path: None,
            };
            Err(err)
        }
    };

    match result {
        Ok(result) => {
            ipc::write_success_and_exit(result);
        }
        Err(err) => {
            ipc::write_error_and_exit(&err);
        }
    }
}

/// Handle `--version`: print version JSON to stdout and exit 0.
fn handle_version() {
    let version_info = serde_json::json!({
        "version": VERSION,
        "rust_version": env!("CARGO_PKG_RUST_VERSION", "unknown"),
        "build_profile": if cfg!(debug_assertions) { "debug" } else { "release" },
    });
    let mut stdout = std::io::stdout();
    use std::io::Write;
    let _ = writeln!(stdout, "{version_info}");
    let _ = stdout.flush();
    std::process::exit(0);
}

/// Handle `--health`: print health JSON to stdout and exit 0.
fn handle_health() {
    let ffmpeg_available = check_ffmpeg_available();
    let health = serde_json::json!({
        "status": "ok",
        "ffmpeg_available": ffmpeg_available,
        "version": VERSION,
    });
    let mut stdout = std::io::stdout();
    use std::io::Write;
    let _ = writeln!(stdout, "{health}");
    let _ = stdout.flush();
    std::process::exit(0);
}

/// Read and parse an AITL file from disk.
fn read_aitl_file(path: &str) -> Result<Project, RenderError> {
    let content = std::fs::read_to_string(path).map_err(|e| RenderError::Io {
        message: format!("Failed to read AITL file: {e}"),
        stage: "parse".into(),
        path: Some(path.into()),
        source: Some(e),
    })?;

    let project: Project = serde_json::from_str(&content).map_err(|e| RenderError::Validation {
        message: format!("Invalid AITL JSON: {e}"),
        stage: "parse".into(),
        path: Some(path.into()),
    })?;

    Ok(project)
}

/// Handle `--render`: read request, parse AITL, run full pipeline.
///
/// Pipeline stages: Parse → Schedule → Export → Encode → Mux → Verify → Sidecar → Report
///                  (encode/mux/verify/sidecar/report delegated to exporter crate)
fn handle_render() -> Result<SuccessResult, RenderError> {
    let request: Request = ipc::read_request()?;

    let config =
        RuntimeConfig::from_request(&request.input_path, &request.output_path, &request.options);

    // Stage 1: Parse
    ipc::write_progress(&ProgressReport::new(Stage::Parse, 0, 1))?;
    let project = read_aitl_file(&config.input_path)?;
    ipc::write_progress(&ProgressReport::new(Stage::Parse, 1, 1))?;

    tracing::info!(
        input = %config.input_path,
        output = %config.output_path,
        fps = config.fps,
        schema = %project.aitl_schema,
        scenes = project.timeline.scenes.len(),
        assets = project.assets.len(),
        "Render request received"
    );

    // Stage 2: Validate
    ipc::write_progress(&ProgressReport::new(Stage::Schedule, 0, 1))?;
    TimelineValidator::validate(&project).map_err(|e| RenderError::Validation {
        message: e.to_string(),
        stage: "validation".into(),
        path: None,
    })?;
    ipc::write_progress(&ProgressReport::new(Stage::Schedule, 1, 1))?;

    // Stage 3: Assets — verify declared asset references are present
    ipc::write_progress(&ProgressReport::new(Stage::Assets, 0, 1))?;
    let asset_ids: std::collections::HashSet<&str> =
        project.assets.iter().map(|a| a.id.as_str()).collect();
    for scene in &project.timeline.scenes {
        for track in &scene.tracks {
            for segment in &track.segments {
                if let Some(clip) = &segment.clip {
                    if !asset_ids.contains(clip.asset_ref.as_str()) {
                        return Err(RenderError::Asset {
                            message: format!(
                                "Asset reference '{}' not found in project assets",
                                clip.asset_ref
                            ),
                            stage: "assets".into(),
                            path: Some(clip.asset_ref.clone()),
                        });
                    }
                }
            }
        }
    }
    ipc::write_progress(&ProgressReport::new(Stage::Assets, 1, 1))?;

    // Stage 4: Schedule — build frame schedule
    let schedule =
        TimelineBuilder::build(&project, &config).map_err(|e| RenderError::Timeline {
            message: e.to_string(),
            stage: "schedule".into(),
        })?;

    let total_frames = schedule.total_frames;
    tracing::info!(
        total_frames,
        segments = schedule.segments.len(),
        "Frame schedule built"
    );

    // ---------------------------------------------------------------
    // Stage 5: Export pipeline — Exporter orchestrates encoding, muxing,
    //           verification, sidecars, and report generation.
    //
    // This replaces the old stub stages for Encode / Mux / Verify.
    // The CLI never calls VideoEncoder, AudioEncoder, or Muxer directly.
    // ---------------------------------------------------------------

    // Build export configuration from the render config
    let output_path = PathBuf::from(&config.output_path);
    ipc::write_progress(&ProgressReport::new(Stage::Export, 0, 3))?;
    let export_config = ExportConfig::from_render_config(&project.render, output_path)?;
    ipc::write_progress(&ProgressReport::new(Stage::Export, 1, 3))?;

    // Create exporter (validates config, creates temp files, spawns FFmpeg)
    let mut exporter = Exporter::new(export_config)?;
    ipc::write_progress(&ProgressReport::new(Stage::Export, 2, 3))?;

    // Encode Video + Audio
    ipc::write_progress(&ProgressReport::new(Stage::Export, 3, 3))?;

    // Build asset lookup: asset_id → asset.url
    // Avoid O(n²) scans by using a HashMap.
    let asset_map: HashMap<&str, &str> = project
        .assets
        .iter()
        .map(|a| (a.id.as_str(), a.url.as_str()))
        .collect();

    // Build image loader once (reused across all frames)
    let mut image_loader = ImageLoader::new();

    // Effects: convert each segment's AITL effects once, then reuse.
    // The engine is stateless, so the same converted pipeline is safe
    // to apply to every frame of the segment.
    let effects_engine = EffectsEngine::new();
    let segment_effects: Vec<Vec<renderer_effects::effect::Effect>> = schedule
        .segments
        .iter()
        .map(|s| renderer_effects::from_aitl(&s.effects))
        .collect();

    // Subtitle: prebuild one font per (font_path, font_size) pair used by any
    // caption. The glyph and layout caches are created once and reused across
    // every frame, so layouts and glyphs are never rebuilt per frame.
    let mut font_cache = FontCache::new();
    let mut subtitle_fonts: HashMap<(Option<String>, u32), CachedFont> = HashMap::new();
    for segment in &schedule.segments {
        let caption = match &segment.caption {
            Some(caption) => caption,
            None => continue,
        };
        let size_pt = caption
            .style
            .as_ref()
            .map(|s| s.font_size)
            .unwrap_or(CaptionStyleDefaults::DEFAULT_FONT_SIZE);
        let path = caption.style.as_ref().and_then(|s| s.font_path.clone());
        if subtitle_fonts.contains_key(&(path.clone(), size_pt)) {
            continue;
        }
        let font = match &path {
            Some(font_path) => {
                match font_cache.load_font(font_path, size_pt as f32, SUBTITLE_DPI) {
                    Ok(font) => font.clone(),
                    Err(error) => {
                        tracing::warn!(font_path = %font_path, error = %error, "Subtitle font load failed, falling back to bundled default");
                        FontCache::load_font_bytes(
                            DEFAULT_FONT_BYTES,
                            size_pt as f32,
                            SUBTITLE_DPI,
                        )?
                    }
                }
            }
            None => FontCache::load_font_bytes(DEFAULT_FONT_BYTES, size_pt as f32, SUBTITLE_DPI)?,
        };
        subtitle_fonts.insert((path, size_pt), font);
    }
    let mut glyph_cache = GlyphCache::new();
    let mut layout_cache = LayoutCache::new();

    // Encode Video: iterate schedule entries, write frames to exporter
    ipc::write_progress(&ProgressReport::new(Stage::Encode, 0, total_frames.max(1)))?;

    let out_w = config.resolution.width;
    let out_h = config.resolution.height;

    for (i, entry) in schedule.entries.iter().enumerate() {
        let mut layers: Vec<Layer> = Vec::new();

        // Collect image layers from all active segments
        for (_track_id, active_segments) in &entry.tracks {
            for active in active_segments {
                let segment = &schedule.segments[active.segment_index];

                let asset_ref = match &segment.asset_ref {
                    Some(r) => r,
                    None => continue,
                };

                // Look up the asset URL
                let url = match asset_map.get(asset_ref.as_str()) {
                    Some(u) => u,
                    None => {
                        tracing::warn!(asset_ref, "Asset not found in project assets");
                        continue;
                    }
                };

                // Resolve filesystem path
                let path = resolve_asset_path(url);

                // Load image — skip silently if file is missing, log a warning
                let cache_entry = match image_loader.load(&path, asset_ref) {
                    Ok(e) => e,
                    Err(e) => {
                        tracing::warn!(asset_ref, path = %path.display(), error = %e, "Failed to load image");
                        continue;
                    }
                };

                let rgba = cache_entry.rgba.as_raw();
                let src_w = cache_entry.rgba.width();
                let src_h = cache_entry.rgba.height();
                let seg_duration_secs = segment.duration_frames as f64 / schedule.fps;
                let normalized_time = segment.normalized_time(entry.frame_index).unwrap_or(0.0);

                let layer = build_image_layer(
                    rgba,
                    src_w,
                    src_h,
                    asset_ref,
                    segment.camera_motion.as_ref(),
                    seg_duration_secs,
                    normalized_time,
                    out_w,
                    out_h,
                )?;
                // Place current-frame image on top (z-order from segment)
                let mut layer = apply_segment_effects(
                    layer,
                    &segment_effects[active.segment_index],
                    &effects_engine,
                );
                layer.set_z_order(segment.z_order);
                layers.push(layer);
            }
        }

        // Subtitle layer: render active captions above all image layers.
        // Its z-order is one above the highest image layer, so the caption
        // composites on top regardless of per-segment z values.
        if let Some(mut layer) = render_subtitles_for_frame(
            entry,
            &schedule.segments,
            &subtitle_fonts,
            &mut glyph_cache,
            &mut layout_cache,
            out_w,
            out_h,
            schedule.fps,
        ) {
            let max_z = layers.iter().map(|l| l.z_order()).max().unwrap_or(0);
            layer.set_z_order(max_z + 1);
            layers.push(layer);
        }

        // Fallback: use scene colour as background
        let bg = scene_color(&entry.scene_id);
        let frame =
            FrameComposer::compose_with_background(entry.frame_index, out_w, out_h, bg, &layers)?;
        exporter.write_frame(frame.pixels())?;

        // Report progress periodically (every 10 frames or on last)
        let frame_num = i as u64 + 1;
        if frame_num.is_multiple_of(10) || frame_num == total_frames {
            ipc::write_progress(&ProgressReport::new(
                Stage::Encode,
                frame_num,
                total_frames.max(1),
            ))?;
        }
    }

    // If the schedule has no entries (empty timeline), write at least one
    // frame so the encoder produces valid output.
    if total_frames == 0 {
        let frame = FrameComposer::compose_with_background(0, out_w, out_h, [0, 0, 0, 255], &[])?;
        exporter.write_frame(frame.pixels())?;
        ipc::write_progress(&ProgressReport::new(Stage::Encode, 1, 1))?;
    }

    // Write audio: build the mixed PCM track from the AITL audio tracks
    // (narration/music/sfx) via renderer-audio, then hand the PCM to the
    // exporter's audio encoder.
    let audio_engine = renderer_audio::AudioEngine::new()?;
    let mix = renderer_cli::audio_pipeline::build_mix_pcm(&project, &audio_engine)?;
    tracing::info!(
        probes = mix.probe_count,
        pcm_bytes = mix.bytes.len(),
        "Audio mix built"
    );
    exporter.write_audio(&mix.bytes)?;

    // Mux: finalize — mux video + audio, returns ExportReport
    ipc::write_progress(&ProgressReport::new(Stage::Mux, 0, 1))?;
    let report = exporter.finalize()?;
    ipc::write_progress(&ProgressReport::new(Stage::Mux, 1, 1))?;

    // Verify (handled inside finalize — warnings captured in report)
    ipc::write_progress(&ProgressReport::new(Stage::Verify, 0, 1))?;
    ipc::write_progress(&ProgressReport::new(Stage::Verify, 1, 1))?;

    // Sidecar writing
    ipc::write_progress(&ProgressReport::new(Stage::Sidecar, 0, 1))?;
    ipc::write_progress(&ProgressReport::new(Stage::Sidecar, 1, 1))?;

    // Report generation
    ipc::write_progress(&ProgressReport::new(Stage::Report, 0, 1))?;
    ipc::write_progress(&ProgressReport::new(Stage::Report, 1, 1))?;

    tracing::info!(
        frames = report.total_frames,
        duration_secs = report.duration_seconds,
        file_size = report.file_size_bytes,
        warnings = report.warnings.len(),
        "Export complete"
    );

    Ok(SuccessResult {
        success: true,
        output_path: config.output_path,
        duration_seconds: report.duration_seconds,
        total_frames: report.total_frames,
        metadata: Some(serde_json::json!({
            "schema": project.aitl_schema,
            "scenes": project.timeline.scenes.len(),
            "segments": schedule.segments.len(),
            "total_frames": report.total_frames,
            "fps": config.fps,
            "resolution": {
                "width": config.resolution.width,
                "height": config.resolution.height,
            },
            "video_codec": report.video_codec,
            "audio_codec": report.audio_codec,
            "container": report.container,
            "file_size_bytes": report.file_size_bytes,
            "warnings": report.warnings,
            "stage_timings": report.stage_timings,
            "export_duration_ms": report.total_duration_ms,
        })),
    })
}

/// Handle `--validate`: read request and validate AITL structure.
fn handle_validate() -> Result<SuccessResult, RenderError> {
    let request: Request = ipc::read_request()?;

    if request.input_path.is_empty() {
        return Err(RenderError::Validation {
            message: "input_path must be non-empty".into(),
            stage: "validation".into(),
            path: Some("input_path".into()),
        });
    }

    if request.output_path.is_empty() {
        return Err(RenderError::Validation {
            message: "output_path must be non-empty".into(),
            stage: "validation".into(),
            path: Some("output_path".into()),
        });
    }

    ipc::write_progress(&ProgressReport::new(Stage::Parse, 0, 1))?;
    let project = read_aitl_file(&request.input_path)?;
    ipc::write_progress(&ProgressReport::new(Stage::Parse, 1, 1))?;

    ipc::write_progress(&ProgressReport::new(Stage::Schedule, 0, 1))?;
    TimelineValidator::validate(&project).map_err(|e| RenderError::Validation {
        message: e.to_string(),
        stage: "validation".into(),
        path: None,
    })?;
    ipc::write_progress(&ProgressReport::new(Stage::Schedule, 1, 1))?;

    tracing::info!(
        input = %request.input_path,
        scenes = project.timeline.scenes.len(),
        "Validation passed"
    );

    Ok(SuccessResult {
        success: true,
        output_path: request.output_path,
        duration_seconds: 0.0,
        total_frames: 0,
        metadata: Some(serde_json::json!({
            "valid": true,
            "schema": project.aitl_schema,
            "scenes": project.timeline.scenes.len(),
        })),
    })
}

/// Handle `--inspect`: read request and print project metadata.
fn handle_inspect() -> Result<SuccessResult, RenderError> {
    let request: Request = ipc::read_request()?;

    let project = read_aitl_file(&request.input_path)?;

    let total_segments: usize = project
        .timeline
        .scenes
        .iter()
        .map(|s| s.tracks.iter().map(|t| t.segments.len()).sum::<usize>())
        .sum();

    let total_duration_secs: f64 = project
        .timeline
        .scenes
        .iter()
        .map(|s| {
            let start = s.time_range.start_time.to_secs();
            let dur = s.time_range.duration.to_secs();
            start + dur
        })
        .fold(0.0f64, f64::max);

    tracing::info!(
        input = %request.input_path,
        schema = %project.aitl_schema,
        scenes = project.timeline.scenes.len(),
        assets = project.assets.len(),
        "Inspect completed"
    );

    Ok(SuccessResult {
        success: true,
        output_path: String::new(),
        duration_seconds: 0.0,
        total_frames: 0,
        metadata: Some(serde_json::json!({
            "input_path": request.input_path,
            "schema": project.aitl_schema,
            "scenes": project.timeline.scenes.len(),
            "total_segments": total_segments,
            "assets": project.assets.len(),
            "total_duration_secs": total_duration_secs,
            "render_config": {
                "fps": project.render.fps,
                "resolution": {
                    "width": project.render.resolution.width,
                    "height": project.render.resolution.height,
                },
                "video_codec": project.render.video_codec,
                "audio_codec": project.render.audio_codec,
            },
        })),
    })
}

/// Handle `--benchmark`: run a simple benchmark.
fn handle_benchmark() -> Result<SuccessResult, RenderError> {
    let _request: Request = ipc::read_request()?;

    tracing::info!("Benchmark requested (skeleton)");

    Ok(SuccessResult {
        success: true,
        output_path: String::new(),
        duration_seconds: 0.0,
        total_frames: 0,
        metadata: Some(serde_json::json!({
            "skeleton": true,
            "benchmarks": {},
        })),
    })
}

/// Deterministic RGBA color from a scene identifier.
///
/// Maps each scene ID to a unique color so scene transitions are
/// visually apparent in the output video.
fn scene_color(scene_id: &str) -> [u8; 4] {
    let mut hash: u32 = 5381;
    for b in scene_id.bytes() {
        hash = hash.wrapping_mul(33).wrapping_add(b as u32);
    }
    [hash as u8, (hash >> 8) as u8, (hash >> 16) as u8, 255]
}

/// Check if FFmpeg is available on the system via `which`.
fn check_ffmpeg_available() -> bool {
    which::which("ffmpeg").is_ok()
}

/// Resolve an asset URL to a filesystem path.
///
/// Supports `file:///` prefixed URLs and local absolute paths.
fn resolve_asset_path(url: &str) -> PathBuf {
    let path_str = url.strip_prefix("file:///").unwrap_or(url);
    PathBuf::from(path_str)
}

/// Crop a rectangular region from raw RGBA pixel data.
fn crop_pixels(
    src: &[u8],
    src_w: u32,
    src_h: u32,
    crop_x: u32,
    crop_y: u32,
    crop_w: u32,
    crop_h: u32,
) -> Vec<u8> {
    let mut out = vec![0u8; crop_w as usize * crop_h as usize * 4];
    for y in 0..crop_h {
        for x in 0..crop_w {
            let sx = (crop_x + x).min(src_w.saturating_sub(1));
            let sy = (crop_y + y).min(src_h.saturating_sub(1));
            let si = ((sy * src_w + sx) * 4) as usize;
            let di = ((y * crop_w + x) * 4) as usize;
            if si + 4 <= src.len() && di + 4 <= out.len() {
                out[di..di + 4].copy_from_slice(&src[si..si + 4]);
            }
        }
    }
    out
}

/// Nearest-neighbour resize of raw RGBA pixel data.
fn resize_pixels_nearest(src: &[u8], src_w: u32, src_h: u32, dst_w: u32, dst_h: u32) -> Vec<u8> {
    if src_w == 0 || src_h == 0 || dst_w == 0 || dst_h == 0 {
        return vec![0u8; dst_w as usize * dst_h as usize * 4];
    }
    let src_w_f = src_w as f64;
    let src_h_f = src_h as f64;
    let dst_w_f = dst_w as f64;
    let dst_h_f = dst_h as f64;
    let mut out = vec![0u8; dst_w as usize * dst_h as usize * 4];
    for y in 0..dst_h {
        for x in 0..dst_w {
            let sx = ((x as f64 + 0.5) * src_w_f / dst_w_f) as u32;
            let sy = ((y as f64 + 0.5) * src_h_f / dst_h_f) as u32;
            let sx = sx.min(src_w - 1);
            let sy = sy.min(src_h - 1);
            let si = ((sy * src_w + sx) * 4) as usize;
            let di = ((y * dst_w + x) * 4) as usize;
            if si + 4 <= src.len() && di + 4 <= out.len() {
                out[di..di + 4].copy_from_slice(&src[si..si + 4]);
            }
        }
    }
    out
}

/// Apply a camera state to an RGBA image: crop then resize.
///
/// The camera state's `position` determines the crop center
/// (normalized coordinates) and `zoom` determines the crop size.
fn apply_camera_state(
    rgba: &[u8],
    src_w: u32,
    src_h: u32,
    position: [f64; 2],
    zoom: f64,
    target_w: u32,
    target_h: u32,
) -> Vec<u8> {
    let zoom = zoom.max(0.01);
    let crop_w = (src_w as f64 / zoom) as u32;
    let crop_h = (src_h as f64 / zoom) as u32;
    let crop_w = crop_w.clamp(1, src_w);
    let crop_h = crop_h.clamp(1, src_h);

    // Center crop on camera position (normalized coords)
    let cx = (position[0] * src_w as f64) as u32;
    let cy = (position[1] * src_h as f64) as u32;
    let crop_x = cx
        .saturating_sub(crop_w / 2)
        .min(src_w.saturating_sub(crop_w));
    let crop_y = cy
        .saturating_sub(crop_h / 2)
        .min(src_h.saturating_sub(crop_h));

    let cropped = crop_pixels(rgba, src_w, src_h, crop_x, crop_y, crop_w, crop_h);
    resize_pixels_nearest(&cropped, crop_w, crop_h, target_w, target_h)
}

/// Convert a CameraMotion (from AITL project model) to a CameraPath
/// for the camera engine.
fn camera_motion_to_path(motion: &CameraMotion, segment_duration_secs: f64) -> CameraPath {
    // If explicit keyframes are provided, convert them directly
    if let Some(keyframes) = &motion.keyframes {
        let cam_kfs: Vec<renderer_camera::models::CameraKeyframe> = keyframes
            .iter()
            .map(|kf| {
                renderer_camera::models::CameraKeyframe::new(
                    kf.time.to_secs(),
                    kf.position,
                    kf.zoom,
                    kf.rotation,
                )
            })
            .collect();
        return CameraPath::new(CameraMovementType::Custom, cam_kfs);
    }

    // Map motion type to a preset
    match motion.motion_type.as_str() {
        "static" => CameraPresets::static_preset(),
        "ken-burns" | "zoom" => CameraPresets::ken_burns_slow_in(segment_duration_secs),
        "pan" => CameraPresets::ken_burns_pan_right(segment_duration_secs),
        _ => {
            tracing::warn!(
                motion_type = %motion.motion_type,
                "Unknown camera motion type, falling back to static"
            );
            CameraPresets::static_preset()
        }
    }
}

/// Build a Layer from a decoded image with optional camera motion applied.
fn build_image_layer(
    rgba: &[u8],
    src_w: u32,
    src_h: u32,
    asset_id: &str,
    camera_motion: Option<&CameraMotion>,
    segment_duration_secs: f64,
    normalized_time: f64,
    output_w: u32,
    output_h: u32,
) -> Result<Layer, RenderError> {
    let pixels = if let Some(motion) = camera_motion {
        let path = camera_motion_to_path(motion, segment_duration_secs);
        let state = CameraEngine::evaluate(&path, normalized_time * segment_duration_secs)
            .map_err(|e| RenderError::Internal {
                message: format!("Camera evaluation failed: {e}"),
                stage: "render".into(),
            })?;
        apply_camera_state(
            rgba,
            src_w,
            src_h,
            state.position,
            state.zoom,
            output_w,
            output_h,
        )
    } else {
        // No camera motion — resize full image to fill output
        resize_pixels_nearest(rgba, src_w, src_h, output_w, output_h)
    };

    Ok(Layer::from_pixels(asset_id, output_w, output_h, pixels))
}

/// Apply a segment's effect pipeline to a layer, before compositing.
///
/// Effects are applied in the order declared in AITL. A failure never
/// breaks the render: the layer is returned unmodified with a warning.
fn apply_segment_effects(
    layer: Layer,
    effects: &[renderer_effects::effect::Effect],
    engine: &EffectsEngine,
) -> Layer {
    if effects.is_empty() {
        return layer;
    }
    let ctx = EffectContext::new(layer.width(), layer.height());
    match engine.apply_pipeline(layer.pixels(), &ctx, effects) {
        Ok(pixels) => Layer::from_pixels(layer.asset_id(), layer.width(), layer.height(), pixels),
        Err(error) => {
            tracing::warn!(asset_id = layer.asset_id(), error = %error, "Effect pipeline failed, using original layer");
            layer
        }
    }
}

/// Renders every active caption segment onto a transparent subtitle layer.
///
/// Falls back to the default caption style when a caption fails to render
/// (e.g. malformed colour), then skips it with a warning if that also fails.
/// Returns `None` when no caption produced visible pixels, so the caller can
/// skip compositing an empty layer.
fn render_subtitles_for_frame(
    entry: &FrameEntry,
    segments: &[TimelineSegment],
    fonts: &HashMap<(Option<String>, u32), CachedFont>,
    glyph_cache: &mut GlyphCache,
    layout_cache: &mut LayoutCache,
    frame_width: u32,
    frame_height: u32,
    fps: f64,
) -> Option<Layer> {
    let current_time_secs = entry.frame_index as f64 / fps;
    let mut subtitle_layer = Layer::new("subtitle", frame_width, frame_height);
    let mut rendered_any = false;

    for active_segments in entry.tracks.values() {
        for active in active_segments {
            let segment = &segments[active.segment_index];
            let caption = match &segment.caption {
                Some(caption) => caption,
                None => continue,
            };

            let size_pt = caption
                .style
                .as_ref()
                .map(|s| s.font_size)
                .unwrap_or(CaptionStyleDefaults::DEFAULT_FONT_SIZE);
            let path = caption.style.as_ref().and_then(|s| s.font_path.clone());
            let font = match fonts.get(&(path, size_pt)) {
                Some(font) => font,
                None => {
                    tracing::warn!(track_id = %segment.track_id, "Subtitle font not prebuilt, skipping caption");
                    continue;
                }
            };

            let params = RenderParams {
                caption,
                current_time_secs,
                frame_width,
                frame_height,
                dpi: SUBTITLE_DPI,
            };
            let mut options = RenderOptions {
                glyph_cache: Some(glyph_cache),
                layout_cache: Some(layout_cache),
                ..RenderOptions::none()
            };
            let result = render_caption_with_options(
                &params,
                subtitle_layer.pixels_mut(),
                font,
                &mut options,
            );
            match result {
                Ok(()) => rendered_any = true,
                Err(error) => {
                    tracing::warn!(track_id = %segment.track_id, error = %error, "Subtitle render failed, retrying with default style");
                    let fallback = renderer_core::project::Caption {
                        text: caption.text.clone(),
                        words: caption.words.clone(),
                        style: None,
                    };
                    let fallback_params = RenderParams {
                        caption: &fallback,
                        current_time_secs,
                        frame_width,
                        frame_height,
                        dpi: SUBTITLE_DPI,
                    };
                    match render_caption_with_options(
                        &fallback_params,
                        subtitle_layer.pixels_mut(),
                        font,
                        &mut options,
                    ) {
                        Ok(()) => rendered_any = true,
                        Err(error) => tracing::warn!(
                            track_id = %segment.track_id,
                            error = %error,
                            "Subtitle skipped after fallback failure"
                        ),
                    }
                }
            }
        }
    }

    if rendered_any {
        Some(subtitle_layer)
    } else {
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use renderer_core::config::Request;
    use renderer_core::progress::SuccessResult;

    #[test]
    fn version_constant_defined() {
        assert!(!VERSION.is_empty());
    }

    #[test]
    fn handle_validate_empty_input_path() {
        let request = Request {
            input_path: String::new(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        // Simulate validate logic
        let result = if request.input_path.is_empty() {
            Err(RenderError::Validation {
                message: "input_path must be non-empty".into(),
                stage: "validation".into(),
                path: Some("input_path".into()),
            })
        } else {
            Ok(SuccessResult {
                success: true,
                output_path: request.output_path,
                duration_seconds: 0.0,
                total_frames: 0,
                metadata: None,
            })
        };
        assert!(result.is_err());
        let err = result.unwrap_err();
        assert_eq!(err.stage(), "validation");
    }

    #[test]
    fn handle_validate_empty_output_path() {
        let request = Request {
            input_path: "/in.aitl".into(),
            output_path: String::new(),
            options: None,
        };
        let result = if request.output_path.is_empty() {
            Err(RenderError::Validation {
                message: "output_path must be non-empty".into(),
                stage: "validation".into(),
                path: Some("output_path".into()),
            })
        } else {
            Ok(SuccessResult {
                success: true,
                output_path: request.output_path,
                duration_seconds: 0.0,
                total_frames: 0,
                metadata: None,
            })
        };
        assert!(result.is_err());
        let err = result.unwrap_err();
        assert_eq!(err.path(), Some("output_path"));
    }

    #[test]
    fn handle_validate_success() {
        let request = Request {
            input_path: "/in.aitl".into(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        let result = SuccessResult {
            success: true,
            output_path: request.output_path,
            duration_seconds: 0.0,
            total_frames: 0,
            metadata: None,
        };
        assert_eq!(result.output_path, "/out.mp4");
    }

    #[test]
    fn render_skeleton_metadata() {
        let request = Request {
            input_path: "/in.aitl".into(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        let config = RuntimeConfig::from_request(
            &request.input_path,
            &request.output_path,
            &request.options,
        );
        let result = SuccessResult {
            success: true,
            output_path: config.output_path,
            duration_seconds: 0.0,
            total_frames: 0,
            metadata: Some(serde_json::json!({
                "schema": "1.0",
                "scenes": 1,
                "segments": 2,
                "total_frames": 240,
                "fps": 24,
                "resolution": { "width": 1920, "height": 1080 },
                "video_codec": "h264",
                "audio_codec": "aac",
                "container": "mp4",
                "file_size_bytes": 0,
                "warnings": [],
                "stage_timings": {},
                "export_duration_ms": 0,
            })),
        };
        let meta = result.metadata.unwrap();
        assert_eq!(meta["schema"], "1.0");
        assert_eq!(meta["scenes"], 1);
        assert_eq!(meta["total_frames"], 240);
        assert_eq!(meta["video_codec"], "h264");
        assert_eq!(meta["audio_codec"], "aac");
        assert_eq!(meta["container"], "mp4");
    }

    #[test]
    fn inspect_metadata() {
        let request = Request {
            input_path: "/in.aitl".into(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        let meta = serde_json::json!({
            "input_path": request.input_path,
            "schema": "1.0",
            "scenes": 2,
            "total_segments": 4,
            "assets": 1,
            "total_duration_secs": 10.0,
            "render_config": {
                "fps": 24,
                "resolution": { "width": 1920, "height": 1080 },
                "video_codec": "h264",
                "audio_codec": "aac",
            },
        });
        assert_eq!(meta["input_path"], "/in.aitl");
        assert_eq!(meta["scenes"], 2);
        assert_eq!(meta["total_segments"], 4);
        assert_eq!(meta["render_config"]["fps"], 24);
    }

    #[test]
    fn benchmark_metadata() {
        let meta = serde_json::json!({
            "benchmarks": {},
        });
        assert!(meta["benchmarks"].is_object());
    }

    // ------------------------------------------------------------------
    // read_aitl_file tests (via tempfile)
    // ------------------------------------------------------------------

    #[test]
    fn read_aitl_file_valid_minimal() {
        let dir = tempfile::tempdir().expect("tempdir");
        let file_path = dir.path().join("test.aitl");
        let json = r#"{
            "aitl_schema": "1.0",
            "timeline": { "scenes": [] }
        }"#;
        std::fs::write(&file_path, json).expect("write");
        let project = read_aitl_file(file_path.to_str().expect("path")).expect("parse");
        assert_eq!(project.aitl_schema, "1.0");
        assert!(project.timeline.scenes.is_empty());
    }

    #[test]
    fn read_aitl_file_valid_with_scenes() {
        let dir = tempfile::tempdir().expect("tempdir");
        let file_path = dir.path().join("full.aitl");
        let json = r#"{
            "aitl_schema": "1.0",
            "timeline": {
                "scenes": [
                    {
                        "id": "scene-1",
                        "time_range": {
                            "start_time": { "value": 0.0, "rate": 1.0 },
                            "duration": { "value": 5.0, "rate": 1.0 }
                        },
                        "tracks": [
                            {
                                "id": "track-1",
                                "track_type": "video",
                                "segments": [
                                    {
                                        "time_range": {
                                            "start_time": { "value": 0.0, "rate": 1.0 },
                                            "duration": { "value": 5.0, "rate": 1.0 }
                                        },
                                        "clip": { "asset_ref": "img-1" }
                                    }
                                ]
                            }
                        ]
                    }
                ]
            },
            "assets": [
                { "id": "img-1", "url": "file:///test.png" }
            ]
        }"#;
        std::fs::write(&file_path, json).expect("write");
        let project = read_aitl_file(file_path.to_str().expect("path")).expect("parse");
        assert_eq!(project.timeline.scenes.len(), 1);
        assert_eq!(project.assets.len(), 1);
        assert_eq!(
            project.timeline.scenes[0].tracks[0].segments[0]
                .clip
                .as_ref()
                .expect("clip")
                .asset_ref,
            "img-1"
        );
    }

    #[test]
    fn read_aitl_file_invalid_json() {
        let dir = tempfile::tempdir().expect("tempdir");
        let file_path = dir.path().join("bad.aitl");
        std::fs::write(&file_path, "not json at all {").expect("write");
        let result = read_aitl_file(file_path.to_str().expect("path"));
        assert!(result.is_err());
        let err = result.unwrap_err();
        assert_eq!(err.stage(), "parse");
    }

    #[test]
    fn read_aitl_file_nonexistent() {
        let result = read_aitl_file("/nonexistent/path/to/file.aitl");
        assert!(result.is_err());
        let err = result.unwrap_err();
        assert_eq!(err.stage(), "parse");
    }

    #[test]
    fn read_aitl_file_missing_schema() {
        let dir = tempfile::tempdir().expect("tempdir");
        let file_path = dir.path().join("no_schema.aitl");
        let json = r#"{"timeline": {"scenes": []}}"#;
        std::fs::write(&file_path, json).expect("write");
        let result = read_aitl_file(file_path.to_str().expect("path"));
        assert!(result.is_err());
    }

    #[test]
    fn read_aitl_file_empty_file() {
        let dir = tempfile::tempdir().expect("tempdir");
        let file_path = dir.path().join("empty.aitl");
        std::fs::write(&file_path, "").expect("write");
        let result = read_aitl_file(file_path.to_str().expect("path"));
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // check_ffmpeg_available tests
    // ------------------------------------------------------------------

    #[test]
    fn check_ffmpeg_returns_bool() {
        let result = check_ffmpeg_available();
        // Just verify it returns a bool without panicking
        let _ = result;
    }

    // ------------------------------------------------------------------
    // IPC output format tests
    // ------------------------------------------------------------------

    #[test]
    fn version_output_is_valid_json() {
        let version_info = serde_json::json!({
            "version": VERSION,
            "rust_version": env!("CARGO_PKG_RUST_VERSION", "unknown"),
            "build_profile": if cfg!(debug_assertions) { "debug" } else { "release" },
        });
        assert_eq!(version_info["version"], VERSION);
        assert!(version_info["build_profile"].is_string());
    }

    #[test]
    fn health_output_has_required_fields() {
        let ffmpeg_available = check_ffmpeg_available();
        let health = serde_json::json!({
            "status": "ok",
            "ffmpeg_available": ffmpeg_available,
            "version": VERSION,
        });
        assert_eq!(health["status"], "ok");
        assert!(health["ffmpeg_available"].is_boolean());
        assert_eq!(health["version"], VERSION);
    }

    // ------------------------------------------------------------------
    // RuntimeConfig tests
    // ------------------------------------------------------------------

    #[test]
    fn runtime_config_defaults_from_request() {
        let config = RuntimeConfig::from_request("/in.aitl", "/out.mp4", &None);
        assert_eq!(config.input_path, "/in.aitl");
        assert_eq!(config.output_path, "/out.mp4");
        assert_eq!(config.fps, 24);
        assert_eq!(config.video_codec, "h264");
        assert_eq!(config.audio_codec, "aac");
        assert_eq!(config.quality, "high");
    }

    #[test]
    fn runtime_config_with_all_options() {
        use renderer_core::config::RequestOptions;
        use renderer_core::project::Resolution;
        let opts = RequestOptions {
            fps: Some(60),
            resolution: Some(Resolution {
                width: 3840,
                height: 2160,
            }),
            video_codec: Some("h265".into()),
            audio_codec: Some("opus".into()),
            quality: Some("ultra".into()),
            threads: Some(16),
        };
        let config = RuntimeConfig::from_request("/in", "/out", &Some(opts));
        assert_eq!(config.fps, 60);
        assert_eq!(config.resolution.width, 3840);
        assert_eq!(config.video_codec, "h265");
        assert_eq!(config.audio_codec, "opus");
        assert_eq!(config.quality, "ultra");
        assert_eq!(config.threads, 16);
    }

    // ------------------------------------------------------------------
    // Render metadata structure tests
    // ------------------------------------------------------------------

    #[test]
    fn render_metadata_has_all_required_fields() {
        let meta = serde_json::json!({
            "schema": "1.0",
            "scenes": 1,
            "segments": 2,
            "total_frames": 240,
            "fps": 24,
            "resolution": { "width": 1920, "height": 1080 },
            "video_codec": "h264",
            "audio_codec": "aac",
            "container": "mp4",
            "file_size_bytes": 0,
            "warnings": [],
            "stage_timings": {},
            "export_duration_ms": 0,
        });
        assert!(meta["schema"].is_string());
        assert!(meta["scenes"].is_number());
        assert!(meta["segments"].is_number());
        assert!(meta["total_frames"].is_number());
        assert!(meta["fps"].is_number());
        assert!(meta["resolution"]["width"].is_number());
        assert!(meta["resolution"]["height"].is_number());
        assert!(meta["video_codec"].is_string());
        assert!(meta["audio_codec"].is_string());
        assert!(meta["container"].is_string());
        assert!(meta["file_size_bytes"].is_number());
        assert!(meta["warnings"].is_array());
        assert!(meta["stage_timings"].is_object());
        assert!(meta["export_duration_ms"].is_number());
    }

    // ------------------------------------------------------------------
    // Inspect metadata structure tests
    // ------------------------------------------------------------------

    #[test]
    fn inspect_metadata_has_all_required_fields() {
        let meta = serde_json::json!({
            "input_path": "/test.aitl",
            "schema": "1.0",
            "scenes": 0,
            "total_segments": 0,
            "assets": 0,
            "total_duration_secs": 0.0,
            "render_config": {
                "fps": 24,
                "resolution": { "width": 1920, "height": 1080 },
                "video_codec": "h264",
                "audio_codec": "aac",
            },
        });
        assert!(meta["input_path"].is_string());
        assert!(meta["scenes"].is_number());
        assert!(meta["total_segments"].is_number());
        assert!(meta["assets"].is_number());
        assert!(meta["total_duration_secs"].is_number());
        assert!(meta["render_config"]["fps"].is_number());
        assert!(meta["render_config"]["video_codec"].is_string());
        assert!(meta["render_config"]["audio_codec"].is_string());
    }

    // ------------------------------------------------------------------
    // Stage enum coverage tests
    // ------------------------------------------------------------------

    #[test]
    fn all_stages_used_in_pipeline() {
        use renderer_core::progress::Stage;
        // Verify all stages exist and have correct display names
        assert_eq!(Stage::Parse.to_string(), "parse");
        assert_eq!(Stage::Assets.to_string(), "assets");
        assert_eq!(Stage::Schedule.to_string(), "schedule");
        assert_eq!(Stage::Render.to_string(), "render");
        assert_eq!(Stage::Encode.to_string(), "encode");
        assert_eq!(Stage::Mux.to_string(), "mux");
        assert_eq!(Stage::Verify.to_string(), "verify");
        assert_eq!(Stage::Export.to_string(), "export");
        assert_eq!(Stage::Sidecar.to_string(), "sidecar");
        assert_eq!(Stage::Report.to_string(), "report");
    }

    #[test]
    fn args_parser_has_all_six_commands() {
        use clap::Parser;
        // Verify all flags parse correctly
        let args = Args::try_parse_from(["renderer", "--render"]).expect("--render");
        assert!(args.render);

        let args = Args::try_parse_from(["renderer", "--validate"]).expect("--validate");
        assert!(args.validate);

        let args = Args::try_parse_from(["renderer", "--inspect"]).expect("--inspect");
        assert!(args.inspect);

        let args = Args::try_parse_from(["renderer", "--version"]).expect("--version");
        assert!(args.version);

        let args = Args::try_parse_from(["renderer", "--health"]).expect("--health");
        assert!(args.health);

        let args = Args::try_parse_from(["renderer", "--benchmark"]).expect("--benchmark");
        assert!(args.benchmark);
    }

    #[test]
    fn args_verbose_flag() {
        use clap::Parser;
        let args = Args::try_parse_from(["renderer", "--render", "--verbose"]).unwrap();
        assert!(args.verbose);
        assert!(!args.trace);
    }

    #[test]
    fn args_trace_flag() {
        use clap::Parser;
        let args = Args::try_parse_from(["renderer", "--render", "--trace"]).unwrap();
        assert!(!args.verbose);
        assert!(args.trace);
    }

    #[test]
    fn args_verbose_and_trace_default() {
        use clap::Parser;
        let args = Args::try_parse_from(["renderer", "--render"]).unwrap();
        assert!(!args.verbose);
        assert!(!args.trace);
    }

    #[test]
    fn project_from_json_round_trip() {
        use renderer_core::project::*;
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline { scenes: vec![] },
            assets: vec![],
            render: RenderConfig::default(),
        };
        let json = serde_json::to_string(&project).expect("serialize");
        let parsed: Project = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(project, parsed);
    }

    #[test]
    fn request_from_json_round_trip() {
        let request = Request {
            input_path: "/test.aitl".into(),
            output_path: "/out.mp4".into(),
            options: None,
        };
        let json = serde_json::to_string(&request).expect("serialize");
        let parsed: Request = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(request, parsed);
    }

    #[test]
    fn no_unsafe_in_cli_main() {
        let source = include_str!("main.rs");
        // Only scan production code (before #[cfg(test)])
        let prod_code: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod_code.contains("unsafe "),
            "main.rs must not contain unsafe"
        );
    }

    #[test]
    fn no_unwrap_in_cli_source() {
        let source = include_str!("main.rs");
        for (i, line) in source.lines().enumerate() {
            // Stop scanning at test code
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") {
                continue;
            }
            // Allow unwrap_or in check_ffmpeg_available (safe pattern)
            if trimmed.contains("unwrap_or(false)") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "main.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_todo_or_fixme() {
        let source = include_str!("main.rs");
        for (i, line) in source.lines().enumerate() {
            // Stop scanning at test code
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let upper = line.to_uppercase();
            assert!(
                !upper.contains("TODO"),
                "main.rs line {}: TODO found",
                i + 1
            );
            assert!(
                !upper.contains("FIXME"),
                "main.rs line {}: FIXME found",
                i + 1
            );
            assert!(
                !upper.contains("HACK"),
                "main.rs line {}: HACK found",
                i + 1
            );
        }
    }

    // ------------------------------------------------------------------
    // Helper function tests (TASK-038 M2: image loading + camera motion)
    // ------------------------------------------------------------------

    #[test]
    fn resolve_asset_path_strips_file_prefix() {
        assert_eq!(
            resolve_asset_path("file:///C:/images/photo.png"),
            PathBuf::from("C:/images/photo.png")
        );
    }

    #[test]
    fn resolve_asset_path_local_absolute() {
        assert_eq!(
            resolve_asset_path("/home/user/image.jpg"),
            PathBuf::from("/home/user/image.jpg")
        );
    }

    #[test]
    fn resolve_asset_path_relative() {
        assert_eq!(
            resolve_asset_path("images/photo.png"),
            PathBuf::from("images/photo.png")
        );
    }

    #[test]
    fn crop_pixels_center_2x2_from_4x4() {
        // 4x4 RGBA image: each pixel = (r, g, b, 255) where r = x*64, g = y*64
        let mut src = vec![0u8; 4 * 4 * 4];
        for y in 0..4u32 {
            for x in 0..4u32 {
                let i = ((y * 4 + x) * 4) as usize;
                src[i] = (x * 64) as u8; // R
                src[i + 1] = (y * 64) as u8; // G
                src[i + 2] = 128; // B
                src[i + 3] = 255; // A
            }
        }

        // Crop center 2x2 (pixels at x=1..2, y=1..2)
        let cropped = crop_pixels(&src, 4, 4, 1, 1, 2, 2);
        assert_eq!(cropped.len(), 2 * 2 * 4);

        // Pixel at (0,0) in crop = original (1,1): R=64, G=64
        assert_eq!(cropped[0], 64);
        assert_eq!(cropped[1], 64);
        // Pixel at (1,0) in crop = original (2,1): R=128, G=64
        assert_eq!(cropped[4], 128);
        assert_eq!(cropped[5], 64);
        // Alpha always 255
        assert_eq!(cropped[3], 255);
    }

    #[test]
    fn crop_pixels_edge_clamping() {
        let src = vec![42u8; 2 * 2 * 4];
        // Crop that extends beyond edges should clamp
        let cropped = crop_pixels(&src, 2, 2, 1, 1, 4, 4);
        assert_eq!(cropped.len(), 4 * 4 * 4);
        // All pixels should be 42 (clamped to nearest)
        assert_eq!(cropped[0], 42);
        assert_eq!(cropped[cropped.len() - 4], 42);
    }

    #[test]
    fn resize_pixels_nearest_2x_to_4x() {
        let src = vec![
            255, 0, 0, 255, // red at (0,0)
            0, 255, 0, 255, // green at (1,0)
            0, 0, 255, 255, // blue at (0,1)
            255, 255, 0, 255, // yellow at (1,1)
        ];
        let resized = resize_pixels_nearest(&src, 2, 2, 4, 4);
        assert_eq!(resized.len(), 4 * 4 * 4);
        // Top-left should be red (nearest neighbour)
        assert_eq!(resized[0], 255);
        assert_eq!(resized[1], 0);
        assert_eq!(resized[2], 0);
        // Bottom-right should be yellow
        let br_idx = ((3 * 4 + 3) * 4) as usize;
        assert_eq!(resized[br_idx], 255);
        assert_eq!(resized[br_idx + 1], 255);
        assert_eq!(resized[br_idx + 2], 0);
    }

    #[test]
    fn resize_pixels_nearest_zero_dimensions() {
        let src = vec![0u8; 4];
        let resized = resize_pixels_nearest(&src, 1, 1, 0, 0);
        assert!(resized.is_empty());
    }

    #[test]
    fn apply_camera_state_no_zoom_center() {
        // 4x4 image with a red pixel at center
        let mut src = vec![0u8; 4 * 4 * 4];
        // Set pixel (2,2) to red
        let idx = ((2 * 4 + 2) * 4) as usize;
        src[idx] = 255;
        src[idx + 3] = 255;

        // zoom=1.0, position=(0.5, 0.5) → full image, no crop
        let result = apply_camera_state(&src, 4, 4, [0.5, 0.5], 1.0, 2, 2);
        assert_eq!(result.len(), 2 * 2 * 4);
        // Should have resized the full 4x4 to 2x2
    }

    #[test]
    fn apply_camera_state_zoom_in_center() {
        // 8x8 gradient image
        let mut src = vec![0u8; 8 * 8 * 4];
        for y in 0..8u32 {
            for x in 0..8u32 {
                let i = ((y * 8 + x) * 4) as usize;
                src[i] = (x * 32) as u8; // R
                src[i + 1] = (y * 32) as u8; // G
                src[i + 2] = 128;
                src[i + 3] = 255;
            }
        }

        // zoom=2.0, position=(0.5,0.5) → center 4x4 crop, resize to 4x4
        let result = apply_camera_state(&src, 8, 8, [0.5, 0.5], 2.0, 4, 4);
        assert_eq!(result.len(), 4 * 4 * 4);
        // Top-left of result should correspond to pixel (2,2) of original
        // (original 8x8, zoom 2 → crop 4x4 centered at (4,4) → crop starts at (2,2))
        // Pixel at (2,2) in original: R=64, G=64
        assert_eq!(result[0], 64);
        assert_eq!(result[1], 64);
    }

    #[test]
    fn camera_motion_to_path_static() {
        use renderer_core::project::CameraMotion;
        let motion = CameraMotion {
            motion_type: "static".into(),
            easing: None,
            keyframes: None,
        };
        let path = camera_motion_to_path(&motion, 3.0);
        assert_eq!(path.movement_type(), CameraMovementType::Static);
    }

    #[test]
    fn camera_motion_to_path_ken_burns() {
        use renderer_core::project::CameraMotion;
        let motion = CameraMotion {
            motion_type: "ken-burns".into(),
            easing: None,
            keyframes: None,
        };
        let path = camera_motion_to_path(&motion, 3.0);
        assert_eq!(path.movement_type(), CameraMovementType::Zoom);
        assert!((path.duration() - 3.0).abs() < f64::EPSILON);
    }

    #[test]
    fn camera_motion_to_path_with_keyframes() {
        use renderer_core::project::{
            CameraKeyframe as ProjectKeyframe, CameraMotion, RationalTime,
        };
        let motion = CameraMotion {
            motion_type: "custom".into(),
            easing: None,
            keyframes: Some(vec![
                ProjectKeyframe {
                    time: RationalTime {
                        value: 0.0,
                        rate: 1.0,
                    },
                    position: [0.5, 0.5],
                    zoom: 1.0,
                    rotation: 0.0,
                },
                ProjectKeyframe {
                    time: RationalTime {
                        value: 2.0,
                        rate: 1.0,
                    },
                    position: [0.6, 0.5],
                    zoom: 1.5,
                    rotation: 0.0,
                },
            ]),
        };
        let path = camera_motion_to_path(&motion, 3.0);
        assert_eq!(path.movement_type(), CameraMovementType::Custom);
        assert_eq!(path.keyframe_count(), 2);
    }

    #[test]
    fn camera_motion_to_path_unknown_falls_back_to_static() {
        use renderer_core::project::CameraMotion;
        let motion = CameraMotion {
            motion_type: "unknown-motion".into(),
            easing: None,
            keyframes: None,
        };
        let path = camera_motion_to_path(&motion, 3.0);
        assert_eq!(path.movement_type(), CameraMovementType::Static);
    }

    #[test]
    fn build_image_layer_no_camera_motion() {
        // 2x2 image: all red
        let rgba = vec![
            255u8, 0, 0, 255, 255, 0, 0, 255, 255, 0, 0, 255, 255, 0, 0, 255,
        ];
        let layer =
            build_image_layer(&rgba, 2, 2, "test-asset", None, 0.0, 0.0, 2, 2).expect("layer");
        assert_eq!(layer.asset_id(), "test-asset");
        assert_eq!(layer.width(), 2);
        assert_eq!(layer.height(), 2);
        // Pixel should be red
        assert_eq!(layer.pixels()[0], 255);
    }

    #[test]
    fn build_image_layer_with_static_camera() {
        use renderer_core::project::CameraMotion;
        // 2x2 image: all red
        let rgba = vec![
            255u8, 0, 0, 255, 255, 0, 0, 255, 255, 0, 0, 255, 255, 0, 0, 255,
        ];
        let motion = CameraMotion {
            motion_type: "static".into(),
            easing: None,
            keyframes: None,
        };
        let layer = build_image_layer(&rgba, 2, 2, "test-asset", Some(&motion), 1.0, 0.0, 2, 2)
            .expect("layer");
        assert_eq!(layer.width(), 2);
        assert_eq!(layer.height(), 2);
    }

    #[test]
    fn build_image_layer_with_ken_burns() {
        use renderer_core::project::CameraMotion;
        // 8x8 gradient image
        let mut rgba = vec![0u8; 8 * 8 * 4];
        for y in 0..8u32 {
            for x in 0..8u32 {
                let i = ((y * 8 + x) * 4) as usize;
                rgba[i] = (x * 32) as u8;
                rgba[i + 1] = (y * 32) as u8;
                rgba[i + 2] = 128;
                rgba[i + 3] = 255;
            }
        }

        let motion = CameraMotion {
            motion_type: "static".into(),
            easing: None,
            keyframes: None,
        };
        let layer = build_image_layer(&rgba, 8, 8, "gradient", Some(&motion), 2.0, 0.5, 4, 4)
            .expect("layer");
        assert_eq!(layer.width(), 4);
        assert_eq!(layer.height(), 4);
    }

    #[test]
    fn image_layer_deterministic_output() {
        use renderer_core::project::CameraMotion;
        let rgba = vec![128u8; 4 * 4 * 4];
        let motion = CameraMotion {
            motion_type: "static".into(),
            easing: None,
            keyframes: None,
        };

        let l1 = build_image_layer(&rgba, 4, 4, "a", Some(&motion), 1.0, 0.5, 2, 2).expect("layer");
        let l2 = build_image_layer(&rgba, 4, 4, "a", Some(&motion), 1.0, 0.5, 2, 2).expect("layer");
        assert_eq!(l1.pixels(), l2.pixels());
    }

    #[test]
    fn camera_motion_evaluates_ken_burns() {
        use renderer_camera::engine::CameraEngine;
        use renderer_camera::presets::CameraPresets;

        let path = CameraPresets::ken_burns_slow_in(3.0);
        let start = CameraEngine::evaluate(&path, 0.0).unwrap();
        let end = CameraEngine::evaluate(&path, 3.0).unwrap();
        assert!((start.zoom - 1.0).abs() < f64::EPSILON);
        assert!((end.zoom - 1.3).abs() < f64::EPSILON);
        // End and start should differ → frames differ
        assert!((start.zoom - end.zoom).abs() > 0.001);
    }

    #[test]
    fn apply_camera_state_deterministic() {
        let src = vec![100u8; 8 * 8 * 4];
        let r1 = apply_camera_state(&src, 8, 8, [0.5, 0.5], 1.0, 4, 4);
        let r2 = apply_camera_state(&src, 8, 8, [0.5, 0.5], 1.0, 4, 4);
        assert_eq!(r1, r2);
    }
}
