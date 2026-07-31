//! # Audio pipeline
//!
//! Builds the project's mixed audio track (M5) from AITL audio tracks
//! (`narration` / `music` / `sfx`) and returns it as f32le PCM ready
//! for `Exporter::write_audio`.
//!
//! # Flow
//!
//! 1. Collect audio segments from the AITL project. Segment times are
//!    scene-relative; absolute placement is `scene.start + segment.start`.
//! 2. For each source asset, probe it once (metadata cache) and derive
//!    the trim range into the asset. Assets whose file is missing or
//!    unreadable are skipped with a warning (M5 spec: never panic).
//! 3. For each audio track, build a full-length file:
//!    `lead silence + trimmed segments + gap/tail silence`
//!    via `engine.concat` (which normalises to PCM internally).
//!    Optional per-track volume (`engine.gain`), fade (`engine.fade`),
//!    and loop (repeat the trim) are applied here — AITL does not
//!    currently carry these fields, so the defaults are neutral.
//! 4. When narration and music coexist, duck the music under the
//!    narration via `engine.duck`.
//! 5. Mix all full-length tracks with a leading full-length silence
//!    (FFmpeg `amix` uses `duration=first`, so the silence pins the
//!    output to exactly the project duration).
//! 6. Decode the final mix once to f32le PCM via `AudioMixer`.
//!
//! # No double-decode guarantee
//!
//! Source assets are probed at most once and decoded at most once per
//! track build. The final mix is decoded exactly once. `MixPcm::probe_count`
//! lets tests assert the cache behaves (M5 acceptance: decoder cache reuse).

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use renderer_audio::{AudioEngine, AudioMixer, AudioTrackType, DuckConfig, FadeSpec, GainSpec};
use renderer_core::error::RenderError;
use renderer_core::project::Project;

/// Stage identifier for audio pipeline errors.
const STAGE: &str = "audio_pipeline";

/// Sample rate used for all intermediate audio files and the final PCM.
/// Matches `AudioMixer::decode_audio` and the exporter defaults.
const SAMPLE_RATE: u32 = 44100;
/// Channel count used for all intermediate audio files and the final PCM.
const CHANNELS: u32 = 2;

/// Per-track audio options.
///
/// The current AITL schema has no volume / fade / loop fields, so the
/// defaults are neutral (0 dB, no fade, no loop). The pipeline honours
/// them so the features work the day a future schema adds the fields.
#[derive(Debug, Clone, Copy)]
pub struct TrackOptions {
    /// Track volume in dB (0.0 = unchanged).
    pub volume_db: f64,
    /// Fade-in / fade-out applied to the whole track.
    pub fade: FadeSpec,
    /// Repeat trimmed clips to fill the full segment duration.
    pub repeat: bool,
}

impl Default for TrackOptions {
    fn default() -> Self {
        Self {
            volume_db: 0.0,
            fade: FadeSpec {
                fade_in_secs: 0.0,
                fade_out_secs: 0.0,
            },
            repeat: false,
        }
    }
}

/// The final mixed PCM, ready for `Exporter::write_audio`.
#[derive(Debug)]
pub struct MixPcm {
    /// Interleaved f32le PCM bytes.
    pub bytes: Vec<u8>,
    /// Sample rate of the PCM.
    pub sample_rate: u32,
    /// Channel count of the PCM.
    pub channels: u32,
    /// Number of FFprobe calls made (one per distinct source asset).
    pub probe_count: usize,
}

/// A single placed audio segment within a track.
#[derive(Clone)]
struct PlacedSegment {
    /// Absolute start time within the project (seconds).
    start_secs: f64,
    /// Absolute end time within the project (seconds).
    end_secs: f64,
    /// Asset reference (`clip.asset_ref`).
    asset_ref: String,
    /// Path to the source asset file.
    asset_path: PathBuf,
    /// Trim start within the source asset (seconds).
    source_start_secs: f64,
}

/// A collected audio track from the AITL project.
struct Track {
    id: String,
    kind: AudioTrackType,
    segments: Vec<PlacedSegment>,
}

/// Resolves an asset URL to a filesystem path (`file://` prefixed or local).
fn resolve_asset_path(url: &str) -> PathBuf {
    PathBuf::from(url.strip_prefix("file:///").unwrap_or(url))
}

