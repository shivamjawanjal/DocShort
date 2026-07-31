//! Timeline builder and validator.
//!
//! The [`TimelineBuilder`] converts a [`Project`] and
//! [`RuntimeConfig`] into a [`FrameSchedule`] by:
//!
//! 1. Validating the project structure ([`TimelineValidator`]).
//! 2. Converting time ranges to frame coordinates.
//! 3. Detecting scene boundaries.
//! 4. Building per-frame entry lists with active segments.
//!
//! The builder is deterministic: the same input always produces the
//! same output.

use indexmap::IndexMap;
use tracing::{debug, info};

use renderer_core::config::RuntimeConfig;
use renderer_core::project::{Project, Segment, TimeRange};

use crate::interpolation::InterpolationMode;
use crate::schedule::{ActiveSegment, FrameEntry, FrameSchedule, SceneBoundary, TrackSchedule};
use crate::segment::TimelineSegment;

/// Errors produced during timeline validation or building.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TimelineError {
    /// A validation error with a human-readable message.
    Validation(String),

    /// A timeline construction error.
    Construction(String),
}

impl std::fmt::Display for TimelineError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Validation(msg) => write!(f, "Validation error: {msg}"),
            Self::Construction(msg) => write!(f, "Construction error: {msg}"),
        }
    }
}

impl std::error::Error for TimelineError {}

/// Compare two `f64` values for ordering, treating `NaN` as greater
/// than all non-`NaN` values. Use in `sort_by` closures where
/// `partial_cmp` may return `None` for `NaN` operands.
fn safe_f64_cmp(a: f64, b: f64) -> std::cmp::Ordering {
    a.partial_cmp(&b).unwrap_or_else(|| {
        if a.is_nan() && !b.is_nan() {
            std::cmp::Ordering::Greater
        } else if !a.is_nan() && b.is_nan() {
            std::cmp::Ordering::Less
        } else {
            std::cmp::Ordering::Equal
        }
    })
}

/// Validates a [`Project`] before building the frame schedule.
///
/// Checks:
/// - Scene time ranges do not overlap.
/// - Scene time ranges are positive.
/// - Segments have valid time ranges within their scenes.
/// - Segment count does not exceed 10,000 (safety limit).
pub struct TimelineValidator;

impl TimelineValidator {
    /// Validate the project timeline structure.
    ///
    /// Returns `Ok(())` if the project is valid, or
    /// `Err(TimelineError)` describing the first error found.
    pub fn validate(project: &Project) -> Result<(), TimelineError> {
        Self::validate_scenes(project)?;
        Self::validate_segments(project)?;
        Self::validate_scene_continuity(project)?;
        Ok(())
    }

    /// Validate that scenes have positive durations and no overlaps.
    fn validate_scenes(project: &Project) -> Result<(), TimelineError> {
        for scene in &project.timeline.scenes {
            if scene.time_range.duration.value <= 0.0 {
                return Err(TimelineError::Validation(format!(
                    "Scene '{}' has non-positive duration ({})",
                    scene.id, scene.time_range.duration.value
                )));
            }
            if scene.time_range.start_time.value < 0.0 {
                return Err(TimelineError::Validation(format!(
                    "Scene '{}' has negative start time ({})",
                    scene.id, scene.time_range.start_time.value
                )));
            }
        }

        // Check for overlapping scenes
        let mut sorted_scenes: Vec<_> = project.timeline.scenes.iter().collect();
        sorted_scenes.sort_by(|a, b| {
            safe_f64_cmp(a.time_range.start_time.value, b.time_range.start_time.value)
        });

        for window in sorted_scenes.windows(2) {
            let prev = window[0];
            let next = window[1];
            let prev_end = prev.time_range.start_time.value + prev.time_range.duration.value;
            if next.time_range.start_time.value < prev_end {
                return Err(TimelineError::Validation(format!(
                    "Scenes '{}' and '{}' overlap: scene '{}' ends at {} but '{}' starts at {}",
                    prev.id, next.id, prev.id, prev_end, next.id, next.time_range.start_time.value
                )));
            }
        }

        Ok(())
    }

