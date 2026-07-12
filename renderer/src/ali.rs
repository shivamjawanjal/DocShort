/// AITL (AI Timeline Language) parsing and model types.

use serde::Deserialize;
use std::path::Path;

#[derive(Debug, Deserialize)]
pub struct Project {
    pub aitl_schema: String,
    pub timeline: Timeline,
    pub assets: Option<Vec<Asset>>,
    pub render: Option<RenderConfig>,
}

#[derive(Debug, Deserialize)]
pub struct Timeline {
    pub scenes: Vec<Scene>,
}

#[derive(Debug, Deserialize)]
pub struct Scene {
    pub id: String,
    #[serde(rename = "time_range")]
    pub time_range: Option<TimeRange>,
    pub tracks: Vec<Track>,
}

#[derive(Debug, Deserialize)]
pub struct Track {
    pub id: String,
    #[serde(rename = "track_type")]
    pub track_type: String,
    pub segments: Vec<Segment>,
}

#[derive(Debug, Deserialize)]
pub struct Segment {
    #[serde(rename = "time_range")]
    pub time_range: TimeRange,
    pub clip: Option<Clip>,
    pub caption: Option<Caption>,
}

#[derive(Debug, Deserialize)]
pub struct Clip {
    #[serde(rename = "asset_ref")]
    pub asset_ref: String,
    pub camera_motion: Option<CameraMotion>,
}

#[derive(Debug, Deserialize)]
pub struct CameraMotion {
    pub r#type: String,
}

#[derive(Debug, Deserialize)]
pub struct Caption {
    pub text: String,
}

#[derive(Debug, Deserialize)]
pub struct TimeRange {
    #[serde(rename = "start_time")]
    pub start_time: RationalTime,
    pub duration: RationalTime,
}

#[derive(Debug, Deserialize)]
pub struct RationalTime {
    pub value: f64,
    pub rate: f64,
}

#[derive(Debug, Deserialize)]
pub struct Asset {
    pub id: String,
    pub url: String,
}

#[derive(Debug, Deserialize)]
pub struct RenderConfig {
    pub fps: Option<u32>,
    pub resolution: Option<Resolution>,
}

#[derive(Debug, Deserialize)]
pub struct Resolution {
    pub width: u32,
    pub height: u32,
}

/// Parse an AITL JSON file into a Project struct.
pub fn parse_aitl(path: &Path) -> Result<Project, Box<dyn std::error::Error>> {
    let content = std::fs::read_to_string(path)?;
    let project: Project = serde_json::from_str(&content)?;
    Ok(project)
}
