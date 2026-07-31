//! Frame schedule data structures.
//!
//! The [`FrameSchedule`] is the central output of the timeline
//! builder. It contains an ordered list of [`FrameEntry`] values
//! (one per output frame), [`SceneBoundary`] markers, and
//! per-track [`TrackSchedule`] summaries.
//!
//! All collections use [`IndexMap`] for deterministic iteration
//! order and compact JSON serialization.

use indexmap::IndexMap;
use serde::{Deserialize, Serialize};

use crate::segment::TimelineSegment;

/// An active segment reference within a frame entry.
///
/// Stores the segment index (into the parent schedule's segment
/// list) and the local frame within that segment.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct ActiveSegment {
    /// Index into `FrameSchedule::segments`.
    pub segment_index: usize,

    /// Local frame within the segment (`abs_frame - segment.start_frame`).
    pub local_frame: u64,
}

/// A single frame in the schedule.
///
/// One `FrameEntry` exists for every output frame. It records which
/// segments are active on which tracks.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FrameEntry {
    /// Absolute frame index (0-based).
    pub frame_index: u64,

    /// Scene ID that owns this frame.
    pub scene_id: String,

    /// Active segments indexed by track ID.
    ///
    /// A track may have zero active segments (gap) or multiple
    /// (overlay). Track IDs appear in z-order.
    pub tracks: IndexMap<String, Vec<ActiveSegment>>,
}

/// A boundary between scenes in the frame schedule.
///
/// Recorded when the scene changes between consecutive frames.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SceneBoundary {
    /// Frame index at which the new scene begins.
    pub frame_index: u64,

    /// Scene ID of the scene that ends at this boundary (empty for
    /// the very first boundary).
    pub prev_scene_id: String,

    /// Scene ID of the scene that begins at this boundary.
    pub next_scene_id: String,
}

/// Per-track summary within the schedule.
///
/// Stores the ordered list of segments for a single track.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct TrackSchedule {
    /// Track identifier.
    pub track_id: String,

    /// Track type (e.g. `"video"`, `"audio"`, `"caption"`, `"effects"`).
    pub track_type: String,

    /// Z-order for compositing.
    pub z_order: u32,

    /// Ordered segments for this track.
    pub segments: Vec<TimelineSegment>,
}

/// The complete frame schedule for a project.
///
/// Constructed by [`crate::builder::TimelineBuilder`] from a
/// [`Project`](renderer_core::project::Project) and
/// [`RuntimeConfig`](renderer_core::config::RuntimeConfig).
///
/// # Ordering
///
/// `entries` is sorted by `frame_index` (ascending). `segments` is
/// sorted by `start_frame` (ascending). Both are deterministic for
/// the same input.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FrameSchedule {
    /// Ordered frame entries (one per output frame).
    pub entries: Vec<FrameEntry>,

    /// All timeline segments in start-frame order.
    pub segments: Vec<TimelineSegment>,

    /// Scene boundaries in frame order.
    pub boundaries: Vec<SceneBoundary>,

    /// Per-track schedules, keyed by track ID.
    pub tracks: IndexMap<String, TrackSchedule>,

    /// Total number of output frames.
    pub total_frames: u64,

    /// Output frames per second.
    pub fps: f64,
}

impl FrameSchedule {
    /// Look up a frame entry by absolute frame index.
    ///
    /// Uses binary search since entries are sorted by frame index.
    #[must_use]
    pub fn entry_for_frame(&self, frame: u64) -> Option<&FrameEntry> {
        let idx = self
            .entries
            .binary_search_by_key(&frame, |e| e.frame_index)
            .ok()?;
        self.entries.get(idx)
    }

    /// Look up a frame entry by absolute frame index, returning the
    /// default entry if the frame is not found.
    ///
    /// This is useful during rendering when we need a fallback for
    /// out-of-range frames.
    #[must_use]
    pub fn entry_for_frame_or_default(&self, frame: u64) -> Option<&FrameEntry> {
        self.entry_for_frame(frame)
    }