    /// Validate segment time ranges within their scenes.
    fn validate_segments(project: &Project) -> Result<(), TimelineError> {
        let mut total_segments = 0usize;

        for scene in &project.timeline.scenes {
            for track in &scene.tracks {
                for segment in &track.segments {
                    total_segments += 1;

                    if total_segments > 10_000 {
                        return Err(TimelineError::Validation(format!(
                            "Too many segments: {total_segments} exceeds maximum of 10,000"
                        )));
                    }

                    if segment.time_range.duration.value <= 0.0 {
                        return Err(TimelineError::Validation(format!(
                            "Segment in scene '{}' track '{}' has non-positive duration",
                            scene.id, track.id
                        )));
                    }

                    // Segment times are scene-relative; check against scene duration
                    let scene_duration = scene.time_range.duration.value;
                    let seg_start = segment.time_range.start_time.value;
                    let seg_end = seg_start + segment.time_range.duration.value;

                    if seg_start < 0.0 {
                        return Err(TimelineError::Validation(format!(
                            "Segment in scene '{}' has negative start time",
                            scene.id
                        )));
                    }

                    if seg_end > scene_duration + 0.001 {
                        return Err(TimelineError::Validation(format!(
                            "Segment in scene '{}' extends beyond scene end",
                            scene.id
                        )));
                    }
                }
            }
        }

        Ok(())
    }

    /// Validate scene continuity (scenes should be in chronological order).
    fn validate_scene_continuity(project: &Project) -> Result<(), TimelineError> {
        let mut sorted_scenes: Vec<_> = project.timeline.scenes.iter().collect();
        sorted_scenes.sort_by(|a, b| {
            safe_f64_cmp(a.time_range.start_time.value, b.time_range.start_time.value)
        });

        // Check for duplicate scene IDs
        let mut seen_ids = std::collections::HashSet::new();
        for scene in &sorted_scenes {
            if !seen_ids.insert(&scene.id) {
                return Err(TimelineError::Validation(format!(
                    "Duplicate scene ID: '{}'",
                    scene.id
                )));
            }
        }

        Ok(())
    }
}

/// Builds a [`FrameSchedule`] from a [`Project`] and
/// [`RuntimeConfig`].
///
/// The builder is the primary entry point for the timeline engine.
/// It validates the project, converts time ranges to frame
/// coordinates, detects scene boundaries, and constructs the
/// per-frame schedule.
pub struct TimelineBuilder;

impl TimelineBuilder {
    /// Build a frame schedule from a project and runtime config.
    ///
    /// # Errors
    ///
    /// Returns `Err(TimelineError)` if the project is invalid or
    /// if schedule construction fails.
    pub fn build(
        project: &Project,
        config: &RuntimeConfig,
    ) -> Result<FrameSchedule, TimelineError> {
        info!("Building frame schedule");
        let fps = f64::from(config.fps);
        debug!("Using FPS: {fps}");

        // Validate first
        TimelineValidator::validate(project)?;

        // Convert all segments to timeline segments
        let mut all_segments = Vec::new();
        let mut tracks_map: IndexMap<String, TrackSchedule> = IndexMap::new();

        for scene in &project.timeline.scenes {
            for track in &scene.tracks {
                let segments: Vec<TimelineSegment> = track
                    .segments
                    .iter()
                    .enumerate()
                    .map(|(i, seg)| {
                        Self::convert_segment(
                            &format!("{}-{}-{}", scene.id, track.id, i),
                            &track.id,
                            &scene.id,
                            &track.track_type,
                            &scene.time_range,
                            seg,
                            fps,
                            track.z_order,
                        )
                    })
                    .collect::<Result<Vec<_>, TimelineError>>()?;

                all_segments.extend(segments.iter().cloned());

                let track_schedule = TrackSchedule {
                    track_id: track.id.clone(),
                    track_type: track.track_type.clone(),
                    z_order: track.z_order,
                    segments,
                };
                tracks_map.insert(track.id.clone(), track_schedule);
            }
        }

        // Sort segments by start frame
        all_segments.sort_by_key(|a| a.start_frame);

        // Determine total frames
        let total_frames = Self::compute_total_frames(project, fps);
        debug!("Total output frames: {total_frames}");

        // Build scene boundaries
        let boundaries = Self::build_boundaries(project, fps);
        debug!("Scene boundaries: {}", boundaries.len());

        // Build scene map: frame -> scene_id
        let scene_map = Self::build_scene_map(project, fps, total_frames);

        // Build per-frame entries
        let entries = Self::build_entries(total_frames, &scene_map, &all_segments);

        let schedule = FrameSchedule {
            entries,
            segments: all_segments,
            boundaries,
            tracks: tracks_map,
            total_frames,
            fps,
        };

        info!(
            "Frame schedule built: {} frames, {} segments",
            schedule.total_frames,
            schedule.segments.len()
        );

        Ok(schedule)
    }

