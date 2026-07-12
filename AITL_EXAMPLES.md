# AITL Examples

**AI Timeline Language v1.0 — Worked Examples**  
**Date:** 2026-07-12  

---

## Example 1: Minimal Project (Single Static Image + Narration)

A 30-second documentary with one image, narration audio, captions, and background music.

**File:** `minimal-doc.aitl.json`

```json
{
  "aitl_schema": "Project.1",
  "metadata": {
    "title": "The Birth of Computing",
    "description": "30-second documentary on early computing history",
    "created": "2026-07-12T10:00:00Z",
    "author": "DocShort Planner v0.1"
  },
  "timeline": {
    "aitl_schema": "Timeline.1",
    "scenes": [
      {
        "aitl_schema": "Scene.1",
        "id": "scene-001",
        "name": "Introduction",
        "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 },
        "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
        "tracks": [
          {
            "aitl_schema": "Track.1",
            "id": "track-video-main",
            "kind": "video",
            "segments": [
              {
                "aitl_schema": "Clip.1",
                "id": "clip-main-image",
                "name": "Early Computer",
                "asset_id": "img-eniac",
                "source_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "transform": {
                  "aitl_schema": "Transform.1",
                  "position": { "x": 960, "y": 540 },
                  "scale": { "x": 1.0, "y": 1.0 },
                  "opacity": 1.0,
                  "anchor": { "x": 0.5, "y": 0.5 }
                },
                "camera_motion": {
                  "aitl_schema": "CameraMotion.1",
                  "start_frame": {
                    "position": { "x": 0.0, "y": 0.0 },
                    "scale": 1.0,
                    "rotation": 0.0
                  },
                  "end_frame": {
                    "position": { "x": 0.03, "y": 0.02 },
                    "scale": 1.08,
                    "rotation": 0.0
                  },
                  "easing": "ease-in-out-cubic",
                  "motion_type": "ken-burns-slow-in"
                }
              },
              {
                "aitl_schema": "Caption.1",
                "id": "cap-line-1",
                "text": "The first electronic computers filled entire rooms.",
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 360, "rate": 24 }
                },
                "words": [
                  { "text": "The", "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 8, "rate": 24 } },
                  { "text": "first", "start_time": { "aitl_schema": "RationalTime.1", "value": 8, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 10, "rate": 24 } },
                  { "text": "electronic", "start_time": { "aitl_schema": "RationalTime.1", "value": 18, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 14, "rate": 24 } },
                  { "text": "computers", "start_time": { "aitl_schema": "RationalTime.1", "value": 32, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 16, "rate": 24 } },
                  { "text": "filled", "start_time": { "aitl_schema": "RationalTime.1", "value": 48, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 12, "rate": 24 } },
                  { "text": "entire", "start_time": { "aitl_schema": "RationalTime.1", "value": 60, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 10, "rate": 24 } },
                  { "text": "rooms.", "start_time": { "aitl_schema": "RationalTime.1", "value": 70, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 14, "rate": 24 } }
                ],
                "style": {
                  "aitl_schema": "CaptionStyle.1",
                  "position": "bottom-center",
                  "font_family": "Inter",
                  "font_size": 48,
                  "font_weight": 600,
                  "text_color": { "r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0 },
                  "background_color": { "r": 0.0, "g": 0.0, "b": 0.0, "a": 0.5 },
                  "highlight_current_word": true,
                  "highlight_color": { "r": 1.0, "g": 0.84, "b": 0.0, "a": 1.0 }
                },
                "playback_behavior": "karaoke"
              },
              {
                "aitl_schema": "Caption.1",
                "id": "cap-line-2",
                "text": "ENIAC weighed thirty tons.",
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 360, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 360, "rate": 24 }
                },
                "words": [
                  { "text": "ENIAC", "start_time": { "aitl_schema": "RationalTime.1", "value": 360, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 } },
                  { "text": "weighed", "start_time": { "aitl_schema": "RationalTime.1", "value": 384, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 18, "rate": 24 } },
                  { "text": "thirty", "start_time": { "aitl_schema": "RationalTime.1", "value": 402, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 14, "rate": 24 } },
                  { "text": "tons.", "start_time": { "aitl_schema": "RationalTime.1", "value": 416, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 20, "rate": 24 } }
                ],
                "style": {
                  "aitl_schema": "CaptionStyle.1",
                  "position": "bottom-center",
                  "font_family": "Inter",
                  "font_size": 48,
                  "font_weight": 600,
                  "text_color": { "r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0 },
                  "background_color": { "r": 0.0, "g": 0.0, "b": 0.0, "a": 0.5 },
                  "highlight_current_word": true,
                  "highlight_color": { "r": 1.0, "g": 0.84, "b": 0.0, "a": 1.0 }
                },
                "playback_behavior": "karaoke"
              }
            ],
            "effects": [],
            "metadata": {}
          },
          {
            "aitl_schema": "Track.1",
            "id": "track-audio-narration",
            "kind": "audio",
            "segments": [
              {
                "aitl_schema": "NarrationClip.1",
                "id": "nar-main",
                "asset_id": "narration-wav",
                "source_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "voice": "default-male",
                "volume": 1.0,
                "effects": []
              }
            ],
            "effects": [],
            "metadata": {}
          },
          {
            "aitl_schema": "Track.1",
            "id": "track-audio-music",
            "kind": "audio",
            "segments": [
              {
                "aitl_schema": "MusicClip.1",
                "id": "mus-bg",
                "asset_id": "bg-music",
                "source_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "volume": 0.25,
                "duck_groups": ["nar-main"],
                "fade_in": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 },
                "fade_out": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 }
              }
            ],
            "effects": [],
            "metadata": {}
          }
        ],
        "transitions": [
          {
            "aitl_schema": "Transition.1",
            "id": "trans-out",
            "transition_type": "fade-to-black",
            "duration": { "aitl_schema": "RationalTime.1", "value": 12, "rate": 24 },
            "direction": "out"
          }
        ],
        "metadata": {
          "scene_type": "intro",
          "narrative_role": "hook"
        }
      }
    ],
    "global_start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 }
  },
  "assets": {
    "img-eniac": {
      "aitl_schema": "ImageAsset.1",
      "id": "img-eniac",
      "src": "file://assets/images/eniac.jpg",
      "width": 1920,
      "height": 1080,
      "checksum": "sha256:a665a45920422f9d417e4867efdc4fb8a04a1f3fff1fa07e998e86f7f7a27ae3"
    },
    "narration-wav": {
      "aitl_schema": "AudioAsset.1",
      "id": "narration-wav",
      "src": "file://assets/audio/narration.wav",
      "channels": 1,
      "sample_rate": 44100,
      "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 },
      "checksum": "sha256:03ac674216f3e15c761ee1a5e255f067953623c8b388b4459e13f978d7c846f4"
    },
    "bg-music": {
      "aitl_schema": "AudioAsset.1",
      "id": "bg-music",
      "src": "file://assets/audio/cinematic-underscore.mp3",
      "channels": 2,
      "sample_rate": 44100,
      "duration": { "aitl_schema": "RationalTime.1", "value": 2880, "rate": 24 },
      "checksum": "sha256:d7a8fbb307d7809469ca9abcb0082e4f8d5651e46d3cdb762d02d0bf37c9e592"
    }
  },
  "render": {
    "aitl_schema": "RenderConfig.1",
    "output_path": "output/the-birth-of-computing.mp4",
    "format": "mp4",
    "video": {
      "codec": "h264",
      "width": 1920,
      "height": 1080,
      "frame_rate": 24,
      "bitrate": "8M",
      "crf": 23,
      "preset": "medium",
      "pixel_format": "yuv420p",
      "profile": "high",
      "level": "4.2",
      "keyframe_interval": 48
    },
    "audio": {
      "codec": "aac",
      "bitrate": "192k",
      "sample_rate": 44100,
      "channels": 2
    }
  }
}
```

