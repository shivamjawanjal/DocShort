# DocShort AI — Data Flow Architecture

**Version 1.1**
**Date:** 2026-07-27
**Changes:** ADR-004 — FFmpeg subprocess replaces C++ FFI as canonical media backend

---

## 1. Overview

Data flows through DocShort in a **linear feed-forward pipeline** with no cycles, no back-edges, and no shared mutable state between stages. Each stage reads an AITL document, transforms it, and writes a new AITL document. The final AITL is consumed by the Rust renderer to produce the output MP4.

---

## 2. Pipeline Data Flow

### 2.1 High-Level Pipeline

```
User Input ──► CLI ──► Config + Topic ──► Script Gen ──AITL──► Scene Planner ──AITL──►
    Narration Gen ──AITL──► Asset Selection ──AITL──► Timeline Gen ──AITL──► Render ──► MP4
```

### 2.2 Stage-by-Stage AITL Evolution

Each stage enriches the AITL document, never removing or overwriting data from previous stages. The AITL grows from a skeleton to a complete renderable document.

```
Stage 0: Script Generation
  Input:  Topic string, duration, tone
  Output: AITL with timeline skeleton
          {
            "aitl_schema": "Project.1",
            "metadata": { "topic": "...", "duration": 120, "tone": "educational" },
            "timeline": {
              "scenes": [
                { "id": "scene-001", "narration": "...", "visual_hint": "..." },
                { "id": "scene-002", "narration": "...", "visual_hint": "..." }
              ]
            }
          }

Stage 1: Scene Planning
  Input:  AITL with scenes + narration + visual hints
  Output: AITL enriched with timing, transitions, music cues
          {
            ...previous fields...,
            "timeline": {
              "scenes": [
                {
                  "id": "scene-001",
                  "narration": "...",
                  "visual_hint": "...",
                  "time_range": { "start_time": {"value":0,"rate":24}, "duration": {"value":120,"rate":24} },
                  "transition": "crossfade",
                  "music_hint": "inspiring-cinematic"
                }
              ]
            }
          }

Stage 2: Narration Generation
  Input:  AITL with timed scenes
  Output: AITL with narration audio references + word-level timings
          {
            ...previous fields...,
            "assets": {
              "narration-scene-001": {
                "type": "audio",
                "source": "generated",
                "url": "file:///projects/abc/audio/narration-scene-001.wav",
                "checksum": "sha256-abc123",
                "word_timings": [
                  { "word": "The", "start": 0.0, "end": 0.12 },
                  { "word": "history", "start": 0.13, "end": 0.35 }
                ]
              }
            },
            "timeline": {
              "scenes": [ ...scene data with captions referencing word_timings... ]
            }
          }

Stage 3: Asset Selection
  Input:  AITL with scenes + visual hints + narration assets
  Output: AITL with all media assets resolved (downloaded or generated)
          {
            ...previous fields...,
            "assets": {
              ...narration assets...,
              "img-intro-001": {
                "type": "image",
                "source": "pexels",
                "url": "file:///cache/pexels/abc123.jpg",
                "checksum": "sha256-def456",
                "dimensions": [1920, 1080]
              },
              "img-scene-002": {
                "type": "image",
                "source": "generated",
                "url": "file:///cache/sd/ghi789.png",
                "checksum": "sha256-ghi789",
                "dimensions": [1920, 1080]
              }
            }
          }

Stage 4: Timeline Generation (Final Assembly)
  Input:  AITL with scenes + assets + narration + music
  Output: Complete AITL with full timeline hierarchy, transforms, captions, render config
          {
            "aitl_schema": "Project.1",
            "metadata": { ... },
            "timeline": {
              "scenes": [
                {
                  "id": "scene-001",
                  "time_range": { ... },
                  "tracks": [
                    {
                      "id": "video-001",
                      "track_type": "video",
                      "segments": [
                        {
                          "time_range": { ... },
                          "clip": {
                            "asset_ref": "img-intro-001",
                            "transform": { "scale": 1.0, "position": [0, 0] },
                            "camera_motion": {
                              "type": "ken-burns-slow-in",
                              "start_frame": { "x":0.2, "y":0.2, "zoom":1.0 },
                              "end_frame": { "x":0.8, "y":0.8, "zoom":1.3 }
                            },
                            "effects": [
                              { "type": "drop_shadow", "params": { "offset": [2,2], "blur": 4 } }
                            ]
                          }
                        }
                      ]
                    },
                    {
                      "id": "caption-001",
                      "track_type": "caption",
                      "segments": [
                        {
                          "time_range": { ... },
                          "caption": {
                            "text": "The history of computing...",
                            "style": { "font": "Inter", "size": 36, "color": { "r":1,"g":1,"b":1,"a":1 } },
                            "behavior": "karaoke",
                            "word_timings": [ ... ]
                          }
                        }
                      ]
                    }
                  ]
                }
              ]
            },
            "assets": { ...all resolved assets... },
            "render": {
              "resolution": { "width": 1920, "height": 1080 },
              "fps": 24,
              "video_codec": "h264",
              "audio_codec": "aac",
              "quality": "high",
              "output_path": "/path/to/output.mp4"
            }
          }

Stage 5: Render (Rust)
  Input:  Complete AITL file (JSON)
  Output: Rendered MP4 file
  Flow:   Parse AITL → Resolve asset paths → For each scene, for each frame:
            → Load/move images (Motion Engine)
            → Composite all video tracks (Camera Engine)
            → Apply effects (Effects Engine)
            → Render captions (Subtitle Engine)
            → Mix audio with ducking (Audio Engine via FFmpeg subprocess)
            → Encode frame (FFmpeg Engine via FFmpeg subprocess)
            → Mux to MP4 (Exporter)
```

