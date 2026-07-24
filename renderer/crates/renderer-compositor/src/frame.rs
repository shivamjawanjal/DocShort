//! FrameBuffer — the output of a single composed frame.
//!
//! A [`FrameBuffer`] wraps a [`Canvas`] and adds frame-level
//! metadata (frame index, dimensions, timing). It is the final
//! output of the composition pipeline, ready for encoding.

use serde::Serialize;

use crate::canvas::Canvas;

/// A composed RGBA frame ready for encoding.
///
/// # Examples
///
/// ```rust
/// use renderer_compositor::frame::FrameBuffer;
///
/// let fb = FrameBuffer::new(0, 1920, 1080);
/// assert_eq!(fb.frame_index(), 0);
/// assert_eq!(fb.width(), 1920);
/// assert_eq!(fb.height(), 1080);
/// assert!(!fb.is_empty());
/// ```
#[derive(Debug, Clone, Default)]
pub struct FrameBuffer {
    /// The frame index (0-based).
    frame_index: u64,

    /// The underlying canvas.
    canvas: Canvas,
}

impl FrameBuffer {
    /// Creates a new empty frame buffer.
    pub fn new(frame_index: u64, width: u32, height: u32) -> Self {
        Self {
            frame_index,
            canvas: Canvas::new(width, height),
        }
    }

    /// Creates a frame buffer with a solid background color.
    pub fn with_background(frame_index: u64, width: u32, height: u32, bg: [u8; 4]) -> Self {
        Self {
            frame_index,
            canvas: Canvas::with_background(width, height, bg),
        }
    }

    /// Wraps an existing canvas into a frame buffer.
    pub fn from_canvas(frame_index: u64, canvas: Canvas) -> Self {
        Self {
            frame_index,
            canvas,
        }
    }

    /// Returns the frame index.
    pub fn frame_index(&self) -> u64 {
        self.frame_index
    }

    /// Returns the frame width.
    pub fn width(&self) -> u32 {
        self.canvas.width()
    }

    /// Returns the frame height.
    pub fn height(&self) -> u32 {
        self.canvas.height()
    }

    /// Returns a reference to the underlying canvas.
    pub fn canvas(&self) -> &Canvas {
        &self.canvas
    }

    /// Returns a mutable reference to the underlying canvas.
    pub fn canvas_mut(&mut self) -> &mut Canvas {
        &mut self.canvas
    }

    /// Consumes the frame buffer and returns the canvas.
    pub fn into_canvas(self) -> Canvas {
        self.canvas
    }

    /// Returns the raw RGBA pixel data.
    pub fn pixels(&self) -> &[u8] {
        self.canvas.pixels()
    }

    /// Returns the total byte length of the pixel data.
    pub fn byte_len(&self) -> usize {
        self.canvas.byte_len()
    }

    /// Returns whether the canvas is empty.
    pub fn is_empty(&self) -> bool {
        self.canvas.is_empty()
    }

    /// Returns the dimensions as `(width, height)`.
    pub fn dimensions(&self) -> (u32, u32) {
        self.canvas.dimensions()
    }

    /// Sets a pixel at `(x, y)`.
    pub fn set_pixel(&mut self, x: u32, y: u32, color: [u8; 4]) {
        self.canvas.set_pixel(x, y, color);
    }

    /// Gets a pixel at `(x, y)`.
    pub fn get_pixel(&self, x: u32, y: u32) -> [u8; 4] {
        self.canvas.get_pixel(x, y)
    }
}

