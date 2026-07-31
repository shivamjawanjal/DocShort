//! Internal timeline segment representation.
//!
//! A [`TimelineSegment`] is the crate's internal, frame-accurate
//! representation of a segment from the AITL project model. It maps
//! source [`Segment`](renderer_core::project::Segment) data into
//! integer frame coordinates relative to the output frame rate.
//!
//! Segments are immutable once created. The builder constructs
//! them during schedule building.

use serde::{Deserialize, Serialize};

use renderer_core::project::{CameraMotion, Caption, Effect};

use crate::interpolation::InterpolationMode;

/// A segment expressed in integer frame coordinates.
///
/// All frame indices are absolute (relative to project start).
/// `start_frame` is inclusive; `end_frame` is exclusive.
///
/// # Invariants
///
/// - `start_frame < end_frame` (non-zero duration).
/// - `duration_frames == end_frame - start_frame`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct TimelineSegment {
    /// Unique segment identifier (derived from source segment position).
    pub segment_id: String,

    /// ID of the track this segment belongs to.
    pub track_id: String,

    /// ID of the scene this segment belongs to.
    pub scene_id: String,

    /// Track type (e.g. `"video"`, `"audio"`, `"caption"`, `"effects"`).
    pub track_type: String,

    /// First frame index (inclusive).
    pub start_frame: u64,

    /// Last frame index (exclusive).
    pub end_frame: u64,

    /// Number of frames (`end_frame - start_frame`).
    pub duration_frames: u64,

    /// Transition-in duration in frames (0 = none).
    pub transition_in_frames: u64,

    /// Transition-out duration in frames (0 = none).
    pub transition_out_frames: u64,

    /// Z-order for compositing (higher = on top).
    pub z_order: u32,

    /// Interpolation mode for transitions affecting this segment.
    pub interpolation: InterpolationMode,

    /// Asset reference (if this segment references an asset).
    pub asset_ref: Option<String>,

    /// Camera motion configuration (Ken Burns, pan, zoom).
    pub camera_motion: Option<CameraMotion>,

    /// Effects from the AITL segment, applied at render time.
    #[serde(default)]
    pub effects: Vec<Effect>,

    /// Caption text (for caption track segments), rendered at render time.
    #[serde(default)]
    pub caption: Option<Caption>,
}

impl TimelineSegment {
    /// Create a new timeline segment from frame coordinates.
    ///
    /// # Errors
    ///
    /// Returns `Err` if `start_frame >= end_frame`.
    #[allow(clippy::too_many_arguments)]
    pub fn new(
        segment_id: String,
        track_id: String,
        scene_id: String,
        track_type: String,
        start_frame: u64,
        end_frame: u64,
        z_order: u32,
        interpolation: InterpolationMode,
        asset_ref: Option<String>,
        camera_motion: Option<CameraMotion>,
        transition_in_frames: u64,
        transition_out_frames: u64,
    ) -> Result<Self, String> {
        if start_frame >= end_frame {
            return Err(format!(
                "Invalid frame range: start_frame ({start_frame}) must be less than end_frame ({end_frame})"
            ));
        }

        let duration_frames = end_frame - start_frame;

        Ok(Self {
            segment_id,
            track_id,
            scene_id,
            track_type,
            start_frame,
            end_frame,
            duration_frames,
            transition_in_frames,
            transition_out_frames,
            z_order,
            interpolation,
            asset_ref,
            camera_motion,
            effects: Vec::new(),
            caption: None,
        })
    }

    /// Check if this segment is active at the given frame index.
    ///
    /// A segment is active at frame `f` if `start_frame <= f < end_frame`.
    #[must_use]
    pub fn is_active_at(&self, frame: u64) -> bool {
        frame >= self.start_frame && frame < self.end_frame
    }

    /// Return the local frame index within this segment for a given
    /// absolute frame.
    ///
    /// Returns `Some(local_frame)` if `frame` is within this segment,
    /// where `local_frame = frame - start_frame`.
    #[must_use]
    pub fn local_frame(&self, frame: u64) -> Option<u64> {
        if self.is_active_at(frame) {
            Some(frame - self.start_frame)
        } else {
            None
        }
    }

