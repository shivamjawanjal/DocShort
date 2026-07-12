# AITL Validation Rules

**AI Timeline Language v1.0 — Validation, Compatibility, and Error Handling**  
**Date:** 2026-07-12  

---

## 1. Purpose

This document defines the validation rules that every AITL document must satisfy, the error-severity model that validators and renderers should follow, and the compatibility rules for version evolution.

A Rust engineer building a renderer should be able to implement these rules directly from this document.

---

## 2. Severity Model

Validation outcomes use three severity levels:

| Level | Renderer Behavior | Example |
|---|---|---|
| **Fatal** | Reject the document. Do not render. | Missing required field, unparseable JSON, unsupported major version |
| **Warning** | Attempt to render with degraded behavior. Log the warning. | Unknown effect type, broken asset reference, deprecated field usage |
| **Info** | Log for debugging. No impact on rendering. | Unknown extension namespace, optional field with unexpected type |

---

## 3. Structural Validation (JSON Level)

These checks run before any semantic validation.

| Rule | Severity | Condition |
|---|---|---|
| Valid JSON | **Fatal** | Document is not parseable as JSON |
| Top-level object | **Fatal** | Root value is not a JSON object |
| `aitl_schema` present | **Fatal** | Root object has no `aitl_schema` field |
| `aitl_schema` is `"Project.1"` | **Fatal** | `aitl_schema` is not `"Project.1"` or a supported version |
| `timeline` present | **Fatal** | `timeline` field is missing |
| `timeline` is object | **Fatal** | `timeline` is not a JSON object |
| No null values in required fields | **Fatal** | Any required field contains JSON `null` |
| No duplicate scene IDs | **Warning** | Two scenes share the same `id` |
| No duplicate track IDs within scene | **Warning** | Two tracks in the same scene share the same `id` |
| No duplicate segment IDs within track | **Warning** | Two segments in the same track share the same `id` |
| No duplicate asset IDs | **Fatal** if referenced | Two assets share the same `id` (if either is referenced) |

---

## 4. Semantic Validation

### 4.1 RationalTime

| Rule | Severity | Condition |
|---|---|---|
| Value is finite | **Fatal** | `value` is NaN, Infinity, or -Infinity |
| Rate is positive | **Fatal** | `rate` is ≤ 0 |
| Value ≥ 0 for durations | **Fatal** | `value` < 0 in a `duration` field |
| Rate matches parent | **Warning** | `rate` differs from scene or project rate without explicit override |

### 4.2 TimeRange

| Rule | Severity | Condition |
|---|---|---|
| start_time value ≥ 0 | **Fatal** | Negative start time |
| duration value > 0 | **Fatal** | Zero or negative duration |
| Timeline range within scene | **Fatal** | A segment's `timeline_range` extends beyond its parent scene's duration |
| Source range within asset | **Warning** | A clip's `source_range` extends beyond its asset's known duration (if asset provides duration) |

### 4.3 Assets

| Rule | Severity | Condition |
|---|---|---|
| Referenced asset exists | **Warning** | A clip's `asset_id` does not match any key in `assets` |
| Asset `src` is valid URI | **Fatal** | `src` is not a valid URI with a recognized scheme (`local://`, `remote://`, `package://`, `provider://`, `generated://`, `plugin://`) |
| Asset `src` is reachable | **Warning** | `local://` path does not exist (if checker is available); `remote://` URL returns non-200 |
| ImageAsset dimensions positive | **Warning** | `width` or `height` specified but ≤ 0 |
| GeneratedAsset has generator_stage | **Fatal** | `generator_stage` is empty or missing |
| Asset checksum mismatch | **Warning** | `checksum` is provided but does not match computed hash |

### 4.4 Transforms

| Rule | Severity | Condition |
|---|---|---|
| Opacity in range | **Warning** | `opacity` is outside [0.0, 1.0]; clamped to range |
| Scale positive | **Fatal** | `scale.x` or `scale.y` is ≤ 0 |
| Anchor in range | **Warning** | `anchor.x` or `anchor.y` outside [0, 1]; clamped |
| Position within reasonable bounds | **Info** | `position` is negative or significantly exceeds output dimensions |

### 4.5 Camera Motion

| Rule | Severity | Condition |
|---|---|---|
| Start scale positive | **Fatal** | `start_frame.scale` ≤ 0 |
| End scale positive | **Fatal** | `end_frame.scale` ≤ 0 |
| Motion type known | **Info** | `motion_type` is not in the built-in preset list |
| Start and end frame defined | **Fatal** | One of `start_frame` or `end_frame` is missing (both required if `motion_type` is absent or "custom") |

