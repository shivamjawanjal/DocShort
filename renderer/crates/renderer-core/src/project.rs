//! AITL project model.
//!
//! This module defines the Rust types that mirror the AITL JSON
//! document structure. All types implement [`serde::Deserialize`]
//! for parsing AITL input and [`serde::Serialize`] for deterministic
//! output.
//!
//! The types are intentionally flat and descriptive rather than
//! compact — readability and debuggability matter more than
//! serialization size in the renderer.

use indexmap::IndexMap;
use serde::{Deserialize, Serialize};

/// Top-level AITL project document.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Project {
    /// AITL schema version string (e.g. `"1.0"`).
    pub aitl_schema: String,

    /// The timeline containing scenes.
    pub timeline: Timeline,

    /// Asset declarations (optional — may be empty for minimal projects).
    #[serde(default)]
    pub assets: Vec<Asset>,

    /// Render configuration (optional — defaults applied if absent).
    #[serde(default)]
    pub render: RenderConfig,
}

/// A timeline is an ordered list of scenes.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Timeline {
    /// Ordered scenes.
    pub scenes: Vec<Scene>,
}

/// A scene groups tracks that share a time range.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Scene {
    /// Unique scene identifier.
    pub id: String,

    /// Time range of this scene within the project timeline.
    #[serde(rename = "time_range")]
    pub time_range: TimeRange,

    /// Tracks within this scene (video, audio, caption, effects).
    #[serde(default)]
    pub tracks: Vec<Track>,
}

/// A track holds an ordered sequence of segments of one type.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Track {
    /// Unique track identifier.
    pub id: String,

    /// Track type: `"video"`, `"audio"`, `"caption"`, or `"effects"`.
    #[serde(rename = "track_type")]
    pub track_type: String,

    /// Z-order for compositing (higher = on top). Defaults to 0.
    #[serde(default)]
    pub z_order: u32,

    /// Ordered segments on this track.
    #[serde(default)]
    pub segments: Vec<Segment>,
}

/// A segment is a contiguous portion of a track.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Segment {
    /// Time range of this segment within the track.
    #[serde(rename = "time_range")]
    pub time_range: TimeRange,

    /// Visual clip reference (for video tracks).
    #[serde(default)]
    pub clip: Option<Clip>,

    /// Caption text (for caption tracks).
    #[serde(default)]
    pub caption: Option<Caption>,

    /// Effects to apply to this segment.
    #[serde(default)]
    pub effects: Vec<Effect>,
}

/// A visual clip referencing an asset.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Clip {
    /// Reference to an asset ID declared in `project.assets`.
    #[serde(rename = "asset_ref")]
    pub asset_ref: String,

    /// Camera motion configuration (Ken Burns, pan, zoom).
    #[serde(default)]
    pub camera_motion: Option<CameraMotion>,
}

/// Camera motion configuration for a clip.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CameraMotion {
    /// Motion type: `"ken-burns"`, `"pan"`, `"zoom"`, `"static"`.
    #[serde(rename = "type")]
    pub motion_type: String,

    /// Easing function name (optional).
    #[serde(default)]
    pub easing: Option<String>,

    /// Keyframes for custom animation (optional).
    #[serde(default)]
    pub keyframes: Option<Vec<CameraKeyframe>>,
}

/// A single keyframe in a camera motion sequence.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CameraKeyframe {
    /// Time offset within the clip.
    pub time: RationalTime,

    /// Camera position `[x, y]` in normalized coordinates.
    pub position: [f64; 2],

    /// Zoom factor (1.0 = no zoom).
    pub zoom: f64,

    /// Rotation angle in degrees.
    pub rotation: f64,
}

/// A caption with optional word-level timing.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Caption {
    /// Caption text content.
    pub text: String,

    /// Word-level timing data (optional — for highlighted captions).
    #[serde(default)]
    pub words: Option<Vec<WordTiming>>,

    /// Caption styling (optional — defaults applied if absent).
    #[serde(default)]
    pub style: Option<CaptionStyle>,
}

/// Timing data for a single word in a caption.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct WordTiming {
    /// The word text.
    pub word: String,

    /// Start time of this word.
    #[serde(rename = "start_time")]
    pub start_time: RationalTime,

    /// End time of this word.
    #[serde(rename = "end_time")]
    pub end_time: RationalTime,
}

