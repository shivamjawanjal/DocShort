//! Frame context for effect application.
//!
//! An [`EffectContext`] carries the frame dimensions and other
//! metadata needed by effects that modify geometry (crop, border)
//! or need to know the frame size (shadow, blur).

/// Context passed to effect functions.
///
/// Carries the current frame dimensions so effects can perform
/// bounds checking and geometric operations.
///
/// # Examples
///
/// ```rust
/// use renderer_effects::context::EffectContext;
///
/// let ctx = EffectContext::new(1920, 1080);
/// assert_eq!(ctx.width(), 1920);
/// assert_eq!(ctx.height(), 1080);
/// assert_eq!(ctx.pixel_count(), 1920 * 1080);
/// ```
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub struct EffectContext {
    width: u32,
    height: u32,
}

impl EffectContext {
    /// Creates a new context with the given frame dimensions.
    pub fn new(width: u32, height: u32) -> Self {
        Self { width, height }
    }

    /// Returns the frame width in pixels.
    pub fn width(&self) -> u32 {
        self.width
    }

    /// Returns the frame height in pixels.
    pub fn height(&self) -> u32 {
        self.height
    }

    /// Returns the total number of pixels.
    pub fn pixel_count(&self) -> usize {
        self.width as usize * self.height as usize
    }

    /// Returns the total byte length (4 bytes per RGBA pixel).
    pub fn byte_len(&self) -> usize {
        self.pixel_count() * 4
    }

    /// Returns dimensions as `(width, height)`.
    pub fn dimensions(&self) -> (u32, u32) {
        (self.width, self.height)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // Construction tests
    // ------------------------------------------------------------------

    #[test]
    fn context_new() {
        let ctx = EffectContext::new(1920, 1080);
        assert_eq!(ctx.width(), 1920);
        assert_eq!(ctx.height(), 1080);
    }

    #[test]
    fn context_pixel_count() {
        let ctx = EffectContext::new(100, 50);
        assert_eq!(ctx.pixel_count(), 5000);
    }

    #[test]
    fn context_byte_len() {
        let ctx = EffectContext::new(100, 50);
        assert_eq!(ctx.byte_len(), 5000 * 4);
    }

    #[test]
    fn context_dimensions_tuple() {
        let ctx = EffectContext::new(640, 480);
        assert_eq!(ctx.dimensions(), (640, 480));
    }

    #[test]
    fn context_default() {
        let ctx = EffectContext::default();
        assert_eq!(ctx.width(), 0);
        assert_eq!(ctx.height(), 0);
    }

    #[test]
    fn context_1x1() {
        let ctx = EffectContext::new(1, 1);
        assert_eq!(ctx.pixel_count(), 1);
        assert_eq!(ctx.byte_len(), 4);
    }

    #[test]
    fn context_clone() {
        let ctx = EffectContext::new(100, 200);
        let cloned = ctx;
        assert_eq!(ctx, cloned);
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("context.rs");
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
                "context.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("context.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "context.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_context_module() {
        let source = include_str!("context.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "context.rs must not contain unsafe in production code"
        );
    }
}