/// Returns the total project duration in seconds (end of the last scene).
fn project_duration_secs(project: &Project) -> f64 {
    project
        .timeline
        .scenes
        .iter()
        .map(|s| s.time_range.start_time.to_secs() + s.time_range.duration.to_secs())
        .fold(0.0, f64::max)
}

/// Collects audio tracks (narration/music/sfx) with absolute placement.
///
/// Segments without a clip (silence gaps) are skipped; their absence is
/// filled with silence by the track builder. Assets whose URL does not
/// resolve to an existing file are skipped with a warning.
fn collect_tracks(project: &Project) -> Vec<Track> {
    let asset_urls: HashMap<&str, &str> = project
        .assets
        .iter()
        .map(|a| (a.id.as_str(), a.url.as_str()))
        .collect();

    let mut tracks = Vec::new();
    for scene in &project.timeline.scenes {
        let scene_start = scene.time_range.start_time.to_secs();
        for track in &scene.tracks {
            let kind = match AudioTrackType::parse(&track.track_type) {
                Ok(kind) => kind,
                Err(_) => continue, // not an audio track (video/caption/effects)
            };

            let mut segments = Vec::new();
            for segment in &track.segments {
                let clip = match &segment.clip {
                    Some(clip) => clip,
                    None => continue, // no source audio: pure silence
                };
                let asset_ref = clip.asset_ref.clone();
                let url = match asset_urls.get(asset_ref.as_str()) {
                    Some(url) => url,
                    None => {
                        tracing::warn!(asset_ref = %asset_ref, "Audio asset not declared in project assets, skipping segment");
                        continue;
                    }
                };
                let asset_path = resolve_asset_path(url);
                if !asset_path.exists() {
                    tracing::warn!(asset_ref = %asset_ref, path = %asset_path.display(), "Audio asset file missing, skipping segment");
                    continue;
                }
                let start_secs = scene_start + segment.time_range.start_time.to_secs();
                let end_secs = start_secs + segment.time_range.duration.to_secs();
                segments.push(PlacedSegment {
                    start_secs,
                    end_secs,
                    asset_ref,
                    asset_path,
                    // Trim the whole asset; shortened below when the asset
                    // ends before the segment does.
                    source_start_secs: 0.0,
                });
            }

            if !segments.is_empty() {
                tracks.push(Track {
                    id: track.id.clone(),
                    kind,
                    segments,
                });
            }
        }
    }
    tracks
}

/// Returns the trimmed source range for a segment, clamped to the asset.
///
/// When the segment extends beyond the asset's end, the asset is clipped
/// at its natural end and the remainder is silence. Returns `None` when
/// the segment lies entirely past the asset (nothing to place).
fn source_range(
    segment: &PlacedSegment,
    asset_duration_secs: f64,
) -> Option<(renderer_audio::TimeRange, f64)> {
    let seg_duration = segment.end_secs - segment.start_secs;
    if segment.source_start_secs >= asset_duration_secs {
        return None;
    }
    let available = asset_duration_secs - segment.source_start_secs;
    let take = if seg_duration > available {
        available
    } else {
        seg_duration
    };
    let range = match renderer_audio::TimeRange::new(
        segment.source_start_secs,
        segment.source_start_secs + take,
    ) {
        Ok(range) => range,
        Err(_) => return None,
    };
    Some((range, take))
}