### 4.6 Effects

| Rule | Severity | Condition |
|---|---|---|
| Effect type recognized | **Warning** | `effect_type` is not in the built-in list and no plugin handles it |
| Effect enabled | **Info** | `enabled` is `false` (skipped) |
| Timeline range within parent | **Warning** | `timeline_range` extends beyond the parent segment's duration |
| Mask bounds valid | **Warning** | Mask bounds have negative dimensions |

### 4.7 Transitions

| Rule | Severity | Condition |
|---|---|---|
| Transition type recognized | **Warning** | `transition_type` is not in the built-in list and no plugin handles it |
| Duration positive | **Fatal** | `duration.value` ≤ 0 |
| Duration ≤ half of shorter adjacent segment | **Warning** | Transition duration exceeds the shorter of the two adjacent segments' durations |
| Direction valid | **Fatal** | `direction` is not one of `"in-out"`, `"in"`, `"out"` |

### 4.8 Captions

| Rule | Severity | Condition |
|---|---|---|
| Word timestamps within caption range | **Warning** | A word's `start_time` or `duration` extends beyond the parent caption's `timeline_range` |
| Playback behavior known | **Info** | `playback_behavior` is not in the built-in list |
| Style position valid | **Fatal** | `position` is not one of the enum values and is not `"custom"` |
| Custom position provided when required | **Warning** | `position` is `"custom"` but `custom_position` is not defined |

### 4.9 Text

| Rule | Severity | Condition |
|---|---|---|
| Content non-empty | **Fatal** | `content` is empty string |
| Animation keyframes ordered | **Warning** | Keyframe `time` values are not monotonically increasing |
| Font family available | **Warning** | `font_family` is not available in the system or asset library |

### 4.10 Audio

| Rule | Severity | Condition |
|---|---|---|
| Volume in range | **Warning** | `volume` is outside [0.0, 1.0]; clamped |
| Duck groups reference valid IDs | **Warning** | A `duck_groups` entry does not match any segment ID |
| Fade duration ≤ segment duration | **Warning** | `fade_in` or `fade_out` exceeds the segment's `timeline_range` duration |
| Sample rate consistent | **Warning** | Asset sample rate differs from render config sample rate (will be resampled) |

### 4.11 Track Segment Validation

| Rule | Severity | Condition |
|---|---|---|
| Valid segments for video track | **Fatal** | A track of kind `"video"` contains segments other than `VideoClip.1`, `ImageClip.1`, or `Gap.1` |
| Valid segments for caption track | **Fatal** | A track of kind `"caption"` contains segments other than `Caption.1`, `Subtitle.1`, or `Gap.1` |
| Valid segments for audio track | **Fatal** | A track of kind `"audio"` contains segments other than `NarrationClip.1`, `MusicClip.1`, `SFXClip.1`, or `Gap.1` |
| Valid segments for effects track | **Fatal** | A track of kind `"effects"` contains segments other than `EffectSegment.1`, `CameraSegment.1`, `MotionSegment.1`, or `Gap.1` |

---

## 5. RenderConfig Validation

| Rule | Severity | Condition |
|---|---|---|
| Codec known | **Fatal** | `video.codec` is not in the supported list |
| Width and height positive | **Fatal** | `video.width` or `video.height` is not a positive integer |
| Frame rate positive | **Fatal** | `video.frame_rate` is not positive |
| Pixel format valid | **Fatal** | `video.pixel_format` is not a recognized FFmpeg pixel format (e.g., yuv420p, yuv422p) |
| H.264 profile valid | **Warning** | `video.profile` is not one of: `"baseline"`, `"main"`, `"high"`, `"high10"`, `"high422"`, `"high444"` |
| CRF in valid range | **Warning** | `video.crf` outside [0, 51]; H.264 valid range is 0–51 |
| Audio codec known | **Fatal** if audio section present | `audio.codec` is not in the supported list |
| Audio bitrate format | **Warning** | `audio.bitrate` does not match pattern like `"192k"`, `"320k"` |
| Output path writeable | **Fatal** | Output directory does not exist and cannot be created |

---

## 6. Version Compatibility Matrix

| Document Version | Renderer v1.0 | Renderer v1.1 | Renderer v2.0 |
|---|---|---|---|
| `Project.1` | Full support | Full support | Backward-compatible |
| `Project.2` | **Reject** | Full support | Full support |
| `Project.0` (pre-release) | Attempt backward compat | Attempt backward compat | Attempt backward compat |

