# AITL — AI Timeline Language Specification

**Version 1.0**  
**Status:** Draft  
**Date:** 2026-07-12  
**Author:** Principal Systems Architect  

---

## 1. Introduction

The AI Timeline Language (AITL) is the single internal representation of a DocShort documentary project. Every AI agent in the DocShort pipeline communicates exclusively through AITL. Renderers never receive prompts or scripts — they receive only AITL.

AITL is a JSON-based format that describes every aspect of a documentary video: scenes, clips, images, narration, music, captions, camera motion, transitions, effects, rendering parameters, and export settings. It is designed to be human-readable, machine-parseable, versioned, extensible, and future-proof.

---

## 2. Design Principles

### 2.1 Single Representation

AITL is the only intermediate format in the pipeline. Every stage from planning to rendering reads and writes AITL. There is no parallel representation, no dual state, no implicit data.

### 2.2 Human Readable

AITL documents are formatted with indentation and meaningful key names. A developer should be able to open an AITL file and understand the documentary's structure within 30 seconds.

### 2.3 Machine Parseable

AITL is strict JSON. No comments, no trailing commas, no non-standard extensions. Any compliant JSON parser can read any valid AITL document.

### 2.4 Versioned

Every AITL document declares its format version. Every major object carries a schema identifier (`aitl_schema`) that allows per-type version evolution. Renderers and tools MUST check version compatibility before processing.

### 2.5 Extensible

Every object carries a `metadata` dictionary for tool-specific, plugin-specific, or experiment-specific data that does not belong in the core schema. Unknown keys in the core schema are tolerated (forward compatibility).

### 2.6 Complete

A renderer should never need to guess. Every piece of information required to produce the final MP4 is in the AITL document: asset references, timing, spatial layout, transitions, effects, audio mixing, and export parameters.

---

## 3. File Format

- **Encoding:** UTF-8
- **Extension:** `.aitl.json`
- **MIME type:** `application/vnd.docshort.aitl+json`
- **Indentation:** 2 spaces (recommended for human readability)
- **Line endings:** LF (Unix) or CRLF (Windows) — both valid

---

## 4. Document Structure

An AITL document is a single JSON object with two required top-level keys and four optional top-level keys:

```json
{
  "aitl_schema": "Project.1",
  "metadata": { ... },
  "timeline": { ... },
  "assets": { ... },
  "render": { ... },
  "extensions": { ... }
}
```

### 4.1 Top-Level Objects

| Key | Required | Type | Description |
|---|---|---|---|
| `aitl_schema` | **YES** | string | Declares the AITL schema type and version. Always `"Project.1"` for the root. |
| `metadata` | no | object | Arbitrary metadata. Used for pipeline provenance, tool-specific data, docstrings. |
| `timeline` | **YES** | object | The timeline object. Contains all scene, track, clip, and effect definitions. |
| `assets` | no | object | Asset library. Declares all external media referenced by the timeline. |
| `render` | no | object | Rendering and export configuration. |
| `extensions` | no | object | Third-party plugin data. Namespaced by reverse domain or UUID. |

---

## 5. The Timeline Model

The timeline is a nested tree structure.

```
Timeline
  └── scenes[]
        └── tracks[]
              └── segments[]
                    ├── clip        (media reference + transform + effects)
                    ├── caption     (subtitle overlay)
                    ├── text        (title / lower third)
                    ├── shape       (geometric overlay)
                    └── gap         (empty space)
```

### 5.1 RationalTime

All time values in AITL use the RationalTime model: a `value` (in ticks) and a `rate` (ticks per second). This avoids floating-point accumulation errors common with frame-count-based systems.

```json
{
  "aitl_schema": "RationalTime.1",
  "value": 2400,
  "rate": 24
}
```

This represents 2400 ticks at 24 ticks/second = 100 seconds.

### 5.2 TimeRange

A duration is a `RationalTime`. A time range includes a start time and a duration.

```json
{
  "aitl_schema": "TimeRange.1",
  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
  "duration": { "aitl_schema": "RationalTime.1", "value": 48, "rate": 24 }
}
```

### 5.3 Coordinate System