    /// Convert a source segment to a [`TimelineSegment`] with
    /// integer frame coordinates.
    #[allow(clippy::too_many_arguments)]
    fn convert_segment(
        segment_id: &str,
        track_id: &str,
        scene_id: &str,
        track_type: &str,
        scene_time: &TimeRange,
        source_segment: &Segment,
        fps: f64,
        z_order: u32,
    ) -> Result<TimelineSegment, TimelineError> {
        let fps = if fps <= 0.0 { 24.0 } else { fps };

        // Segment start relative to scene, then offset by scene start
        let scene_start_secs = scene_time.start_time.to_secs();
        let seg_start_secs = source_segment.time_range.start_time.to_secs();
        let seg_duration_secs = source_segment.time_range.duration.to_secs();

        let abs_start_secs = scene_start_secs + seg_start_secs;
        let abs_end_secs = abs_start_secs + seg_duration_secs;

        let start_frame = (abs_start_secs * fps).round() as u64;
        let end_frame = (abs_end_secs * fps).round() as u64;

        // Ensure end_frame > start_frame
        let end_frame = if end_frame <= start_frame {
            start_frame + 1
        } else {
            end_frame
        };

        let asset_ref = source_segment.clip.as_ref().map(|c| c.asset_ref.clone());

        // Preserve camera motion data for render-time evaluation
        let camera_motion = source_segment
            .clip
            .as_ref()
            .and_then(|c| c.camera_motion.clone());

        // Determine interpolation from camera motion easing
        let interpolation = camera_motion
            .as_ref()
            .and_then(|cm| cm.easing.as_deref())
            .and_then(|e| e.parse::<InterpolationMode>().ok())
            .unwrap_or(InterpolationMode::Linear);

        let mut segment = TimelineSegment::new(
            segment_id.into(),
            track_id.into(),
            scene_id.into(),
            track_type.into(),
            start_frame,
            end_frame,
            z_order,
            interpolation,
            asset_ref,
            camera_motion,
            0,
            0,
        )
        .map_err(TimelineError::Construction)?;

        // Preserve effects for render-time processing
        segment.effects = source_segment.effects.clone();
        // Preserve caption for render-time processing
        segment.caption = source_segment.caption.clone();
        Ok(segment)
    }

    /// Compute the total number of output frames.
    fn compute_total_frames(project: &Project, fps: f64) -> u64 {
        if project.timeline.scenes.is_empty() {
            return 0;
        }

        let mut max_end = 0.0f64;
        for scene in &project.timeline.scenes {
            let start = scene.time_range.start_time.to_secs();
            let duration = scene.time_range.duration.to_secs();
            let end = start + duration;
            if end > max_end {
                max_end = end;
            }
        }

        (max_end * fps).round() as u64
    }

    /// Build scene boundaries from the project timeline.
    fn build_boundaries(project: &Project, fps: f64) -> Vec<SceneBoundary> {
        let mut sorted_scenes: Vec<_> = project.timeline.scenes.iter().collect();
        sorted_scenes.sort_by(|a, b| {
            safe_f64_cmp(a.time_range.start_time.value, b.time_range.start_time.value)
        });

        let mut boundaries = Vec::new();
        for (i, scene) in sorted_scenes.iter().enumerate() {
            let frame = (scene.time_range.start_time.to_secs() * fps).round() as u64;
            let prev_id = if i == 0 {
                String::new()
            } else {
                sorted_scenes[i - 1].id.clone()
            };
            boundaries.push(SceneBoundary {
                frame_index: frame,
                prev_scene_id: prev_id,
                next_scene_id: scene.id.clone(),
            });
        }

        boundaries
    }

