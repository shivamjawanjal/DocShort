# renderer-effects

Visual effects pipeline for the DocShort Rust rendering engine. Applies pixel-level effects to RGBA image buffers.

## Modules

| Module | Description |
|--------|-------------|
| `pipeline` | `EffectsPipeline` — chains effects over an image buffer |
| `effect` | `EffectDefinition`, `EffectType` — effect configuration model |
| `blur` | Gaussian and box blur filters |
| `shadow` | Drop shadow with offset, blur, and opacity |
| `glow` | Bloom/glow effect with threshold and intensity |
| `color` | Color correction: brightness, contrast, saturation, temperature |
| `border` | Border effects: solid, rounded, dashed |
| `crop` | Crop and region-of-interest extraction |
| `opacity` | Transparency and fade effects |
| `context` | `EffectContext` — per-frame effect evaluation context |
| `validator` | Effect parameter validation |
| `error` | `EffectError` — effect-specific error types |

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- Each effect is a pure function: (image, params) → image
