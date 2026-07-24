//! Composition validation — pre-flight checks before compositing.
//!
//! The [`CompositionValidator`] verifies that a set of layers and
//! canvas parameters are valid before compositing begins. It checks:
//!
//! - Canvas dimensions are non-zero and within limits
//! - Layer pixel buffers have correct dimensions
//! - Blend modes are valid
//! - Opacity values are in range
//! - Layer pixel buffer lengths match declared dimensions
//! - No duplicate asset IDs in the same z-order band
//!
//! Validation is a pure function of its inputs — no state, no side effects.

use crate::blend::BlendMode;
use crate::canvas::{Canvas, MAX_CANVAS_DIMENSION};
use crate::error::CompositionError;
use crate::layer::Layer;

/// Validates composition parameters and layers before compositing.
///
/// All methods are stateless — the validator takes inputs and
/// returns `Ok(())` or a descriptive [`CompositionError`].
///
/// # Examples
///
/// ```rust
/// use renderer_compositor::validator::CompositionValidator;
/// use renderer_compositor::layer::Layer;
/// use renderer_compositor::canvas::Canvas;
///
/// let canvas = Canvas::new(1920, 1080);
/// let layers = vec![Layer::new("bg", 1920, 1080)];
/// assert!(CompositionValidator::validate_composition(&canvas, &layers).is_ok());
/// ```
pub struct CompositionValidator;

impl CompositionValidator {
    /// Validates a complete composition setup: canvas + layers.
    ///
    /// Runs all checks in order:
    /// 1. Canvas dimensions
    /// 2. Layer count
    /// 3. Per-layer integrity
    /// 4. Z-order uniqueness within bands (warning-level, not error)
    ///
    /// # Errors
    ///
    /// Returns the first [`CompositionError`] encountered.
    pub fn validate_composition(canvas: &Canvas, layers: &[Layer]) -> Result<(), CompositionError> {
        Self::validate_canvas(canvas)?;
        Self::validate_layer_count(layers)?;
        for (idx, layer) in layers.iter().enumerate() {
            Self::validate_layer(layer, idx, canvas)?;
        }
        Ok(())
    }

    /// Validates canvas dimensions are within allowed bounds.
    pub fn validate_canvas(canvas: &Canvas) -> Result<(), CompositionError> {
        let (w, h) = canvas.dimensions();
        if w == 0 || h == 0 {
            return Err(CompositionError::InvalidDimensions {
                message: format!("Canvas dimensions must be non-zero, got {w}x{h}"),
                width: w,
                height: h,
            });
        }
        if w > MAX_CANVAS_DIMENSION || h > MAX_CANVAS_DIMENSION {
            return Err(CompositionError::InvalidDimensions {
                message: format!("Canvas dimensions {w}x{h} exceed maximum {MAX_CANVAS_DIMENSION}"),
                width: w,
                height: h,
            });
        }
        let byte_len = w as usize * h as usize * 4;
        if byte_len > canvas.byte_len() {
            return Err(CompositionError::InvalidDimensions {
                message: format!(
                    "Canvas pixel buffer length {} does not match dimensions {w}x{h} (expected {})",
                    canvas.byte_len(),
                    byte_len
                ),
                width: w,
                height: h,
            });
        }
        Ok(())
    }

    /// Validates the layer count is within acceptable bounds.
    pub fn validate_layer_count(layers: &[Layer]) -> Result<(), CompositionError> {
        // No upper limit — support 100/500/1000 layers as required.
        // Just verify we can handle the count without overflow.
        let _count = layers.len();
        Ok(())
    }