---

## 3. Asset Resolution Flow

Assets are resolved in two stages:

### 3.1 Narration Assets (Stage 2)

```
Script Text ──► TTS Engine ──► WAV file ──► Asset registration
                                    │
                                    ▼
                            Word-level timing extraction
                                    │
                                    ▼
                            Caption segment generation
```

### 3.2 Visual Assets (Stage 3)

```
Visual Hint ──► Asset Manager
                    │
                    ├──► Pexels API ──► Image ──► Cache
                    │                       │
                    │                       ▼
                    │                 Checksum + register
                    │
                    ├──► Unsplash API ──► Image ──► Cache
                    │                       │
                    │                       ▼
                    │                 Checksum + register
                    │
                    └──► Stable Diffusion ──► Image ──► Cache (fallback)
                                            │
                                            ▼
                                      Checksum + register
```

### 3.3 Asset Resolution During Render

```
AITL asset_ref ──► AssetCache::resolve(ref)
                        │
                        ├── url starts with "file://" ──► Read from cache path
                        │
                        ├── url starts with "generated://" ──► Generate on demand
                        │
                        └── url starts with "http" ──► Download (future)
```

---

## 4. Frame Rendering Loop

To avoid massive memory buffering in the FFmpeg muxer, the renderer does NOT dump scene-level audio at the end of a scene. Instead, it employs an interleaved packet flow: processing, encoding, and muxing video frames and corresponding audio samples in tight sequence on a frame-by-frame basis:

