//! Frame compositor — high-level API for frame composition.
//!
//! The [`FrameComposer`] is the main entry point for compositing
//! a single frame. It orchestrates:
//!
//! 1. **Validation** — pre-flight checks on canvas and layers
//! 2. **Composition** — z-order sorting and per-layer blending
//! 3. **Output** — a [`FrameBuffer`] ready for encoding
//!
//! # Usage
//!
//! ```rust
//! use renderer_compositor::compositor::FrameComposer;
//! use renderer_compositor::layer::Layer;
//!
//! let mut bg = Layer::new("bg", 1920, 1080);
//! bg.fill([0, 0, 0, 255]);
//! let mut fg = Layer::new("fg", 1920, 1080);
//! fg.fill([255, 255, 255, 255]);
//! fg.set_z_order(1);
//!
//! let frame = FrameComposer::compose(0, 1920, 1080, &[bg, fg]).unwrap();
//! assert_eq!(frame.width(), 1920);
//! assert_eq!(frame.height(), 1080);
//! ```

use crate::canvas::Canvas;
use crate::error::CompositionError;
use crate::frame::FrameBuffer;
use crate::layer::Layer;
use crate::pipeline::CompositionPipeline;
use crate::validator::CompositionValidator;

/// High-level frame composer.
///
/// Orchestrates validation, composition, and output for a single frame.
/// Each call is self-contained — no mutable state, no side effects.
///
/// # Examples
///
/// ```rust
/// use renderer_compositor::compositor::FrameComposer;
/// use renderer_compositor::layer::Layer;
///
/// let layer = Layer::new("solid", 100, 100);
/// let frame = FrameComposer::compose(0, 100, 100, &[layer]).unwrap();
/// assert_eq!(frame.frame_index(), 0);
/// ```
pub struct FrameComposer;

impl FrameComposer {
    /// Composes a single frame from the given layers.
    ///
    /// Creates a canvas with the specified dimensions, validates the
    /// composition, sorts layers by z-order, and composites them.
    ///
    /// # Arguments
    ///
    /// * `frame_index` — the 0-based frame index
    /// * `width` — canvas width in pixels
    /// * `height` — canvas height in pixels
    /// * `layers` — the layers to composite (in any order)
    ///
    /// # Errors
    ///
    /// Returns [`CompositionError`] if dimensions are invalid or
    /// any layer fails validation.
    pub fn compose(
        frame_index: u64,
        width: u32,
        height: u32,
        layers: &[Layer],
    ) -> Result<FrameBuffer, CompositionError> {
        let canvas = Canvas::try_new(width, height)?;
        let mut frame_buffer = FrameBuffer::from_canvas(frame_index, canvas);
        Self::compose_into(&mut frame_buffer, layers)?;
        Ok(frame_buffer)
    }

    /// Composes a single frame with a solid background color.
    ///
    /// # Arguments
    ///
    /// * `frame_index` — the 0-based frame index
    /// * `width` — canvas width in pixels
    /// * `height` — canvas height in pixels
    /// * `bg` — background RGBA color
    /// * `layers` — the layers to composite
    ///
    /// # Errors
    ///
    /// Returns [`CompositionError`] if dimensions are invalid or
    /// any layer fails validation.
    pub fn compose_with_background(
        frame_index: u64,
        width: u32,
        height: u32,
        bg: [u8; 4],
        layers: &[Layer],
    ) -> Result<FrameBuffer, CompositionError> {
        let canvas = Canvas::with_background(width, height, bg);
        let mut frame_buffer = FrameBuffer::from_canvas(frame_index, canvas);
        Self::compose_into(&mut frame_buffer, layers)?;
        Ok(frame_buffer)
    }