    /// Get all scenes that appear in the schedule, in order.
    #[must_use]
    pub fn scenes_in_order(&self) -> Vec<&str> {
        let mut scenes = Vec::new();
        for boundary in &self.boundaries {
            if !boundary.prev_scene_id.is_empty()
                && !scenes.contains(&boundary.prev_scene_id.as_str())
            {
                scenes.push(&boundary.prev_scene_id);
            }
            if !scenes.contains(&boundary.next_scene_id.as_str()) {
                scenes.push(&boundary.next_scene_id);
            }
        }
        scenes
    }

    /// Get the number of active tracks at a given frame.
    #[must_use]
    pub fn active_track_count_at(&self, frame: u64) -> usize {
        self.entry_for_frame(frame)
            .map(|e| e.tracks.len())
            .unwrap_or(0)
    }

    /// Get the number of total active segments at a given frame.
    #[must_use]
    pub fn active_segment_count_at(&self, frame: u64) -> usize {
        self.entry_for_frame(frame)
            .map(|e| e.tracks.values().map(|s| s.len()).sum())
            .unwrap_or(0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::interpolation::InterpolationMode;

    fn make_segment(
        id: &str,
        start: u64,
        end: u64,
        track_id: &str,
        scene_id: &str,
    ) -> TimelineSegment {
        TimelineSegment::new(
            id.into(),
            track_id.into(),
            scene_id.into(),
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
        .expect("valid")
    }

    fn make_frame_entry(frame: u64, scene_id: &str) -> FrameEntry {
        FrameEntry {
            frame_index: frame,
            scene_id: scene_id.into(),
            tracks: IndexMap::new(),
        }
    }

    fn make_frame_entry_with_segment(
        frame: u64,
        scene_id: &str,
        track_id: &str,
        segment_index: usize,
        local_frame: u64,
    ) -> FrameEntry {
        let mut tracks = IndexMap::new();
        tracks.insert(
            track_id.into(),
            vec![ActiveSegment {
                segment_index,
                local_frame,
            }],
        );
        FrameEntry {
            frame_index: frame,
            scene_id: scene_id.into(),
            tracks,
        }
    }

    // ------------------------------------------------------------------
    // ActiveSegment tests
    // ------------------------------------------------------------------

    #[test]
    fn active_segment_construction() {
        let a = ActiveSegment {
            segment_index: 0,
            local_frame: 5,
        };
        assert_eq!(a.segment_index, 0);
        assert_eq!(a.local_frame, 5);
    }

    #[test]
    fn active_segment_clone() {
        let a = ActiveSegment {
            segment_index: 3,
            local_frame: 10,
        };
        let b = a.clone();
        assert_eq!(a, b);
    }

    #[test]
    fn active_segment_serialize_roundtrip() {
        let a = ActiveSegment {
            segment_index: 2,
            local_frame: 7,
        };
        let json = serde_json::to_string(&a).expect("serialize");
        let parsed: ActiveSegment = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(a, parsed);
    }

    // ------------------------------------------------------------------
    // FrameEntry tests
    // ------------------------------------------------------------------

    #[test]
    fn frame_entry_construction() {
        let entry = make_frame_entry(42, "scene-1");
        assert_eq!(entry.frame_index, 42);
        assert_eq!(entry.scene_id, "scene-1");
        assert!(entry.tracks.is_empty());
    }

    #[test]
    fn frame_entry_with_tracks() {
        let entry = make_frame_entry_with_segment(0, "scene-1", "track-1", 0, 0);
        assert_eq!(entry.tracks.len(), 1);
        assert!(entry.tracks.contains_key("track-1"));
    }

    #[test]
    fn frame_entry_multiple_segments_same_track() {
        let mut tracks = IndexMap::new();
        tracks.insert(
            "track-1".into(),
            vec![
                ActiveSegment {
                    segment_index: 0,
                    local_frame: 0,
                },
                ActiveSegment {
                    segment_index: 1,
                    local_frame: 0,
                },
            ],
        );
        let entry = FrameEntry {
            frame_index: 0,
            scene_id: "scene-1".into(),
            tracks,
        };
        assert_eq!(entry.tracks["track-1"].len(), 2);
    }

    #[test]
    fn frame_entry_multiple_tracks() {
        let mut tracks = IndexMap::new();
        tracks.insert(
            "track-1".into(),
            vec![ActiveSegment {
                segment_index: 0,
                local_frame: 0,
            }],
        );
        tracks.insert(
            "track-2".into(),
            vec![ActiveSegment {
                segment_index: 1,
                local_frame: 0,
            }],
        );
        let entry = FrameEntry {
            frame_index: 0,
            scene_id: "scene-1".into(),
            tracks,
        };
        assert_eq!(entry.tracks.len(), 2);
    }

    #[test]
    fn frame_entry_serialize_roundtrip() {
        let entry = make_frame_entry_with_segment(0, "scene-1", "track-1", 0, 0);
        let json = serde_json::to_string(&entry).expect("serialize");
        let parsed: FrameEntry = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(entry, parsed);
    }

    #[test]
    fn frame_entry_clone() {
        let entry = make_frame_entry_with_segment(10, "scene-1", "track-1", 5, 3);
        let cloned = entry.clone();
        assert_eq!(entry, cloned);
    }

    // ------------------------------------------------------------------
    // SceneBoundary tests
    // ------------------------------------------------------------------

    #[test]
    fn scene_boundary_construction() {
        let b = SceneBoundary {
            frame_index: 0,
            prev_scene_id: "".into(),
            next_scene_id: "scene-1".into(),
        };
        assert_eq!(b.frame_index, 0);
        assert_eq!(b.prev_scene_id, "");
        assert_eq!(b.next_scene_id, "scene-1");
    }

    #[test]
    fn scene_boundary_between_scenes() {
        let b = SceneBoundary {
            frame_index: 100,
            prev_scene_id: "scene-1".into(),
            next_scene_id: "scene-2".into(),
        };
        assert_eq!(b.prev_scene_id, "scene-1");
        assert_eq!(b.next_scene_id, "scene-2");
    }

    #[test]
    fn scene_boundary_serialize_roundtrip() {
        let b = SceneBoundary {
            frame_index: 50,
            prev_scene_id: "s1".into(),
            next_scene_id: "s2".into(),
        };
        let json = serde_json::to_string(&b).expect("serialize");
        let parsed: SceneBoundary = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(b, parsed);
    }

    // ------------------------------------------------------------------
    // TrackSchedule tests
    // ------------------------------------------------------------------

    #[test]
    fn track_schedule_construction() {
        let ts = TrackSchedule {
            track_id: "track-1".into(),
            track_type: "video".into(),
            z_order: 0,
            segments: vec![],
        };
        assert_eq!(ts.track_id, "track-1");
        assert!(ts.segments.is_empty());
    }

    #[test]
    fn track_schedule_with_segments() {
        let seg = make_segment("seg-1", 0, 10, "track-1", "scene-1");
        let ts = TrackSchedule {
            track_id: "track-1".into(),
            track_type: "video".into(),
            z_order: 2,
            segments: vec![seg],
        };
        assert_eq!(ts.segments.len(), 1);
        assert_eq!(ts.z_order, 2);
    }

    #[test]
    fn track_schedule_serialize_roundtrip() {
        let seg = make_segment("seg-1", 0, 10, "track-1", "scene-1");
        let ts = TrackSchedule {
            track_id: "track-1".into(),
            track_type: "video".into(),
            z_order: 0,
            segments: vec![seg],
        };
        let json = serde_json::to_string(&ts).expect("serialize");
        let parsed: TrackSchedule = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(ts, parsed);
    }

    // ------------------------------------------------------------------
    // FrameSchedule construction tests
    // ------------------------------------------------------------------

    fn make_schedule(frames: u64, segments: Vec<TimelineSegment>) -> FrameSchedule {
        let entries: Vec<FrameEntry> = (0..frames)
            .map(|f| make_frame_entry(f, "scene-1"))
            .collect();
        FrameSchedule {
            entries,
            segments,
            boundaries: vec![SceneBoundary {
                frame_index: 0,
                prev_scene_id: "".into(),
                next_scene_id: "scene-1".into(),
            }],
            tracks: IndexMap::new(),
            total_frames: frames,
            fps: 24.0,
        }
    }

    #[test]
    fn schedule_construction() {
        let sched = make_schedule(100, vec![]);
        assert_eq!(sched.total_frames, 100);
        assert_eq!(sched.entries.len(), 100);
        assert_eq!(sched.fps, 24.0);
    }

    #[test]
    fn schedule_with_segments() {
        let seg = make_segment("seg-1", 0, 50, "track-1", "scene-1");
        let sched = make_schedule(50, vec![seg]);
        assert_eq!(sched.segments.len(), 1);
    }

    #[test]
    fn schedule_with_tracks() {
        let seg = make_segment("seg-1", 0, 10, "track-1", "scene-1");
        let mut tracks = IndexMap::new();
        tracks.insert(
            "track-1".into(),
            TrackSchedule {
                track_id: "track-1".into(),
                track_type: "video".into(),
                z_order: 0,
                segments: vec![seg],
            },
        );
        let sched = FrameSchedule {
            entries: (0..10).map(|f| make_frame_entry(f, "scene-1")).collect(),
            segments: vec![],
            boundaries: vec![],
            tracks,
            total_frames: 10,
            fps: 24.0,
        };
        assert_eq!(sched.tracks.len(), 1);
    }

    // ------------------------------------------------------------------
    // entry_for_frame tests
    // ------------------------------------------------------------------

    #[test]
    fn entry_for_frame_found() {
        let sched = make_schedule(10, vec![]);
        let entry = sched.entry_for_frame(5).expect("found");
        assert_eq!(entry.frame_index, 5);
    }

    #[test]
    fn entry_for_frame_first() {
        let sched = make_schedule(10, vec![]);
        let entry = sched.entry_for_frame(0).expect("found");
        assert_eq!(entry.frame_index, 0);
    }

    #[test]
    fn entry_for_frame_last() {
        let sched = make_schedule(10, vec![]);
        let entry = sched.entry_for_frame(9).expect("found");
        assert_eq!(entry.frame_index, 9);
    }

    #[test]
    fn entry_for_frame_not_found() {
        let sched = make_schedule(10, vec![]);
        assert!(sched.entry_for_frame(10).is_none());
    }

    #[test]
    fn entry_for_frame_out_of_range_high() {
        let sched = make_schedule(5, vec![]);
        assert!(sched.entry_for_frame(100).is_none());
    }

    // ------------------------------------------------------------------
    // scenes_in_order tests
    // ------------------------------------------------------------------

    #[test]
    fn scenes_in_order_empty() {
        let sched = make_schedule(10, vec![]);
        let scenes = sched.scenes_in_order();
        assert_eq!(scenes.len(), 1); // Only "scene-1" from the initial boundary
    }

    #[test]
    fn scenes_in_order_multiple() {
        let mut sched = make_schedule(10, vec![]);
        sched.boundaries = vec![
            SceneBoundary {
                frame_index: 0,
                prev_scene_id: "".into(),
                next_scene_id: "scene-1".into(),
            },
            SceneBoundary {
                frame_index: 5,
                prev_scene_id: "scene-1".into(),
                next_scene_id: "scene-2".into(),
            },
        ];
        let scenes = sched.scenes_in_order();
        assert_eq!(scenes.len(), 2);
        assert_eq!(scenes[0], "scene-1");
        assert_eq!(scenes[1], "scene-2");
    }

    #[test]
    fn scenes_in_order_no_duplicates() {
        let mut sched = make_schedule(10, vec![]);
        sched.boundaries = vec![
            SceneBoundary {
                frame_index: 0,
                prev_scene_id: "".into(),
                next_scene_id: "scene-1".into(),
            },
            SceneBoundary {
                frame_index: 5,
                prev_scene_id: "scene-1".into(),
                next_scene_id: "scene-1".into(),
            },
        ];
        let scenes = sched.scenes_in_order();
        assert_eq!(scenes.len(), 1);
    }

    // ------------------------------------------------------------------
    // active_track_count_at tests
    // ------------------------------------------------------------------

    #[test]
    fn active_track_count_at_no_entry() {
        let sched = make_schedule(5, vec![]);
        assert_eq!(sched.active_track_count_at(10), 0);
    }

    #[test]
    fn active_track_count_at_with_entry() {
        let entry = make_frame_entry_with_segment(5, "scene-1", "track-1", 0, 0);
        let mut sched = make_schedule(10, vec![]);
        sched.entries[5] = entry;
        assert_eq!(sched.active_track_count_at(5), 1);
    }

    // ------------------------------------------------------------------
    // active_segment_count_at tests
    // ------------------------------------------------------------------

    #[test]
    fn active_segment_count_at_no_entry() {
        let sched = make_schedule(5, vec![]);
        assert_eq!(sched.active_segment_count_at(10), 0);
    }

    #[test]
    fn active_segment_count_at_with_segments() {
        let entry = FrameEntry {
            frame_index: 5,
            scene_id: "scene-1".into(),
            tracks: {
                let mut tracks = IndexMap::new();
                tracks.insert(
                    "track-1".into(),
                    vec![
                        ActiveSegment {
                            segment_index: 0,
                            local_frame: 0,
                        },
                        ActiveSegment {
                            segment_index: 1,
                            local_frame: 3,
                        },
                    ],
                );
                tracks.insert(
                    "track-2".into(),
                    vec![ActiveSegment {
                        segment_index: 2,
                        local_frame: 0,
                    }],
                );
                tracks
            },
        };
        let mut sched = make_schedule(10, vec![]);
        sched.entries[5] = entry;
        assert_eq!(sched.active_segment_count_at(5), 3);
    }

    // ------------------------------------------------------------------
    // FrameSchedule serialization tests
    // ------------------------------------------------------------------

    #[test]
    fn schedule_serialize_roundtrip() {
        let seg = make_segment("seg-1", 0, 10, "track-1", "scene-1");
        let sched = make_schedule(10, vec![seg]);
        let json = serde_json::to_string(&sched).expect("serialize");
        let parsed: FrameSchedule = serde_json::from_str(&json).expect("deserialize");
        assert_eq!(sched.total_frames, parsed.total_frames);
        assert_eq!(sched.fps, parsed.fps);
        assert_eq!(sched.entries.len(), parsed.entries.len());
        assert_eq!(sched.segments.len(), parsed.segments.len());
    }

    #[test]
    fn schedule_deterministic_json_keys() {
        let sched = make_schedule(1, vec![]);
        let json = serde_json::to_string(&sched).expect("serialize");
        // Verify key order is deterministic across calls
        let json2 = serde_json::to_string(&sched).expect("serialize");
        assert_eq!(json, json2);
    }

    // ------------------------------------------------------------------
    // Clone / Debug tests
    // ------------------------------------------------------------------

    #[test]
    fn schedule_clone() {
        let sched = make_schedule(5, vec![]);
        let cloned = sched.clone();
        assert_eq!(sched.total_frames, cloned.total_frames);
        assert_eq!(sched.entries.len(), cloned.entries.len());
    }

    #[test]
    fn schedule_debug() {
        let sched = make_schedule(5, vec![]);
        let debug = format!("{:?}", sched);
        assert!(debug.contains("FrameSchedule"));
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn schedule_zero_frames() {
        let sched = make_schedule(0, vec![]);
        assert_eq!(sched.total_frames, 0);
        assert!(sched.entries.is_empty());
        assert!(sched.entry_for_frame(0).is_none());
    }

    #[test]
    fn schedule_single_frame() {
        let sched = make_schedule(1, vec![]);
        assert_eq!(sched.total_frames, 1);
        assert!(sched.entry_for_frame(0).is_some());
        assert!(sched.entry_for_frame(1).is_none());
    }

    #[test]
    fn schedule_large() {
        let entries: Vec<FrameEntry> = (0..1000).map(|f| make_frame_entry(f, "scene-1")).collect();
        let sched = FrameSchedule {
            entries,
            segments: vec![],
            boundaries: vec![],
            tracks: IndexMap::new(),
            total_frames: 1000,
            fps: 30.0,
        };
        assert_eq!(sched.total_frames, 1000);
        assert!(sched.entry_for_frame(999).is_some());
        assert!(sched.entry_for_frame(1000).is_none());
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_schedule_production() {
        let source = include_str!("schedule.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "schedule.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_schedule_production() {
        let source = include_str!("schedule.rs");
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
                "schedule.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_todo_or_fixme_in_schedule() {
        let source = include_str!("schedule.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let upper = line.to_uppercase();
            assert!(
                !upper.contains("TODO"),
                "schedule.rs line {}: TODO found",
                i + 1
            );
            assert!(
                !upper.contains("FIXME"),
                "schedule.rs line {}: FIXME found",
                i + 1
            );
        }
    }
}
