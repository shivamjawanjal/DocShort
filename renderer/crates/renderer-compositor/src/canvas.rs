//! RGBA8 canvas — owns the pixel framebuffer for composition.
//!
//! A [`Canvas`] is a fixed-size RGBA8 pixel buffer that the
//! compositor writes to. It supports:
//!
//! - Creating a blank canvas (clear to solid color)
//! - Pixel-level read/write access
//! - Clearing to any RGBA value
//! - Resizing (re-allocating the buffer)
//! - Cloning (deep copy)
//!
//! The canvas does not perform any blending or compositing —
//! that logic lives in [`crate::blend`] and [`crate::pipeline`].

use serde::Serialize;

/// An RGBA8 pixel canvas.
///
/// The pixel data is stored as a flat `Vec<u8>` with
/// 4 bytes per pixel (R, G, B, A) in row-major order.
///
/// # Examples
///
/// ```rust
/// use renderer_compositor::canvas::Canvas;
///
/// let mut canvas = Canvas::new(1920, 1080);
/// assert_eq!(canvas.width(), 1920);
/// assert_eq!(canvas.height(), 1080);
/// assert_eq!(canvas.pixel_count(), 1920 * 1080);
/// assert_eq!(canvas.byte_len(), 1920 * 1080 * 4);
/// ```
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct Canvas {
    width: u32,
    height: u32,
    pixels: Vec<u8>,
}

/// Maximum canvas dimension (10,000 × 10,000).
pub const MAX_CANVAS_DIMENSION: u32 = 10_000;

/// Maximum canvas byte size (10,000 × 10,000 × 4 = 400 MB).
pub const MAX_CANVAS_BYTES: usize =
    MAX_CANVAS_DIMENSION as usize * MAX_CANVAS_DIMENSION as usize * 4;

impl Canvas {
    /// Creates a new canvas with the given dimensions, cleared to transparent black.
    ///
    /// # Panics
    ///
    /// Panics if width or height is 0, or if the total byte size
    /// exceeds `MAX_CANVAS_BYTES`. Use [`Canvas::try_new`] for
    /// non-panicking construction.
    pub fn new(width: u32, height: u32) -> Self {
        Self::try_new(width, height).unwrap_or_else(|e| panic!("Canvas::new: {e}"))
    }

    /// Creates a new canvas with the given dimensions, returning
    /// an error if dimensions are invalid.
    pub fn try_new(width: u32, height: u32) -> Result<Self, crate::error::CompositionError> {
        if width == 0 || height == 0 {
            return Err(crate::error::CompositionError::InvalidDimensions {
                message: format!("Canvas dimensions must be non-zero, got {width}x{height}"),
                width,
                height,
            });
        }
        let pixel_count = width as usize * height as usize;
        let byte_len = pixel_count * 4;
        if byte_len > MAX_CANVAS_BYTES {
            return Err(crate::error::CompositionError::InvalidDimensions {
                message: format!("Canvas byte size {byte_len} exceeds maximum {MAX_CANVAS_BYTES}"),
                width,
                height,
            });
        }
        Ok(Self {
            width,
            height,
            pixels: vec![0u8; byte_len],
        })
    }

    /// Creates a canvas filled with a solid RGBA color.
    pub fn with_background(width: u32, height: u32, color: [u8; 4]) -> Self {
        let mut canvas = Self::new(width, height);
        canvas.clear(color);
        canvas
    }

    /// Returns the canvas width in pixels.
    pub fn width(&self) -> u32 {
        self.width
    }

    /// Returns the canvas height in pixels.
    pub fn height(&self) -> u32 {
        self.height
    }

    /// Returns the total number of pixels.
    pub fn pixel_count(&self) -> usize {
        self.width as usize * self.height as usize
    }

    /// Returns the total byte length of the pixel buffer.
    pub fn byte_len(&self) -> usize {
        self.pixels.len()
    }

    /// Returns whether the canvas is empty (0 pixels).
    pub fn is_empty(&self) -> bool {
        self.pixels.is_empty()
    }

    /// Returns the canvas dimensions as `(width, height)`.
    pub fn dimensions(&self) -> (u32, u32) {
        (self.width, self.height)
    }

    /// Returns an immutable reference to the raw RGBA pixel data.
    pub fn pixels(&self) -> &[u8] {
        &self.pixels
    }

    /// Returns a mutable reference to the raw RGBA pixel data.
    pub fn pixels_mut(&mut self) -> &mut [u8] {
        &mut self.pixels
    }