/// Builds one full-length track file: lead silence + placed audio + tail.
///
/// Returns `None` if every segment failed to place (warnings already
/// emitted) or the track has zero duration.
fn build_track_file(
    engine: &AudioEngine,
    track: &Track,
    options: &TrackOptions,
    total_duration_secs: f64,
    asset_metadata: &HashMap<String, renderer_audio::AudioMetadata>,
    work_dir: &Path,
    index: usize,
) -> Result<Option<PathBuf>, RenderError> {
    // Sort segments by start so the piece list is ordered.
    let mut segments = track.segments.clone();
    segments.sort_by(|a, b| {
        a.start_secs
            .partial_cmp(&b.start_secs)
            .unwrap_or(std::cmp::Ordering::Equal)
    });

    let mut pieces: Vec<PathBuf> = Vec::new();
    let mut cursor = 0.0f64;
    let mut placed_any = false;

    for (i, segment) in segments.iter().enumerate() {
        let seg_duration = segment.end_secs - segment.start_secs;
        if segment.start_secs > cursor + 0.001 {
            pieces.push(silence_file(
                engine,
                segment.start_secs - cursor,
                work_dir,
                &format!("track{index}_gap{i}"),
            )?);
        }
        cursor = cursor.max(segment.end_secs);

        // Asset duration from the probe cache; probe lazily on first use.
        let asset_duration = if let Some(meta) = asset_metadata.get(&segment.asset_ref) {
            meta.duration_secs
        } else {
            continue;
        };
        let trimmed_duration = match source_range(segment, asset_duration) {
            Some((range, duration)) => {
                let trimmed = work_dir.join(format!("track{index}_seg{i}.wav"));
                if let Err(error) = engine.trim(&segment.asset_path, &range, &trimmed) {
                    tracing::warn!(asset_ref = %segment.asset_ref, error = %error, "Audio trim failed, skipping segment");
                    continue;
                }
                duration
            }
            None => continue,
        };

        // Volume (skipped at the neutral default to save a subprocess).
        let content = if options.volume_db.abs() > f64::EPSILON {
            let spec = match GainSpec::new(options.volume_db) {
                Ok(spec) => spec,
                Err(_) => continue,
            };
            let gained = work_dir.join(format!("track{index}_seg{i}_gain.wav"));
            if let Err(error) = engine.gain(
                &work_dir.join(format!("track{index}_seg{i}.wav")),
                &spec,
                &gained,
            ) {
                tracing::warn!(asset_ref = %segment.asset_ref, error = %error, "Audio gain failed, skipping segment");
                continue;
            }
            gained
        } else {
            work_dir.join(format!("track{index}_seg{i}.wav"))
        };

        // Loop: repeat the trim until the segment duration is filled.
        if options.repeat && trimmed_duration < seg_duration - 0.001 {
            let repeat_count = (seg_duration / trimmed_duration).ceil() as usize;
            let mut copies: Vec<&Path> = Vec::with_capacity(repeat_count);
            for _ in 0..repeat_count {
                copies.push(content.as_path());
            }
            let repeated = work_dir.join(format!("track{index}_seg{i}_repeat.wav"));
            if let Err(error) = engine.concat(&copies, &repeated) {
                tracing::warn!(asset_ref = %segment.asset_ref, error = %error, "Audio loop failed, skipping segment");
                continue;
            }
            // Trim the repeated content back to exactly the segment duration.
            let exact = work_dir.join(format!("track{index}_seg{i}_exact.wav"));
            let range = match renderer_audio::TimeRange::new(0.0, seg_duration) {
                Ok(range) => range,
                Err(_) => continue,
            };
            if let Err(error) = engine.trim(&repeated, &range, &exact) {
                tracing::warn!(asset_ref = %segment.asset_ref, error = %error, "Audio loop trim failed, skipping segment");
                continue;
            }
            pieces.push(exact);
        } else {
            pieces.push(content);
        }
        placed_any = true;
    }

    // Tail silence to reach the full project duration.
    if total_duration_secs > cursor + 0.001 {
        pieces.push(silence_file(
            engine,
            total_duration_secs - cursor,
            work_dir,
            &format!("track{index}_tail"),
        )?);
    }

    if !placed_any {
        return Ok(None);
    }

    let piece_refs: Vec<&Path> = pieces.iter().map(PathBuf::as_path).collect();
    let out = work_dir.join(format!("track{index}.wav"));
    engine.concat(&piece_refs, &out)?;

    // Per-track fade-in / fade-out on the full-length track (neutral
    // default → skipped so no extra subprocess is spawned).
    if !options.fade.is_noop() {
        let faded = work_dir.join(format!("track{index}_faded.wav"));
        engine.fade(&out, &options.fade, &faded)?;
        return Ok(Some(faded));
    }
    Ok(Some(out))
}

/// Generates a silence file of the given duration (named `stem.wav`).
fn silence_file(
    engine: &AudioEngine,
    duration_secs: f64,
    work_dir: &Path,
    stem: &str,
) -> Result<PathBuf, RenderError> {
    let path = work_dir.join(format!("{stem}.wav"));
    engine.generate_silence(duration_secs, SAMPLE_RATE, CHANNELS, &path)?;
    Ok(path)
}

