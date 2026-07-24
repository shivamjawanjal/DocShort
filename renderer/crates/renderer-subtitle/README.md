# renderer-subtitle

Caption rendering with word-level highlighting using `ab_glyph` for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `font` | `FontCache` — font loading, caching, and DPI-aware sizing via `ab_glyph` |
| `layout` | Word positioning, line breaking, background pill layout, caption style resolution |
| `render` | `render_caption()` — rasterizes glyphs with word-level highlight coloring |

## Features

- Word-level highlighting (currently spoken word in accent color)
- Background pill rendering (semi-transparent behind text)
- DPI-aware font sizing
- Line breaking at whitespace boundaries
- Font caching by path

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- Uses `tracing` for logging
- Uses `RenderError` from `renderer-core`