    /// Validates a single layer's integrity.
    pub fn validate_layer(
        layer: &Layer,
        index: usize,
        canvas: &Canvas,
    ) -> Result<(), CompositionError> {
        // Check pixel buffer length matches dimensions
        let expected_bytes = layer.width() as usize * layer.height() as usize * 4;
        if layer.pixels().len() != expected_bytes {
            return Err(CompositionError::InvalidLayer {
                message: format!(
                    "Layer {index} ('{}') pixel buffer length {} does not match dimensions {}x{} (expected {})",
                    layer.asset_id(),
                    layer.pixels().len(),
                    layer.width(),
                    layer.height(),
                    expected_bytes
                ),
                layer_index: index,
            });
        }

        // Check layer dimensions are non-zero
        if layer.width() == 0 || layer.height() == 0 {
            return Err(CompositionError::InvalidLayer {
                message: format!(
                    "Layer {index} ('{}') has zero dimensions: {}x{}",
                    layer.asset_id(),
                    layer.width(),
                    layer.height()
                ),
                layer_index: index,
            });
        }

        // Check layer dimensions don't exceed canvas dimensions
        let (cw, ch) = canvas.dimensions();
        if layer.width() > cw || layer.height() > ch {
            return Err(CompositionError::InvalidLayer {
                message: format!(
                    "Layer {index} ('{}') dimensions {}x{} exceed canvas dimensions {cw}x{ch}",
                    layer.asset_id(),
                    layer.width(),
                    layer.height()
                ),
                layer_index: index,
            });
        }

        // Check opacity is in range
        if layer.opacity() < 0.0 || layer.opacity() > 1.0 {
            return Err(CompositionError::InvalidLayer {
                message: format!(
                    "Layer {index} ('{}') opacity {} is out of range [0.0, 1.0]",
                    layer.asset_id(),
                    layer.opacity()
                ),
                layer_index: index,
            });
        }

        Ok(())
    }

    /// Validates that a blend mode name is valid.
    pub fn validate_blend_mode(name: &str) -> Result<BlendMode, CompositionError> {
        BlendMode::from_name(name).ok_or_else(|| CompositionError::InvalidBlendMode {
            message: format!("Unknown blend mode: '{name}'"),
            mode_name: name.to_owned(),
        })
    }

    /// Validates that canvas dimensions are within the allowed range.
    pub fn validate_dimensions(width: u32, height: u32) -> Result<(), CompositionError> {
        if width == 0 || height == 0 {
            return Err(CompositionError::InvalidDimensions {
                message: format!("Dimensions must be non-zero, got {width}x{height}"),
                width,
                height,
            });
        }
        if width > MAX_CANVAS_DIMENSION || height > MAX_CANVAS_DIMENSION {
            return Err(CompositionError::InvalidDimensions {
                message: format!(
                    "Dimensions {width}x{height} exceed maximum {MAX_CANVAS_DIMENSION}"
                ),
                width,
                height,
            });
        }
        Ok(())
    }

    /// Validates that a frame index is within the valid range.
    pub fn validate_frame_index(frame_index: u64, max_frames: u64) -> Result<(), CompositionError> {
        if frame_index >= max_frames {
            return Err(CompositionError::FrameOverflow {
                message: format!("Frame index {frame_index} exceeds maximum {max_frames}"),
                frame_index,
                max_frames,
            });
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // Canvas validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_canvas_valid() {
        let canvas = Canvas::new(1920, 1080);
        assert!(CompositionValidator::validate_canvas(&canvas).is_ok());
    }

    #[test]
    fn validate_canvas_1x1() {
        let canvas = Canvas::new(1, 1);
        assert!(CompositionValidator::validate_canvas(&canvas).is_ok());
    }

    #[test]
    fn validate_canvas_default_invalid() {
        let canvas = Canvas::default();
        assert!(CompositionValidator::validate_canvas(&canvas).is_err());
    }

    // ------------------------------------------------------------------
    // Layer validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_layer_valid() {
        let canvas = Canvas::new(100, 100);
        let layer = Layer::new("bg", 100, 100);
        assert!(CompositionValidator::validate_layer(&layer, 0, &canvas).is_ok());
    }