    /// Return the normalized time `t ∈ [0.0, 1.0]` for a given
    /// absolute frame within this segment.
    ///
    /// `0.0` is the start of the segment, `1.0` is the end.
    #[must_use]
    pub fn normalized_time(&self, frame: u64) -> Option<f64> {
        self.local_frame(frame)
            .map(|local| local as f64 / self.duration_frames as f64)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn make_segment(start: u64, end: u64) -> TimelineSegment {
        TimelineSegment::new(
            "seg-1".into(),
            "track-1".into(),
            "scene-1".into(),
            "video".into(),
            start,
            end,
            0,
            InterpolationMode::Linear,
            Some("asset-1".into()),
            None,
            0,
            0,
        )
        .expect("valid segment")
    }

    fn make_segment_with_id(id: &str, start: u64, end: u64) -> TimelineSegment {
        TimelineSegment::new(
            id.into(),
            "track-1".into(),
            "scene-1".into(),
            "video".into(),
            start,
            end,
            0,
            InterpolationMode::Linear,
            None,
            None,
            0,
            0,
        )
        .expect("valid segment")
    }

    // ------------------------------------------------------------------
    // Construction tests
    // ------------------------------------------------------------------

    #[test]
    fn construct_valid_segment() {
        let seg = make_segment(0, 100);
        assert_eq!(seg.segment_id, "seg-1");
        assert_eq!(seg.track_id, "track-1");
        assert_eq!(seg.scene_id, "scene-1");
        assert_eq!(seg.track_type, "video");
        assert_eq!(seg.start_frame, 0);
        assert_eq!(seg.end_frame, 100);
        assert_eq!(seg.duration_frames, 100);
    }

    #[test]
    fn construct_with_z_order() {
        let seg = TimelineSegment::new(
            "seg-1".into(),
            "track-1".into(),
            "scene-1".into(),
            "video".into(),
            0,
            100,
            5,
            InterpolationMode::Linear,
            None,
            None,
            0,
            0,
        )
        .expect("valid");
        assert_eq!(seg.z_order, 5);
    }

    #[test]
    fn construct_with_transitions() {
        let seg = TimelineSegment::new(
            "seg-1".into(),
            "track-1".into(),
            "scene-1".into(),
            "video".into(),
            0,
            100,
            0,
            InterpolationMode::EaseIn,
            None,
            None,
            10,
            5,
        )
        .expect("valid");
        assert_eq!(seg.transition_in_frames, 10);
        assert_eq!(seg.transition_out_frames, 5);
        assert_eq!(seg.interpolation, InterpolationMode::EaseIn);
    }

    #[test]
    fn construct_invalid_start_equals_end() {
        let result = TimelineSegment::new(
            "seg-1".into(),
            "track-1".into(),
            "scene-1".into(),
            "video".into(),
            50,
            50,
            0,
            InterpolationMode::Linear,
            None,
            None,
            0,
            0,
        );
        assert!(result.is_err());
    }

    #[test]
    fn construct_invalid_start_greater_than_end() {
        let result = TimelineSegment::new(
            "seg-1".into(),
            "track-1".into(),
            "scene-1".into(),
            "video".into(),
            100,
            50,
            0,
            InterpolationMode::Linear,
            None,
            None,
            0,
            0,
        );
        assert!(result.is_err());
    }

    #[test]
    fn construct_error_message() {
        let result = TimelineSegment::new(
            "seg-1".into(),
            "track-1".into(),
            "scene-1".into(),
            "video".into(),
            100,
            50,
            0,
            InterpolationMode::Linear,
            None,
            None,
            0,
            0,
        );
        let err = result.expect_err("should error");
        assert!(err.contains("start_frame"));
        assert!(err.contains("end_frame"));
    }

    // ------------------------------------------------------------------
    // is_active_at tests
    // ------------------------------------------------------------------

    #[test]
    fn active_at_start_frame() {
        let seg = make_segment(10, 20);
        assert!(seg.is_active_at(10));
    }

    #[test]
    fn active_at_middle() {
        let seg = make_segment(10, 20);
        assert!(seg.is_active_at(15));
    }

    #[test]
    fn not_active_at_end_frame() {
        let seg = make_segment(10, 20);
        assert!(!seg.is_active_at(20));
    }

    #[test]
    fn not_active_before_start() {
        let seg = make_segment(10, 20);
        assert!(!seg.is_active_at(9));
    }

    #[test]
    fn active_at_zero_start() {
        let seg = make_segment(0, 5);
        assert!(seg.is_active_at(0));
    }

    #[test]
    fn not_active_far_future() {
        let seg = make_segment(10, 20);
        assert!(!seg.is_active_at(100));
    }

    // ------------------------------------------------------------------
    // local_frame tests
    // ------------------------------------------------------------------

    #[test]
    fn local_frame_at_start() {
        let seg = make_segment(10, 20);
        assert_eq!(seg.local_frame(10), Some(0));
    }

    #[test]
    fn local_frame_at_middle() {
        let seg = make_segment(10, 20);
        assert_eq!(seg.local_frame(15), Some(5));
    }

    #[test]
    fn local_frame_at_end() {
        let seg = make_segment(10, 20);
        assert_eq!(seg.local_frame(20), None);
    }

    #[test]
    fn local_frame_before_start() {
        let seg = make_segment(10, 20);
        assert_eq!(seg.local_frame(5), None);
    }

    #[test]
    fn local_frame_zero_start() {
        let seg = make_segment(0, 10);
        assert_eq!(seg.local_frame(0), Some(0));
    }

    #[test]
    fn local_frame_last_valid() {
        let seg = make_segment(10, 20);
        assert_eq!(seg.local_frame(19), Some(9));
    }

    // ------------------------------------------------------------------
    // normalized_time tests
    // ------------------------------------------------------------------

    #[test]
    fn normalized_time_at_start() {
        let seg = make_segment(0, 100);
        let t = seg.normalized_time(0).expect("active");
        assert!((t - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn normalized_time_at_end() {
        let seg = make_segment(0, 100);
        // end_frame is exclusive, so frame 100 is NOT active
        assert!(seg.normalized_time(100).is_none());
    }

    #[test]
    fn normalized_time_at_middle() {
        let seg = make_segment(0, 100);
        let t = seg.normalized_time(50).expect("active");
        assert!((t - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn normalized_time_outside() {
        let seg = make_segment(10, 20);
        assert!(seg.normalized_time(5).is_none());
    }

    #[test]
    fn normalized_time_offset_start() {
        let seg = make_segment(20, 40);
        let t = seg.normalized_time(20).expect("active");
        assert!((t - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn normalized_time_offset_middle() {
        let seg = make_segment(20, 40);
        let t = seg.normalized_time(30).expect("active");
        assert!((t - 0.5).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Clone / Debug / Serialize tests
    // ------------------------------------------------------------------

    #[test]
    fn clone_segment() {
        let seg = make_segment(0, 10);
        let cloned = seg.clone();
        assert_eq!(seg, cloned);
    }

    #[test]
    fn debug_segment() {
        let seg = make_segment(0, 10);
        let debug = format!("{:?}", seg);
        assert!(debug.contains("TimelineSegment"));
    }

    #[test]
    fn serialize_roundtrip() {
        let seg = make_segment(0, 100);
        let json = serde_json::to_string(&seg).expect("serialize");
        let parsed: TimelineSegment = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(seg, parsed);
    }

    #[test]
    fn serialize_json_keys() {
        let seg = make_segment(0, 100);
        let json = serde_json::to_string(&seg).expect("serialize");
        assert!(json.contains("segment_id"));
        assert!(json.contains("start_frame"));
        assert!(json.contains("end_frame"));
        assert!(json.contains("duration_frames"));
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn single_frame_segment() {
        let seg = make_segment(5, 6);
        assert_eq!(seg.duration_frames, 1);
        assert!(seg.is_active_at(5));
        assert!(!seg.is_active_at(6));
    }

    #[test]
    fn large_frame_range() {
        let seg = make_segment(0, 1_000_000);
        assert_eq!(seg.duration_frames, 1_000_000);
        assert!(seg.is_active_at(999_999));
        assert!(!seg.is_active_at(1_000_000));
    }

    #[test]
    fn segment_without_asset() {
        let seg = TimelineSegment::new(
            "seg-1".into(),
            "track-1".into(),
            "scene-1".into(),
            "caption".into(),
            0,
            10,
            0,
            InterpolationMode::Linear,
            None,
            None,
            0,
            0,
        )
        .expect("valid");
        assert!(seg.asset_ref.is_none());
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_segment_production() {
        let source = include_str!("segment.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "segment.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_segment_production() {
        let source = include_str!("segment.rs");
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
                "segment.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_todo_or_fixme() {
        let source = include_str!("segment.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let upper = line.to_uppercase();
            assert!(
                !upper.contains("TODO"),
                "segment.rs line {}: TODO found",
                i + 1
            );
            assert!(
                !upper.contains("FIXME"),
                "segment.rs line {}: FIXME found",
                i + 1
            );
        }
    }

    #[test]
    fn make_segment_with_id_works() {
        let seg = make_segment_with_id("custom-id", 0, 10);
        assert_eq!(seg.segment_id, "custom-id");
    }
}