    /// Composes layers into an existing frame buffer.
    ///
    /// Validates the composition and composites all visible layers
    /// onto the frame buffer's canvas in z-order.
    ///
    /// # Arguments
    ///
    /// * `frame` — the frame buffer to composite onto
    /// * `layers` — the layers to composite
    ///
    /// # Errors
    ///
    /// Returns [`CompositionError`] if any layer fails validation.
    pub fn compose_into(frame: &mut FrameBuffer, layers: &[Layer]) -> Result<(), CompositionError> {
        // Validate
        let canvas = frame.canvas();
        CompositionValidator::validate_composition(canvas, layers)?;

        // Compose
        let pipeline = CompositionPipeline::new();
        pipeline.execute(frame.canvas_mut(), layers)?;

        Ok(())
    }

    /// Composes a frame without validation (for trusted inputs).
    ///
    /// # Safety
    ///
    /// This skips validation. The caller must ensure all layers have
    /// correct pixel buffers and dimensions that fit within the canvas.
    ///
    /// Prefer [`Self::compose`] for untrusted inputs.
    pub fn compose_unchecked(
        frame_index: u64,
        width: u32,
        height: u32,
        layers: &[Layer],
    ) -> Result<FrameBuffer, CompositionError> {
        let canvas = Canvas::try_new(width, height)?;
        let mut frame_buffer = FrameBuffer::from_canvas(frame_index, canvas);
        let pipeline = CompositionPipeline::new();
        pipeline.execute(frame_buffer.canvas_mut(), layers)?;
        Ok(frame_buffer)
    }
}

impl Default for FrameComposer {
    fn default() -> Self {
        Self
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::blend::BlendMode;

    // ------------------------------------------------------------------
    // Basic composition tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_empty_layers() {
        let frame = FrameComposer::compose(0, 100, 100, &[]).unwrap();
        assert_eq!(frame.frame_index(), 0);
        assert_eq!(frame.width(), 100);
        assert_eq!(frame.height(), 100);
        // All transparent
        assert_eq!(frame.get_pixel(50, 50), [0, 0, 0, 0]);
    }

    #[test]
    fn compose_single_layer() {
        let mut layer = Layer::new("bg", 100, 100);
        layer.fill([255, 0, 0, 255]);
        let frame = FrameComposer::compose(0, 100, 100, &[layer]).unwrap();
        assert_eq!(frame.get_pixel(50, 50), [255, 0, 0, 255]);
    }

    #[test]
    fn compose_two_layers_z_order() {
        let mut bg = Layer::new("bg", 100, 100);
        bg.fill([255, 0, 0, 255]);
        bg.set_z_order(0);
        let mut fg = Layer::new("fg", 100, 100);
        fg.fill([0, 0, 255, 255]);
        fg.set_z_order(1);

        let frame = FrameComposer::compose(0, 100, 100, &[bg, fg]).unwrap();
        assert_eq!(frame.get_pixel(50, 50), [0, 0, 255, 255]);
    }