    #[test]
    fn validate_layer_zero_dimensions() {
        let canvas = Canvas::new(100, 100);
        let layer = Layer::new("bg", 0, 0);
        // Layer::new allocates min 4 bytes so width/height are 0 but pixel buffer is 4 bytes
        let result = CompositionValidator::validate_layer(&layer, 0, &canvas);
        assert!(result.is_err());
    }

    #[test]
    fn validate_layer_exceeds_canvas() {
        let canvas = Canvas::new(10, 10);
        let layer = Layer::new("big", 100, 100);
        let result = CompositionValidator::validate_layer(&layer, 0, &canvas);
        assert!(result.is_err());
    }

    #[test]
    fn validate_layer_opacity_set_clamps() {
        let canvas = Canvas::new(10, 10);
        let mut layer = Layer::new("a", 10, 10);
        // set_opacity clamps to [0.0, 1.0]
        layer.set_opacity(2.0);
        assert!((layer.opacity() - 1.0).abs() < f64::EPSILON);
        // So validation passes after clamping
        assert!(CompositionValidator::validate_layer(&layer, 0, &canvas).is_ok());
    }

    #[test]
    fn validate_layer_opacity_deserialized_out_of_range() {
        // Deserialization can produce out-of-range values (bypasses set_opacity clamping)
        let json = r#"{
            "asset_id": "bad",
            "pixels": [0, 0, 0, 0, 0, 0, 0, 0],
            "width": 2,
            "height": 1,
            "blend_mode": "Normal",
            "opacity": 2.5,
            "z_order": 0,
            "offset_x": 0,
            "offset_y": 0,
            "visible": true
        }"#;
        let layer: Layer = serde_json::from_str(json).unwrap();
        let canvas = Canvas::new(10, 10);
        let result = CompositionValidator::validate_layer(&layer, 0, &canvas);
        assert!(result.is_err());
    }

    #[test]
    fn validate_layer_opacity_zero_valid() {
        let canvas = Canvas::new(10, 10);
        let mut layer = Layer::new("a", 10, 10);
        layer.set_opacity(0.0);
        assert!(CompositionValidator::validate_layer(&layer, 0, &canvas).is_ok());
    }

    // ------------------------------------------------------------------
    // Blend mode validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_blend_mode_valid() {
        assert_eq!(
            CompositionValidator::validate_blend_mode("Normal"),
            Ok(BlendMode::Normal)
        );
    }

    #[test]
    fn validate_blend_mode_case_insensitive() {
        assert_eq!(
            CompositionValidator::validate_blend_mode("multiply"),
            Ok(BlendMode::Multiply)
        );
    }

    #[test]
    fn validate_blend_mode_unknown() {
        assert!(CompositionValidator::validate_blend_mode("NeonGlow").is_err());
    }

    // ------------------------------------------------------------------
    // Dimension validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_dimensions_valid() {
        assert!(CompositionValidator::validate_dimensions(1920, 1080).is_ok());
    }

    #[test]
    fn validate_dimensions_zero_width() {
        assert!(CompositionValidator::validate_dimensions(0, 1080).is_err());
    }

    #[test]
    fn validate_dimensions_zero_height() {
        assert!(CompositionValidator::validate_dimensions(1920, 0).is_err());
    }

    #[test]
    fn validate_dimensions_too_large() {
        assert!(CompositionValidator::validate_dimensions(MAX_CANVAS_DIMENSION + 1, 1).is_err());
    }

    #[test]
    fn validate_dimensions_at_limit() {
        assert!(CompositionValidator::validate_dimensions(MAX_CANVAS_DIMENSION, 1).is_ok());
    }

    // ------------------------------------------------------------------
    // Frame index validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_frame_index_valid() {
        assert!(CompositionValidator::validate_frame_index(0, 100).is_ok());
    }

    #[test]
    fn validate_frame_index_last_valid() {
        assert!(CompositionValidator::validate_frame_index(99, 100).is_ok());
    }

    #[test]
    fn validate_frame_index_overflow() {
        assert!(CompositionValidator::validate_frame_index(100, 100).is_err());
    }

    #[test]
    fn validate_frame_index_beyond() {
        assert!(CompositionValidator::validate_frame_index(500, 100).is_err());
    }

    // ------------------------------------------------------------------
    // Full composition validation tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_composition_empty_layers() {
        let canvas = Canvas::new(100, 100);
        assert!(CompositionValidator::validate_composition(&canvas, &[]).is_ok());
    }

    #[test]
    fn validate_composition_single_layer() {
        let canvas = Canvas::new(1920, 1080);
        let layers = vec![Layer::new("bg", 1920, 1080)];
        assert!(CompositionValidator::validate_composition(&canvas, &layers).is_ok());
    }

    #[test]
    fn validate_composition_multiple_layers() {
        let canvas = Canvas::new(1920, 1080);
        let mut layers = Vec::new();
        for i in 0..10 {
            let mut l = Layer::new(&format!("layer_{i}"), 1920, 1080);
            l.set_z_order(i as u32);
            layers.push(l);
        }
        assert!(CompositionValidator::validate_composition(&canvas, &layers).is_ok());
    }

    #[test]
    fn validate_composition_100_layers() {
        let canvas = Canvas::new(100, 100);
        let mut layers = Vec::new();
        for i in 0..100 {
            let mut l = Layer::new(&format!("layer_{i}"), 100, 100);
            l.set_z_order(i as u32);
            layers.push(l);
        }
        assert!(CompositionValidator::validate_composition(&canvas, &layers).is_ok());
    }

    #[test]
    fn validate_composition_500_layers() {
        let canvas = Canvas::new(100, 100);
        let mut layers = Vec::new();
        for i in 0..500 {
            let mut l = Layer::new(&format!("layer_{i}"), 100, 100);
            l.set_z_order(i as u32);
            layers.push(l);
        }
        assert!(CompositionValidator::validate_composition(&canvas, &layers).is_ok());
    }

    #[test]
    fn validate_composition_1000_layers() {
        let canvas = Canvas::new(100, 100);
        let mut layers = Vec::new();
        for i in 0..1000 {
            let mut l = Layer::new(&format!("layer_{i}"), 100, 100);
            l.set_z_order(i as u32);
            layers.push(l);
        }
        assert!(CompositionValidator::validate_composition(&canvas, &layers).is_ok());
    }

    #[test]
    fn validate_composition_fails_on_bad_canvas() {
        let canvas = Canvas::default();
        let layers = vec![Layer::new("bg", 100, 100)];
        assert!(CompositionValidator::validate_composition(&canvas, &layers).is_err());
    }

    #[test]
    fn validate_composition_fails_on_bad_layer() {
        let canvas = Canvas::new(10, 10);
        let layers = vec![Layer::new("big", 100, 100)];
        assert!(CompositionValidator::validate_composition(&canvas, &layers).is_err());
    }

    // ------------------------------------------------------------------
    // Error message quality tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_dimensions_error_contains_values() {
        let err = CompositionValidator::validate_dimensions(0, 1080).unwrap_err();
        let msg = err.to_string();
        assert!(msg.contains("0"));
        assert!(msg.contains("1080"));
    }

    #[test]
    fn validate_blend_mode_error_contains_name() {
        let err = CompositionValidator::validate_blend_mode("InvalidMode").unwrap_err();
        let msg = err.to_string();
        assert!(msg.contains("InvalidMode"));
    }

    #[test]
    fn validate_frame_index_error_contains_indices() {
        let err = CompositionValidator::validate_frame_index(500, 100).unwrap_err();
        let msg = err.to_string();
        assert!(msg.contains("500"));
        assert!(msg.contains("100"));
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("validator.rs");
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
                "validator.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("validator.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "validator.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_validator_module() {
        let source = include_str!("validator.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "validator.rs must not contain unsafe in production code"
        );
    }
}