impl Serialize for FrameBuffer {
    fn serialize<S>(&self, serializer: S) -> Result<S::Ok, S::Error>
    where
        S: serde::Serializer,
    {
        use serde::ser::SerializeStruct;
        let mut state = serializer.serialize_struct("FrameBuffer", 4)?;
        state.serialize_field("frame_index", &self.frame_index)?;
        state.serialize_field("width", &self.canvas.width())?;
        state.serialize_field("height", &self.canvas.height())?;
        state.serialize_field("pixel_count", &self.canvas.pixel_count())?;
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
    fn frame_buffer_new() {
        let fb = FrameBuffer::new(5, 1920, 1080);
        assert_eq!(fb.frame_index(), 5);
        assert_eq!(fb.width(), 1920);
        assert_eq!(fb.height(), 1080);
    }

    #[test]
    fn frame_buffer_with_background() {
        let fb = FrameBuffer::with_background(0, 2, 2, [255, 0, 0, 255]);
        assert_eq!(fb.get_pixel(0, 0), [255, 0, 0, 255]);
        assert_eq!(fb.get_pixel(1, 1), [255, 0, 0, 255]);
    }

    #[test]
    fn frame_buffer_from_canvas() {
        let mut c = Canvas::new(3, 3);
        c.set_pixel(1, 1, [42, 42, 42, 255]);
        let fb = FrameBuffer::from_canvas(10, c);
        assert_eq!(fb.frame_index(), 10);
        assert_eq!(fb.get_pixel(1, 1), [42, 42, 42, 255]);
    }

    #[test]
    fn frame_buffer_default() {
        let fb = FrameBuffer::default();
        assert_eq!(fb.frame_index(), 0);
        assert!(fb.is_empty());
    }

    // ------------------------------------------------------------------
    // Accessor tests
    // ------------------------------------------------------------------

    #[test]
    fn frame_buffer_pixels() {
        let mut fb = FrameBuffer::new(0, 2, 2);
        fb.set_pixel(0, 0, [1, 2, 3, 4]);
        let px = fb.pixels();
        assert_eq!(px[0], 1);
        assert_eq!(px[1], 2);
        assert_eq!(px[2], 3);
        assert_eq!(px[3], 4);
    }

    #[test]
    fn frame_buffer_byte_len() {
        let fb = FrameBuffer::new(0, 100, 50);
        assert_eq!(fb.byte_len(), 100 * 50 * 4);
    }

    #[test]
    fn frame_buffer_dimensions() {
        let fb = FrameBuffer::new(0, 640, 480);
        assert_eq!(fb.dimensions(), (640, 480));
    }

    #[test]
    fn frame_buffer_canvas_ref() {
        let fb = FrameBuffer::new(0, 10, 10);
        let c = fb.canvas();
        assert_eq!(c.width(), 10);
    }

    #[test]
    fn frame_buffer_canvas_mut() {
        let mut fb = FrameBuffer::new(0, 10, 10);
        fb.canvas_mut().set_pixel(0, 0, [1, 2, 3, 4]);
        assert_eq!(fb.get_pixel(0, 0), [1, 2, 3, 4]);
    }

    #[test]
    fn frame_buffer_into_canvas() {
        let fb = FrameBuffer::new(0, 5, 5);
        let c = fb.into_canvas();
        assert_eq!(c.width(), 5);
    }

    // ------------------------------------------------------------------
    // Serialization tests
    // ------------------------------------------------------------------

    #[test]
    fn frame_buffer_serialize() {
        let fb = FrameBuffer::new(42, 1920, 1080);
        let json = serde_json::to_string(&fb).unwrap();
        assert!(json.contains("42"));
        assert!(json.contains("1920"));
        assert!(json.contains("1080"));
    }

    // ------------------------------------------------------------------
    // Clone tests
    // ------------------------------------------------------------------

    #[test]
    fn frame_buffer_clone() {
        let mut fb = FrameBuffer::new(0, 2, 2);
        fb.set_pixel(0, 0, [42, 42, 42, 255]);
        let c = fb.clone();
        assert_eq!(c.get_pixel(0, 0), [42, 42, 42, 255]);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("frame.rs");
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
                "frame.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("frame.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "frame.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_frame_module() {
        let source = include_str!("frame.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "frame.rs must not contain unsafe in production code"
        );
    }
}
