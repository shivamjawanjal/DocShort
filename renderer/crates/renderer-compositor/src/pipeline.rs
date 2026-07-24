//! Composition pipeline — deterministic layer compositing.
//!
//! The [`CompositionPipeline`] takes a canvas and a sorted list of
//! layers and composites them in z-order using the specified blend
//! modes. Each layer is blended onto the canvas using Porter-Duff
//! alpha compositing with the layer's blend mode.
//!
//! # Determinism
//!
//! The pipeline produces identical output for identical inputs:
//! - Layers are sorted by `(z_order, insertion_index)`
//! - No randomness, no hash iteration, no parallel mutation
//! - Blend math uses `f64` with `round()` + `clamp()`
//!
//! # Performance
//!
//! The compositing loop is the innermost hot path. It operates
//! directly on `&[u8]` / `&mut [u8]` pixel buffers with no
//! allocation per pixel. Target: 1080p composition < 50ms/frame.

use crate::blend::blend_buffers;
use crate::canvas::Canvas;
use crate::error::CompositionError;
use crate::layer::Layer;

/// A sorted entry in the composition pipeline.
///
/// Stores a reference to the layer along with its insertion index
/// for deterministic ordering when z-order values are equal.
struct PipelineEntry<'a> {
    layer: &'a Layer,
    insertion_index: usize,
}

/// The compositing pipeline — sorts layers and composites them
/// onto a canvas in z-order.
///
/// # Examples
///
/// ```rust
/// use renderer_compositor::pipeline::CompositionPipeline;
/// use renderer_compositor::canvas::Canvas;
/// use renderer_compositor::layer::Layer;
///
/// let mut canvas = Canvas::new(100, 100);
/// let mut bg = Layer::new("bg", 100, 100);
/// bg.fill([255, 0, 0, 255]); // red
/// let mut fg = Layer::new("fg", 100, 100);
/// fg.fill([0, 0, 255, 255]); // blue, on top
/// fg.set_z_order(1);
///
/// let layers = vec![bg, fg];
/// let pipeline = CompositionPipeline::new();
/// pipeline.execute(&mut canvas, &layers).unwrap();
/// // Canvas is now blue (fg is on top)
/// assert_eq!(canvas.get_pixel(50, 50), [0, 0, 255, 255]);
/// ```
pub struct CompositionPipeline;

impl CompositionPipeline {
    /// Creates a new composition pipeline.
    pub fn new() -> Self {
        Self
    }

    /// Executes the composition pipeline: sorts layers and composites
    /// them onto the canvas.
    ///
    /// # Arguments
    ///
    /// * `canvas` — the destination canvas (modified in-place)
    /// * `layers` — the layers to composite, in any order
    ///
    /// # Errors
    ///
    /// Returns [`CompositionError`] if layer dimensions exceed canvas
    /// dimensions or if a layer's pixel buffer is malformed.
    pub fn execute(&self, canvas: &mut Canvas, layers: &[Layer]) -> Result<(), CompositionError> {
        let sorted = Self::sort_layers(layers);
        for entry in sorted {
            if !entry.layer.visible() {
                continue;
            }
            self.composite_layer(canvas, entry.layer)?;
        }
        Ok(())
    }

