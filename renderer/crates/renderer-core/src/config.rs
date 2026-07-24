//! Runtime configuration for the renderer.
//!
//! [`RuntimeConfig`] merges CLI arguments with per-request options
//! to produce the final configuration used during a render job.

use serde::{Deserialize, Serialize};

use crate::project::Resolution;

/// Runtime configuration derived from CLI args + request options.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct RuntimeConfig {
    /// Path to the input AITL JSON file.
    pub input_path: String,

    /// Path for the output MP4 file.
    pub output_path: String,

    /// Frames per second.
    pub fps: u32,

    /// Output resolution.
    pub resolution: Resolution,

    /// Video codec name.
    pub video_codec: String,

    /// Audio codec name.
    pub audio_codec: String,

    /// Quality preset.
    pub quality: String,

    /// Thread count (0 = auto).
    pub threads: u32,
}

impl RuntimeConfig {
    /// Create a runtime config from a request and optional overrides.
    pub fn from_request(
        input_path: &str,
        output_path: &str,
        options: &Option<RequestOptions>,
    ) -> Self {
        let opts = options.as_ref();
        Self {
            input_path: input_path.to_string(),
            output_path: output_path.to_string(),
            fps: opts.and_then(|o| o.fps).unwrap_or(24),
            resolution: opts.and_then(|o| o.resolution.clone()).unwrap_or_default(),
            video_codec: opts
                .and_then(|o| o.video_codec.clone())
                .unwrap_or_else(|| "h264".into()),
            audio_codec: opts
                .and_then(|o| o.audio_codec.clone())
                .unwrap_or_else(|| "aac".into()),
            quality: opts
                .and_then(|o| o.quality.clone())
                .unwrap_or_else(|| "high".into()),
            threads: opts.and_then(|o| o.threads).unwrap_or(0),
        }
    }
}

/// Optional rendering options from the request JSON.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct RequestOptions {
    /// Frames per second override.
    #[serde(default)]
    pub fps: Option<u32>,

    /// Resolution override.
    #[serde(default)]
    pub resolution: Option<Resolution>,

    /// Video codec override.
    #[serde(default)]
    pub video_codec: Option<String>,

    /// Audio codec override.
    #[serde(default)]
    pub audio_codec: Option<String>,

    /// Quality override.
    #[serde(default)]
    pub quality: Option<String>,

    /// Thread count override (0 = auto).
    #[serde(default)]
    pub threads: Option<u32>,
}

/// The IPC request structure read from stdin.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Request {
    /// Path to the input AITL file.
    pub input_path: String,

    /// Path for the output file.
    pub output_path: String,

    /// Optional rendering options.
    #[serde(default)]
    pub options: Option<RequestOptions>,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn runtime_config_from_request_no_options() {
        let cfg = RuntimeConfig::from_request("/in.json", "/out.mp4", &None);
        assert_eq!(cfg.input_path, "/in.json");
        assert_eq!(cfg.output_path, "/out.mp4");
        assert_eq!(cfg.fps, 24);
        assert_eq!(cfg.resolution.width, 1920);
        assert_eq!(cfg.resolution.height, 1080);
        assert_eq!(cfg.video_codec, "h264");
        assert_eq!(cfg.audio_codec, "aac");
        assert_eq!(cfg.quality, "high");
        assert_eq!(cfg.threads, 0);
    }

    #[test]
    fn runtime_config_from_request_with_options() {
        let opts = RequestOptions {
            fps: Some(30),
            resolution: Some(Resolution {
                width: 1280,
                height: 720,
            }),
            video_codec: Some("h265".into()),
            audio_codec: Some("mp3".into()),
            quality: Some("low".into()),
            threads: Some(8),
        };
        let cfg = RuntimeConfig::from_request("/in.json", "/out.mp4", &Some(opts));
        assert_eq!(cfg.fps, 30);
        assert_eq!(cfg.resolution.width, 1280);
        assert_eq!(cfg.video_codec, "h265");
        assert_eq!(cfg.audio_codec, "mp3");
        assert_eq!(cfg.quality, "low");
        assert_eq!(cfg.threads, 8);
    }

    #[test]
    fn runtime_config_from_request_partial_options() {
        let opts = RequestOptions {
            fps: Some(60),
            resolution: None,
            video_codec: None,
            audio_codec: None,
            quality: None,
            threads: None,
        };
        let cfg = RuntimeConfig::from_request("/in.json", "/out.mp4", &Some(opts));
        assert_eq!(cfg.fps, 60);
        assert_eq!(cfg.resolution.width, 1920);
        assert_eq!(cfg.video_codec, "h264");
    }

    #[test]
    fn request_round_trip() {
        let req = Request {
            input_path: "/input.aitl".into(),
            output_path: "/output.mp4".into(),
            options: Some(RequestOptions {
                fps: Some(30),
                resolution: Some(Resolution {
                    width: 1280,
                    height: 720,
                }),
                video_codec: None,
                audio_codec: None,
                quality: None,
                threads: None,
            }),
        };
        let json = serde_json::to_string(&req).unwrap();
        let parsed: Request = serde_json::from_str(&json).unwrap();
        assert_eq!(req, parsed);
    }

    #[test]
    fn request_minimal_json() {
        let json = r#"{"input_path": "/in.aitl", "output_path": "/out.mp4"}"#;
        let req: Request = serde_json::from_str(json).unwrap();
        assert_eq!(req.input_path, "/in.aitl");
        assert_eq!(req.output_path, "/out.mp4");
        assert!(req.options.is_none());
    }

    #[test]
    fn request_options_defaults() {
        let json = "{}";
        let opts: RequestOptions = serde_json::from_str(json).unwrap();
        assert!(opts.fps.is_none());
        assert!(opts.resolution.is_none());
        assert!(opts.video_codec.is_none());
        assert!(opts.audio_codec.is_none());
        assert!(opts.quality.is_none());
        assert!(opts.threads.is_none());
    }

    #[test]
    fn no_unsafe_in_config_module() {
        let source = include_str!("config.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "config.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_config_source() {
        let source = include_str!("config.rs");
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
                "config.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }
}
