# renderer-image

Image decoding, caching, resizing, validation, and metadata extraction for the DocShort Rust rendering engine.

## Modules

| Module | Description |
|--------|-------------|
| `decoder` | Decode images from bytes/file (PNG, JPEG, WebP, BMP, TIFF) via `image` crate |
| `cache` | `ImageCache` — asset_id to RgbaImage caching |
| `resize` | `ResizeMode`, resize/crop to target resolution |
| `validator` | File and byte validation (dimensions, format, corruption) |
| `metadata` | `ImageMetadata` — dimensions, format, color space extraction |
| `formats` | `ImageFormat`, `ColorSpace` — format detection and metadata |
| `loader` | `ImageLoader` — high-level image loading with cache integration |
| `error` | `ImageError` — image-specific error types |

## Architecture Compliance

- No `unsafe` code
- No `unwrap()` in production paths
- Supported formats: PNG, JPEG, WebP, BMP, TIFF