- Origin: top-left corner of the frame.
- X-axis: positive right.
- Y-axis: positive down.
- Z-axis: positive toward viewer (stacking order).
- Units: fractional pixels relative to the output frame size.

All positions, sizes, and transforms are expressed in pixels, not normalized coordinates.

Anchor points are relative to the object's own bounding box, where `(0, 0)` is top-left and `(1, 1)` is bottom-right. Default anchor is `(0.5, 0.5)` (center).

---

## 6. Scenes

A scene is a logical unit of the documentary. Each scene corresponds to one narrative beat. Scenes are rendered sequentially. Within a scene, tracks are composited in Z-order.

```json
{
  "aitl_schema": "Scene.1",
  "id": "scene-001",
  "name": "Introduction to AI",
  "duration": { "aitl_schema": "RationalTime.1", "value": 1800, "rate": 24 },
  "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
  "tracks": [],
  "transitions": [],
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `aitl_schema` | **YES** | string | Always `"Scene.1"`. |
| `id` | **YES** | string | Unique identifier within the timeline. |
| `name` | no | string | Human-readable scene name. |
| `duration` | **YES** | RationalTime | Duration of the scene. |
| `start_time` | **YES** | RationalTime | Start time of the scene relative to timeline time=0. |
| `tracks` | **YES** | array | Array of Track objects. Composited in Z-order (last = top). |
| `transitions` | no | array | Array of Transition objects that bridge this scene to the next. |
| `metadata` | no | object | Extensible metadata. |

---

## 7. Tracks

A track is a stack of segments arranged along the timeline. Tracks within a scene are composited in Z-order (last track in the array renders on top).

```json
{
  "aitl_schema": "Track.1",
  "id": "track-video-main",
  "name": "Main Video Track",
  "kind": "video",
  "segments": [],
  "effects": [],
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `aitl_schema` | **YES** | string | Always `"Track.1"`. |
| `id` | **YES** | string | Unique identifier within the scene. |
| `name` | no | string | Human-readable name. |
| `kind` | **YES** | string | `"video"` or `"audio"` — determines compositing behavior. |
| `segments` | **YES** | array | Array of segment objects (clip, caption, text, shape, gap). |
| `effects` | no | array | Array of Effect objects applied to the entire track. |
| `metadata` | no | object | Extensible metadata. |

---

## 8. Segments

### 8.1 Clip

A clip references a media asset from the asset library and applies a timeline transform.

```json
{
  "aitl_schema": "Clip.1",
  "id": "clip-001",
  "name": "AI_History_Image",
  "asset_id": "img-intro-001",
  "source_range": {
    "aitl_schema": "TimeRange.1",
    "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
    "duration": { "aitl_schema": "RationalTime.1", "value": 1800, "rate": 24 }
  },
  "timeline_range": {
    "aitl_schema": "TimeRange.1",
    "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
    "duration": { "aitl_schema": "RationalTime.1", "value": 1800, "rate": 24 }
  },
  "transform": { ... },
  "effects": [],
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `aitl_schema` | **YES** | string | Always `"Clip.1"`. |
| `id` | **YES** | string | Unique within the track. |
| `name` | no | string | Human-readable name. |
| `asset_id` | **YES** | string | References an asset in the top-level `assets` object. |
| `source_range` | **YES** | TimeRange | Region of the source asset to use. |
| `timeline_range` | **YES** | TimeRange | Position and duration on the timeline. May differ from source_range for speed changes. |
| `transform` | no | object | Transform object (position, scale, rotation, opacity, anchor). |
| `effects` | no | array | Array of per-clip Effect objects. |
| `metadata` | no | object | Extensible metadata. |

### 8.2 Caption

A caption is a subtitle overlay with animated word-level highlighting.

```json
{
  "aitl_schema": "Caption.1",
  "id": "cap-001",
  "text": "Artificial intelligence began as a dream.",
  "timeline_range": { ... },
  "words": [
    {
      "text": "Artificial",
      "start_time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
      "duration": { "aitl_schema": "RationalTime.1", "value": 12, "rate": 24 }
    }
  ],
  "style": { ... },
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `aitl_schema` | **YES** | string | Always `"Caption.1"`. |
| `id` | **YES** | string | Unique within the track. |
| `text` | **YES** | string | The full caption text. |
| `timeline_range` | **YES** | TimeRange | On-screen period. |
| `words` | **YES** | array | Array of Word objects with per-word timing for highlighting. |
| `style` | **YES** | object | CaptionStyle object. |
| `playback_behavior` | no | string | `"pop-on"` (default), `"karaoke"`, `"typewriter"`, `"fade-in-out"`. |
| `metadata` | no | object | Extensible metadata. |

### 8.3 Text

A text segment is a static or animated text overlay (title, lower third, label).

```json
{
  "aitl_schema": "Text.1",
  "id": "txt-001",
  "content": "The Rise of AI",
  "timeline_range": { ... },
  "position": { "x": 960, "y": 100 },
  "style": { ... },
  "animation_in": { ... },
  "animation_out": { ... },
  "effects": [],
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `aitl_schema` | **YES** | string | Always `"Text.1"`. |
| `id` | **YES** | string | Unique within the track. |
| `content` | **YES** | string | The text string. |
| `timeline_range` | **YES** | TimeRange | On-screen period. |
| `position` | **YES** | object | `{ x, y }` in pixels. |
| `style` | **YES** | object | TextStyle object. |
| `anchor` | no | object | Anchor point `{ x, y }` in normalized coords `[0,1]`. Default: `{0.5, 0.5}`. |
| `animation_in` | no | object | Animation keyframes for entrance. |
| `animation_out` | no | object | Animation keyframes for exit. |
| `effects` | no | array | Array of Effect objects. |
| `metadata` | no | object | Extensible metadata. |

### 8.4 Shape

A shape segment is a geometric overlay (rectangle, ellipse, line, polygon).

```json
{
  "aitl_schema": "Shape.1",
  "id": "shp-001",
  "shape_type": "rectangle",
  "bounds": { "x": 100, "y": 100, "width": 200, "height": 50 },
  "timeline_range": { ... },
  "fill": { ... },
  "stroke": { ... },
  "corner_radius": 8,
  "effects": [],
  "metadata": {}
}
```

### 8.5 Gap

A gap represents empty space in a track. It has no visual or audio content.

```json
{
  "aitl_schema": "Gap.1",
  "id": "gap-001",
  "timeline_range": { ... },
  "metadata": {}
}
```

---

## 9. Transform

The Transform object defines spatial properties for a clip or text segment.

```json
{
  "aitl_schema": "Transform.1",
  "position": { "x": 960, "y": 540 },
  "scale": { "x": 1.0, "y": 1.0 },
  "rotation": 0.0,
  "opacity": 1.0,
  "anchor": { "x": 0.5, "y": 0.5 },
  "size": { "width": 1920, "height": 1080 }
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `position` | **YES** | object | Center position `{ x, y }` in pixels. |
| `scale` | no | object | `{ x, y }` multipliers. Default: `{1.0, 1.0}`. |
| `rotation` | no | number | Degrees clockwise. Default: `0.0`. |
| `opacity` | no | number | `0.0` (transparent) to `1.0` (opaque). Default: `1.0`. |
| `anchor` | no | object | `{ x, y }` normalized `[0,1]`. Default: `{0.5, 0.5}`. |
| `size` | no | object | Rendered dimensions `{ width, height }` in pixels. |

---

## 10. Animation Model

Animations are defined as keyframe sequences. Each keyframe specifies a time offset and a set of animated properties.

```json
{
  "aitl_schema": "Animation.1",
  "keyframes": [
    {
      "time": { "aitl_schema": "RationalTime.1", "value": 0, "rate": 24 },
      "values": {
        "opacity": 0.0,
        "scale": { "x": 0.8, "y": 0.8 }
      },
      "easing": "ease-out-cubic"
    },
    {
      "time": { "aitl_schema": "RationalTime.1", "value": 24, "rate": 24 },
      "values": {
        "opacity": 1.0,
        "scale": { "x": 1.0, "y": 1.0 }
      },
      "easing": "ease-out-cubic"
    }
  ],
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `keyframes` | **YES** | array | Ordered array of Keyframe objects. |
| `loop` | no | boolean | Whether the animation loops. Default: `false`. |

Each keyframe:

| Field | Required | Description |
|---|---|---|
| `time` | **YES** | RationalTime offset from segment start. |
| `values` | **YES** | Object mapping property names to their animated values. |
| `easing` | no | Easing function name (see easing presets). Default: `"linear"`. |

Supported easing functions: `"linear"`, `"ease-in"`, `"ease-out"`, `"ease-in-out"`, `"ease-in-cubic"`, `"ease-out-cubic"`, `"ease-in-out-cubic"`, `"ease-in-back"`, `"ease-out-back"`, `"ease-in-out-back"`, `"ease-in-elastic"`, `"ease-out-elastic"`.

---

## 11. Camera Motion Model

Camera motion defines Ken Burns-style pan-and-zoom effects on still images. It is expressed as an interpolation between two transforms over a duration.

```json
{
  "aitl_schema": "CameraMotion.1",
  "start_frame": {
    "position": { "x": 0.0, "y": 0.0 },
    "scale": 1.0,
    "rotation": 0.0
  },
  "end_frame": {
    "position": { "x": 0.05, "y": 0.03 },
    "scale": 1.15,
    "rotation": 0.0
  },
  "easing": "ease-in-out-cubic",
  "motion_type": "ken-burns-slow-in"
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `start_frame` | **YES** | object | Camera state at the beginning of the clip. Coordinates are normalized `[-1, 1]` offsets from center. |
| `end_frame` | **YES** | object | Camera state at the end. |
| `easing` | no | string | Easing function. Default: `"linear"`. |
| `motion_type` | no | string | Named preset identifier (see Motion Preset System). |

### Motion Preset System

Motion presets are named, reusable camera motion configurations. Built-in presets:

| Preset | Description |
|---|---|
| `"ken-burns-slow-in"` | Slow zoom in from 100% to 115% over full duration |
| `"ken-burns-slow-out"` | Slow zoom out from 115% to 100% |
| `"ken-burns-pan-right"` | Slow pan right with 5% drift, 105% scale |
| `"ken-burns-pan-left"` | Slow pan left with 5% drift, 105% scale |
| `"push-in"` | Quick zoom in (1.0→1.3) over 1 second |
| `"push-out"` | Quick zoom out (1.3→1.0) over 1 second |
| `"drift"` | Subtle sub-pixel drift (0.5% over full duration) |
| `"static"` | No motion |

Custom presets can be defined in the `extensions` object under `motion_presets`.

---

## 12. Audio Model

### 12.1 Narration Track

Narration is represented as a standard Clip segment referencing an audio asset. Additional fields describe the narration voice and settings.

```json
{
  "aitl_schema": "NarrationClip.1",
  "id": "nar-001",
  "asset_id": "narration-wav",
  "source_range": { ... },
  "timeline_range": { ... },
  "voice": "default-male",
  "volume": 1.0,
  "ducking": { ... },
  "effects": [],
  "metadata": {}
}
```

### 12.2 Music Track

Music is represented as a Clip segment referencing an audio asset with additional mixing parameters.

```json
{
  "aitl_schema": "MusicClip.1",
  "id": "mus-001",
  "asset_id": "background-music",
  "source_range": { ... },
  "timeline_range": { ... },
  "volume": 0.3,
  "duck_groups": ["narration"],
  "fade_in": { "aitl_schema": "RationalTime.1", "value": 12, "rate": 24 },
  "fade_out": { "aitl_schema": "RationalTime.1", "value": 12, "rate": 24 },
  "effects": [],
  "metadata": {}
}
```

### 12.3 Ducking

Ducking (sidechain compression) reduces the volume of one audio stream when another is active.

```json
{
  "aitl_schema": "DuckingConfig.1",
  "sidechain_source_id": "nar-001",
  "reduction_db": -15.0,
  "attack_ms": 50,
  "release_ms": 200,
  "threshold_db": -20.0
}
```

---

## 13. Transition Model

Transitions define how one scene or segment blends into the next.

```json
{
  "aitl_schema": "Transition.1",
  "id": "trans-001",
  "transition_type": "crossfade",
  "duration": { "aitl_schema": "RationalTime.1", "value": 12, "rate": 24 },
  "direction": "in-out",
  "parameters": {},
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `transition_type` | **YES** | string | One of: `"crossfade"`, `"fade-to-black"`, `"fade-from-black"`, `"dip-to-black"`, `"push-left"`, `"push-right"`, `"push-up"`, `"push-down"`, `"wipe-left"`, `"wipe-right"`, `"zoom-in"`, `"zoom-out"`, `"slide-left"`, `"slide-right"`, `"luma-wipe"`, `"custom"`. |
| `duration` | **YES** | RationalTime | Duration of the transition. |
| `direction` | no | string | `"in-out"` (default, overlapping), `"in"` (outgoing only), `"out"` (incoming only). |
| `parameters` | no | object | Type-specific parameters (e.g., border width, angle, custom shader path for `"custom"`). |
| `metadata` | no | object | Extensible metadata. |

Transitions can be placed:
1. **On a scene**: the transition bridges the end of the current scene to the start of the next.
2. **On a track**: the transition bridges between two clips on the same track.
3. **Between scenes**: defined in the scene's `transitions` array.

---

## 14. Effect Model

Effects are visual or audio post-processing operations applied to a segment, track, or scene.

```json
{
  "aitl_schema": "Effect.1",
  "id": "eff-001",
  "effect_type": "drop-shadow",
  "enabled": true,
  "parameters": {
    "offset_x": 2,
    "offset_y": 2,
    "blur_radius": 4,
    "color": { "r": 0, "g": 0, "b": 0, "a": 0.5 }
  },
  "timeline_range": { ... },
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `effect_type` | **YES** | string | Effect identifier. Built-in: `"drop-shadow"`, `"glow"`, `"blur"`, `"color-grade"`, `"chroma-key"`, `"mask"`, `"crop"`, `"corner-pin"`, `"shader"`, `"custom"`. |
| `enabled` | no | boolean | Default: `true`. |
| `parameters` | no | object | Effect-specific parameters. |
| `timeline_range` | no | TimeRange | If specified, the effect is active only during this window. If absent, the effect applies for the full parent duration. |
| `metadata` | no | object | Extensible metadata. |

### 14.1 Color Parameters

Colors are expressed as RGBA objects:

```json
{
  "r": 0.0,
  "g": 0.0,
  "b": 0.0,
  "a": 1.0
}
```

All values are floats in range `[0.0, 1.0]`.

### 14.2 Mask

A mask restricts effect application to a region defined by a path or shape reference.

```json
{
  "aitl_schema": "Mask.1",
  "shape_type": "rectangle",
  "bounds": { "x": 100, "y": 100, "width": 400, "height": 300 },
  "feather": 10,
  "inverted": false
}
```

---

## 15. Style Objects

### 15.1 CaptionStyle

```json
{
  "aitl_schema": "CaptionStyle.1",
  "font_family": "Inter",
  "font_size": 48,
  "font_weight": 600,
  "text_color": { "r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0 },
  "background_color": { "r": 0.0, "g": 0.0, "b": 0.0, "a": 0.5 },
  "background_padding": { "top": 4, "right": 8, "bottom": 4, "left": 8 },
  "position": "bottom-center",
  "alignment": "center",
  "highlight_color": { "r": 1.0, "g": 0.84, "b": 0.0, "a": 1.0 },
  "highlight_current_word": true,
  "line_height": 1.4,
  "letter_spacing": 0.5,
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `position` | **YES** | string | `"bottom-center"`, `"top-center"`, `"bottom-left"`, `"custom"`. |
| `custom_position` | no | object | `{ x, y }` in pixels. Required if position is `"custom"`. |
| `font_family` | no | string | Default: `"Inter"`. |
| `font_size` | no | number | Default: `48`. |
| `font_weight` | no | number | CSS-like weight (400=normal, 600=semi-bold, 700=bold). Default: `600`. |
| `text_color` | no | Color | Default: white. |
| `background_color` | no | Color | Background pill behind text. Default: semi-transparent black. |
| `highlight_current_word` | no | boolean | Default: `true`. |
| `highlight_color` | no | Color | Color for the currently spoken word. Default: yellow. |

### 15.2 TextStyle

```json
{
  "aitl_schema": "TextStyle.1",
  "font_family": "Playfair Display",
  "font_size": 72,
  "font_weight": 700,
  "text_color": { "r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0 },
  "alignment": "center",
  "line_height": 1.2,
  "letter_spacing": 1.0,
  "transform": "uppercase",
  "effects": [],
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `transform` | no | string | `"none"` (default), `"uppercase"`, `"lowercase"`, `"capitalize"`. |

---

## 16. Asset Library

The `assets` object declares all external media referenced by the timeline. Assets are keyed by their `id`, which is referenced by clips in the timeline.

```json
{
  "image-intro-001": {
    "aitl_schema": "ImageAsset.1",
    "id": "image-intro-001",
    "src": "file:///assets/images/ai-intro.jpg",
    "width": 1920,
    "height": 1080,
    "checksum": "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "metadata": {}
  },
  "narration-wav": {
    "aitl_schema": "AudioAsset.1",
    "id": "narration-wav",
    "src": "file:///assets/audio/narration.wav",
    "channels": 1,
    "sample_rate": 44100,
    "duration": { "aitl_schema": "RationalTime.1", "value": 1800, "rate": 24 },
    "checksum": "sha256:...",
    "metadata": {}
  }
}
```

### 16.1 Asset Types

| Schema | Content |
|---|---|
| `ImageAsset.1` | Still images (JPEG, PNG, WebP) |
| `VideoAsset.1` | Video clips (MP4, MOV) |
| `AudioAsset.1` | Audio files (WAV, MP3, AAC) |
| `FontAsset.1` | Font files (TTF, OTF, WOFF2) |
| `DocumentAsset.1` | Reference documents (PDF, SRT, ASS) |
| `GeneratedAsset.1` | AI-generated content (no pre-existing file; renderer must generate at render time) |

### 16.2 Asset URIs

Asset `src` fields use URIs. Supported schemes:

| Scheme | Example | Description |
|---|---|---|
| `file://` | `file:///assets/images/intro.jpg` | Local file path (absolute or relative to project root) |
| `http://` / `https://` | `https://cdn.example.com/video.mp4` | Remote URL (renderer must download) |
| `data://` | `data://image/png;base64,...` | Inline base64-encoded data |
| `generated://` | `generated://{pipeline-stage}` | Content generated by a pipeline stage (see GeneratedAsset) |
| `plugin://` | `plugin://com.example.plugin/asset-id` | Handled by a registered plugin |

### 16.3 GeneratedAsset

For content that does not exist yet but will be generated by an AI pipeline stage:

```json
{
  "aitl_schema": "GeneratedAsset.1",
  "id": "gen-001",
  "generator_stage": "narration",
  "generator_params": {
    "voice": "default-male",
    "speed": 1.0,
    "pitch": 1.0
  },
  "metadata": {}
}
```

---

## 17. Rendering Configuration

The `render` object defines parameters for the final output.

```json
{
  "aitl_schema": "RenderConfig.1",
  "output_path": "output/docushort-ai-documentary.mp4",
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
    "keyframe_interval": 48,
    "metadata": {}
  },
  "audio": {
    "codec": "aac",
    "bitrate": "192k",
    "sample_rate": 44100,
    "channels": 2,
    "metadata": {}
  },
  "metadata": {}
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `output_path` | **YES** | string | Path for the output file. |
| `format` | **YES** | string | Container format: `"mp4"`, `"mov"`, `"webm"`, `"gif"`. |
| `video` | **YES** | object | Video encoding parameters. |
| `audio` | no | object | Audio encoding parameters (omit for silent output). |
| `metadata` | no | object | Extensible metadata. |

---

## 18. Extensions

The `extensions` object provides a namespace for third-party tool data, plugin data, and custom presets.

```json
{
  "extensions": {
    "com.docshort.planner": {
      "version": "1.0",
      "generation_params": {
        "model": "grok-3",
        "temperature": 0.7,
        "max_tokens": 4096
      },
      "script_source": "The Rise of Artificial Intelligence"
    },
    "com.example.custom-plugin": {
      "version": "0.1",
      "custom_data": { ... }
    },
    "motion_presets": {
      "my-custom-ken-burns": {
        "start_frame": { "position": { "x": -0.1, "y": 0.0 }, "scale": 1.0 },
        "end_frame": { "position": { "x": 0.1, "y": 0.0 }, "scale": 1.2 },
        "easing": "ease-in-out-cubic"
      }
    }
  }
}
```

Extension keys should use reverse domain name notation to avoid naming collisions. The DocShort project reserves the `com.docshort.*` namespace.

---

## 19. Versioning Strategy

### 19.1 Schema-Level Versioning

Each object carries an `aitl_schema` field of the form `"TypeName.MajorVersion"`. Example: `"Scene.1"`, `"Clip.1"`.

- **Major version increment**: Breaking change to the object's required fields or semantics.
- **Minor/patch changes**: Handled by adding optional fields. Renderers MUST tolerate unknown fields.

### 19.2 File-Level Versioning

The root `aitl_schema` value `"Project.1"` defines the overall document format version. Renderers MUST check this before processing.

### 19.3 Compatibility Rules

| Scenario | Behavior |
|---|---|
| Major version matches | Process normally |
| Major version is higher than renderer supports | Reject with error: unsupported version |
| Major version is lower than renderer supports | Attempt backward-compatible processing. Renderer may upgrade in memory. |
| Unknown optional fields | Preserve and pass through |
| Unknown extension namespace | Ignore |
| Unknown effect type | Skip effect, emit warning |

---

## 20. Built-in Presets

### 20.1 Transition Presets

| String | Description |
|---|---|
| `"crossfade"` | Standard dissolve between A and B |
| `"fade-to-black"` | Fade out to black |
| `"fade-from-black"` | Fade in from black |
| `"dip-to-black"` | Fade out to black, then fade in to next |
| `"push-left"` | B pushes A off screen to the left |
| `"push-right"` | B pushes A off screen to the right |
| `"push-up"` | B pushes A off screen upward |
| `"push-down"` | B pushes A off screen downward |
| `"wipe-left"` | Wipe from right to left |
| `"wipe-right"` | Wipe from left to right |
| `"zoom-in"` | A zooms into center and fades out as B fades in |
| `"zoom-out"` | A fades out as B zooms out from center |
| `"slide-left"` | B slides in from the right |
| `"slide-right"` | B slides in from the left |
| `"luma-wipe"` | Wipe driven by a luminance map |
| `"custom"` | Custom shader or plugin-based transition |

### 20.2 Motion Presets

| Preset | Start Scale | End Scale | Start Offsets | End Offsets |
|---|---|---|---|---|
| `"ken-burns-slow-in"` | 1.0 | 1.15 | (0, 0) | (0.05, 0.03) |
| `"ken-burns-slow-out"` | 1.15 | 1.0 | (0.05, 0.03) | (0, 0) |
| `"ken-burns-pan-right"` | 1.05 | 1.05 | (-0.05, 0) | (0.05, 0) |
| `"ken-burns-pan-left"` | 1.05 | 1.05 | (0.05, 0) | (-0.05, 0) |
| `"push-in"` | 1.0 | 1.3 | (0, 0) | (0, 0) |
| `"push-out"` | 1.3 | 1.0 | (0, 0) | (0, 0) |
| `"drift"` | 1.01 | 1.01 | (0, 0) | (0.005, 0.003) |
| `"static"` | 1.0 | 1.0 | (0, 0) | (0, 0) |

### 20.3 Easing Presets

| String | Equation |
|---|---|
| `"linear"` | t |
| `"ease-in"` | t² |
| `"ease-out"` | 1-(1-t)² |
| `"ease-in-out"` | t² for t<0.5, 1-(1-t)² for t≥0.5 |
| `"ease-in-cubic"` | t³ |
| `"ease-out-cubic"` | 1-(1-t)³ |
| `"ease-in-out-cubic"` | 4t³ for t<0.5, 1-(-2t+2)³/2 for t≥0.5 |
| `"ease-in-back"` | c3*t³ - c1*t² (c1=1.70158, c3=c1+1) |
| `"ease-out-back"` | 1 + c3*(t-1)³ + c1*(t-1)² |
| `"ease-in-out-back"` | Composite with adjusted overshoot |
| `"ease-in-elastic"` | Damped sinusoidal overshoot at start |
| `"ease-out-elastic"` | Damped sinusoidal overshoot at end |

---

## 21. Core Object Summary

| aitl_schema | Parent | Description |
|---|---|---|
| `Project.1` | Root | Top-level document |
| `Timeline.1` | Project | Container for scenes |
| `Scene.1` | Timeline | One narrative beat |
| `Track.1` | Scene | Stack of segments (video or audio) |
| `Clip.1` | Track | Media playback segment |
| `NarrationClip.1` | Track | Narration audio segment |
| `MusicClip.1` | Track | Background music segment |
| `Caption.1` | Track | Subtitle overlay segment |
| `Text.1` | Track | Static/animated text overlay |
| `Shape.1` | Track | Geometric overlay |
| `Gap.1` | Track | Empty space |
| `Transition.1` | Scene/Track | Blend between adjacent segments |
| `Effect.1` | Clip/Track/Scene | Visual or audio post-processing |
| `Mask.1` | Effect | Region constraint |
| `Animation.1` | Segment | Keyframe animation sequence |
| `CameraMotion.1` | Clip | Ken Burns pan-and-zoom |
| `Transform.1` | Segment | Spatial properties |
| `RationalTime.1` | (used everywhere) | Time value in ticks + rate |
| `TimeRange.1` | (used everywhere) | Start time + duration |
| `Color.1` | Style/Effect | RGBA color |
| `CaptionStyle.1` | Caption | Subtitle appearance |
| `TextStyle.1` | Text | Text appearance |
| `DuckingConfig.1` | Audio | Sidechain compression config |
| `ImageAsset.1` | Assets | Still image asset |
| `VideoAsset.1` | Assets | Video asset |
| `AudioAsset.1` | Assets | Audio asset |
| `FontAsset.1` | Assets | Font asset |
| `DocumentAsset.1` | Assets | Reference document asset |
| `GeneratedAsset.1` | Assets | AI-generated content placeholder |
| `RenderConfig.1` | Project | Export encoding parameters |
| `Metadata.1` | (everywhere) | Extensible metadata dictionary |

---

## 22. Pipeline Integration

AITL is produced and consumed at every stage of the DocShort pipeline:

```
[Topic Input]
     │
     ▼
[Planner Agent] ── writes ──► script.aitl.json (scenes, narration text, visual hints)
     │
     ▼
[Narrator Agent] ── writes ──► narration.aitl.json (+ assets: narration audio)
     │
     ▼
[Visuals Agent] ── writes ──► visuals.aitl.json (+ assets: images, clips)
     │
     ▼
[Composer Agent] ── writes ──► final.aitl.json (complete timeline + render config)
     │
     ▼
[Renderer] ── reads ──► final.aitl.json ──► output.mp4
```

Each stage reads the previous AITL, enriches it with new data, and writes the augmented version. The final AITL contains everything the renderer needs.

---

## 23. Renderer Compatibility

An AITL-compatible renderer MUST:

1. Parse valid JSON.
2. Identify the `aitl_schema` field at the root level.
3. Verify major version compatibility.
4. Resolve all asset references and download/generate them as needed.
5. Construct a timeline from the `scenes`, `tracks`, and `segments` hierarchy.
6. Apply transforms, animations, camera motion, and effects to each segment.
7. Apply transitions between scenes and between segments.
8. Mix audio according to volume, ducking, and fade parameters.
9. Encode the final output according to the `render` configuration.

A renderer SHOULD:
- Preserve all unknown fields and pass them through.
- Emit warnings for missing assets or unsupported effects instead of failing.
- Support all built-in transition, motion, and easing presets.
- Log the pipeline stages and render time to `metadata`.

A renderer MAY:
- Support plugin-loaded effects, transitions, or asset resolvers via the `extensions` namespace.
- Ignore `extensions` blocks it does not recognize.
