//! Font loading, metrics extraction, and DPI-aware sizing.
//!
//! This module provides a [`FontCache`] for loading fonts via
//! [`ab_glyph::FontRef`] and extracting metrics needed for
//! caption layout. Font data is cached by path so repeated
//! loads are free.

use std::collections::HashMap;

use ab_glyph::{Font, FontRef, PxScale, ScaleFont};
use renderer_core::error::RenderError;

/// Cached font data with extracted metrics.
#[derive(Debug, Clone)]
pub struct CachedFont {
    /// The font size in pixels used for metrics extraction.
    pub font_size_px: f32,
    /// The scaled ascent for this font at the given size.
    pub ascent: f32,
    /// Descent (negative below baseline).
    pub descent: f32,
    /// Line gap between lines.
    pub line_gap: f32,
    /// The underlying font data (owned bytes).
    font_data: Vec<u8>,
}

impl CachedFont {
    /// Returns the scaled ascent for the font.
    pub fn ascent(&self) -> f32 {
        self.ascent
    }

    /// Returns the scaled descent for the font.
    pub fn descent(&self) -> f32 {
        self.descent
    }

    /// Returns the scaled line gap for the font.
    pub fn line_gap(&self) -> f32 {
        self.line_gap
    }

    /// Returns the font size in pixels.
    pub fn font_size_px(&self) -> f32 {
        self.font_size_px
    }

    /// Returns a reference to the raw font bytes.
    pub fn data(&self) -> &[u8] {
        &self.font_data
    }

    /// Parse the font as an [`ab_glyph::FontRef`].
    pub fn as_font_ref(&self) -> Result<FontRef<'_>, RenderError> {
        FontRef::try_from_slice(&self.font_data).map_err(|e| RenderError::Asset {
            message: format!("Failed to parse cached font: {e}"),
            stage: "subtitle_font_load".into(),
            path: None,
        })
    }
}

/// A cache of loaded fonts keyed by file path.
///
/// # Examples
///
/// ```rust
/// use renderer_subtitle::font::FontCache;
///
/// let mut cache = FontCache::new();
/// assert!(cache.is_empty());
/// ```
#[derive(Debug, Default)]
pub struct FontCache {
    fonts: HashMap<String, CachedFont>,
}

impl FontCache {
    /// Creates a new empty font cache.
    pub fn new() -> Self {
        Self {
            fonts: HashMap::new(),
        }
    }

    /// Returns `true` if the cache contains no fonts.
    pub fn is_empty(&self) -> bool {
        self.fonts.is_empty()
    }

    /// Returns the number of cached fonts.
    pub fn len(&self) -> usize {
        self.fonts.len()
    }

    /// Loads a font from a file path, caches it, and returns metrics.
    ///
    /// If the font is already cached at the same effective size, returns
    /// the cached entry without re-reading the file.
    pub fn load_font(
        &mut self,
        path: &str,
        font_size_pt: f32,
        dpi: f32,
    ) -> Result<&CachedFont, RenderError> {
        let effective_size = font_size_to_px(font_size_pt, dpi);

        // Check if already cached at same size
        let needs_load = match self.fonts.get(path) {
            Some(cached) => (cached.font_size_px - effective_size).abs() > f32::EPSILON,
            None => true,
        };

        if needs_load {
            let font_data = std::fs::read(path).map_err(|e| RenderError::Io {
                message: format!("Failed to read font file: {e}"),
                stage: "subtitle_font_load".into(),
                path: Some(path.into()),
                source: Some(e),
            })?;

            let cached = extract_metrics(&font_data, effective_size)?;
            self.fonts.insert(path.into(), cached);
        }

        Ok(self
            .fonts
            .get(path)
            .ok_or_else(|| crate::error::SubtitleError::Font {
                message: "font cache lookup failed after insert".into(),
                font_path: path.into(),
            })?)
    }

    /// Loads a font from raw bytes and returns metrics.
    ///
    /// The font is not cached since there is no path key.
    pub fn load_font_bytes(
        font_data: &[u8],
        font_size_pt: f32,
        dpi: f32,
    ) -> Result<CachedFont, RenderError> {
        let effective_size = font_size_to_px(font_size_pt, dpi);
        extract_metrics(font_data, effective_size)
    }