/// Styling configuration for captions.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct CaptionStyle {
    /// Font file path (optional — system default if absent).
    #[serde(default)]
    pub font_path: Option<String>,

    /// Font size in points.
    #[serde(default = "default_font_size")]
    pub font_size: u32,

    /// Text color as hex string (e.g. `"#FFFFFF"`).
    #[serde(default = "default_color")]
    pub color: String,

    /// Highlight color for the currently spoken word.
    #[serde(default = "default_highlight_color")]
    pub highlight_color: String,

    /// Stroke/outline color as hex string (optional).
    #[serde(default)]
    pub stroke_color: Option<String>,

    /// Stroke width in pixels (optional).
    #[serde(default)]
    pub stroke_width: Option<u32>,

    /// Position: `"bottom"` or `"top"`.
    #[serde(default = "default_position")]
    pub position: String,

    /// Bottom margin in pixels.
    #[serde(default = "default_margin_bottom")]
    pub margin_bottom: u32,

    /// Side margins in pixels.
    #[serde(default = "default_margin_sides")]
    pub margin_sides: u32,
}

fn default_font_size() -> u32 {
    32
}
fn default_color() -> String {
    "#FFFFFF".into()
}
fn default_highlight_color() -> String {
    "#FFD700".into()
}
fn default_position() -> String {
    "bottom".into()
}
fn default_margin_bottom() -> u32 {
    40
}
fn default_margin_sides() -> u32 {
    40
}

/// A visual effect applied to a segment.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Effect {
    /// Effect type name (e.g. `"drop_shadow"`, `"blur"`, `"color_grade"`).
    #[serde(rename = "effect_type")]
    pub effect_type: String,

    /// Effect parameters as key-value pairs.
    #[serde(default)]
    pub params: IndexMap<String, serde_json::Value>,
}

/// A time range defined by a start time and duration.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct TimeRange {
    /// Start time.
    #[serde(rename = "start_time")]
    pub start_time: RationalTime,

    /// Duration.
    pub duration: RationalTime,
}

/// A rational time value (value / rate).
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct RationalTime {
    /// Numerator (time value).
    pub value: f64,

    /// Denominator (rate, e.g. 24.0 for 24fps).
    pub rate: f64,
}

impl RationalTime {
    /// Convert to seconds.
    pub fn to_secs(&self) -> f64 {
        if self.rate == 0.0 {
            0.0
        } else {
            self.value / self.rate
        }
    }

    /// Convert to frames at the given FPS.
    pub fn to_frames(&self, fps: f64) -> u64 {
        let secs = self.to_secs();
        (secs * fps).round() as u64
    }
}

/// An asset declaration in the AITL document.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Asset {
    /// Unique asset identifier.
    pub id: String,

    /// Asset URL or file path.
    pub url: String,

    /// Asset type hint (optional).
    #[serde(default)]
    pub asset_type: Option<String>,
}

/// Render configuration.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct RenderConfig {
    /// Frames per second.
    #[serde(default = "default_fps")]
    pub fps: u32,

    /// Output resolution.
    #[serde(default)]
    pub resolution: Resolution,

    /// Video codec name.
    #[serde(default = "default_video_codec")]
    pub video_codec: String,

    /// Audio codec name.
    #[serde(default = "default_audio_codec")]
    pub audio_codec: String,

    /// Quality preset.
    #[serde(default = "default_quality")]
    pub quality: String,
}

fn default_fps() -> u32 {
    24
}
fn default_video_codec() -> String {
    "h264".into()
}
fn default_audio_codec() -> String {
    "aac".into()
}
fn default_quality() -> String {
    "high".into()
}

impl Default for RenderConfig {
    fn default() -> Self {
        Self {
            fps: default_fps(),
            resolution: Resolution::default(),
            video_codec: default_video_codec(),
            audio_codec: default_audio_codec(),
            quality: default_quality(),
        }
    }
}

/// Output resolution.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Resolution {
    /// Width in pixels.
    pub width: u32,

    /// Height in pixels.
    pub height: u32,
}