### 6.1 Schema-Level Compatibility

Each object type carries its own version:

```json
{ "aitl_schema": "Clip.1" }
```

| Rule | Condition |
|---|---|
| Same major version | Process normally. |
| Higher major version than renderer supports | Renderer MUST reject this object. |
| Lower major version than renderer supports | Renderer SHOULD attempt backward-compatible processing. Renderer MAY upgrade to current version in memory. |
| Unknown `aitl_schema` value | Renderer SHOULD emit a warning and treat the object as a generic container with metadata. |

### 6.2 Field-Level Compatibility

When a renderer encounters a field it does not recognize:

| Field Location | Renderer Behavior |
|---|---|
| In a known object type | PRESERVE the field in memory. Include it in any AITL re-export. Do not use it for rendering. |
| In `metadata` | PRESERVE. No action needed. |
| In `extensions` | IGNORE the entire extension namespace if the renderer does not handle it. |
| In `parameters` of an effect or transition | IGNORE unknown parameters. Use defaults for known parameters. |

---

## 7. Asset Resolution Rules

### 7.1 URI Scheme Resolution

| Scheme | Resolver Behavior |
|---|---|
| `file://` | Resolve relative to the AITL document's parent directory, or use absolute path if provided. |
| `http://` / `https://` | Download to a temporary cache directory. Fail if unreachable after 3 retries (5s timeout). |
| `data://` | Decode base64 content in-place. No file I/O needed. |
| `generated://` | Look up the `GeneratedAsset` definition and invoke or queue the generator stage. |
| `plugin://` | Delegate to the registered plugin for that authority. |

### 7.2 Missing Asset Behavior

When an asset cannot be resolved:

1. Emit a **Warning** with the asset ID and reason.
2. For image/video assets: render a placeholder (e.g., black frame with centered text showing the missing asset name).
3. For audio assets: silence for the duration of the missing clip.
4. For font assets: fall back to a system default sans-serif font.

---

## 8. Renderer Error Recovery

### 8.1 Per-Segment Isolation

A failure in one segment MUST NOT prevent other segments from rendering. The renderer should:

1. Isolate the failed segment.
2. Replace it with a placeholder (black frame for video, silence for audio).
3. Continue processing remaining segments.
4. Log the failure with full context.

### 8.2 Per-Scene Isolation

A failure in one scene MUST NOT prevent subsequent scenes from rendering. Scene-level isolation follows the same pattern as segment-level isolation.

### 8.3 Partial Output

If the renderer fails midway, it SHOULD:

1. Preserve any fully-rendered scenes as individual temporary files.
2. Write a partial output file with a `.partial.aitl.json` extension noting which scenes completed.
3. Log the point of failure with scene ID, track ID, segment ID, and error message.

---

## 9. Output Verification

After rendering, the renderer SHOULD verify:

| Check | Description |
|---|---|
| Output file exists | The expected MP4/MOV/etc file is present at `render.output_path` |
| Output duration matches | Duration is within ±5% of the timeline's total duration |
| Output resolution matches | Width and height match `render.video` configuration |
| Output frame rate matches | Frame rate matches `render.video.frame_rate` |
| Audio present when expected | Output has audio stream if any audio segments were in the timeline |
| File size is reasonable | Not trivially small (e.g., < 1 KB) |

---

## 10. Validation Pipeline

The recommended validation order for a renderer:

```
1. Parse JSON                          → FATAL if invalid
2. Check root aitl_schema version      → FATAL if unsupported
3. Check top-level required fields     → FATAL if missing
4. Validate timeline structure         → FATAL if invalid
5. Validate all asset references       → WARNING if broken
6. Validate all time values            → FATAL if negative/zero durations
7. Validate all transforms             → WARNING if out of range
8. Validate all effects                → WARNING if unknown
9. Validate all transitions            → WARNING if unknown
10. Validate render config             → FATAL if impossible
11. Validate all cross-references      → WARNING if broken (segment IDs, asset IDs)
12. Log all INFO-level observations    → No impact
```

A renderer may choose to short-circuit on fatal errors or collect all errors before reporting.

---

## 11. Formal Validation Scripts

The DocShort project provides the following validation tools (not implemented in this specification):

- `aitl-validate` — Standalone CLI validator. Takes an `.aitl.json` file, runs all checks, exits 0 on pass, 1 on warnings, 2 on fatal errors.
- `aitl-schema.json` — JSON Schema file for IDE validation and CI pipelines.
- `aitl-lint` — Linter for style checks (field ordering, formatting, naming conventions).