    /// Removes all cached fonts.
    pub fn clear(&mut self) {
        self.fonts.clear();
    }
}

/// Converts a font size from points to pixels given a DPI.
///
/// Formula: `font_size_px = font_size_pt * dpi / 72.0`
///
/// # Examples
///
/// ```rust
/// use renderer_subtitle::font::font_size_to_px;
///
/// let px = font_size_to_px(32.0, 72.0);
/// assert!((px - 32.0).abs() < f32::EPSILON);
/// ```
pub fn font_size_to_px(font_size_pt: f32, dpi: f32) -> f32 {
    font_size_pt * dpi / 72.0
}

/// Computes the line height from font metrics.
///
/// `line_height = ascent - descent + line_gap`
pub fn line_height(ascent: f32, descent: f32, line_gap: f32) -> f32 {
    ascent - descent + line_gap
}

/// Measures the advance width of a text string using the given font.
pub fn measure_text_width(
    font_data: &[u8],
    text: &str,
    font_size_px: f32,
) -> Result<f32, RenderError> {
    let font = FontRef::try_from_slice(font_data).map_err(|e| RenderError::Asset {
        message: format!("Failed to parse font for measurement: {e}"),
        stage: "subtitle_font_measure".into(),
        path: None,
    })?;
    let scale = PxScale::from(font_size_px);
    let scaled_font = font.as_scaled(scale);

    let mut width = 0.0f32;
    let mut prev_glyph: Option<ab_glyph::GlyphId> = None;
    for ch in text.chars() {
        let glyph_id = scaled_font.glyph_id(ch);
        if let Some(prev) = prev_glyph {
            width += scaled_font.kern(prev, glyph_id);
        }
        width += scaled_font.h_advance(glyph_id);
        prev_glyph = Some(glyph_id);
    }
    Ok(width)
}

/// Parses a hex color string like `"#FFFFFF"` into `[r, g, b, a]` (0-255).
///
/// Accepts `#RGB`, `#RRGGBB`, and `#RRGGBBAA` formats.
pub fn parse_hex_color(hex: &str) -> Result<[u8; 4], RenderError> {
    let s = hex.trim().trim_start_matches('#');
    match s.len() {
        3 => {
            let r = parse_hex_pair(s, 0, hex)?;
            let g = parse_hex_pair(s, 1, hex)?;
            let b = parse_hex_pair(s, 2, hex)?;
            Ok([r * 17, g * 17, b * 17, 255])
        }
        6 => {
            let r = parse_hex_double(s, 0, hex)?;
            let g = parse_hex_double(s, 2, hex)?;
            let b = parse_hex_double(s, 4, hex)?;
            Ok([r, g, b, 255])
        }
        8 => {
            let r = parse_hex_double(s, 0, hex)?;
            let g = parse_hex_double(s, 2, hex)?;
            let b = parse_hex_double(s, 4, hex)?;
            let a = parse_hex_double(s, 6, hex)?;
            Ok([r, g, b, a])
        }
        _ => Err(RenderError::Validation {
            message: format!("Invalid hex color '{hex}': expected 3, 6, or 8 hex digits"),
            stage: "subtitle_color_parse".into(),
            path: None,
        }),
    }
}

fn parse_hex_pair(s: &str, idx: usize, original: &str) -> Result<u8, RenderError> {
    u8::from_str_radix(&s[idx..idx + 1], 16).map_err(|e| RenderError::Validation {
        message: format!("Invalid hex color '{original}': {e}"),
        stage: "subtitle_color_parse".into(),
        path: None,
    })
}

fn parse_hex_double(s: &str, start: usize, original: &str) -> Result<u8, RenderError> {
    u8::from_str_radix(&s[start..start + 2], 16).map_err(|e| RenderError::Validation {
        message: format!("Invalid hex color '{original}': {e}"),
        stage: "subtitle_color_parse".into(),
        path: None,
    })
}