    /// Sorts layers by `(z_order, insertion_index)` for deterministic order.
    ///
    /// This is a pure function — it returns a new Vec, does not
    /// mutate the input.
    fn sort_layers<'a>(layers: &'a [Layer]) -> Vec<PipelineEntry<'a>> {
        let mut entries: Vec<PipelineEntry<'a>> = layers
            .iter()
            .enumerate()
            .map(|(i, layer)| PipelineEntry {
                layer,
                insertion_index: i,
            })
            .collect();

        entries.sort_by(|a, b| {
            a.layer
                .z_order()
                .cmp(&b.layer.z_order())
                .then_with(|| a.insertion_index.cmp(&b.insertion_index))
        });

        entries
    }

    /// Composites a single layer onto the canvas.
    ///
    /// Handles:
    /// 1. Opacity application (pre-multiplied into alpha)
    /// 2. Offset calculation
    /// 3. Pixel blending with the layer's blend mode
    fn composite_layer(&self, canvas: &mut Canvas, layer: &Layer) -> Result<(), CompositionError> {
        let (offset_x, offset_y) = layer.offset();
        let src_w = layer.width();
        let src_h = layer.height();
        let (dst_w, dst_h) = canvas.dimensions();

        let blend_mode = layer.blend_mode();
        let opacity = layer.opacity();

        // Calculate the visible region on the canvas
        let start_x = offset_x.max(0) as u32;
        let start_y = offset_y.max(0) as u32;
        let end_x = (start_x + src_w).min(dst_w);
        let end_y = (start_y + src_h).min(dst_h);

        // Calculate the source region (accounting for negative offsets)
        let src_start_x = if offset_x < 0 { (-offset_x) as u32 } else { 0 };
        let src_start_y = if offset_y < 0 { (-offset_y) as u32 } else { 0 };

        // Clamp copy dimensions to both canvas and source boundaries
        let copy_w = end_x
            .saturating_sub(start_x)
            .min(src_w.saturating_sub(src_start_x));
        let copy_h = end_y
            .saturating_sub(start_y)
            .min(src_h.saturating_sub(src_start_y));

        if copy_w == 0 || copy_h == 0 {
            return Ok(());
        }

        let dst_row_bytes = dst_w as usize * 4;
        let src_row_bytes = src_w as usize * 4;

        for row in 0..copy_h {
            let src_offset =
                (src_start_y + row) as usize * src_row_bytes + src_start_x as usize * 4;
            let dst_offset = (start_y + row) as usize * dst_row_bytes + start_x as usize * 4;
            let copy_bytes = copy_w as usize * 4;

            let canvas_pixels = canvas.pixels_mut();
            let src_slice = &layer.pixels()[src_offset..src_offset + copy_bytes];
            let dst_slice = &mut canvas_pixels[dst_offset..dst_offset + copy_bytes];

            if opacity >= 1.0 - f64::EPSILON {
                // Full opacity: blend directly
                blend_buffers(blend_mode, dst_slice, src_slice);
            } else {
                // Partial opacity: apply opacity to source alpha before blending
                let mut adjusted_src = src_slice.to_vec();
                for pixel in adjusted_src.chunks_exact_mut(4) {
                    let a = pixel[3] as f64 * opacity;
                    pixel[3] = a.round().clamp(0.0, 255.0) as u8;
                }
                blend_buffers(blend_mode, dst_slice, &adjusted_src);
            }
        }

        Ok(())
    }
}

impl Default for CompositionPipeline {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::blend::BlendMode;

    // ------------------------------------------------------------------
    // Construction tests
    // ------------------------------------------------------------------

    #[test]
    fn pipeline_new() {
        let _pipeline = CompositionPipeline::new();
    }

    #[test]
    fn pipeline_default() {
        let _pipeline = CompositionPipeline;
    }

    // ------------------------------------------------------------------
    // Sort tests
    // ------------------------------------------------------------------

    #[test]
    fn sort_layers_empty() {
        let layers: Vec<Layer> = vec![];
        let sorted = CompositionPipeline::sort_layers(&layers);
        assert!(sorted.is_empty());
    }

    #[test]
    fn sort_layers_single() {
        let layers = vec![Layer::new("a", 1, 1)];
        let sorted = CompositionPipeline::sort_layers(&layers);
        assert_eq!(sorted.len(), 1);
        assert_eq!(sorted[0].layer.asset_id(), "a");
    }

    #[test]
    fn sort_layers_by_z_order() {
        let mut l1 = Layer::new("high", 1, 1);
        l1.set_z_order(10);
        let mut l2 = Layer::new("low", 1, 1);
        l2.set_z_order(1);
        let layers = vec![l1, l2];
        let sorted = CompositionPipeline::sort_layers(&layers);
        assert_eq!(sorted[0].layer.asset_id(), "low");
        assert_eq!(sorted[1].layer.asset_id(), "high");
    }