    /// Build a mapping from frame index to scene ID.
    fn build_scene_map(project: &Project, fps: f64, total_frames: u64) -> Vec<String> {
        let mut sorted_scenes: Vec<_> = project.timeline.scenes.iter().collect();
        sorted_scenes.sort_by(|a, b| {
            safe_f64_cmp(a.time_range.start_time.value, b.time_range.start_time.value)
        });

        let mut scene_map = vec![String::new(); total_frames as usize];

        for (i, frame) in scene_map.iter_mut().enumerate() {
            let time = (i as f64) / fps;
            // Find the scene that contains this time
            for scene in &sorted_scenes {
                let start = scene.time_range.start_time.to_secs();
                let end = start + scene.time_range.duration.to_secs();
                if time + 0.001 >= start && time < end {
                    *frame = scene.id.clone();
                    break;
                }
            }
        }

        scene_map
    }

    /// Build per-frame entries with active segments.
    fn build_entries(
        total_frames: u64,
        scene_map: &[String],
        segments: &[TimelineSegment],
    ) -> Vec<FrameEntry> {
        (0..total_frames)
            .map(|frame_index| {
                let scene_id = scene_map
                    .get(frame_index as usize)
                    .cloned()
                    .unwrap_or_default();

                let mut tracks: IndexMap<String, Vec<ActiveSegment>> = IndexMap::new();

                // Find all segments active at this frame
                for (seg_idx, seg) in segments.iter().enumerate() {
                    if seg.is_active_at(frame_index) {
                        let local = seg.local_frame(frame_index).unwrap_or(0);
                        let active = ActiveSegment {
                            segment_index: seg_idx,
                            local_frame: local,
                        };
                        tracks.entry(seg.track_id.clone()).or_default().push(active);
                    }
                }

                FrameEntry {
                    frame_index,
                    scene_id,
                    tracks,
                }
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use renderer_core::project::{Clip, RationalTime, Scene, Segment, TimeRange, Timeline, Track};

    use renderer_core::config::RuntimeConfig;
    use renderer_core::project::{Asset, Project, RenderConfig};

    fn default_config() -> RuntimeConfig {
        RuntimeConfig {
            input_path: "test.aitl".into(),
            output_path: "out.mp4".into(),
            fps: 24,
            resolution: renderer_core::project::Resolution::default(),
            video_codec: "h264".into(),
            audio_codec: "aac".into(),
            quality: "high".into(),
            threads: 0,
        }
    }

    fn empty_project() -> Project {
        Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline { scenes: vec![] },
            assets: vec![],
            render: RenderConfig::default(),
        }
    }

    fn single_scene_project(scene_id: &str, start: f64, duration: f64) -> Project {
        Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline {
                scenes: vec![Scene {
                    id: scene_id.into(),
                    time_range: TimeRange {
                        start_time: RationalTime {
                            value: start,
                            rate: 1.0,
                        },
                        duration: RationalTime {
                            value: duration,
                            rate: 1.0,
                        },
                    },
                    tracks: vec![],
                }],
            },
            assets: vec![],
            render: RenderConfig::default(),
        }
    }

    fn project_with_segment(
        scene_id: &str,
        track_id: &str,
        scene_start: f64,
        scene_duration: f64,
        seg_start: f64,
        seg_duration: f64,
    ) -> Project {
        Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline {
                scenes: vec![Scene {
                    id: scene_id.into(),
                    time_range: TimeRange {
                        start_time: RationalTime {
                            value: scene_start,
                            rate: 1.0,
                        },
                        duration: RationalTime {
                            value: scene_duration,
                            rate: 1.0,
                        },
                    },
                    tracks: vec![Track {
                        id: track_id.into(),
                        track_type: "video".into(),
                        z_order: 0,
                        segments: vec![Segment {
                            time_range: TimeRange {
                                start_time: RationalTime {
                                    value: seg_start,
                                    rate: 1.0,
                                },
                                duration: RationalTime {
                                    value: seg_duration,
                                    rate: 1.0,
                                },
                            },
                            clip: Some(Clip {
                                asset_ref: "asset-1".into(),
                                camera_motion: None,
                            }),
                            caption: None,
                            effects: vec![],
                        }],
                    }],
                }],
            },
            assets: vec![Asset {
                id: "asset-1".into(),
                url: "file:///test.png".into(),
                asset_type: Some("image".into()),
            }],
            render: RenderConfig::default(),
        }
    }

