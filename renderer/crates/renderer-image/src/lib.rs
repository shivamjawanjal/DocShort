//! # Renderer Image
//!
//! Image decoding, validation, caching, and resizing for the DocShort
//! AI rendering pipeline.
//!
//! This crate is part of the `renderer` workspace and provides the
//! **Stage 2: Asset System** functionality.  Images are decoded from
//! supported formats (PNG, JPEG, WebP, BMP, TIFF) into RGBA8 pixel
//! buffers, cached by asset ID, and resized to the target resolution
//! as needed.
//!
//! ## Modules
//!
//! | Module | Purpose |
//! |--------|---------|
//! | [`error`] | Error types (`ImageError`) |
//! | [`formats`] | Supported image formats and color spaces |
//! | [`metadata`] | Image metadata extraction |
//! | [`decoder`] | Image file decoding into RGBA buffers |
//! | [`cache`] | In-memory cache for decoded images |
//! | [`resize`] | Image resizing with multiple modes |
//! | [`validator`] | Pre-decode validation |
//! | [`loader`] | High-level entry point combining all stages |
//!
//! ## Quick Start
//!
//! ```no_run
//! use renderer_image::loader::ImageLoader;
//! use std::path::Path;
//!
//! let mut loader = ImageLoader::new();
//! let entry = loader.load(Path::new("photo.png"), "asset-1").unwrap();
//! println!("Loaded {}x{}", entry.width(), entry.height());
//! ```
//!
//! ## Constraints
//!
//! - Maximum image dimensions: 10,000 x 10,000 pixels
//! - No `unsafe` code in any module
//! - No global mutable state
//! - No async runtime dependency
//! - All errors map to [`renderer_core::error::RenderError`]

pub mod cache;
pub mod decoder;
pub mod error;
pub mod formats;
pub mod loader;
pub mod metadata;
pub mod resize;
pub mod validator;

// Re-export primary types for convenience.
pub use cache::{CacheEntry, CacheKey, ImageCache};
pub use decoder::{DecodedImage, ImageDecoder};
pub use error::ImageError;
pub use formats::{ColorSpace, ImageFormat};
pub use loader::ImageLoader;
pub use metadata::ImageMetadata;
pub use resize::{ResizeEngine, ResizeMode};
pub use validator::ImageValidator;

// Re-export renderer_core for downstream crates.
pub use renderer_core;
