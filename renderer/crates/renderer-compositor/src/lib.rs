//! # renderer-compositor
//!
//! Deterministic frame compositor for the DocShort Rust renderer.
//!
//! This crate composites multiple layers onto an RGBA8 canvas using
//! z-order-based compositing with configurable blend modes and opacity.
//!
//! ## Architecture
//!
//! ```text
//! ┌─────────────────┐
//! │  FrameComposer   │  ← High-level API
//! └────────┬────────┘
//!          │
//! ┌────────▼────────┐
//! │   Validator      │  ← Pre-flight checks
//! └────────┬────────┘
//!          │
//! ┌────────▼────────┐
//! │   Pipeline       │  ← Sort + composite
//! └────────┬────────┘
//!          │
//! ┌────────▼────────┐
//! │   Blend          │  ← Per-pixel math
//! └─────────────────┘
//! ```
//!
//! ## Usage
//!
//! ```rust
//! use renderer_compositor::compositor::FrameComposer;
//! use renderer_compositor::layer::Layer;
//!
//! let mut bg = Layer::new("background", 1920, 1080);
//! bg.fill([0, 0, 0, 255]);
//!
//! let mut overlay = Layer::new("overlay", 1920, 1080);
//! overlay.fill([255, 255, 255, 128]);
//! overlay.set_z_order(1);
//!
//! let frame = FrameComposer::compose(0, 1920, 1080, &[bg, overlay]).unwrap();
//! assert_eq!(frame.width(), 1920);
//! ```

pub mod blend;
pub mod canvas;
pub mod compositor;
pub mod error;
pub mod frame;
pub mod layer;
pub mod pipeline;
pub mod subtitle;
pub mod validator;
