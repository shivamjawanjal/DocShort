//! Subtitle rendering with word-level highlighting.
//!
//! This crate provides caption rendering for the DocShort renderer,
//! including:
//!
//! - **Font loading and metrics** ([`font`]) — DPI-aware font loading
//!   via `ab_glyph` with a font cache and glyph cache.
//! - **Caption layout** ([`layout`]) — word positioning, line breaking,
//!   background pill computation, style defaults, and layout cache.
//! - **Caption rendering** ([`render`]) — rasterizing glyphs onto RGBA
//!   buffers with word-level color highlighting, configurable pill,
//!   and optional glyph cache.
//! - **Animation** ([`animation`]) — fade (opacity) and colour
//!   interpolation for caption animations.
//! - **Error types** ([`error`]) — domain-specific [`error::SubtitleError`]
//!   with conversion to [`renderer_core::error::RenderError`].
//!
//! # Architecture
//!
//! The rendering pipeline is:
//!
//! 1. Load a font via [`font::FontCache`] (or [`font::FontCache::load_font_bytes`]).
//! 2. Call [`render::render_caption`] with the caption, frame buffer,
//!    and cached font.
//! 3. The renderer internally resolves styles, computes layout,
//!    draws background pills, and rasterizes glyphs.
//!
//! For advanced usage with caching and animation:
//!
//! 1. Create a [`font::GlyphCache`] and/or [`layout::LayoutCache`].
//! 2. Optionally create [`animation::FadeAnimation`] / [`animation::ColourAnimation`].
//! 3. Call [`render::render_caption_with_options`] with [`render::RenderOptions`].

pub mod animation;
pub mod error;
pub mod font;
pub mod layout;
pub mod render;
pub mod validator;

pub use renderer_core;

/// Re-export commonly used types for convenience.
pub use animation::{AnimationState, ColourAnimation, FadeAnimation};
pub use error::SubtitleError;
pub use font::{CachedFont, CachedGlyph, FontCache, GlyphCache};
pub use layout::{
    CaptionLayout, CaptionPosition, LayoutCache, LayoutLine, PositionedWord, ResolvedStyle,
};
pub use render::{
    render_caption, render_caption_with_options, PillStyle, RenderOptions, RenderParams,
};
pub use validator::SubtitleValidator;

#[cfg(test)]
mod tests {
    // ------------------------------------------------------------------
    // Architecture compliance tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_lib_rs() {
        let source = include_str!("lib.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "lib.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_lib_rs() {
        let source = include_str!("lib.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with('#') {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "lib.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_lib_rs() {
        let source = include_str!("lib.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "lib.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_tokio_in_lib_rs() {
        let source = include_str!("lib.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("tokio"), "lib.rs must not import tokio");
    }

    #[test]
    fn no_anyhow_in_lib_rs() {
        let source = include_str!("lib.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("anyhow"), "lib.rs must not import anyhow");
    }

    #[test]
    fn no_fixme_in_lib_rs() {
        let source = include_str!("lib.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("FIXME"), "lib.rs must not contain FIXME");
    }
}