---

## Example 2: Multi-Scene Documentary with Transitions

A 90-second documentary with 3 scenes, multiple images per scene, transitions between scenes, and animated text overlays.

**File:** `rise-of-ai.aitl.json`

```json
{
  "aitl_schema": "Project.1",
  "metadata": {
    "title": "The Rise of Artificial Intelligence",
    "description": "90-second documentary covering the history and future of AI",
    "created": "2026-07-12T14:30:00Z",
    "author": "DocShort Planner v0.1"
  },
  "timeline": {
    "aitl_schema": "Timeline.1",
    "scenes": [
      {
        "aitl_schema": "Scene.1",
        "id": "scene-001",
        "name": "Introduction — What is AI?",
        "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 },
        "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
        "tracks": [
          {
            "aitl_schema": "Track.1",
            "id": "track-video",
            "kind": "video",
            "segments": [
              {
                "aitl_schema": "Clip.1",
                "id": "clip-brain",
                "name": "Brain vs Computer",
                "asset_id": "img-brain-circuit",
                "source_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "transform": {
                  "aitl_schema": "Transform.1",
                  "position": { "x": 960, "y": 540 },
                  "scale": { "x": 1.0, "y": 1.0 },
                  "opacity": 1.0,
                  "anchor": { "x": 0.5, "y": 0.5 }
                },
                "camera_motion": {
                  "aitl_schema": "CameraMotion.1",
                  "start_frame": { "position": { "x": 0.0, "y": 0.0 }, "scale": 1.0, "rotation": 0.0 },
                  "end_frame": { "position": { "x": 0.02, "y": 0.01 }, "scale": 1.1, "rotation": 0.0 },
                  "easing": "ease-in-out-cubic",
                  "motion_type": "ken-burns-slow-in"
                }
              },
              {
                "aitl_schema": "Text.1",
                "id": "txt-title",
                "content": "THE RISE OF ARTIFICIAL INTELLIGENCE",
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 48, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 240, "rate": 24 }
                },
                "position": { "x": 960, "y": 120 },
                "anchor": { "x": 0.5, "y": 0.5 },
                "style": {
                  "aitl_schema": "TextStyle.1",
                  "font_family": "Playfair Display",
                  "font_size": 64,
                  "font_weight": 700,
                  "text_color": { "r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0 },
                  "alignment": "center",
                  "transform": "uppercase",
                  "letter_spacing": 4.0
                },
                "animation_in": {
                  "aitl_schema": "Animation.1",
                  "keyframes": [
                    {
                      "time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                      "values": { "opacity": 0.0, "position.y": 180 },
                      "easing": "ease-out-cubic"
                    },
                    {
                      "time": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 },
                      "values": { "opacity": 1.0, "position.y": 120 },
                      "easing": "ease-out-cubic"
                    }
                  ]
                }
              }
            ],
            "effects": [
              {
                "aitl_schema": "Effect.1",
                "id": "eff-vignette",
                "effect_type": "shader",
                "enabled": true,
                "parameters": {
                  "shader_name": "vignette",
                  "intensity": 0.3,
                  "radius": 0.8
                }
              }
            ],
            "metadata": {}
          },
          {
            "aitl_schema": "Track.1",
            "id": "track-captions",
            "kind": "video",
            "segments": [
              {
                "aitl_schema": "Caption.1",
                "id": "cap-intro",
                "text": "Artificial intelligence is reshaping our world.",
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 288, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 432, "rate": 24 }
                },
                "words": [
                  { "text": "Artificial", "start_time": { "aitl_schema": "RationalTime.1", "value": 288, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 } },
                  { "text": "intelligence", "start_time": { "aitl_schema": "RationalTime.1", "value": 312, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 30, "rate": 24 } },
                  { "text": "is", "start_time": { "aitl_schema": "RationalTime.1", "value": 342, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 10, "rate": 24 } },
                  { "text": "reshaping", "start_time": { "aitl_schema": "RationalTime.1", "value": 352, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 } },
                  { "text": "our", "start_time": { "aitl_schema": "RationalTime.1", "value": 376, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 10, "rate": 24 } },
                  { "text": "world.", "start_time": { "aitl_schema": "RationalTime.1", "value": 386, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 } }
                ],
                "style": {
                  "aitl_schema": "CaptionStyle.1",
                  "position": "bottom-center",
                  "font_family": "Inter",
                  "font_size": 48,
                  "font_weight": 600,
                  "text_color": { "r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0 },
                  "background_color": { "r": 0.0, "g": 0.0, "b": 0.0, "a": 0.5 },
                  "highlight_current_word": true,
                  "highlight_color": { "r": 1.0, "g": 0.84, "b": 0.0, "a": 1.0 }
                },
                "playback_behavior": "karaoke"
              }
            ],
            "effects": [],
            "metadata": {}
          },
          {
            "aitl_schema": "Track.1",
            "id": "track-audio-narration",
            "kind": "audio",
            "segments": [
              {
                "aitl_schema": "NarrationClip.1",
                "id": "nar-intro",
                "asset_id": "narration-intro",
                "source_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "voice": "default-male",
                "volume": 1.0,
                "effects": []
              }
            ],
            "effects": [],
            "metadata": {}
          }
        ],
        "transitions": [
          {
            "aitl_schema": "Transition.1",
            "id": "trans-001-to-002",
            "transition_type": "crossfade",
            "duration": { "aitl_schema": "RationalTime.1", "value": 12, "rate": 24 },
            "direction": "in-out",
            "parameters": {}
          }
        ],
        "metadata": { "narrative_role": "hook" }
      },
      {
        "aitl_schema": "Scene.1",
        "id": "scene-002",
        "name": "Historical Context",
        "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 },
        "start_time": { "aitl_schema": "RationalTime.1", "value": 708, "rate": 24 },
        "tracks": [
          {
            "aitl_schema": "Track.1",
            "id": "track-video-scene2",
            "kind": "video",
            "segments": [
              {
                "aitl_schema": "Clip.1",
                "id": "clip-turing",
                "name": "Alan Turing",
                "asset_id": "img-turing",
                "source_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 360, "rate": 24 }
                },
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 360, "rate": 24 }
                },
                "transform": {
                  "aitl_schema": "Transform.1",
                  "position": { "x": 960, "y": 540 },
                  "scale": { "x": 1.0, "y": 1.0 },
                  "opacity": 1.0
                },
                "camera_motion": {
                  "aitl_schema": "CameraMotion.1",
                  "start_frame": { "position": { "x": 0.0, "y": 0.0 }, "scale": 1.0, "rotation": 0.0 },
                  "end_frame": { "position": { "x": 0.04, "y": 0.0 }, "scale": 1.12, "rotation": 0.0 },
                  "easing": "ease-in-out-cubic",
                  "motion_type": "ken-burns-pan-right"
                }
              },
              {
                "aitl_schema": "Clip.1",
                "id": "clip-dartmouth",
                "name": "Dartmouth Conference",
                "asset_id": "img-dartmouth",
                "source_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 360, "rate": 24 }
                },
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 360, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 360, "rate": 24 }
                },
                "transform": {
                  "aitl_schema": "Transform.1",
                  "position": { "x": 960, "y": 540 },
                  "scale": { "x": 1.0, "y": 1.0 },
                  "opacity": 1.0
                },
                "camera_motion": {
                  "aitl_schema": "CameraMotion.1",
                  "motion_type": "ken-burns-slow-in"
                }
              }
            ],
            "effects": [],
            "metadata": {}
          },
          {
            "aitl_schema": "Track.1",
            "id": "track-captions-scene2",
            "kind": "video",
            "segments": [
              {
                "aitl_schema": "Caption.1",
                "id": "cap-turing",
                "text": "Alan Turing asked: Can machines think?",
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 336, "rate": 24 }
                },
                "words": [
                  { "text": "Alan", "start_time": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 12, "rate": 24 } },
                  { "text": "Turing", "start_time": { "aitl_schema": "RationalTime.1", "value": 36, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 18, "rate": 24 } },
                  { "text": "asked:", "start_time": { "aitl_schema": "RationalTime.1", "value": 54, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 14, "rate": 24 } },
                  { "text": "Can", "start_time": { "aitl_schema": "RationalTime.1", "value": 68, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 10, "rate": 24 } },
                  { "text": "machines", "start_time": { "aitl_schema": "RationalTime.1", "value": 78, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 20, "rate": 24 } },
                  { "text": "think?", "start_time": { "aitl_schema": "RationalTime.1", "value": 98, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 16, "rate": 24 } }
                ],
                "style": {
                  "aitl_schema": "CaptionStyle.1",
                  "position": "bottom-center",
                  "font_family": "Inter",
                  "font_size": 48,
                  "font_weight": 600,
                  "text_color": { "r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0 },
                  "background_color": { "r": 0.0, "g": 0.0, "b": 0.0, "a": 0.5 },
                  "highlight_current_word": true,
                  "highlight_color": { "r": 1.0, "g": 0.84, "b": 0.0, "a": 1.0 }
                },
                "playback_behavior": "karaoke"
              }
            ],
            "effects": [],
            "metadata": {}
          },
          {
            "aitl_schema": "Track.1",
            "id": "track-audio-narration-scene2",
            "kind": "audio",
            "segments": [
              {
                "aitl_schema": "NarrationClip.1",
                "id": "nar-history",
                "asset_id": "narration-history",
                "source_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "voice": "default-male",
                "volume": 1.0
              }
            ],
            "effects": [],
            "metadata": {}
          }
        ],
        "transitions": [],
        "metadata": { "narrative_role": "context" }
      },
      {
        "aitl_schema": "Scene.1",
        "id": "scene-003",
        "name": "Modern AI",
        "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 },
        "start_time": { "aitl_schema": "RationalTime.1", "value": 1416, "rate": 24 },
        "tracks": [
          {
            "aitl_schema": "Track.1",
            "id": "track-video-scene3",
            "kind": "video",
            "segments": [
              {
                "aitl_schema": "Clip.1",
                "id": "clip-ai-modern",
                "name": "Modern AI",
                "asset_id": "img-ai-modern",
                "source_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "transform": {
                  "aitl_schema": "Transform.1",
                  "position": { "x": 960, "y": 540 },
                  "scale": { "x": 1.0, "y": 1.0 },
                  "opacity": 1.0
                },
                "camera_motion": {
                  "aitl_schema": "CameraMotion.1",
                  "motion_type": "drift"
                }
              }
            ],
            "effects": [],
            "metadata": {}
          },
          {
            "aitl_schema": "Track.1",
            "id": "track-captions-scene3",
            "kind": "video",
            "segments": [
              {
                "aitl_schema": "Caption.1",
                "id": "cap-modern",
                "text": "Today AI writes, creates, and explores worlds.",
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 100, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 400, "rate": 24 }
                },
                "words": [
                  { "text": "Today", "start_time": { "aitl_schema": "RationalTime.1", "value": 100, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 14, "rate": 24 } },
                  { "text": "AI", "start_time": { "aitl_schema": "RationalTime.1", "value": 114, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 10, "rate": 24 } },
                  { "text": "writes,", "start_time": { "aitl_schema": "RationalTime.1", "value": 124, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 18, "rate": 24 } },
                  { "text": "creates,", "start_time": { "aitl_schema": "RationalTime.1", "value": 142, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 20, "rate": 24 } },
                  { "text": "and", "start_time": { "aitl_schema": "RationalTime.1", "value": 162, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 10, "rate": 24 } },
                  { "text": "explores", "start_time": { "aitl_schema": "RationalTime.1", "value": 172, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 20, "rate": 24 } },
                  { "text": "worlds.", "start_time": { "aitl_schema": "RationalTime.1", "value": 192, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 } }
                ],
                "style": {
                  "aitl_schema": "CaptionStyle.1",
                  "position": "bottom-center",
                  "font_family": "Inter",
                  "font_size": 48,
                  "font_weight": 600,
                  "text_color": { "r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0 },
                  "background_color": { "r": 0.0, "g": 0.0, "b": 0.0, "a": 0.5 },
                  "highlight_current_word": true,
                  "highlight_color": { "r": 1.0, "g": 0.84, "b": 0.0, "a": 1.0 }
                },
                "playback_behavior": "karaoke"
              },
              {
                "aitl_schema": "Caption.1",
                "id": "cap-outro",
                "text": "This is just the beginning.",
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 600, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 120, "rate": 24 }
                },
                "words": [
                  { "text": "This", "start_time": { "aitl_schema": "RationalTime.1", "value": 600, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 10, "rate": 24 } },
                  { "text": "is", "start_time": { "aitl_schema": "RationalTime.1", "value": 610, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 8, "rate": 24 } },
                  { "text": "just", "start_time": { "aitl_schema": "RationalTime.1", "value": 618, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 10, "rate": 24 } },
                  { "text": "the", "start_time": { "aitl_schema": "RationalTime.1", "value": 628, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 8, "rate": 24 } },
                  { "text": "beginning.", "start_time": { "aitl_schema": "RationalTime.1", "value": 636, "rate": 24 }, "duration": { "aitl_schema": "RationalTime.1", "value": 20, "rate": 24 } }
                ],
                "style": {
                  "aitl_schema": "CaptionStyle.1",
                  "position": "bottom-center",
                  "font_family": "Inter",
                  "font_size": 48,
                  "font_weight": 600,
                  "text_color": { "r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0 },
                  "background_color": { "r": 0.0, "g": 0.0, "b": 0.0, "a": 0.5 },
                  "highlight_current_word": true,
                  "highlight_color": { "r": 1.0, "g": 0.84, "b": 0.0, "a": 1.0 }
                },
                "playback_behavior": "karaoke"
              }
            ],
            "effects": [],
            "metadata": {}
          },
          {
            "aitl_schema": "Track.1",
            "id": "track-audio-narration-scene3",
            "kind": "audio",
            "segments": [
              {
                "aitl_schema": "NarrationClip.1",
                "id": "nar-modern",
                "asset_id": "narration-modern",
                "source_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "timeline_range": {
                  "aitl_schema": "TimeRange.1",
                  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
                  "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
                },
                "voice": "default-male",
                "volume": 1.0
              }
            ],
            "effects": [],
            "metadata": {}
          }
        ],
        "transitions": [
          {
            "aitl_schema": "Transition.1",
            "id": "trans-scene3-end",
            "transition_type": "fade-to-black",
            "duration": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 },
            "direction": "out"
          }
        ],
        "metadata": { "narrative_role": "climax-and-outro" }
      }
    ],
    "global_start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 }
  },
  "assets": {
    "img-brain-circuit": {
      "aitl_schema": "ImageAsset.1", "id": "img-brain-circuit",
      "src": "file://assets/images/brain-circuit.jpg",
      "width": 1920, "height": 1080
    },
    "img-turing": {
      "aitl_schema": "ImageAsset.1", "id": "img-turing",
      "src": "file://assets/images/alan-turing.jpg",
      "width": 1920, "height": 1080
    },
    "img-dartmouth": {
      "aitl_schema": "ImageAsset.1", "id": "img-dartmouth",
      "src": "file://assets/images/dartmouth-1956.jpg",
      "width": 1920, "height": 1080
    },
    "img-ai-modern": {
      "aitl_schema": "ImageAsset.1", "id": "img-ai-modern",
      "src": "file://assets/images/ai-modern.jpg",
      "width": 1920, "height": 1080
    },
    "narration-intro": {
      "aitl_schema": "AudioAsset.1", "id": "narration-intro",
      "src": "file://assets/audio/narration-intro.wav",
      "channels": 1, "sample_rate": 44100,
      "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
    },
    "narration-history": {
      "aitl_schema": "AudioAsset.1", "id": "narration-history",
      "src": "file://assets/audio/narration-history.wav",
      "channels": 1, "sample_rate": 44100,
      "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
    },
    "narration-modern": {
      "aitl_schema": "AudioAsset.1", "id": "narration-modern",
      "src": "file://assets/audio/narration-modern.wav",
      "channels": 1, "sample_rate": 44100,
      "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
    }
  },
  "render": {
    "aitl_schema": "RenderConfig.1",
    "output_path": "output/rise-of-ai-documentary.mp4",
    "format": "mp4",
    "video": {
      "codec": "h264", "width": 1920, "height": 1080,
      "frame_rate": 24, "bitrate": "8M", "crf": 23,
      "preset": "medium", "pixel_format": "yuv420p",
      "profile": "high", "level": "4.2"
    },
    "audio": {
      "codec": "aac", "bitrate": "192k",
      "sample_rate": 44100, "channels": 2
    }
  },
  "extensions": {
    "com.docshort.planner": {
      "version": "1.0",
      "generation_params": {
        "model": "grok-3",
        "temperature": 0.7,
        "duration_target_seconds": 90
      },
      "script_source": "The Rise of Artificial Intelligence"
    }
  }
}
```