```rust
for scene in project.timeline.scenes:
    let scene_duration_frames = scene.duration.to_frames(render_config.video.frame_rate);
    let samples_per_frame = render_config.audio.sample_rate / render_config.video.frame_rate;
    
    for frame_idx in 0..scene_duration_frames {
        // --- PHASE 1: VIDEO PIPELINE ---
        let mut track_buffers = Vec::new();
        
        // 1.1 Process each video track segment active at this frame
        for track in scene.tracks where track.kind == "video" {
            if let Some(segment) = track.segment_at_frame(frame_idx) {
                let pixels = asset_cache.get(segment.asset_id);
                let transform = motion_engine.compute(segment.camera_motion, frame_idx, segment.timeline_range.duration);
                let warped_pixels = motion_engine.apply(pixels, transform, render_resolution);
                let filtered_pixels = effects_engine.apply(warped_pixels, segment.effects, render_resolution);
                track_buffers.push(TrackLayer { filtered_pixels, z_order: track.z_order });
            }
        }

        // 1.2 Composite all video tracks into a single background frame
        let mut final_frame = camera_engine.composite(track_buffers, render_resolution);

        // 1.3 Rasterize and overlay subtitles on the composited frame
        for track in scene.tracks where track.kind == "caption" {
            if let Some(segment) = track.segment_at_frame(frame_idx) {
                subtitle_engine.render(&mut final_frame, segment, frame_idx);
            }
        }

        // 1.4 Encode video frame and immediately write packet to muxer
        let video_packet = exporter.video_encoder.encode(final_frame);
        if let Some(pkt) = video_packet {
            exporter.muxer.write_packet(pkt);
        }

        // --- PHASE 2: AUDIO PIPELINE (INTERLEAVED) ---
        // 2.1 Calculate sample range for this frame
        let start_sample = frame_idx * samples_per_frame;
        
        // 2.2 Mix and duck only the audio tracks active during this specific frame's sample span
        let mixed_audio_buffer = audio_engine.mix_and_duck_span(
            scene.tracks, 
            start_sample, 
            samples_per_frame
        );
        
        // 2.3 Encode audio samples and immediately write packet to muxer
        let audio_packets = exporter.audio_encoder.encode(mixed_audio_buffer);
        for pkt in audio_packets {
            exporter.muxer.write_packet(pkt);
        }
    }
```

---

## 5. Audio Mixing Flow

```
For each audio track in scene:
    │
    ├── Narration Track (priority = 0)
    │   └── Decode narration WAV ──► float PCM buffer
    │
    ├── Music Track (priority = 1)  
    │   └── Decode music file ──► float PCM buffer
    │
    └── SFX Track (priority = 2, future)
        └── Decode SFX files ──► float PCM buffer

After decoding all tracks:
    │
    ├── Apply ducking: music gain reduced when narration is active
    │   └── audio_engine_duck(music_buffer, narration_buffer, -6.0dB, 50ms, 200ms)
    │
    ├── Apply fades per segment
    │   └── audio_engine_fade(narration_buffer, 100_samples, fade_in=True)
    │
    └── Mix all buffers
        └── audio_engine_mix([narration, music], [1.0, 0.7], 2, num_samples, channels)

Mixed PCM ──► audio_encoder_send_samples() ──► audio_encoder_receive_packet() ──► muxer
```

---

## 6. Plugin Hook Data Flow

Plugins intercept AITL data at defined hook points. The data flow through a hook point:

```
Stage Output (AITL dict)
    │
    ▼
Plugin Manager
    │
    ├── Hook: before_pipeline
    │   └── Plugin receives (config, topic) → may modify config
    │
    ├── Hook: after_script_generation
    │   └── Plugin receives (aitl_partial) → may add/modify fields
    │
    ├── Hook: after_asset_selection
    │   └── Plugin receives (aitl_with_assets) → may add/modify assets
    │
    ├── Hook: before_render
    │   └── Plugin receives (final_aitl) → may add extensions, modify render config
    │
    └── Hook: after_render
        └── Plugin receives (output_path, render_report) → read-only, logging
```

---

## 7. Progress Reporting Flow

During render, the Rust binary reports progress to stdout as JSON lines:

```
{"stage":"render","current":0,"total":150}
{"stage":"render","current":1,"total":150}
...
{"stage":"render","current":150,"total":150}
{"stage":"encode","current":0,"total":1}
{"stage":"encode","current":1,"total":1}
{"stage":"mux","current":0,"total":1}
{"stage":"mux","current":1,"total":1}
{"stage":"done","output":"/path/to/output.mp4","duration_seconds":120.0}
```

The Python Workflow Engine reads these lines from the subprocess stdout and forwards them to the Logging module and CLI progress display.

---

## 8. Error Data Flow

When a module encounters an error:

```
Module detects error
    │
    ├── Log error (Logging module)
    │
    ├── Wrap error context in AITL metadata.error
    │   {
    │     "metadata": {
    │       "errors": [
    │         { "stage": "asset_selection", "message": "No images found for query", "query": "..." }
    │       ]
    │     }
    │   }
    │
    └── Return error to Workflow Engine
        │
        ├── If retries remain → re-run stage
        │
        └── If no retries → abort pipeline, write partial AITL with error context
```