    // ------------------------------------------------------------------
    // TimelineValidator tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_empty_project() {
        let project = empty_project();
        assert!(TimelineValidator::validate(&project).is_ok());
    }

    #[test]
    fn validate_single_scene() {
        let project = single_scene_project("scene-1", 0.0, 10.0);
        assert!(TimelineValidator::validate(&project).is_ok());
    }

    #[test]
    fn validate_scene_non_positive_duration() {
        let mut project = single_scene_project("scene-1", 0.0, 0.0);
        project.timeline.scenes[0].time_range.duration.value = 0.0;
        let result = TimelineValidator::validate(&project);
        assert!(result.is_err());
        let err = result.expect_err("should error");
        assert!(err.to_string().contains("non-positive duration"));
    }

    #[test]
    fn validate_scene_negative_start() {
        let mut project = single_scene_project("scene-1", -5.0, 10.0);
        project.timeline.scenes[0].time_range.start_time.value = -5.0;
        let result = TimelineValidator::validate(&project);
        assert!(result.is_err());
        let err = result.expect_err("should error");
        assert!(err.to_string().contains("negative start time"));
    }

    #[test]
    fn validate_non_overlapping_scenes() {
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline {
                scenes: vec![
                    Scene {
                        id: "scene-1".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 10.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                    Scene {
                        id: "scene-2".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 10.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 10.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                ],
            },
            assets: vec![],
            render: RenderConfig::default(),
        };
        assert!(TimelineValidator::validate(&project).is_ok());
    }

    #[test]
    fn validate_overlapping_scenes() {
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline {
                scenes: vec![
                    Scene {
                        id: "scene-1".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 15.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                    Scene {
                        id: "scene-2".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 10.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 10.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                ],
            },
            assets: vec![],
            render: RenderConfig::default(),
        };
        let result = TimelineValidator::validate(&project);
        assert!(result.is_err());
        let err = result.expect_err("should error");
        assert!(err.to_string().contains("overlap"));
    }

    #[test]
    fn validate_segment_within_scene() {
        let project = project_with_segment("scene-1", "track-1", 0.0, 10.0, 0.0, 5.0);
        assert!(TimelineValidator::validate(&project).is_ok());
    }

    #[test]
    fn validate_segment_extends_beyond_scene() {
        let project = project_with_segment("scene-1", "track-1", 0.0, 10.0, 5.0, 10.0);
        let result = TimelineValidator::validate(&project);
        assert!(result.is_err());
        let err = result.expect_err("should error");
        assert!(err.to_string().contains("beyond scene end"));
    }

    #[test]
    fn validate_duplicate_scene_ids() {
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline {
                scenes: vec![
                    Scene {
                        id: "scene-1".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 10.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                    Scene {
                        id: "scene-1".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 10.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 10.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                ],
            },
            assets: vec![],
            render: RenderConfig::default(),
        };
        let result = TimelineValidator::validate(&project);
        assert!(result.is_err());
        let err = result.expect_err("should error");
        assert!(err.to_string().contains("Duplicate scene ID"));
    }

    #[test]
    fn validate_segment_non_positive_duration() {
        let mut project = project_with_segment("scene-1", "track-1", 0.0, 10.0, 0.0, 5.0);
        project.timeline.scenes[0].tracks[0].segments[0]
            .time_range
            .duration
            .value = 0.0;
        let result = TimelineValidator::validate(&project);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // TimelineBuilder::build tests
    // ------------------------------------------------------------------

    #[test]
    fn build_empty_project() {
        let project = empty_project();
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        assert_eq!(schedule.total_frames, 0);
        assert!(schedule.entries.is_empty());
    }

    #[test]
    fn build_single_scene_no_tracks() {
        let project = single_scene_project("scene-1", 0.0, 10.0);
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        // 10 seconds * 24 fps = 240 frames
        assert_eq!(schedule.total_frames, 240);
        assert_eq!(schedule.entries.len(), 240);
        assert_eq!(schedule.fps, 24.0);
    }

    #[test]
    fn build_single_scene_with_segment() {
        let project = project_with_segment("scene-1", "track-1", 0.0, 5.0, 0.0, 5.0);
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        assert_eq!(schedule.total_frames, 120); // 5s * 24fps
        assert_eq!(schedule.segments.len(), 1);

        // All frames should have an active segment
        for entry in &schedule.entries {
            assert!(
                entry.tracks.contains_key("track-1"),
                "Frame {} should have track-1 active",
                entry.frame_index
            );
        }
    }

    #[test]
    fn build_segment_with_asset_ref() {
        let project = project_with_segment("scene-1", "track-1", 0.0, 5.0, 0.0, 5.0);
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        let seg = &schedule.segments[0];
        assert_eq!(seg.asset_ref.as_deref(), Some("asset-1"));
    }

    #[test]
    fn build_two_scenes() {
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline {
                scenes: vec![
                    Scene {
                        id: "scene-1".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                    Scene {
                        id: "scene-2".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                ],
            },
            assets: vec![],
            render: RenderConfig::default(),
        };
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        assert_eq!(schedule.total_frames, 240);
        assert_eq!(schedule.boundaries.len(), 2);
        assert_eq!(schedule.boundaries[0].next_scene_id, "scene-1");
        assert_eq!(schedule.boundaries[1].next_scene_id, "scene-2");
    }

    #[test]
    fn build_scene_boundary_frames() {
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline {
                scenes: vec![
                    Scene {
                        id: "scene-1".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                    Scene {
                        id: "scene-2".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                ],
            },
            assets: vec![],
            render: RenderConfig::default(),
        };
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        assert_eq!(schedule.boundaries[0].frame_index, 0);
        assert_eq!(schedule.boundaries[1].frame_index, 120); // 5s * 24fps
    }

    #[test]
    fn build_scene_ids_in_entries() {
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline {
                scenes: vec![
                    Scene {
                        id: "scene-1".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 0.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                    Scene {
                        id: "scene-2".into(),
                        time_range: TimeRange {
                            start_time: RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                            duration: RationalTime {
                                value: 5.0,
                                rate: 1.0,
                            },
                        },
                        tracks: vec![],
                    },
                ],
            },
            assets: vec![],
            render: RenderConfig::default(),
        };
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");

        // First 120 frames should be scene-1
        for entry in &schedule.entries[0..120] {
            assert_eq!(entry.scene_id, "scene-1");
        }
        // Next 120 frames should be scene-2
        for entry in &schedule.entries[120..240] {
            assert_eq!(entry.scene_id, "scene-2");
        }
    }

    #[test]
    fn build_with_different_fps() {
        let project = single_scene_project("scene-1", 0.0, 10.0);
        let mut config = default_config();
        config.fps = 30;
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        // 10 seconds * 30 fps = 300 frames
        assert_eq!(schedule.total_frames, 300);
        assert_eq!(schedule.fps, 30.0);
    }

    #[test]
    fn build_deterministic() {
        let project = project_with_segment("scene-1", "track-1", 0.0, 5.0, 0.0, 5.0);
        let config = default_config();
        let s1 = TimelineBuilder::build(&project, &config).expect("build 1");
        let s2 = TimelineBuilder::build(&project, &config).expect("build 2");
        assert_eq!(s1.total_frames, s2.total_frames);
        assert_eq!(s1.segments.len(), s2.segments.len());
        assert_eq!(s1.entries.len(), s2.entries.len());
        assert_eq!(s1.boundaries, s2.boundaries);
    }

    #[test]
    fn build_tracks_populated() {
        let project = project_with_segment("scene-1", "track-1", 0.0, 5.0, 0.0, 5.0);
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        assert!(schedule.tracks.contains_key("track-1"));
        let ts = &schedule.tracks["track-1"];
        assert_eq!(ts.track_type, "video");
        assert_eq!(ts.segments.len(), 1);
    }

    #[test]
    fn build_local_frames_correct() {
        let project = project_with_segment("scene-1", "track-1", 0.0, 5.0, 0.0, 5.0);
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");

        // Frame 0 should have local_frame 0
        let entry = &schedule.entries[0];
        let active = &entry.tracks["track-1"][0];
        assert_eq!(active.local_frame, 0);

        // Frame 10 should have local_frame 10
        let entry = &schedule.entries[10];
        let active = &entry.tracks["track-1"][0];
        assert_eq!(active.local_frame, 10);
    }

    // ------------------------------------------------------------------
    // TimelineError tests
    // ------------------------------------------------------------------

    #[test]
    fn error_display_validation() {
        let err = TimelineError::Validation("test error".into());
        assert_eq!(err.to_string(), "Validation error: test error");
    }

    #[test]
    fn error_display_construction() {
        let err = TimelineError::Construction("build failed".into());
        assert_eq!(err.to_string(), "Construction error: build failed");
    }

    #[test]
    fn error_is_std_error() {
        let err = TimelineError::Validation("test".into());
        let _: &dyn std::error::Error = &err;
    }

    // ------------------------------------------------------------------
    // Segment conversion tests
    // ------------------------------------------------------------------

    #[test]
    fn convert_segment_frame_range() {
        let project = project_with_segment("scene-1", "track-1", 0.0, 10.0, 2.0, 3.0);
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        let seg = &schedule.segments[0];
        // 2.0 * 24 = 48, 5.0 * 24 = 120
        assert_eq!(seg.start_frame, 48);
        assert_eq!(seg.end_frame, 120);
        assert_eq!(seg.duration_frames, 72);
    }

    #[test]
    fn convert_segment_offset_scene() {
        let project = project_with_segment("scene-1", "track-1", 5.0, 10.0, 1.0, 2.0);
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        let seg = &schedule.segments[0];
        // scene starts at 5s, segment starts 1s into scene = 6s
        // 6.0 * 24 = 144, 8.0 * 24 = 192
        assert_eq!(seg.start_frame, 144);
        assert_eq!(seg.end_frame, 192);
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn build_single_frame_scene() {
        let project = single_scene_project("scene-1", 0.0, 0.041666666666666664); // ~1 frame at 24fps
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        assert!(schedule.total_frames >= 1);
    }

    #[test]
    fn build_many_segments() {
        let mut segments = Vec::new();
        for i in 0..50 {
            segments.push(Segment {
                time_range: TimeRange {
                    start_time: RationalTime {
                        value: i as f64,
                        rate: 1.0,
                    },
                    duration: RationalTime {
                        value: 1.0,
                        rate: 1.0,
                    },
                },
                clip: None,
                caption: None,
                effects: vec![],
            });
        }
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline {
                scenes: vec![Scene {
                    id: "scene-1".into(),
                    time_range: TimeRange {
                        start_time: RationalTime {
                            value: 0.0,
                            rate: 1.0,
                        },
                        duration: RationalTime {
                            value: 50.0,
                            rate: 1.0,
                        },
                    },
                    tracks: vec![Track {
                        id: "track-1".into(),
                        track_type: "video".into(),
                        z_order: 0,
                        segments,
                    }],
                }],
            },
            assets: vec![],
            render: RenderConfig::default(),
        };
        let config = default_config();
        let schedule = TimelineBuilder::build(&project, &config).expect("build");
        assert_eq!(schedule.segments.len(), 50);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_builder_production() {
        let source = include_str!("builder.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "builder.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_builder_production() {
        let source = include_str!("builder.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.is_empty() {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "builder.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_todo_or_fixme_in_builder() {
        let source = include_str!("builder.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let upper = line.to_uppercase();
            assert!(
                !upper.contains("TODO"),
                "builder.rs line {}: TODO found",
                i + 1
            );
            assert!(
                !upper.contains("FIXME"),
                "builder.rs line {}: FIXME found",
                i + 1
            );
        }
    }
}