/// Builds the project's mixed audio as f32le PCM with default track options.
///
/// # Errors
///
/// Returns [`RenderError::Ffmpeg`] if an engine operation fails on a
/// valid file (missing/broken assets are skipped with a warning, not
/// errors, per M5 spec). Returns `Ok` with a silence buffer for
/// projects without audio tracks or with zero duration.
pub fn build_mix_pcm(project: &Project, engine: &AudioEngine) -> Result<MixPcm, RenderError> {
    build_mix_pcm_with_options(project, engine, &HashMap::new())
}

/// Builds the project's mixed audio as f32le PCM.
///
/// `track_options` maps AITL track ID → per-track options (volume, fade,
/// loop). Tracks absent from the map use neutral defaults. The current
/// AITL schema has no volume/fade/loop fields, so production renders use
/// [`build_mix_pcm`]; this entry point exists so the features are
/// exercised (M5 acceptance: fade in / fade out) and ready for a future
/// schema that carries them.
///
/// # Errors
///
/// Returns [`RenderError::Ffmpeg`] if an engine operation fails on a
/// valid file (missing/broken assets are skipped with a warning, not
/// errors, per M5 spec). Returns `Ok` with a silence buffer for
/// projects without audio tracks or with zero duration.
pub fn build_mix_pcm_with_options(
    project: &Project,
    engine: &AudioEngine,
    track_options: &HashMap<String, TrackOptions>,
) -> Result<MixPcm, RenderError> {
    let total_duration_secs = project_duration_secs(project);
    if total_duration_secs <= 0.0 {
        return Ok(MixPcm {
            // One second of silence, matching the pre-M5 CLI behaviour.
            bytes: vec![0u8; (SAMPLE_RATE * CHANNELS * 4) as usize],
            sample_rate: SAMPLE_RATE,
            channels: CHANNELS,
            probe_count: 0,
        });
    }

    let tracks = collect_tracks(project);
    if tracks.is_empty() {
        return Ok(MixPcm {
            bytes: vec![0u8; (SAMPLE_RATE * CHANNELS * 4) as usize],
            sample_rate: SAMPLE_RATE,
            channels: CHANNELS,
            probe_count: 0,
        });
    }

    let work_dir = tempfile::tempdir().map_err(|e| RenderError::Io {
        message: format!("Failed to create audio temp dir: {e}"),
        stage: STAGE.into(),
        path: None,
        source: Some(e),
    })?;

    // Probe each distinct source asset once; reuse the metadata for all
    // segments referencing it (M5: decoder cache reuse, no double decode).
    let mut asset_metadata: HashMap<String, renderer_audio::AudioMetadata> = HashMap::new();
    let mut probe_count = 0usize;
    for track in &tracks {
        for segment in &track.segments {
            if asset_metadata.contains_key(&segment.asset_ref) {
                continue;
            }
            match engine.probe(&segment.asset_path) {
                Ok(meta) => {
                    probe_count += 1;
                    asset_metadata.insert(segment.asset_ref.clone(), meta);
                }
                Err(error) => {
                    tracing::warn!(asset_ref = %segment.asset_ref, error = %error, "Audio asset probe failed, skipping");
                }
            }
        }
    }
    if asset_metadata.is_empty() {
        return Ok(MixPcm {
            bytes: vec![0u8; (SAMPLE_RATE * CHANNELS * 4) as usize],
            sample_rate: SAMPLE_RATE,
            channels: CHANNELS,
            probe_count,
        });
    }

    // Build one full-length file per track.
    let mut track_files: Vec<(AudioTrackType, PathBuf)> = Vec::new();
    for (index, track) in tracks.iter().enumerate() {
        let options = track_options.get(&track.id).copied().unwrap_or_default();
        match build_track_file(
            engine,
            track,
            &options,
            total_duration_secs,
            &asset_metadata,
            work_dir.path(),
            index,
        )? {
            Some(path) => track_files.push((track.kind, path)),
            None => {
                tracing::warn!(track_id = %track.id, "Audio track produced no placeable segments, skipping");
            }
        }
    }

    if track_files.is_empty() {
        return Ok(MixPcm {
            bytes: vec![0u8; (SAMPLE_RATE * CHANNELS * 4) as usize],
            sample_rate: SAMPLE_RATE,
            channels: CHANNELS,
            probe_count,
        });
    }

    // Duck music under narration when both are present.
    let narration_path = track_files
        .iter()
        .find(|(kind, _)| *kind == AudioTrackType::Narration)
        .map(|(_, path)| path.as_path());
    let mut mixed_tracks: Vec<(AudioTrackType, PathBuf)> = Vec::with_capacity(track_files.len());
    for (kind, path) in &track_files {
        if *kind == AudioTrackType::Music {
            if let Some(narration_path) = narration_path {
                let ducked = work_dir
                    .path()
                    .join(format!("track_ducked_{}.wav", mixed_tracks.len()));
                engine.duck(path, narration_path, &DuckConfig::default(), &ducked)?;
                mixed_tracks.push((*kind, ducked));
                continue;
            }
        }
        mixed_tracks.push((*kind, path.clone()));
    }

    // Final mix: full-length silence first pins the output duration to
    // exactly the project duration (`amix` uses `duration=first`).
    let silence_path = silence_file(engine, total_duration_secs, work_dir.path(), "full_silence")?;
    let mut mix_inputs: Vec<(&Path, f64)> = vec![(silence_path.as_path(), 0.0)];
    for (_, path) in &mixed_tracks {
        mix_inputs.push((path.as_path(), 0.0));
    }
    let mixed_path = work_dir.path().join("mixed.wav");
    engine.mix(&mix_inputs, &mixed_path)?;

    // Decode the final mix exactly once to f32le PCM.
    let pcm = AudioMixer::new().decode_audio(&mixed_path)?;

    Ok(MixPcm {
        bytes: pcm,
        sample_rate: SAMPLE_RATE,
        channels: CHANNELS,
        probe_count,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn project_duration_is_max_scene_end() {
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: renderer_core::project::Timeline {
                scenes: vec![
                    renderer_core::project::Scene {
                        id: "s1".into(),
                        time_range: renderer_core::project::TimeRange {
                            start_time: renderer_core::project::RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: renderer_core::project::RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                    renderer_core::project::Scene {
                        id: "s2".into(),
                        time_range: renderer_core::project::TimeRange {
                            start_time: renderer_core::project::RationalTime {
                                value: 7.0,
                                rate: 1.0,
                            },
                            duration: renderer_core::project::RationalTime {
                                value: 3.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                ],
            },
            assets: vec![],
            render: renderer_core::project::RenderConfig::default(),
        };
        assert!((project_duration_secs(&project) - 10.0).abs() < 1e-9);
    }

    #[test]
    fn default_options_are_neutral() {
        let options = TrackOptions::default();
        assert_eq!(options.volume_db, 0.0);
        assert!(options.fade.is_noop());
        assert!(!options.repeat);
    }

    #[test]
    fn source_range_clamps_to_asset_end() {
        let segment = PlacedSegment {
            start_secs: 0.0,
            end_secs: 5.0,
            asset_ref: "a".into(),
            asset_path: PathBuf::from("x.wav"),
            source_start_secs: 0.0,
        };
        // Asset is only 3s long → clamp to 3s.
        let (range, duration) = source_range(&segment, 3.0).expect("in range");
        assert!((duration - 3.0).abs() < 1e-9);
        assert!((range.end_secs - 3.0).abs() < 1e-9);
    }

    #[test]
    fn source_range_beyond_asset_is_none() {
        let segment = PlacedSegment {
            start_secs: 0.0,
            end_secs: 5.0,
            asset_ref: "a".into(),
            asset_path: PathBuf::from("x.wav"),
            source_start_secs: 6.0,
        };
        assert!(source_range(&segment, 5.0).is_none());
    }

    #[test]
    fn empty_project_returns_silence() {
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: renderer_core::project::Timeline { scenes: vec![] },
            assets: vec![],
            render: renderer_core::project::RenderConfig::default(),
        };
        let mix = build_mix_pcm(
            &project,
            &AudioEngine {
                ffmpeg_path: PathBuf::from("ffmpeg"),
            },
        )
        .expect("silence build");
        assert_eq!(mix.sample_rate, SAMPLE_RATE);
        assert_eq!(mix.channels, CHANNELS);
        assert!(!mix.bytes.is_empty());
    }
}