fn extract_metrics(font_data: &[u8], font_size_px: f32) -> Result<CachedFont, RenderError> {
    let font = FontRef::try_from_slice(font_data).map_err(|e| RenderError::Asset {
        message: format!("Failed to parse font data: {e}"),
        stage: "subtitle_font_load".into(),
        path: None,
    })?;

    let scale = PxScale::from(font_size_px);
    let scaled_font = font.as_scaled(scale);

    let ascent = scaled_font.ascent();
    let descent = scaled_font.descent();
    let line_gap = scaled_font.line_gap();

    Ok(CachedFont {
        font_size_px,
        ascent,
        descent,
        line_gap,
        font_data: font_data.to_vec(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // font_size_to_px tests
    // ------------------------------------------------------------------

    #[test]
    fn font_size_px_72_dpi() {
        let px = font_size_to_px(32.0, 72.0);
        assert!((px - 32.0).abs() < f32::EPSILON);
    }

    #[test]
    fn font_size_px_144_dpi() {
        let px = font_size_to_px(32.0, 144.0);
        assert!((px - 64.0).abs() < f32::EPSILON);
    }

    #[test]
    fn font_size_px_96_dpi() {
        let px = font_size_to_px(12.0, 96.0);
        assert!((px - 16.0).abs() < f32::EPSILON);
    }

    // ------------------------------------------------------------------
    // line_height tests
    // ------------------------------------------------------------------

    #[test]
    fn line_height_basic() {
        let lh = line_height(10.0, -2.0, 1.0);
        assert!((lh - 13.0).abs() < f32::EPSILON);
    }

    #[test]
    fn line_height_zero_gap() {
        let lh = line_height(12.0, -3.0, 0.0);
        assert!((lh - 15.0).abs() < f32::EPSILON);
    }

    // ------------------------------------------------------------------
    // parse_hex_color tests
    // ------------------------------------------------------------------

    #[test]
    fn parse_hex_6_digit() {
        let c = parse_hex_color("#FF8800").unwrap();
        assert_eq!(c, [255, 136, 0, 255]);
    }

    #[test]
    fn parse_hex_3_digit() {
        let c = parse_hex_color("#F0A").unwrap();
        assert_eq!(c, [255, 0, 170, 255]);
    }

    #[test]
    fn parse_hex_8_digit() {
        let c = parse_hex_color("#FF000080").unwrap();
        assert_eq!(c, [255, 0, 0, 128]);
    }

    #[test]
    fn parse_hex_no_hash() {
        let c = parse_hex_color("FFFFFF").unwrap();
        assert_eq!(c, [255, 255, 255, 255]);
    }

    #[test]
    fn parse_hex_invalid_length() {
        assert!(parse_hex_color("#FF").is_err());
        assert!(parse_hex_color("#1234567890").is_err());
    }

    #[test]
    fn parse_hex_invalid_chars() {
        assert!(parse_hex_color("#GGHHII").is_err());
    }

    // ------------------------------------------------------------------
    // FontCache tests
    // ------------------------------------------------------------------

    #[test]
    fn font_cache_new_is_empty() {
        let cache = FontCache::new();
        assert!(cache.is_empty());
        assert_eq!(cache.len(), 0);
    }

    #[test]
    fn font_cache_clear() {
        let mut cache = FontCache::new();
        cache.clear();
        assert!(cache.is_empty());
    }

    #[test]
    fn load_font_nonexistent_path() {
        let mut cache = FontCache::new();
        let result = cache.load_font("/nonexistent/font.ttf", 32.0, 72.0);
        assert!(result.is_err());
    }

    // ------------------------------------------------------------------
    // Architecture compliance tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("font.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "font.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("font.rs");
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
                "font.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("font.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with('#') {
                continue;
            }
            assert!(
                !trimmed.contains(".expect("),
                "font.rs line {}: expect() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("font.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "font.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_tokio_in_source() {
        let source = include_str!("font.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("tokio"), "font.rs must not import tokio");
    }

    #[test]
    fn no_anyhow_in_source() {
        let source = include_str!("font.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("anyhow"), "font.rs must not import anyhow");
    }
}