---

## 9. Data Flow Diagram (ASCII)

```
┌──────────────────────────────────────────────────────────────────────────┐
│                        DOCSHORT DATA FLOW                                │
├──────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  User Input                                                              │
│   topic: "History of Computing"                                          │
│   duration: 120                                                          │
│   tone: "educational"                                                    │
│       │                                                                  │
│       ▼                                                                  │
│  ┌─────────┐     ┌─────────┐     ┌───────────┐     ┌──────────┐        │
│  │  CLI    │────►│  Config │────►│  Workflow  │────►│  Script  │        │
│  │         │     │  Loader │     │  Engine    │     │  Gen     │        │
│  └─────────┘     └─────────┘     └───────────┘     └────┬─────┘        │
│                                                          │ AITL (scenes)│
│                                                          ▼              │
│                                                    ┌──────────┐        │
│                                                    │  Scene   │        │
│                                                    │  Planner │        │
│                                                    └────┬─────┘        │
│                                                         │ AITL (+timing)│
│                                                         ▼              │
│                                                    ┌──────────┐        │
│                                           ┌────────│ Narration│        │
│                                           │        │ Gen      │        │
│                                           │        └────┬─────┘        │
│                                           │             │ AITL (+audio)│
│                                           ▼             ▼              │
│                                    ┌──────────────────────────┐        │
│                                    │      Asset Manager       │        │
│                                    │  ┌────────┐ ┌────────┐  │        │
│                                    │  │ Pexels │ │   SD   │  │        │
│                                    │  └────────┘ └────────┘  │        │
│                                    └───────────┬──────────────┘        │
│                                                │ AITL (+assets)        │
│                                                ▼                       │
│                                    ┌──────────────────────┐            │
│                                    │   Timeline Generator │            │
│                                    │  (Final Assembly)    │            │
│                                    └──────────┬───────────┘            │
│                                               │ AITL (complete)        │
│                                               ▼                        │
│                                    ┌──────────────────────┐            │
│                                    │   AITL Validator     │            │
│                                    └──────────┬───────────┘            │
│                                               │ (validated)            │
│                                               ▼                        │
│                                    ╔══════════════════════╗            │
│                                    ║    RUST RENDERER     ║            │
│                                    ║  (subprocess)        ║            │
│                                    ╠══════════════════════╣            │
│                                    ║  Parse AITL          ║            │
│                                    ║  Resolve Assets      ║            │
│                                    ║  ┌──────────────┐    ║            │
│                                    ║  │ Motion Engine│    ║            │
│                                    ║  └──────┬───────┘    ║            │
│                                    ║         ▼            ║            │
│                                    ║  ┌──────────────┐    ║            │
│                                    ║  │Camera Engine │    ║            │
│                                    ║  └──────┬───────┘    ║            │
│                                    ║         ▼            ║            │
│                                    ║  ┌──────────────┐    ║            │
│                                    ║  │  Effects     │    ║            │
│                                    ║  │  Engine      │    ║            │
│                                    ║  └──────┬───────┘    ║            │
│                                    ║         ▼            ║            │
│                                    ║  ┌──────────────┐    ║  ┌──────┐  │
│                                    ║  │  Subtitle    │    ║  │Audio │  │
│                                    ║  │  Engine      │    ║  │Engine│  │
│                                    ║  └──────┬───────┘    ║  │(Rust) │  │
│                                    ║         │            ║  └──┬───┘  │
│                                    ║         ▼            ║     │      │
│                                    ║  ┌──────────────────┐║     │      │
│                                    ║  │   Exporter       │║◄────┘      │
│                                    ║  │ ┌──────────────┐ │║            │
│                                    ║  │ │FFmpeg (Rust)  │ │║            │
│                                    ║  │ └──────────────┘ │║            │
│                                    ║  └────────┬─────────┘║            │
│                                    ╚═══════════╪═══════════╝            │
│                                                │                        │
│                                                ▼                        │
│                                          ┌──────────┐                   │
│                                          │ MP4 File │                   │
│                                          └──────────┘                   │
│                                                                         │
└──────────────────────────────────────────────────────────────────────────┘
```