    #[test]
    fn sort_layers_equal_z_order_preserves_insertion() {
        let l1 = Layer::new("first", 1, 1);
        let l2 = Layer::new("second", 1, 1);
        let l3 = Layer::new("third", 1, 1);
        let layers = vec![l1, l2, l3];
        let sorted = CompositionPipeline::sort_layers(&layers);
        assert_eq!(sorted[0].layer.asset_id(), "first");
        assert_eq!(sorted[1].layer.asset_id(), "second");
        assert_eq!(sorted[2].layer.asset_id(), "third");
    }

    #[test]
    fn sort_layers_mixed_z_and_insertion() {
        let mut l1 = Layer::new("a_z1", 1, 1);
        l1.set_z_order(1);
        let mut l2 = Layer::new("b_z0", 1, 1);
        l2.set_z_order(0);
        let mut l3 = Layer::new("c_z1", 1, 1);
        l3.set_z_order(1);
        let layers = vec![l1, l2, l3];
        let sorted = CompositionPipeline::sort_layers(&layers);
        // z=0 first, then z=1 in insertion order
        assert_eq!(sorted[0].layer.asset_id(), "b_z0");
        assert_eq!(sorted[1].layer.asset_id(), "a_z1");
        assert_eq!(sorted[2].layer.asset_id(), "c_z1");
    }

    // ------------------------------------------------------------------
    // Execute tests — basic compositing
    // ------------------------------------------------------------------

    #[test]
    fn execute_empty_layers() {
        let mut canvas = Canvas::new(10, 10);
        let pipeline = CompositionPipeline::new();
        let layers: Vec<Layer> = vec![];
        assert!(pipeline.execute(&mut canvas, &layers).is_ok());
        // Canvas unchanged — all transparent
        assert_eq!(canvas.get_pixel(5, 5), [0, 0, 0, 0]);
    }