---

## Example 3: Extensions and Plugin Data

Demonstrates how a third-party plugin stores custom data in the `extensions` namespace:

```json
{
  "aitl_schema": "Project.1",
  "metadata": {
    "title": "Demo with Plugin Data"
  },
  "timeline": {
    "aitl_schema": "Timeline.1",
    "scenes": []
  },
  "extensions": {
    "com.docshort.narrator": {
      "version": "1.0",
      "voice_profile": "documentary-narrator",
      "speed": 1.0,
      "pitch_adjustment": 0.0,
      "emphasis_tags": true
    },
    "com.docshort.visuals": {
      "version": "0.9",
      "source_preference": "pexels",
      "fallback_to_generation": true,
      "image_style": "photorealistic",
      "min_image_resolution": 1920
    },
    "com.custom.color-grader": {
      "version": "2.1",
      "lut_path": "file://assets/luts/documentary-warm.cube",
      "temperature_shift": -5,
      "contrast_boost": 1.15,
      "shadow_tint": { "r": 0.9, "g": 0.7, "b": 0.5, "a": 1.0 }
    },
    "com.custom.ai-reviewer": {
      "version": "0.1",
      "quality_checklist": [
        "no_audio_clipping",
        "captions_within_safe_zone",
        "minimum_shot_duration_2s",
        "ken_burns_ends_before_transition"
      ]
    },
    "motion_presets": {
      "dramatic-zoom-in": {
        "start_frame": { "position": { "x": 0.0, "y": 0.0 }, "scale": 1.0, "rotation": 0.0 },
        "end_frame": { "position": { "x": 0.08, "y": 0.05 }, "scale": 1.3, "rotation": 1.5 },
        "easing": "ease-in-out-cubic"
      }
    }
  },
  "render": {
    "aitl_schema": "RenderConfig.1",
    "output_path": "output/demo.mp4",
    "format": "mp4",
    "video": {
      "codec": "h264", "width": 1920, "height": 1080, "frame_rate": 24,
      "bitrate": "8M", "crf": 23, "preset": "medium",
      "pixel_format": "yuv420p"
    }
  }
}
```