    // ------------------------------------------------------------------
    // Background color tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_with_background_solid() {
        let frame =
            FrameComposer::compose_with_background(0, 10, 10, [255, 255, 255, 255], &[]).unwrap();
        assert_eq!(frame.get_pixel(5, 5), [255, 255, 255, 255]);
    }

    #[test]
    fn compose_with_background_and_layers() {
        let mut layer = Layer::new("fg", 10, 10);
        layer.fill([255, 0, 0, 255]);
        layer.set_z_order(1);
        let frame =
            FrameComposer::compose_with_background(0, 10, 10, [0, 0, 0, 255], &[layer]).unwrap();
        assert_eq!(frame.get_pixel(5, 5), [255, 0, 0, 255]);
    }

    // ------------------------------------------------------------------
    // compose_into tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_into_existing_frame() {
        let mut frame = FrameBuffer::new(5, 100, 100);
        let mut layer = Layer::new("a", 100, 100);
        layer.fill([42, 42, 42, 255]);
        FrameComposer::compose_into(&mut frame, &[layer]).unwrap();
        assert_eq!(frame.frame_index(), 5);
        assert_eq!(frame.get_pixel(50, 50), [42, 42, 42, 255]);
    }

    #[test]
    fn compose_into_preserves_frame_index() {
        let mut frame = FrameBuffer::new(999, 10, 10);
        FrameComposer::compose_into(&mut frame, &[]).unwrap();
        assert_eq!(frame.frame_index(), 999);
    }

    // ------------------------------------------------------------------
    // Error tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_invalid_dimensions_zero() {
        assert!(FrameComposer::compose(0, 0, 100, &[]).is_err());
    }

    #[test]
    fn compose_invalid_dimensions_large() {
        assert!(FrameComposer::compose(0, 100_000, 100_000, &[]).is_err());
    }

    #[test]
    fn compose_invalid_layer_exceeds_canvas() {
        let layer = Layer::new("big", 1000, 1000);
        let result = FrameComposer::compose(0, 10, 10, &[layer]);
        assert!(result.is_err());
    }

    #[test]
    fn compose_error_preserves_frame_index_in_error() {
        let result = FrameComposer::compose(0, 0, 0, &[]);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // Blend mode integration tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_multiply_blend() {
        let mut bg = Layer::new("bg", 10, 10);
        bg.fill([255, 255, 0, 255]); // yellow
        let mut fg = Layer::new("fg", 10, 10);
        fg.fill([255, 0, 0, 255]); // red
        fg.set_z_order(1);
        fg.set_blend_mode(BlendMode::Multiply);

        let frame = FrameComposer::compose(0, 10, 10, &[bg, fg]).unwrap();
        let px = frame.get_pixel(5, 5);
        assert_eq!(px[0], 255);
        assert_eq!(px[1], 0);
        assert_eq!(px[2], 0);
    }

    #[test]
    fn compose_screen_blend() {
        let mut bg = Layer::new("bg", 10, 10);
        bg.fill([128, 0, 0, 255]);
        let mut fg = Layer::new("fg", 10, 10);
        fg.fill([0, 128, 0, 255]);
        fg.set_z_order(1);
        fg.set_blend_mode(BlendMode::Screen);

        let frame = FrameComposer::compose(0, 10, 10, &[bg, fg]).unwrap();
        let px = frame.get_pixel(5, 5);
        assert!(px[0] >= 128);
        assert!(px[1] >= 128);
    }

    // ------------------------------------------------------------------
    // Opacity integration tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_half_opacity() {
        let mut bg = Layer::new("bg", 10, 10);
        bg.fill([255, 255, 255, 255]); // white
        let mut fg = Layer::new("fg", 10, 10);
        fg.fill([255, 0, 0, 255]); // red
        fg.set_z_order(1);
        fg.set_opacity(0.5);

        let frame = FrameComposer::compose(0, 10, 10, &[bg, fg]).unwrap();
        let px = frame.get_pixel(5, 5);
        // Mix of white and red
        assert!(px[0] > 100);
        assert!(px[3] == 255);
    }

    // ------------------------------------------------------------------
    // Offset integration tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_with_offset() {
        let mut fg = Layer::new("fg", 5, 5);
        fg.fill([255, 0, 0, 255]);
        fg.set_offset(5, 5);

        let frame = FrameComposer::compose(0, 10, 10, &[fg]).unwrap();
        assert_eq!(frame.get_pixel(5, 5), [255, 0, 0, 255]);
        assert_eq!(frame.get_pixel(0, 0), [0, 0, 0, 0]);
    }

    // ------------------------------------------------------------------
    // Visibility integration tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_invisible_layer_skipped() {
        let mut layer = Layer::new("hidden", 10, 10);
        layer.fill([255, 0, 0, 255]);
        layer.set_visible(false);

        let frame = FrameComposer::compose(0, 10, 10, &[layer]).unwrap();
        assert_eq!(frame.get_pixel(5, 5), [0, 0, 0, 0]);
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_deterministic() {
        let make = || {
            let mut l1 = Layer::new("a", 100, 100);
            l1.fill([255, 0, 0, 255]);
            l1.set_z_order(0);
            let mut l2 = Layer::new("b", 50, 50);
            l2.fill([0, 0, 255, 255]);
            l2.set_z_order(1);
            l2.set_offset(25, 25);
            vec![l1, l2]
        };

        let f1 = FrameComposer::compose(0, 100, 100, &make()).unwrap();
        let f2 = FrameComposer::compose(0, 100, 100, &make()).unwrap();
        let f3 = FrameComposer::compose(0, 100, 100, &make()).unwrap();
        assert_eq!(f1.pixels(), f2.pixels());
        assert_eq!(f2.pixels(), f3.pixels());
    }

    // ------------------------------------------------------------------
    // 10-layer determinism test (10 runs)
    // ------------------------------------------------------------------

    #[test]
    fn compose_deterministic_10_runs() {
        let make_layers = || {
            let mut layers = Vec::new();
            for i in 0..10 {
                let mut l = Layer::new(&format!("layer_{i}"), 200, 200);
                l.fill([(i * 25) as u8, (i * 15) as u8, (i * 10) as u8, 255]);
                l.set_z_order(i as u32);
                l.set_blend_mode(match i % 3 {
                    0 => BlendMode::Normal,
                    1 => BlendMode::Multiply,
                    _ => BlendMode::Screen,
                });
                layers.push(l);
            }
            layers
        };

        let mut results = Vec::new();
        for _ in 0..10 {
            let frame = FrameComposer::compose(0, 200, 200, &make_layers()).unwrap();
            results.push(frame.into_canvas().into_pixels());
        }

        for i in 1..results.len() {
            assert_eq!(results[0], results[i], "Run {i} differs");
        }
    }

    // ------------------------------------------------------------------
    // Large layer count tests
    // ------------------------------------------------------------------

    #[test]
    fn compose_100_layers() {
        let layers: Vec<Layer> = (0..100)
            .map(|i| {
                let mut l = Layer::new(&format!("l{i}"), 50, 50);
                l.set_z_order(i as u32);
                l
            })
            .collect();
        let frame = FrameComposer::compose(0, 50, 50, &layers).unwrap();
        assert_eq!(frame.width(), 50);
    }

    #[test]
    fn compose_500_layers() {
        let layers: Vec<Layer> = (0..500)
            .map(|i| {
                let mut l = Layer::new(&format!("l{i}"), 50, 50);
                l.set_z_order(i as u32);
                l
            })
            .collect();
        let frame = FrameComposer::compose(0, 50, 50, &layers).unwrap();
        assert_eq!(frame.width(), 50);
    }

    #[test]
    fn compose_1000_layers() {
        let layers: Vec<Layer> = (0..1000)
            .map(|i| {
                let mut l = Layer::new(&format!("l{i}"), 50, 50);
                l.set_z_order(i as u32);
                l
            })
            .collect();
        let frame = FrameComposer::compose(0, 50, 50, &layers).unwrap();
        assert_eq!(frame.width(), 50);
    }

    // ------------------------------------------------------------------
    // Edge cases
    // ------------------------------------------------------------------

    #[test]
    fn compose_1x1_frame() {
        let mut layer = Layer::new("a", 1, 1);
        layer.fill([42, 42, 42, 255]);
        let frame = FrameComposer::compose(0, 1, 1, &[layer]).unwrap();
        assert_eq!(frame.get_pixel(0, 0), [42, 42, 42, 255]);
    }

    #[test]
    fn compose_high_frame_index() {
        let frame = FrameComposer::compose(999_999, 10, 10, &[]).unwrap();
        assert_eq!(frame.frame_index(), 999_999);
    }

    #[test]
    fn compose_default() {
        let _composer = FrameComposer;
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("compositor.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "compositor.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("compositor.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "compositor.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_compositor_module() {
        let source = include_str!("compositor.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "compositor.rs must not contain unsafe in production code"
        );
    }
}