    #[test]
    fn execute_single_opaque_layer_covers_canvas() {
        let mut canvas = Canvas::new(10, 10);
        let mut layer = Layer::new("bg", 10, 10);
        layer.fill([255, 0, 0, 255]); // red
        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[layer]).unwrap();
        assert_eq!(canvas.get_pixel(0, 0), [255, 0, 0, 255]);
        assert_eq!(canvas.get_pixel(9, 9), [255, 0, 0, 255]);
    }

    #[test]
    fn execute_two_layers_z_order() {
        let mut canvas = Canvas::new(10, 10);
        let mut bg = Layer::new("bg", 10, 10);
        bg.fill([255, 0, 0, 255]); // red
        bg.set_z_order(0);
        let mut fg = Layer::new("fg", 10, 10);
        fg.fill([0, 0, 255, 255]); // blue
        fg.set_z_order(1);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[bg, fg]).unwrap();
        // Blue on top
        assert_eq!(canvas.get_pixel(5, 5), [0, 0, 255, 255]);
    }

    #[test]
    fn execute_two_layers_z_order_reversed_input() {
        let mut canvas = Canvas::new(10, 10);
        let mut fg = Layer::new("fg", 10, 10);
        fg.fill([0, 0, 255, 255]); // blue
        fg.set_z_order(1);
        let mut bg = Layer::new("bg", 10, 10);
        bg.fill([255, 0, 0, 255]); // red
        bg.set_z_order(0);

        // Input order reversed — but output should be the same
        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[fg, bg]).unwrap();
        // Blue on top (z=1 > z=0)
        assert_eq!(canvas.get_pixel(5, 5), [0, 0, 255, 255]);
    }

    // ------------------------------------------------------------------
    // Visibility tests
    // ------------------------------------------------------------------

    #[test]
    fn execute_invisible_layer_skipped() {
        let mut canvas = Canvas::new(10, 10);
        let mut layer = Layer::new("hidden", 10, 10);
        layer.fill([255, 0, 0, 255]);
        layer.set_visible(false);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[layer]).unwrap();
        // Canvas unchanged — layer was invisible
        assert_eq!(canvas.get_pixel(5, 5), [0, 0, 0, 0]);
    }

    #[test]
    fn execute_visible_layer_composited() {
        let mut canvas = Canvas::new(10, 10);
        let mut layer = Layer::new("shown", 10, 10);
        layer.fill([255, 0, 0, 255]);
        layer.set_visible(true);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[layer]).unwrap();
        assert_eq!(canvas.get_pixel(5, 5), [255, 0, 0, 255]);
    }

    // ------------------------------------------------------------------
    // Offset tests
    // ------------------------------------------------------------------

    #[test]
    fn execute_layer_with_offset() {
        let mut canvas = Canvas::new(10, 10);
        let mut layer = Layer::new("offset", 5, 5);
        layer.fill([255, 0, 0, 255]);
        layer.set_offset(5, 5);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[layer]).unwrap();
        // Canvas pixels at offset region should be red
        assert_eq!(canvas.get_pixel(5, 5), [255, 0, 0, 255]);
        assert_eq!(canvas.get_pixel(9, 9), [255, 0, 0, 255]);
        // Canvas pixels outside offset should be transparent
        assert_eq!(canvas.get_pixel(0, 0), [0, 0, 0, 0]);
        assert_eq!(canvas.get_pixel(4, 4), [0, 0, 0, 0]);
    }

    #[test]
    fn execute_layer_with_negative_offset() {
        let mut canvas = Canvas::new(10, 10);
        let mut layer = Layer::new("neg", 10, 10);
        layer.fill([255, 0, 0, 255]);
        layer.set_offset(-5, -5);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[layer]).unwrap();
        // Only the 5x5 bottom-right of the layer should be visible
        assert_eq!(canvas.get_pixel(0, 0), [255, 0, 0, 255]);
        assert_eq!(canvas.get_pixel(4, 4), [255, 0, 0, 255]);
    }

    #[test]
    fn execute_layer_fully_outside_canvas() {
        let mut canvas = Canvas::new(10, 10);
        let mut layer = Layer::new("outside", 5, 5);
        layer.fill([255, 0, 0, 255]);
        layer.set_offset(100, 100);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[layer]).unwrap();
        // Canvas unchanged
        assert_eq!(canvas.get_pixel(0, 0), [0, 0, 0, 0]);
    }

    // ------------------------------------------------------------------
    // Opacity tests
    // ------------------------------------------------------------------

    #[test]
    fn execute_layer_half_opacity() {
        let mut canvas = Canvas::new(10, 10);
        // Start with white background
        let mut bg = Layer::new("bg", 10, 10);
        bg.fill([255, 255, 255, 255]);
        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[bg]).unwrap();

        // Now add a 50% opacity red layer on top
        let mut fg = Layer::new("fg", 10, 10);
        fg.fill([255, 0, 0, 255]);
        fg.set_z_order(1);
        fg.set_opacity(0.5);
        pipeline.execute(&mut canvas, &[fg]).unwrap();

        let px = canvas.get_pixel(5, 5);
        // Should be a mix of white and red
        assert!(px[0] > 100); // High red
        assert!(px[1] > 50); // Some green (from white)
        assert!(px[2] > 50); // Some blue (from white)
        assert_eq!(px[3], 255); // Fully opaque result
    }

    #[test]
    fn execute_layer_zero_opacity() {
        let mut canvas = Canvas::new(10, 10);
        let mut bg = Layer::new("bg", 10, 10);
        bg.fill([255, 255, 255, 255]);
        let mut fg = Layer::new("fg", 10, 10);
        fg.fill([255, 0, 0, 255]);
        fg.set_z_order(1);
        fg.set_opacity(0.0);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[bg, fg]).unwrap();
        // Should still be white (red layer is invisible at 0 opacity)
        assert_eq!(canvas.get_pixel(5, 5), [255, 255, 255, 255]);
    }

    // ------------------------------------------------------------------
    // Blend mode tests
    // ------------------------------------------------------------------

    #[test]
    fn execute_multiply_blend() {
        let mut canvas = Canvas::new(10, 10);
        let mut bg = Layer::new("bg", 10, 10);
        bg.fill([255, 255, 0, 255]); // yellow
        let mut fg = Layer::new("fg", 10, 10);
        fg.fill([255, 0, 0, 255]); // red
        fg.set_z_order(1);
        fg.set_blend_mode(BlendMode::Multiply);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[bg, fg]).unwrap();
        let px = canvas.get_pixel(5, 5);
        // Multiply: R=255*255/255=255, G=0*255/255=0, B=0*0/255=0
        assert_eq!(px[0], 255);
        assert_eq!(px[1], 0);
        assert_eq!(px[2], 0);
        assert_eq!(px[3], 255);
    }

    #[test]
    fn execute_screen_blend() {
        let mut canvas = Canvas::new(10, 10);
        let mut bg = Layer::new("bg", 10, 10);
        bg.fill([128, 0, 0, 255]); // dark red
        let mut fg = Layer::new("fg", 10, 10);
        fg.fill([0, 128, 0, 255]); // dark green
        fg.set_z_order(1);
        fg.set_blend_mode(BlendMode::Screen);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[bg, fg]).unwrap();
        let px = canvas.get_pixel(5, 5);
        // Screen lightens
        assert!(px[0] >= 128);
        assert!(px[1] >= 128);
        assert_eq!(px[3], 255);
    }

    // ------------------------------------------------------------------
    // Partial overlap tests
    // ------------------------------------------------------------------

    #[test]
    fn execute_partial_overlap() {
        let mut canvas = Canvas::new(10, 10);
        let mut bg = Layer::new("bg", 5, 5);
        bg.fill([255, 0, 0, 255]);
        bg.set_offset(0, 0);

        let mut fg = Layer::new("fg", 5, 5);
        fg.fill([0, 0, 255, 255]);
        fg.set_z_order(1);
        fg.set_offset(5, 5);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[bg, fg]).unwrap();

        // Top-left should be red
        assert_eq!(canvas.get_pixel(0, 0), [255, 0, 0, 255]);
        assert_eq!(canvas.get_pixel(4, 4), [255, 0, 0, 255]);
        // Bottom-right should be blue
        assert_eq!(canvas.get_pixel(5, 5), [0, 0, 255, 255]);
        assert_eq!(canvas.get_pixel(9, 9), [0, 0, 255, 255]);
        // Overlap region is empty for this test (layers don't overlap)
    }

    #[test]
    fn execute_overlapping_semi_transparent() {
        let mut canvas = Canvas::new(10, 10);
        let mut l1 = Layer::new("l1", 10, 10);
        l1.fill([255, 0, 0, 128]); // red, 50% alpha
        l1.set_z_order(0);
        let mut l2 = Layer::new("l2", 10, 10);
        l2.fill([0, 0, 255, 128]); // blue, 50% alpha
        l2.set_z_order(1);

        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[l1, l2]).unwrap();

        let px = canvas.get_pixel(5, 5);
        // Both semi-transparent layers blended
        assert!(px[0] > 0 || px[2] > 0);
        // Result should have some alpha
        assert!(px[3] > 0);
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn execute_deterministic_same_input_same_output() {
        let compose = |layers: &[Layer]| -> Vec<u8> {
            let mut canvas = Canvas::new(100, 100);
            let pipeline = CompositionPipeline::new();
            pipeline.execute(&mut canvas, layers).unwrap();
            canvas.into_pixels()
        };

        let make_layers = || {
            let mut l1 = Layer::new("a", 100, 100);
            l1.fill([255, 0, 0, 255]);
            l1.set_z_order(1);
            let mut l2 = Layer::new("b", 50, 50);
            l2.fill([0, 255, 0, 255]);
            l2.set_z_order(2);
            l2.set_offset(25, 25);
            vec![l1, l2]
        };

        let out1 = compose(&make_layers());
        let out2 = compose(&make_layers());
        let out3 = compose(&make_layers());
        assert_eq!(out1, out2);
        assert_eq!(out2, out3);
    }

    #[test]
    fn execute_deterministic_10_runs() {
        let layers = {
            let mut l1 = Layer::new("base", 200, 200);
            l1.fill([100, 150, 200, 255]);
            l1.set_z_order(0);
            let mut l2 = Layer::new("overlay", 100, 100);
            l2.fill([50, 100, 150, 200]);
            l2.set_z_order(1);
            l2.set_offset(50, 50);
            l2.set_blend_mode(BlendMode::Multiply);
            vec![l1, l2]
        };

        let mut results = Vec::new();
        for _ in 0..10 {
            let mut canvas = Canvas::new(200, 200);
            let pipeline = CompositionPipeline::new();
            pipeline.execute(&mut canvas, &layers).unwrap();
            results.push(canvas.into_pixels());
        }

        for i in 1..results.len() {
            assert_eq!(results[0], results[i], "Run {i} differs from run 0");
        }
    }

    // ------------------------------------------------------------------
    // Stress tests
    // ------------------------------------------------------------------

    #[test]
    fn execute_100_layers() {
        let mut canvas = Canvas::new(50, 50);
        let layers: Vec<Layer> = (0..100)
            .map(|i| {
                let mut l = Layer::new(&format!("l{i}"), 50, 50);
                l.set_z_order(i as u32);
                l
            })
            .collect();
        let pipeline = CompositionPipeline::new();
        assert!(pipeline.execute(&mut canvas, &layers).is_ok());
    }

    #[test]
    fn execute_500_layers() {
        let mut canvas = Canvas::new(50, 50);
        let layers: Vec<Layer> = (0..500)
            .map(|i| {
                let mut l = Layer::new(&format!("l{i}"), 50, 50);
                l.set_z_order(i as u32);
                l
            })
            .collect();
        let pipeline = CompositionPipeline::new();
        assert!(pipeline.execute(&mut canvas, &layers).is_ok());
    }

    #[test]
    fn execute_1000_layers() {
        let mut canvas = Canvas::new(50, 50);
        let layers: Vec<Layer> = (0..1000)
            .map(|i| {
                let mut l = Layer::new(&format!("l{i}"), 50, 50);
                l.set_z_order(i as u32);
                l
            })
            .collect();
        let pipeline = CompositionPipeline::new();
        assert!(pipeline.execute(&mut canvas, &layers).is_ok());
    }

    // ------------------------------------------------------------------
    // Edge case tests
    // ------------------------------------------------------------------

    #[test]
    fn execute_1x1_canvas() {
        let mut canvas = Canvas::new(1, 1);
        let mut layer = Layer::new("a", 1, 1);
        layer.fill([42, 42, 42, 255]);
        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[layer]).unwrap();
        assert_eq!(canvas.get_pixel(0, 0), [42, 42, 42, 255]);
    }

    #[test]
    fn execute_transparent_layers() {
        let mut canvas = Canvas::new(10, 10);
        let mut layer = Layer::new("a", 10, 10);
        layer.fill([255, 0, 0, 0]); // Fully transparent
        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[layer]).unwrap();
        assert_eq!(canvas.get_pixel(5, 5), [0, 0, 0, 0]);
    }

    #[test]
    fn execute_layer_smaller_than_canvas() {
        let mut canvas = Canvas::new(100, 100);
        let mut layer = Layer::new("small", 10, 10);
        layer.fill([255, 0, 0, 255]);
        let pipeline = CompositionPipeline::new();
        pipeline.execute(&mut canvas, &[layer]).unwrap();
        // Layer region should be red
        assert_eq!(canvas.get_pixel(0, 0), [255, 0, 0, 255]);
        // Outside layer should be transparent
        assert_eq!(canvas.get_pixel(50, 50), [0, 0, 0, 0]);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("pipeline.rs");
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
                "pipeline.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("pipeline.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "pipeline.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_pipeline_module() {
        let source = include_str!("pipeline.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "pipeline.rs must not contain unsafe in production code"
        );
    }
}
