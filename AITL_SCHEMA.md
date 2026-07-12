# AITL JSON Schema

**AI Timeline Language v1.0 — Formal JSON Schema**  
**Date:** 2026-07-12  

---

This document defines the complete JSON Schema (Draft 2020-12) for AITL. A renderer or validation tool can use this schema directly to validate AITL documents.

---

## Root Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://docshort.ai/schemas/aitl/v1/project.json",
  "title": "AITL Project",
  "description": "Root schema for an AI Timeline Language (AITL) documentary project document.",
  "type": "object",
  "required": ["aitl_schema", "timeline"],
  "properties": {
    "aitl_schema": {
      "type": "string",
      "const": "Project.1",
      "description": "AITL schema identifier and version."
    },
    "metadata": {
      "$ref": "#/definitions/Metadata"
    },
    "timeline": {
      "$ref": "#/definitions/Timeline",
      "description": "The documentary timeline containing all scenes, tracks, and segments."
    },
    "assets": {
      "type": "object",
      "description": "Asset library. Keys are asset IDs, values are asset objects.",
      "additionalProperties": {
        "$ref": "#/definitions/Asset"
      }
    },
    "render": {
      "$ref": "#/definitions/RenderConfig"
    },
    "extensions": {
      "type": "object",
      "description": "Third-party plugin and tool data. Keys should use reverse domain notation.",
      "additionalProperties": {
        "type": "object"
      }
    }
  }
}
```

---

## Definitions

### RationalTime

```json
{
  "$id": "#/definitions/RationalTime",
  "title": "RationalTime",
  "type": "object",
  "required": ["aitl_schema", "value", "rate"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "RationalTime.1" },
    "value": { "type": "number", "description": "Time in ticks." },
    "rate": { "type": "number", "description": "Ticks per second." }
  }
}
```

### TimeRange

```json
{
  "$id": "#/definitions/TimeRange",
  "title": "TimeRange",
  "type": "object",
  "required": ["aitl_schema", "start_time", "duration"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "TimeRange.1" },
    "start_time": { "$ref": "#/definitions/RationalTime" },
    "duration": { "$ref": "#/definitions/RationalTime" }
  }
}
```

### Color

```json
{
  "$id": "#/definitions/Color",
  "title": "Color",
  "type": "object",
  "required": ["r", "g", "b", "a"],
  "properties": {
    "r": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "g": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "b": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "a": { "type": "number", "minimum": 0.0, "maximum": 1.0 }
  }
}
```

### Metadata

```json
{
  "$id": "#/definitions/Metadata",
  "title": "Metadata",
  "type": "object",
  "description": "Extensible key-value metadata. Values may be any valid JSON type.",
  "additionalProperties": true
}
```

---

### Timeline

```json
{
  "$id": "#/definitions/Timeline",
  "title": "Timeline",
  "type": "object",
  "required": ["aitl_schema", "scenes"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Timeline.1" },
    "scenes": {
      "type": "array",
      "items": { "$ref": "#/definitions/Scene" }
    },
    "global_start_time": { "$ref": "#/definitions/RationalTime" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### Scene

```json
{
  "$id": "#/definitions/Scene",
  "title": "Scene",
  "type": "object",
  "required": ["aitl_schema", "id", "duration", "start_time", "tracks"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Scene.1" },
    "id": { "type": "string" },
    "name": { "type": "string" },
    "duration": { "$ref": "#/definitions/RationalTime" },
    "start_time": { "$ref": "#/definitions/RationalTime" },
    "tracks": {
      "type": "array",
      "items": { "$ref": "#/definitions/Track" },
      "description": "Tracks composited in Z-order. Last track renders on top."
    },
    "transitions": {
      "type": "array",
      "items": { "$ref": "#/definitions/Transition" },
      "description": "Transitions bridging this scene to the next scene."
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### Track

```json
{
  "$id": "#/definitions/Track",
  "title": "Track",
  "type": "object",
  "required": ["aitl_schema", "id", "kind", "segments"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Track.1" },
    "id": { "type": "string" },
    "name": { "type": "string" },
    "kind": {
      "type": "string",
      "enum": ["video", "caption", "audio", "effects"]
    },
    "segments": {
      "type": "array",
      "items": { "$ref": "#/definitions/Segment" }
    },
    "effects": {
      "type": "array",
      "items": { "$ref": "#/definitions/Effect" }
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  },
  "allOf": [
    {
      "if": { "properties": { "kind": { "const": "video" } } },
      "then": {
        "properties": {
          "segments": {
            "items": {
              "anyOf": [
                { "$ref": "#/definitions/VideoClip" },
                { "$ref": "#/definitions/ImageClip" },
                { "$ref": "#/definitions/Gap" }
              ]
            }
          }
        }
      }
    },
    {
      "if": { "properties": { "kind": { "const": "caption" } } },
      "then": {
        "properties": {
          "segments": {
            "items": {
              "anyOf": [
                { "$ref": "#/definitions/Caption" },
                { "$ref": "#/definitions/Subtitle" },
                { "$ref": "#/definitions/Gap" }
              ]
            }
          }
        }
      }
    },
    {
      "if": { "properties": { "kind": { "const": "audio" } } },
      "then": {
        "properties": {
          "segments": {
            "items": {
              "anyOf": [
                { "$ref": "#/definitions/NarrationClip" },
                { "$ref": "#/definitions/MusicClip" },
                { "$ref": "#/definitions/SFXClip" },
                { "$ref": "#/definitions/Gap" }
              ]
            }
          }
        }
      }
    },
    {
      "if": { "properties": { "kind": { "const": "effects" } } },
      "then": {
        "properties": {
          "segments": {
            "items": {
              "anyOf": [
                { "$ref": "#/definitions/EffectSegment" },
                { "$ref": "#/definitions/CameraSegment" },
                { "$ref": "#/definitions/MotionSegment" },
                { "$ref": "#/definitions/Gap" }
              ]
            }
          }
        }
      }
    }
  ]
}
```

---

### Segment (union)

```json
{
  "$id": "#/definitions/Segment",
  "title": "Segment",
  "oneOf": [
    { "$ref": "#/definitions/VideoClip" },
    { "$ref": "#/definitions/ImageClip" },
    { "$ref": "#/definitions/Caption" },
    { "$ref": "#/definitions/Subtitle" },
    { "$ref": "#/definitions/NarrationClip" },
    { "$ref": "#/definitions/MusicClip" },
    { "$ref": "#/definitions/SFXClip" },
    { "$ref": "#/definitions/EffectSegment" },
    { "$ref": "#/definitions/CameraSegment" },
    { "$ref": "#/definitions/MotionSegment" },
    { "$ref": "#/definitions/Gap" }
  ]
}
```

---

### VideoClip

```json
{
  "$id": "#/definitions/VideoClip",
  "title": "VideoClip",
  "type": "object",
  "required": ["aitl_schema", "id", "asset_id", "source_range", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "VideoClip.1" },
    "id": { "type": "string" },
    "name": { "type": "string" },
    "asset_id": { "type": "string" },
    "source_range": { "$ref": "#/definitions/TimeRange" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "transform": { "$ref": "#/definitions/Transform" },
    "speed": { "type": "number", "minimum": 0.01, "default": 1.0 },
    "effects": {
      "type": "array",
      "items": { "$ref": "#/definitions/Effect" }
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### ImageClip

```json
{
  "$id": "#/definitions/ImageClip",
  "title": "ImageClip",
  "type": "object",
  "required": ["aitl_schema", "id", "asset_id", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "ImageClip.1" },
    "id": { "type": "string" },
    "name": { "type": "string" },
    "asset_id": { "type": "string" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "transform": { "$ref": "#/definitions/Transform" },
    "camera_motion": { "$ref": "#/definitions/CameraMotion" },
    "effects": {
      "type": "array",
      "items": { "$ref": "#/definitions/Effect" }
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### Subtitle

```json
{
  "$id": "#/definitions/Subtitle",
  "title": "Subtitle",
  "type": "object",
  "required": ["aitl_schema", "id", "text", "timeline_range", "style"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Subtitle.1" },
    "id": { "type": "string" },
    "text": { "type": "string" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "style": { "$ref": "#/definitions/CaptionStyle" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### SFXClip

```json
{
  "$id": "#/definitions/SFXClip",
  "title": "SFXClip",
  "type": "object",
  "required": ["aitl_schema", "id", "asset_id", "source_range", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "SFXClip.1" },
    "id": { "type": "string" },
    "asset_id": { "type": "string" },
    "source_range": { "$ref": "#/definitions/TimeRange" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "volume": { "type": "number", "minimum": 0.0, "maximum": 1.0, "default": 1.0 },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### EffectSegment

```json
{
  "$id": "#/definitions/EffectSegment",
  "title": "EffectSegment",
  "type": "object",
  "required": ["aitl_schema", "id", "effect", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "EffectSegment.1" },
    "id": { "type": "string" },
    "effect": { "$ref": "#/definitions/Effect" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### CameraSegment

```json
{
  "$id": "#/definitions/CameraSegment",
  "title": "CameraSegment",
  "type": "object",
  "required": ["aitl_schema", "id", "camera_motion", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "CameraSegment.1" },
    "id": { "type": "string" },
    "camera_motion": { "$ref": "#/definitions/CameraMotion" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### MotionSegment

```json
{
  "$id": "#/definitions/MotionSegment",
  "title": "MotionSegment",
  "type": "object",
  "required": ["aitl_schema", "id", "animation", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "MotionSegment.1" },
    "id": { "type": "string" },
    "animation": { "$ref": "#/definitions/Animation" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### Clip (Deprecated)

```json
{
  "$id": "#/definitions/Clip",
  "title": "Clip (Deprecated - use VideoClip or ImageClip)",
  "type": "object",
  "required": ["aitl_schema", "id", "asset_id", "source_range", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Clip.1" },
    "id": { "type": "string" },
    "name": { "type": "string" },
    "asset_id": { "type": "string" },
    "source_range": { "$ref": "#/definitions/TimeRange" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "transform": { "$ref": "#/definitions/Transform" },
    "camera_motion": { "$ref": "#/definitions/CameraMotion" },
    "animation": { "$ref": "#/definitions/Animation" },
    "effects": {
      "type": "array",
      "items": { "$ref": "#/definitions/Effect" }
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}

```

### NarrationClip

```json
{
  "$id": "#/definitions/NarrationClip",
  "title": "NarrationClip",
  "type": "object",
  "required": ["aitl_schema", "id", "asset_id", "source_range", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "NarrationClip.1" },
    "id": { "type": "string" },
    "asset_id": { "type": "string" },
    "source_range": { "$ref": "#/definitions/TimeRange" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "voice": { "type": "string" },
    "volume": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "ducking": { "$ref": "#/definitions/DuckingConfig" },
    "effects": {
      "type": "array",
      "items": { "$ref": "#/definitions/Effect" }
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

### MusicClip

```json
{
  "$id": "#/definitions/MusicClip",
  "title": "MusicClip",
  "type": "object",
  "required": ["aitl_schema", "id", "asset_id", "source_range", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "MusicClip.1" },
    "id": { "type": "string" },
    "asset_id": { "type": "string" },
    "source_range": { "$ref": "#/definitions/TimeRange" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "volume": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "duck_groups": {
      "type": "array",
      "items": { "type": "string" },
      "description": "List of audio clip IDs that should trigger ducking on this clip."
    },
    "fade_in": { "$ref": "#/definitions/RationalTime" },
    "fade_out": { "$ref": "#/definitions/RationalTime" },
    "effects": {
      "type": "array",
      "items": { "$ref": "#/definitions/Effect" }
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

### Caption

```json
{
  "$id": "#/definitions/Caption",
  "title": "Caption",
  "type": "object",
  "required": ["aitl_schema", "id", "text", "timeline_range", "words", "style"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Caption.1" },
    "id": { "type": "string" },
    "text": { "type": "string" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "words": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["text", "start_time", "duration"],
        "properties": {
          "text": { "type": "string" },
          "start_time": { "$ref": "#/definitions/RationalTime" },
          "duration": { "$ref": "#/definitions/RationalTime" }
        }
      }
    },
    "style": { "$ref": "#/definitions/CaptionStyle" },
    "playback_behavior": {
      "type": "string",
      "enum": ["pop-on", "karaoke", "typewriter", "fade-in-out"],
      "default": "pop-on"
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

### Text

```json
{
  "$id": "#/definitions/Text",
  "title": "Text",
  "type": "object",
  "required": ["aitl_schema", "id", "content", "timeline_range", "position", "style"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Text.1" },
    "id": { "type": "string" },
    "content": { "type": "string" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "position": {
      "type": "object",
      "required": ["x", "y"],
      "properties": {
        "x": { "type": "number" },
        "y": { "type": "number" }
      }
    },
    "anchor": {
      "type": "object",
      "required": ["x", "y"],
      "properties": {
        "x": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
        "y": { "type": "number", "minimum": 0.0, "maximum": 1.0 }
      }
    },
    "style": { "$ref": "#/definitions/TextStyle" },
    "animation_in": { "$ref": "#/definitions/Animation" },
    "animation_out": { "$ref": "#/definitions/Animation" },
    "effects": {
      "type": "array",
      "items": { "$ref": "#/definitions/Effect" }
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

### Shape

```json
{
  "$id": "#/definitions/Shape",
  "title": "Shape",
  "type": "object",
  "required": ["aitl_schema", "id", "shape_type", "bounds", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Shape.1" },
    "id": { "type": "string" },
    "shape_type": {
      "type": "string",
      "enum": ["rectangle", "ellipse", "line", "polygon", "rounded-rectangle"]
    },
    "bounds": {
      "type": "object",
      "required": ["x", "y", "width", "height"],
      "properties": {
        "x": { "type": "number" },
        "y": { "type": "number" },
        "width": { "type": "number", "minimum": 0 },
        "height": { "type": "number", "minimum": 0 }
      }
    },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "fill": { "$ref": "#/definitions/Color" },
    "stroke": {
      "type": "object",
      "properties": {
        "color": { "$ref": "#/definitions/Color" },
        "width": { "type": "number", "minimum": 0 }
      }
    },
    "corner_radius": { "type": "number", "minimum": 0 },
    "points": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["x", "y"],
        "properties": {
          "x": { "type": "number" },
          "y": { "type": "number" }
        }
      },
      "description": "Required if shape_type is 'polygon' or 'line'."
    },
    "effects": {
      "type": "array",
      "items": { "$ref": "#/definitions/Effect" }
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

### Gap

```json
{
  "$id": "#/definitions/Gap",
  "title": "Gap",
  "type": "object",
  "required": ["aitl_schema", "id", "timeline_range"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Gap.1" },
    "id": { "type": "string" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### Transform

```json
{
  "$id": "#/definitions/Transform",
  "title": "Transform",
  "type": "object",
  "required": ["position"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Transform.1" },
    "position": {
      "type": "object",
      "required": ["x", "y"],
      "properties": {
        "x": { "type": "number" },
        "y": { "type": "number" }
      }
    },
    "scale": {
      "type": "object",
      "required": ["x", "y"],
      "properties": {
        "x": { "type": "number", "minimum": 0.01 },
        "y": { "type": "number", "minimum": 0.01 }
      }
    },
    "rotation": { "type": "number" },
    "opacity": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
    "anchor": {
      "type": "object",
      "required": ["x", "y"],
      "properties": {
        "x": { "type": "number", "minimum": 0.0, "maximum": 1.0 },
        "y": { "type": "number", "minimum": 0.0, "maximum": 1.0 }
      }
    },
    "size": {
      "type": "object",
      "properties": {
        "width": { "type": "number", "minimum": 0 },
        "height": { "type": "number", "minimum": 0 }
      }
    }
  }
}
```

---

### CameraMotion

```json
{
  "$id": "#/definitions/CameraMotion",
  "title": "CameraMotion",
  "type": "object",
  "properties": {
    "aitl_schema": { "type": "string", "const": "CameraMotion.1" },
    "start_frame": {
      "type": "object",
      "required": ["position", "scale", "rotation"],
      "properties": {
        "position": {
          "type": "object",
          "required": ["x", "y"],
          "properties": {
            "x": { "type": "number" },
            "y": { "type": "number" }
          }
        },
        "scale": { "type": "number", "minimum": 0.01 },
        "rotation": { "type": "number" }
      }
    },
    "end_frame": {
      "type": "object",
      "required": ["position", "scale", "rotation"],
      "properties": {
        "position": {
          "type": "object",
          "required": ["x", "y"],
          "properties": {
            "x": { "type": "number" },
            "y": { "type": "number" }
          }
        },
        "scale": { "type": "number", "minimum": 0.01 },
        "rotation": { "type": "number" }
      }
    },
    "easing": { "type": "string" },
    "motion_type": { "type": "string" }
  }
}
```

---

### Animation

```json
{
  "$id": "#/definitions/Animation",
  "title": "Animation",
  "type": "object",
  "required": ["aitl_schema", "keyframes"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Animation.1" },
    "keyframes": {
      "type": "array",
      "items": { "$ref": "#/definitions/Keyframe" }
    },
    "loop": { "type": "boolean" }
  }
}
```

### Keyframe

```json
{
  "$id": "#/definitions/Keyframe",
  "title": "Keyframe",
  "type": "object",
  "required": ["time", "values"],
  "properties": {
    "time": { "$ref": "#/definitions/RationalTime" },
    "values": {
      "type": "object",
      "description": "Property name → value mapping. Supported: opacity, scale.x, scale.y, position.x, position.y, rotation."
    },
    "easing": { "type": "string" }
  }
}
```

---

### Transition

```json
{
  "$id": "#/definitions/Transition",
  "title": "Transition",
  "type": "object",
  "required": ["aitl_schema", "id", "transition_type", "duration"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Transition.1" },
    "id": { "type": "string" },
    "transition_type": {
      "type": "string",
      "enum": [
        "crossfade", "fade-to-black", "fade-from-black", "dip-to-black",
        "push-left", "push-right", "push-up", "push-down",
        "wipe-left", "wipe-right",
        "zoom-in", "zoom-out",
        "slide-left", "slide-right",
        "luma-wipe", "custom"
      ]
    },
    "duration": { "$ref": "#/definitions/RationalTime" },
    "direction": {
      "type": "string",
      "enum": ["in-out", "in", "out"],
      "default": "in-out"
    },
    "parameters": {
      "type": "object",
      "description": "Type-specific parameters. For 'custom': { 'shader_path': '...' }."
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### Effect

```json
{
  "$id": "#/definitions/Effect",
  "title": "Effect",
  "type": "object",
  "required": ["aitl_schema", "id", "effect_type"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "Effect.1" },
    "id": { "type": "string" },
    "effect_type": {
      "type": "string",
      "enum": [
        "drop-shadow", "glow", "blur", "color-grade",
        "chroma-key", "mask", "crop", "corner-pin",
        "shader", "custom"
      ]
    },
    "enabled": { "type": "boolean", "default": true },
    "parameters": { "type": "object" },
    "timeline_range": { "$ref": "#/definitions/TimeRange" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### DuckingConfig

```json
{
  "$id": "#/definitions/DuckingConfig",
  "title": "DuckingConfig",
  "type": "object",
  "required": ["aitl_schema", "sidechain_source_id"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "DuckingConfig.1" },
    "sidechain_source_id": { "type": "string" },
    "reduction_db": { "type": "number", "default": -15.0 },
    "attack_ms": { "type": "number", "minimum": 0, "default": 50 },
    "release_ms": { "type": "number", "minimum": 0, "default": 200 },
    "threshold_db": { "type": "number", "default": -20.0 }
  }
}
```

---

### Style Objects

#### CaptionStyle

```json
{
  "$id": "#/definitions/CaptionStyle",
  "title": "CaptionStyle",
  "type": "object",
  "required": ["aitl_schema", "position"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "CaptionStyle.1" },
    "position": {
      "type": "string",
      "enum": ["bottom-center", "top-center", "bottom-left", "custom"]
    },
    "custom_position": {
      "type": "object",
      "properties": {
        "x": { "type": "number" },
        "y": { "type": "number" }
      }
    },
    "font_family": { "type": "string", "default": "Inter" },
    "font_size": { "type": "number", "default": 48 },
    "font_weight": { "type": "number", "default": 600 },
    "text_color": { "$ref": "#/definitions/Color" },
    "background_color": { "$ref": "#/definitions/Color" },
    "background_padding": {
      "type": "object",
      "properties": {
        "top": { "type": "number", "minimum": 0 },
        "right": { "type": "number", "minimum": 0 },
        "bottom": { "type": "number", "minimum": 0 },
        "left": { "type": "number", "minimum": 0 }
      }
    },
    "alignment": {
      "type": "string",
      "enum": ["left", "center", "right"],
      "default": "center"
    },
    "highlight_color": { "$ref": "#/definitions/Color" },
    "highlight_current_word": { "type": "boolean", "default": true },
    "line_height": { "type": "number", "default": 1.4 },
    "letter_spacing": { "type": "number", "default": 0.5 },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

#### TextStyle

```json
{
  "$id": "#/definitions/TextStyle",
  "title": "TextStyle",
  "type": "object",
  "required": ["aitl_schema"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "TextStyle.1" },
    "font_family": { "type": "string", "default": "Playfair Display" },
    "font_size": { "type": "number", "default": 72 },
    "font_weight": { "type": "number", "default": 700 },
    "text_color": { "$ref": "#/definitions/Color" },
    "alignment": {
      "type": "string",
      "enum": ["left", "center", "right"],
      "default": "center"
    },
    "line_height": { "type": "number", "default": 1.2 },
    "letter_spacing": { "type": "number", "default": 1.0 },
    "transform": {
      "type": "string",
      "enum": ["none", "uppercase", "lowercase", "capitalize"],
      "default": "none"
    },
    "effects": {
      "type": "array",
      "items": { "$ref": "#/definitions/Effect" }
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### Asset Definitions

```json
{
  "$id": "#/definitions/Asset",
  "title": "Asset",
  "oneOf": [
    { "$ref": "#/definitions/ImageAsset" },
    { "$ref": "#/definitions/VideoAsset" },
    { "$ref": "#/definitions/AudioAsset" },
    { "$ref": "#/definitions/FontAsset" },
    { "$ref": "#/definitions/DocumentAsset" },
    { "$ref": "#/definitions/GeneratedAsset" }
  ]
}
```

#### ImageAsset

```json
{
  "$id": "#/definitions/ImageAsset",
  "title": "ImageAsset",
  "type": "object",
  "required": ["aitl_schema", "id", "src"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "ImageAsset.1" },
    "id": { "type": "string" },
    "src": { "type": "string" },
    "width": { "type": "number", "minimum": 1 },
    "height": { "type": "number", "minimum": 1 },
    "checksum": { "type": "string" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

#### VideoAsset

```json
{
  "$id": "#/definitions/VideoAsset",
  "title": "VideoAsset",
  "type": "object",
  "required": ["aitl_schema", "id", "src"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "VideoAsset.1" },
    "id": { "type": "string" },
    "src": { "type": "string" },
    "width": { "type": "number" },
    "height": { "type": "number" },
    "duration": { "$ref": "#/definitions/RationalTime" },
    "frame_rate": { "type": "number" },
    "has_audio": { "type": "boolean" },
    "checksum": { "type": "string" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

#### AudioAsset

```json
{
  "$id": "#/definitions/AudioAsset",
  "title": "AudioAsset",
  "type": "object",
  "required": ["aitl_schema", "id", "src"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "AudioAsset.1" },
    "id": { "type": "string" },
    "src": { "type": "string" },
    "channels": { "type": "integer", "minimum": 1 },
    "sample_rate": { "type": "integer" },
    "duration": { "$ref": "#/definitions/RationalTime" },
    "checksum": { "type": "string" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

#### FontAsset

```json
{
  "$id": "#/definitions/FontAsset",
  "title": "FontAsset",
  "type": "object",
  "required": ["aitl_schema", "id", "src"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "FontAsset.1" },
    "id": { "type": "string" },
    "src": { "type": "string" },
    "font_family": { "type": "string" },
    "font_style": {
      "type": "string",
      "enum": ["normal", "italic"],
      "default": "normal"
    },
    "font_weight": { "type": "number" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

#### DocumentAsset

```json
{
  "$id": "#/definitions/DocumentAsset",
  "title": "DocumentAsset",
  "type": "object",
  "required": ["aitl_schema", "id", "src"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "DocumentAsset.1" },
    "id": { "type": "string" },
    "src": { "type": "string" },
    "mime_type": { "type": "string" },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

#### GeneratedAsset

```json
{
  "$id": "#/definitions/GeneratedAsset",
  "title": "GeneratedAsset",
  "type": "object",
  "required": ["aitl_schema", "id", "generator_stage"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "GeneratedAsset.1" },
    "id": { "type": "string" },
    "generator_stage": { "type": "string" },
    "generator_params": {
      "type": "object",
      "description": "Parameters passed to the generator stage."
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```

---

### RenderConfig

```json
{
  "$id": "#/definitions/RenderConfig",
  "title": "RenderConfig",
  "type": "object",
  "required": ["aitl_schema", "output_path", "format", "video"],
  "properties": {
    "aitl_schema": { "type": "string", "const": "RenderConfig.1" },
    "output_path": { "type": "string" },
    "format": {
      "type": "string",
      "enum": ["mp4", "mov", "webm", "gif"]
    },
    "video": {
      "type": "object",
      "required": ["codec", "width", "height", "frame_rate"],
      "properties": {
        "codec": {
          "type": "string",
          "enum": ["h264", "h265", "vp9", "av1"]
        },
        "width": { "type": "number", "minimum": 1 },
        "height": { "type": "number", "minimum": 1 },
        "frame_rate": { "type": "number", "minimum": 1 },
        "bitrate": { "type": "string" },
        "crf": { "type": "number" },
        "preset": {
          "type": "string",
          "enum": ["ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"]
        },
        "pixel_format": { "type": "string" },
        "profile": { "type": "string" },
        "level": { "type": "string" },
        "keyframe_interval": { "type": "number" },
        "metadata": { "$ref": "#/definitions/Metadata" }
      }
    },
    "audio": {
      "type": "object",
      "properties": {
        "codec": {
          "type": "string",
          "enum": ["aac", "mp3", "opus", "flac", "pcm_s16le"]
        },
        "bitrate": { "type": "string" },
        "sample_rate": { "type": "integer" },
        "channels": { "type": "integer", "minimum": 1 },
        "metadata": { "$ref": "#/definitions/Metadata" }
      }
    },
    "metadata": { "$ref": "#/definitions/Metadata" }
  }
}
```