    /// Consumes the canvas and returns the raw pixel buffer.
    pub fn into_pixels(self) -> Vec<u8> {
        self.pixels
    }

    /// Sets a single pixel at `(x, y)`.
    ///
    /// Coordinates are 0-based from the top-left corner.
    /// Does nothing if coordinates are out of bounds.
    pub fn set_pixel(&mut self, x: u32, y: u32, color: [u8; 4]) {
        if x < self.width && y < self.height {
            let idx = ((y as usize) * (self.width as usize) + (x as usize)) * 4;
            self.pixels[idx] = color[0];
            self.pixels[idx + 1] = color[1];
            self.pixels[idx + 2] = color[2];
            self.pixels[idx + 3] = color[3];
        }
    }

    /// Returns the RGBA color of a pixel at `(x, y)`.
    ///
    /// Returns `[0, 0, 0, 0]` if coordinates are out of bounds.
    pub fn get_pixel(&self, x: u32, y: u32) -> [u8; 4] {
        if x < self.width && y < self.height {
            let idx = ((y as usize) * (self.width as usize) + (x as usize)) * 4;
            [
                self.pixels[idx],
                self.pixels[idx + 1],
                self.pixels[idx + 2],
                self.pixels[idx + 3],
            ]
        } else {
            [0, 0, 0, 0]
        }
    }

    /// Clears the entire canvas to a solid RGBA color.
    pub fn clear(&mut self, color: [u8; 4]) {
        for pixel in self.pixels.chunks_exact_mut(4) {
            pixel[0] = color[0];
            pixel[1] = color[1];
            pixel[2] = color[2];
            pixel[3] = color[3];
        }
    }

    /// Resizes the canvas to new dimensions.
    ///
    /// Pixels beyond the new dimensions are discarded.
    /// New pixels are filled with transparent black.
    pub fn resize(
        &mut self,
        new_width: u32,
        new_height: u32,
    ) -> Result<(), crate::error::CompositionError> {
        if new_width == 0 || new_height == 0 {
            return Err(crate::error::CompositionError::InvalidDimensions {
                message: format!(
                    "Resize dimensions must be non-zero, got {new_width}x{new_height}"
                ),
                width: new_width,
                height: new_height,
            });
        }
        let new_byte_len = new_width as usize * new_height as usize * 4;
        if new_byte_len > MAX_CANVAS_BYTES {
            return Err(crate::error::CompositionError::InvalidDimensions {
                message: format!(
                    "Resize byte size {new_byte_len} exceeds maximum {MAX_CANVAS_BYTES}"
                ),
                width: new_width,
                height: new_height,
            });
        }

        let old_width = self.width as usize;
        let old_height = self.height as usize;
        let mut new_pixels = vec![0u8; new_byte_len];

        // Copy overlapping region
        let copy_w = (old_width).min(new_width as usize);
        let copy_h = (old_height).min(new_height as usize);
        for y in 0..copy_h {
            let src_start = y * old_width * 4;
            let dst_start = y * (new_width as usize) * 4;
            let copy_bytes = copy_w * 4;
            new_pixels[dst_start..dst_start + copy_bytes]
                .copy_from_slice(&self.pixels[src_start..src_start + copy_bytes]);
        }

        self.width = new_width;
        self.height = new_height;
        self.pixels = new_pixels;
        Ok(())
    }

    /// Deep-copies a rectangular region into a new pixel buffer.
    ///
    /// Returns the pixel data for the region `(x, y, w, h)`.
    /// Out-of-bounds regions are clamped.
    pub fn copy_region(&self, x: u32, y: u32, w: u32, h: u32) -> Vec<u8> {
        let x = x.min(self.width);
        let y = y.min(self.height);
        let w = w.min(self.width - x);
        let h = h.min(self.height - y);
        let mut buf = vec![0u8; (w * h * 4) as usize];
        for row in 0..h {
            let src_start = ((y + row) as usize * self.width as usize + x as usize) * 4;
            let dst_start = row as usize * w as usize * 4;
            let copy_bytes = w as usize * 4;
            buf[dst_start..dst_start + copy_bytes]
                .copy_from_slice(&self.pixels[src_start..src_start + copy_bytes]);
        }
        buf
    }

    /// Returns a reference to the underlying pixel data.
    pub fn data(&self) -> &[u8] {
        &self.pixels
    }
}

