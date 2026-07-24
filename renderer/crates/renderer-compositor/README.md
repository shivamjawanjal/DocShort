# renderer-compositor

Frame compositing, canvas management, layer blending, and z-order rendering for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `canvas` | `Canvas` — RGBA pixel buffer with resize and pixel access |
| `compositor` | `Compositor` — orchestrates multi-layer frame composition |
| `layer` | `Layer` — compositing layer with transform and blend mode |
| `frame` | `FrameBuffer` — per-frame compositing buffer |
| `blend` | `BlendMode` — normal, multiply, screen, overlay, and more |
| `pipeline` | `CompositorPipeline` — chain of compositing operations |
| `validator` | Compositor configuration validation |
| `error` | `CompositionError` — compositing-specific error types |

## Architecture Compliance

- No `unsafe` code
- `Canvas::new()` is a documented-panic convenience constructor; `Canvas::try_new()` is the safe alternative
- No mutable global state