impl Default for Resolution {
    fn default() -> Self {
        Self {
            width: 1920,
            height: 1080,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // RationalTime tests
    // ------------------------------------------------------------------

    #[test]
    fn rational_time_to_secs() {
        let rt = RationalTime {
            value: 48.0,
            rate: 24.0,
        };
        assert!((rt.to_secs() - 2.0).abs() < f64::EPSILON);
    }

    #[test]
    fn rational_time_to_frames() {
        let rt = RationalTime {
            value: 48.0,
            rate: 24.0,
        };
        assert_eq!(rt.to_frames(24.0), 48);
    }

    #[test]
    fn rational_time_zero_rate() {
        let rt = RationalTime {
            value: 10.0,
            rate: 0.0,
        };
        assert!((rt.to_secs() - 0.0).abs() < f64::EPSILON);
    }

    // ------------------------------------------------------------------
    // Default tests
    // ------------------------------------------------------------------

    #[test]
    fn render_config_defaults() {
        let rc = RenderConfig::default();
        assert_eq!(rc.fps, 24);
        assert_eq!(rc.resolution.width, 1920);
        assert_eq!(rc.resolution.height, 1080);
        assert_eq!(rc.video_codec, "h264");
        assert_eq!(rc.audio_codec, "aac");
        assert_eq!(rc.quality, "high");
    }

    #[test]
    fn resolution_default() {
        let r = Resolution::default();
        assert_eq!(r.width, 1920);
        assert_eq!(r.height, 1080);
    }

    #[test]
    fn caption_style_defaults() {
        let cs = CaptionStyle {
            font_path: None,
            font_size: 0,
            color: String::new(),
            highlight_color: String::new(),
            stroke_color: None,
            stroke_width: None,
            position: String::new(),
            margin_bottom: 0,
            margin_sides: 0,
        };
        // Verify defaults via serde
        let json = "{}";
        let style: CaptionStyle = serde_json::from_str(json).unwrap();
        assert_eq!(style.font_size, 32);
        assert_eq!(style.color, "#FFFFFF");
        assert_eq!(style.highlight_color, "#FFD700");
        assert_eq!(style.position, "bottom");
        assert_eq!(style.margin_bottom, 40);
        assert_eq!(style.margin_sides, 40);
        let _ = cs;
    }

    // ------------------------------------------------------------------
    // Serialization round-trip tests
    // ------------------------------------------------------------------

    #[test]
    fn project_round_trip() {
        let project = Project {
            aitl_schema: "1.0".into(),
            timeline: Timeline {
                scenes: vec![Scene {
                    id: "scene-1".into(),
                    time_range: TimeRange {
                        start_time: RationalTime {
                            value: 0.0,
                            rate: 24.0,
                        },
                        duration: RationalTime {
                            value: 240.0,
                            rate: 24.0,
                        },
                    },
                    tracks: vec![],
                }],
            },
            assets: vec![Asset {
                id: "img-1".into(),
                url: "file:///img.png".into(),
                asset_type: Some("image".into()),
            }],
            render: RenderConfig::default(),
        };

        let json = serde_json::to_string(&project).unwrap();
        let parsed: Project = serde_json::from_str(&json).unwrap();
        assert_eq!(project, parsed);
    }

    #[test]
    fn project_minimal_json() {
        let json = r#"{
            "aitl_schema": "1.0",
            "timeline": { "scenes": [] }
        }"#;
        let project: Project = serde_json::from_str(json).unwrap();
        assert_eq!(project.aitl_schema, "1.0");
        assert!(project.timeline.scenes.is_empty());
        assert!(project.assets.is_empty());
        assert_eq!(project.render.fps, 24);
    }

    #[test]
    fn scene_with_tracks_round_trip() {
        let scene = Scene {
            id: "s1".into(),
            time_range: TimeRange {
                start_time: RationalTime {
                    value: 0.0,
                    rate: 24.0,
                },
                duration: RationalTime {
                    value: 48.0,
                    rate: 24.0,
                },
            },
            tracks: vec![Track {
                id: "t1".into(),
                track_type: "video".into(),
                z_order: 0,
                segments: vec![Segment {
                    time_range: TimeRange {
                        start_time: RationalTime {
                            value: 0.0,
                            rate: 24.0,
                        },
                        duration: RationalTime {
                            value: 48.0,
                            rate: 24.0,
                        },
                    },
                    clip: Some(Clip {
                        asset_ref: "img-1".into(),
                        camera_motion: Some(CameraMotion {
                            motion_type: "ken-burns".into(),
                            easing: Some("ease-in-out".into()),
                            keyframes: None,
                        }),
                    }),
                    caption: None,
                    effects: vec![],
                }],
            }],
        };

        let json = serde_json::to_string(&scene).unwrap();
        let parsed: Scene = serde_json::from_str(&json).unwrap();
        assert_eq!(scene, parsed);
    }

    #[test]
    fn segment_with_caption_round_trip() {
        let segment = Segment {
            time_range: TimeRange {
                start_time: RationalTime {
                    value: 0.0,
                    rate: 24.0,
                },
                duration: RationalTime {
                    value: 24.0,
                    rate: 24.0,
                },
            },
            clip: None,
            caption: Some(Caption {
                text: "Hello world".into(),
                words: Some(vec![
                    WordTiming {
                        word: "Hello".into(),
                        start_time: RationalTime {
                            value: 0.0,
                            rate: 24.0,
                        },
                        end_time: RationalTime {
                            value: 12.0,
                            rate: 24.0,
                        },
                    },
                    WordTiming {
                        word: "world".into(),
                        start_time: RationalTime {
                            value: 12.0,
                            rate: 24.0,
                        },
                        end_time: RationalTime {
                            value: 24.0,
                            rate: 24.0,
                        },
                    },
                ]),
                style: Some(CaptionStyle {
                    font_path: Some("/fonts/Roboto.ttf".into()),
                    font_size: 48,
                    color: "#FFFFFF".into(),
                    highlight_color: "#FFD700".into(),
                    stroke_color: Some("#000000".into()),
                    stroke_width: Some(2),
                    position: "bottom".into(),
                    margin_bottom: 40,
                    margin_sides: 40,
                }),
            }),
            effects: vec![Effect {
                effect_type: "drop_shadow".into(),
                params: {
                    let mut m = IndexMap::new();
                    m.insert("offset_x".into(), serde_json::json!(2));
                    m.insert("offset_y".into(), serde_json::json!(2));
                    m
                },
            }],
        };

        let json = serde_json::to_string(&segment).unwrap();
        let parsed: Segment = serde_json::from_str(&json).unwrap();
        assert_eq!(segment, parsed);
    }

    #[test]
    fn asset_round_trip() {
        let asset = Asset {
            id: "a1".into(),
            url: "file:///path/to/image.png".into(),
            asset_type: Some("image".into()),
        };
        let json = serde_json::to_string(&asset).unwrap();
        let parsed: Asset = serde_json::from_str(&json).unwrap();
        assert_eq!(asset, parsed);
    }

    #[test]
    fn asset_minimal() {
        let json = r#"{"id": "a1", "url": "file:///img.png"}"#;
        let asset: Asset = serde_json::from_str(json).unwrap();
        assert_eq!(asset.id, "a1");
        assert!(asset.asset_type.is_none());
    }

    #[test]
    fn effect_round_trip() {
        let effect = Effect {
            effect_type: "blur".into(),
            params: {
                let mut m = IndexMap::new();
                m.insert("radius".into(), serde_json::json!(5.0));
                m
            },
        };
        let json = serde_json::to_string(&effect).unwrap();
        let parsed: Effect = serde_json::from_str(&json).unwrap();
        assert_eq!(effect, parsed);
    }

    #[test]
    fn camera_keyframe_round_trip() {
        let kf = CameraKeyframe {
            time: RationalTime {
                value: 0.0,
                rate: 24.0,
            },
            position: [0.5, 0.5],
            zoom: 1.0,
            rotation: 0.0,
        };
        let json = serde_json::to_string(&kf).unwrap();
        let parsed: CameraKeyframe = serde_json::from_str(&json).unwrap();
        assert_eq!(kf, parsed);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_project_module() {
        let source = include_str!("project.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "project.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_project_source() {
        let source = include_str!("project.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "project.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }
}