impl Serialize for Canvas {
    fn serialize<S>(&self, serializer: S) -> Result<S::Ok, S::Error>
    where
        S: serde::Serializer,
    {
        use serde::ser::SerializeStruct;
        let mut state = serializer.serialize_struct("Canvas", 3)?;
        state.serialize_field("width", &self.width)?;
        state.serialize_field("height", &self.height)?;
        state.serialize_field("pixel_count", &self.pixel_count())?;
        state.end()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // Construction tests
    // ------------------------------------------------------------------

    #[test]
    fn canvas_new_1x1() {
        let c = Canvas::new(1, 1);
        assert_eq!(c.width(), 1);
        assert_eq!(c.height(), 1);
        assert_eq!(c.pixel_count(), 1);
        assert_eq!(c.byte_len(), 4);
        assert!(!c.is_empty());
    }

    #[test]
    fn canvas_new_1920x1080() {
        let c = Canvas::new(1920, 1080);
        assert_eq!(c.width(), 1920);
        assert_eq!(c.height(), 1080);
        assert_eq!(c.pixel_count(), 1920 * 1080);
        assert_eq!(c.byte_len(), 1920 * 1080 * 4);
    }

    #[test]
    fn canvas_try_new_valid() {
        let c = Canvas::try_new(100, 50);
        assert!(c.is_ok());
    }

    #[test]
    fn canvas_try_new_zero_width() {
        let c = Canvas::try_new(0, 100);
        assert!(c.is_err());
    }

    #[test]
    fn canvas_try_new_zero_height() {
        let c = Canvas::try_new(100, 0);
        assert!(c.is_err());
    }

    #[test]
    fn canvas_new_zero_width_panics() {
        let result = std::panic::catch_unwind(|| {
            let _c = Canvas::new(0, 100);
        });
        assert!(result.is_err());
    }

    #[test]
    fn canvas_with_background() {
        let c = Canvas::with_background(2, 2, [255, 0, 0, 255]);
        assert_eq!(c.get_pixel(0, 0), [255, 0, 0, 255]);
        assert_eq!(c.get_pixel(1, 1), [255, 0, 0, 255]);
    }

    #[test]
    fn canvas_default() {
        let c = Canvas::default();
        assert!(c.is_empty());
        assert_eq!(c.width(), 0);
        assert_eq!(c.height(), 0);
    }

    // ------------------------------------------------------------------
    // Pixel access tests
    // ------------------------------------------------------------------

    #[test]
    fn canvas_set_get_pixel() {
        let mut c = Canvas::new(10, 10);
        c.set_pixel(5, 3, [100, 200, 50, 255]);
        assert_eq!(c.get_pixel(5, 3), [100, 200, 50, 255]);
    }

    #[test]
    fn canvas_get_pixel_out_of_bounds() {
        let c = Canvas::new(5, 5);
        assert_eq!(c.get_pixel(5, 0), [0, 0, 0, 0]);
        assert_eq!(c.get_pixel(0, 5), [0, 0, 0, 0]);
        assert_eq!(c.get_pixel(100, 100), [0, 0, 0, 0]);
    }

    #[test]
    fn canvas_set_pixel_out_of_bounds_no_panic() {
        let mut c = Canvas::new(5, 5);
        c.set_pixel(5, 0, [1, 2, 3, 4]);
        c.set_pixel(0, 5, [1, 2, 3, 4]);
        c.set_pixel(100, 100, [1, 2, 3, 4]);
    }

    #[test]
    fn canvas_pixel_corners() {
        let mut c = Canvas::new(10, 10);
        c.set_pixel(0, 0, [1, 0, 0, 255]);
        c.set_pixel(9, 0, [0, 1, 0, 255]);
        c.set_pixel(0, 9, [0, 0, 1, 255]);
        c.set_pixel(9, 9, [1, 1, 1, 255]);
        assert_eq!(c.get_pixel(0, 0), [1, 0, 0, 255]);
        assert_eq!(c.get_pixel(9, 0), [0, 1, 0, 255]);
        assert_eq!(c.get_pixel(0, 9), [0, 0, 1, 255]);
        assert_eq!(c.get_pixel(9, 9), [1, 1, 1, 255]);
    }

    // ------------------------------------------------------------------
    // Clear tests
    // ------------------------------------------------------------------

    #[test]
    fn canvas_clear() {
        let mut c = Canvas::new(5, 5);
        c.set_pixel(2, 2, [255, 255, 255, 255]);
        c.clear([0, 0, 0, 0]);
        assert_eq!(c.get_pixel(2, 2), [0, 0, 0, 0]);
    }

    #[test]
    fn canvas_clear_to_color() {
        let mut c = Canvas::new(3, 3);
        c.clear([255, 128, 64, 32]);
        for y in 0..3 {
            for x in 0..3 {
                assert_eq!(c.get_pixel(x, y), [255, 128, 64, 32]);
            }
        }
    }

    // ------------------------------------------------------------------
    // Resize tests
    // ------------------------------------------------------------------

    #[test]
    fn canvas_resize_larger() {
        let mut c = Canvas::new(2, 2);
        c.set_pixel(0, 0, [255, 0, 0, 255]);
        c.resize(4, 4).unwrap();
        assert_eq!(c.width(), 4);
        assert_eq!(c.height(), 4);
        assert_eq!(c.get_pixel(0, 0), [255, 0, 0, 255]);
        // New pixels should be transparent
        assert_eq!(c.get_pixel(3, 3), [0, 0, 0, 0]);
    }

    #[test]
    fn canvas_resize_smaller() {
        let mut c = Canvas::new(4, 4);
        c.set_pixel(0, 0, [255, 0, 0, 255]);
        c.set_pixel(3, 3, [0, 255, 0, 255]);
        c.resize(2, 2).unwrap();
        assert_eq!(c.width(), 2);
        assert_eq!(c.height(), 2);
        assert_eq!(c.get_pixel(0, 0), [255, 0, 0, 255]);
    }

    #[test]
    fn canvas_resize_zero_invalid() {
        let mut c = Canvas::new(10, 10);
        assert!(c.resize(0, 10).is_err());
        assert!(c.resize(10, 0).is_err());
    }

    #[test]
    fn canvas_resize_preserves_content() {
        let mut c = Canvas::new(3, 3);
        c.set_pixel(1, 1, [42, 42, 42, 255]);
        c.resize(5, 5).unwrap();
        assert_eq!(c.get_pixel(1, 1), [42, 42, 42, 255]);
    }

    // ------------------------------------------------------------------
    // Copy region tests
    // ------------------------------------------------------------------

    #[test]
    fn canvas_copy_region_full() {
        let mut c = Canvas::new(4, 4);
        c.clear([100, 100, 100, 255]);
        let region = c.copy_region(0, 0, 4, 4);
        assert_eq!(region.len(), 4 * 4 * 4);
        assert_eq!(region[0], 100);
    }

    #[test]
    fn canvas_copy_region_partial() {
        let mut c = Canvas::new(4, 4);
        c.set_pixel(1, 1, [200, 0, 0, 255]);
        let region = c.copy_region(0, 0, 2, 2);
        assert_eq!(region.len(), 2 * 2 * 4);
    }

    #[test]
    fn canvas_copy_region_clamped() {
        let c = Canvas::new(4, 4);
        let region = c.copy_region(3, 3, 10, 10);
        assert_eq!(region.len(), 4);
    }

    // ------------------------------------------------------------------
    // dimensions and data tests
    // ------------------------------------------------------------------

    #[test]
    fn canvas_dimensions_tuple() {
        let c = Canvas::new(100, 200);
        assert_eq!(c.dimensions(), (100, 200));
    }

    #[test]
    fn canvas_data() {
        let mut c = Canvas::new(2, 2);
        c.set_pixel(0, 0, [1, 2, 3, 4]);
        let data = c.data();
        assert_eq!(data[0], 1);
        assert_eq!(data[1], 2);
        assert_eq!(data[2], 3);
        assert_eq!(data[3], 4);
    }

    #[test]
    fn canvas_pixels_mut() {
        let mut c = Canvas::new(1, 1);
        let px = c.pixels_mut();
        px[0] = 42;
        px[1] = 43;
        px[2] = 44;
        px[3] = 45;
        assert_eq!(c.get_pixel(0, 0), [42, 43, 44, 45]);
    }

    #[test]
    fn canvas_into_pixels() {
        let c = Canvas::new(1, 1);
        let pixels = c.into_pixels();
        assert_eq!(pixels.len(), 4);
    }

    // ------------------------------------------------------------------
    // Serialization tests
    // ------------------------------------------------------------------

    #[test]
    fn canvas_serialize_metadata() {
        let c = Canvas::new(1920, 1080);
        let json = serde_json::to_string(&c).unwrap();
        assert!(json.contains("1920"));
        assert!(json.contains("1080"));
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("canvas.rs");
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
                "canvas.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("canvas.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "canvas.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_canvas_module() {
        let source = include_str!("canvas.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "canvas.rs must not contain unsafe in production code"
        );
    }
}