---

## Example 4: Pipeline Stage Transitions (Narrator Output)

After the narrator stage processes Example 2, it adds generated assets to the AITL. This only modifies the `assets` section and adds a `NarrationClip` segment — the rest of the AITL stays the same.

**Stage 2 output (partial — assets only):**

```json
{
  "assets": {
    "img-brain-circuit": {
      "aitl_schema": "ImageAsset.1", "id": "img-brain-circuit",
      "src": "file://assets/images/brain-circuit.jpg",
      "width": 1920, "height": 1080
    },
    "img-turing": {
      "aitl_schema": "ImageAsset.1", "id": "img-turing",
      "src": "file://assets/images/alan-turing.jpg",
      "width": 1920, "height": 1080
    },
    "img-dartmouth": {
      "aitl_schema": "ImageAsset.1", "id": "img-dartmouth",
      "src": "file://assets/images/dartmouth-1956.jpg",
      "width": 1920, "height": 1080
    },
    "img-ai-modern": {
      "aitl_schema": "ImageAsset.1", "id": "img-ai-modern",
      "src": "file://assets/images/ai-modern.jpg",
      "width": 1920, "height": 1080
    },
    "narration-intro": {
      "aitl_schema": "AudioAsset.1", "id": "narration-intro",
      "src": "file://assets/audio/narration-intro.wav",
      "channels": 1, "sample_rate": 44100,
      "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
    },
    "narration-history": {
      "aitl_schema": "AudioAsset.1", "id": "narration-history",
      "src": "file://assets/audio/narration-history.wav",
      "channels": 1, "sample_rate": 44100,
      "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
    },
    "narration-modern": {
      "aitl_schema": "AudioAsset.1", "id": "narration-modern",
      "src": "file://assets/audio/narration-modern.wav",
      "channels": 1, "sample_rate": 44100,
      "duration": { "aitl_schema": "RationalTime.1", "value": 720, "rate": 24 }
    },
    "bg-music": {
      "aitl_schema": "AudioAsset.1", "id": "bg-music",
      "src": "file://assets/audio/cinematic-score.mp3",
      "channels": 2, "sample_rate": 44100,
      "duration": { "aitl_schema": "RationalTime.1", "value": 4320, "rate": 24 }
    }
  },
  "extensions": {
    "com.docshort.narrator": {
      "version": "1.0",
      "voice": "default-male",
      "model": "whisper-tts",
      "generated_at": "2026-07-12T14:31:15Z"
    }
  }
}
```

Note that the assets object in a pipeline stage output only contains the assets that stage is responsible for generating. The final stage merges all assets from all pipeline stages.
