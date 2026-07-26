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

## Test Structure

Tests are organized in `src/tests/` following the pattern established by `renderer-motion` and `renderer-camera`.

| File | Description |
|------|-------------|
| `tests/mod.rs` | `ALL_MODULES` const, `production_code()` helper, shared test helpers |
| `tests/architecture.rs` | 14 centralized architecture compliance tests |

### Shared Test Helpers

- `solid_frame(w, h, color)` — create solid RGBA frame
- `test_context()` — standard 100×100 context
- `test_frame()` — standard 100×100 mid-gray frame
- Per-effect factory functions: `brightness_effect()`, `contrast_effect()`, `saturation_effect()`, `gamma_effect()`, `opacity_effect()`, `gaussian_blur_effect()`, `box_blur_effect()`, `drop_shadow_effect()`, `glow_effect()`, `color_overlay_effect()`, `tint_effect()`, `border_effect()`, `crop_effect()`, `grayscale_effect()`, `invert_effect()`, `sepia_effect()`
