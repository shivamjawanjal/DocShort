//! Word positioning, line breaking, and background pill layout.
//!
//! This module computes the layout of caption words onto lines,
//! positions them within the frame, and determines the background
//! pill rectangle for semi-transparent backgrounds.

use std::collections::HashMap;

use renderer_core::project::CaptionStyle;

use crate::font::{font_size_to_px, line_height, measure_text_width_with_font, CachedFont};

/// Resolved caption style with all defaults applied.
#[derive(Debug, Clone)]
pub struct ResolvedStyle {
    /// Font size in pixels.
    pub font_size_px: f32,
    /// Text color as RGBA.
    pub color: [u8; 4],
    /// Highlight color for currently spoken word as RGBA.
    pub highlight_color: [u8; 4],
    /// Stroke color as RGBA (if enabled).
    pub stroke_color: Option<[u8; 4]>,
    /// Stroke width in pixels.
    pub stroke_width: u32,
    /// Position: top or bottom.
    pub position: CaptionPosition,
    /// Bottom margin in pixels.
    pub margin_bottom: u32,
    /// Side margins in pixels.
    pub margin_sides: u32,
    /// Font file path (if specified).
    pub font_path: Option<String>,
}

/// Caption vertical position.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub enum CaptionPosition {
    /// Position at the bottom of the frame.
    #[default]
    Bottom,
    /// Position at the top of the frame.
    Top,
}

/// Default values for caption styling.
pub struct CaptionStyleDefaults;

impl CaptionStyleDefaults {
    /// Default font size in points.
    pub const DEFAULT_FONT_SIZE: u32 = 32;
    /// Default text color.
    pub const DEFAULT_COLOR: &'static str = "#FFFFFF";
    /// Default highlight color.
    pub const DEFAULT_HIGHLIGHT_COLOR: &'static str = "#FFD700";
    /// Default position.
    pub const DEFAULT_POSITION: &'static str = "bottom";
    /// Default bottom margin in pixels.
    pub const DEFAULT_MARGIN_BOTTOM: u32 = 40;
    /// Default side margins in pixels.
    pub const DEFAULT_MARGIN_SIDES: u32 = 40;
}

/// Creates a [`CaptionStyle`] with all default values applied.
fn default_caption_style() -> CaptionStyle {
    CaptionStyle {
        font_path: None,
        font_size: CaptionStyleDefaults::DEFAULT_FONT_SIZE,
        color: CaptionStyleDefaults::DEFAULT_COLOR.into(),
        highlight_color: CaptionStyleDefaults::DEFAULT_HIGHLIGHT_COLOR.into(),
        stroke_color: None,
        stroke_width: None,
        position: CaptionStyleDefaults::DEFAULT_POSITION.into(),
        margin_bottom: CaptionStyleDefaults::DEFAULT_MARGIN_BOTTOM,
        margin_sides: CaptionStyleDefaults::DEFAULT_MARGIN_SIDES,
    }
}

/// Resolves a [`CaptionStyle`] into a [`ResolvedStyle`] with all defaults applied.
///
/// Uses the project's serde defaults from [`CaptionStyle`] as the base,
/// then converts hex colors to RGBA.
pub fn resolve_style(
    style: Option<&CaptionStyle>,
    dpi: f32,
) -> Result<ResolvedStyle, renderer_core::error::RenderError> {
    use crate::font::parse_hex_color;

    let base = style.cloned().unwrap_or_else(default_caption_style);

    let color = parse_hex_color(&base.color)?;
    let highlight_color = parse_hex_color(&base.highlight_color)?;

    let stroke_color = match &base.stroke_color {
        Some(hex) => Some(parse_hex_color(hex)?),
        None => None,
    };

    let position = match base.position.as_str() {
        "top" => CaptionPosition::Top,
        _ => CaptionPosition::Bottom,
    };

    let font_size_px = font_size_to_px(base.font_size as f32, dpi);

    Ok(ResolvedStyle {
        font_size_px,
        color,
        highlight_color,
        stroke_color,
        stroke_width: base.stroke_width.unwrap_or(0),
        position,
        margin_bottom: base.margin_bottom,
        margin_sides: base.margin_sides,
        font_path: base.font_path,
    })
}

/// A positioned word with its bounding rectangle.
#[derive(Debug, Clone)]
pub struct PositionedWord {
    /// The word text.
    pub word: String,
    /// X coordinate of the word's left edge.
    pub x: f32,
    /// Y coordinate of the word's top edge.
    pub y: f32,
    /// Width of the word in pixels.
    pub width: f32,
    /// Height of the word in pixels (ascent + |descent|).
    pub height: f32,
    /// Index of the line this word belongs to.
    pub line_index: usize,
}

/// A layout line containing one or more positioned words.
#[derive(Debug, Clone)]
pub struct LayoutLine {
    /// The words on this line.
    pub words: Vec<PositionedWord>,
    /// Y coordinate of the line's top edge.
    pub y: f32,
    /// Total line height.
    pub height: f32,
}

/// Complete layout result for a caption.
#[derive(Debug, Clone)]
pub struct CaptionLayout {
    /// Resolved style used for this layout.
    pub style: ResolvedStyle,
    /// Lines of positioned words.
    pub lines: Vec<LayoutLine>,
    /// Background pill rectangle: (x, y, width, height).
    pub pill: Option<(f32, f32, f32, f32)>,
}

/// Lays out caption words into lines within the given frame dimensions.
///
/// # Arguments
///
/// * `words` - The words to layout.
/// * `cached_font` - Font with metrics for measuring.
/// * `style` - Resolved caption style.
/// * `frame_width` - Width of the output frame in pixels.
/// * `frame_height` - Height of the output frame in pixels.
/// * `word_spacing` - Additional space between words in pixels.
pub fn layout_caption(
    words: &[String],
    cached_font: &CachedFont,
    style: &ResolvedStyle,
    frame_width: u32,
    frame_height: u32,
    word_spacing: f32,
) -> Result<CaptionLayout, renderer_core::error::RenderError> {
    let font = cached_font.as_font_ref()?;
    let font_size = cached_font.font_size_px();
    let lh = line_height(
        cached_font.ascent(),
        cached_font.descent(),
        cached_font.line_gap(),
    );

    let margin = style.margin_sides as f32;
    let max_text_width = frame_width as f32 - 2.0 * margin;

    let lines = break_into_lines(words, &font, font_size, lh, max_text_width, word_spacing)?;

    let positioned_lines = position_lines(
        &lines,
        &font,
        style,
        frame_width,
        frame_height,
        word_spacing,
        font_size,
        lh,
    )?;

    let pill = compute_pill(&positioned_lines, style, frame_width);

    Ok(CaptionLayout {
        style: style.clone(),
        lines: positioned_lines,
        pill,
    })
}

fn break_into_lines(
    words: &[String],
    font: &ab_glyph::FontRef<'_>,
    font_size: f32,
    _line_height: f32,
    max_width: f32,
    word_spacing: f32,
) -> Result<Vec<Vec<String>>, renderer_core::error::RenderError> {
    let mut lines: Vec<Vec<String>> = Vec::new();
    let mut current_line: Vec<String> = Vec::new();
    let mut current_width: f32 = 0.0;

    for word in words {
        let word_width = measure_text_width_with_font(font, word, font_size);
        let total_width = if current_line.is_empty() {
            word_width
        } else {
            current_width + word_spacing + word_width
        };

        if !current_line.is_empty() && total_width > max_width {
            lines.push(current_line);
            current_line = vec![word.clone()];
            current_width = word_width;
        } else {
            current_line.push(word.clone());
            current_width = total_width;
        }
    }

    if !current_line.is_empty() {
        lines.push(current_line);
    }

    Ok(lines)
}

fn position_lines(
    lines: &[Vec<String>],
    font: &ab_glyph::FontRef<'_>,
    style: &ResolvedStyle,
    _frame_width: u32,
    frame_height: u32,
    word_spacing: f32,
    font_size: f32,
    line_height: f32,
) -> Result<Vec<LayoutLine>, crate::error::SubtitleError> {
    let margin_bottom = style.margin_bottom as f32;
    let margin_sides = style.margin_sides as f32;

    let total_text_height = lines.len() as f32 * line_height;

    let start_y = match style.position {
        CaptionPosition::Bottom => frame_height as f32 - margin_bottom - total_text_height,
        CaptionPosition::Top => margin_bottom,
    };

    let mut result = Vec::new();
    let mut y_cursor = start_y;

    for line_words in lines {
        let mut positioned_words = Vec::new();
        let mut x_cursor = margin_sides;

        for word in line_words {
            let word_width = measure_text_width_with_font(font, word, font_size);

            positioned_words.push(PositionedWord {
                word: word.clone(),
                x: x_cursor,
                y: y_cursor,
                width: word_width,
                height: line_height,
                line_index: result.len(),
            });

            x_cursor += word_width + word_spacing;
        }

        result.push(LayoutLine {
            words: positioned_words,
            y: y_cursor,
            height: line_height,
        });

        y_cursor += line_height;
    }

    Ok(result)
}

fn compute_pill(
    lines: &[LayoutLine],
    style: &ResolvedStyle,
    frame_width: u32,
) -> Option<(f32, f32, f32, f32)> {
    if lines.is_empty() {
        return None;
    }

    let mut min_x = f32::MAX;
    let mut max_x = f32::MIN;
    let mut min_y = f32::MAX;
    let mut max_y = f32::MIN;

    for line in lines {
        for word in &line.words {
            min_x = min_x.min(word.x);
            max_x = max_x.max(word.x + word.width);
            min_y = min_y.min(word.y);
            max_y = max_y.max(word.y + word.height);
        }
    }

    if min_x > max_x {
        return None;
    }

    let padding_x = style.font_size_px * 0.5;
    let padding_y = style.font_size_px * 0.25;

    let pill_x = (min_x - padding_x).max(0.0);
    let pill_y = min_y - padding_y;
    let pill_w = (max_x + padding_x).min(frame_width as f32) - pill_x;
    let pill_h = max_y + padding_y - pill_y;

    Some((pill_x, pill_y, pill_w, pill_h))
}

/// Splits caption text into words, preserving whitespace handling.
///
/// Returns an empty vec if the text is empty or whitespace-only.
pub fn split_words(text: &str) -> Vec<String> {
    text.split_whitespace().map(String::from).collect()
}

/// Deterministic key for layout caching.
///
/// Captures all inputs that affect the layout result. Two identical
/// keys always produce identical layouts.
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub(crate) struct LayoutCacheKey {
    /// FNV-1a hash of the word list.
    words_hash: u64,
    /// Font size in pixels as bits (for exact f32 comparison).
    font_size_bits: u32,
    /// Frame width in pixels.
    frame_width: u32,
    /// Frame height in pixels.
    frame_height: u32,
    /// Position variant as u8 (0 = Bottom, 1 = Top).
    position: u8,
    /// Bottom margin in pixels.
    margin_bottom: u32,
    /// Side margins in pixels.
    margin_sides: u32,
    /// Word spacing in pixels as bits (for exact f32 comparison).
    word_spacing_bits: u32,
}

impl LayoutCacheKey {
    /// Computes a deterministic cache key from layout inputs.
    fn compute(
        words: &[String],
        font_size_px: f32,
        frame_width: u32,
        frame_height: u32,
        position: CaptionPosition,
        margin_bottom: u32,
        margin_sides: u32,
        word_spacing: f32,
    ) -> Self {
        LayoutCacheKey {
            words_hash: Self::hash_words(words),
            font_size_bits: font_size_px.to_bits(),
            frame_width,
            frame_height,
            position: match position {
                CaptionPosition::Bottom => 0,
                CaptionPosition::Top => 1,
            },
            margin_bottom,
            margin_sides,
            word_spacing_bits: word_spacing.to_bits(),
        }
    }

    /// Computes a deterministic FNV-1a hash of a word list.
    fn hash_words(words: &[String]) -> u64 {
        let mut hash: u64 = 0xcbf29ce484222325; // FNV offset basis
        for word in words {
            for byte in word.as_bytes() {
                hash ^= *byte as u64;
                hash = hash.wrapping_mul(0x100000001b3); // FNV prime
            }
            hash ^= 0xff; // word separator
            hash = hash.wrapping_mul(0x100000001b3);
        }
        hash
    }
}

/// A cache of layout results, keyed by deterministic layout inputs.
///
/// Avoids recomputing line breaking and word positioning when the same
/// caption is rendered with identical parameters. The cache stores
/// complete [`CaptionLayout`] results.
///
/// # Thread Safety
///
/// `LayoutCache` is not thread-safe. Each thread should maintain
/// its own cache instance.
///
/// # Usage
///
/// ```rust
/// use renderer_subtitle::layout::LayoutCache;
///
/// let mut cache = LayoutCache::new();
/// assert!(cache.is_empty());
///
/// // Manual clear when switching contexts
/// cache.clear();
/// assert!(cache.is_empty());
/// ```
#[derive(Debug)]
pub struct LayoutCache {
    entries: HashMap<LayoutCacheKey, CaptionLayout>,
}

impl LayoutCache {
    /// Creates a new empty layout cache with default capacity.
    pub fn new() -> Self {
        Self {
            entries: HashMap::with_capacity(64),
        }
    }

    /// Creates a new layout cache with the specified capacity.
    pub fn with_capacity(capacity: usize) -> Self {
        Self {
            entries: HashMap::with_capacity(capacity),
        }
    }

    /// Returns `true` if the cache contains no entries.
    pub fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }

    /// Returns the number of cached layout entries.
    pub fn len(&self) -> usize {
        self.entries.len()
    }

    /// Looks up a cached layout result.
    pub(crate) fn get(&self, key: &LayoutCacheKey) -> Option<&CaptionLayout> {
        self.entries.get(key)
    }

    /// Inserts a layout result into the cache.
    pub(crate) fn insert(&mut self, key: LayoutCacheKey, layout: CaptionLayout) {
        self.entries.insert(key, layout);
    }

    /// Removes all cached entries.
    pub fn clear(&mut self) {
        self.entries.clear();
    }

    /// Computes a cache key from layout inputs without storing anything.
    ///
    /// Useful for checking cache hit before computing layout. Primarily
    /// used in tests to verify cache key consistency.
    #[allow(dead_code)]
    pub(crate) fn compute_key(
        words: &[String],
        cached_font: &CachedFont,
        style: &ResolvedStyle,
        frame_width: u32,
        frame_height: u32,
        word_spacing: f32,
    ) -> LayoutCacheKey {
        LayoutCacheKey::compute(
            words,
            cached_font.font_size_px(),
            frame_width,
            frame_height,
            style.position,
            style.margin_bottom,
            style.margin_sides,
            word_spacing,
        )
    }
}

impl Default for LayoutCache {
    fn default() -> Self {
        Self::new()
    }
}

/// Lays out caption words into lines, using a cache if provided.
///
/// This is the cached version of [`layout_caption`]. When a [`LayoutCache`]
/// is provided, the function checks for a cached result before computing.
/// On cache miss, the result is stored for future lookups.
///
/// # Arguments
///
/// * `words` - The words to layout.
/// * `cached_font` - Font with metrics for measuring.
/// * `style` - Resolved caption style.
/// * `frame_width` - Width of the output frame in pixels.
/// * `frame_height` - Height of the output frame in pixels.
/// * `word_spacing` - Additional space between words in pixels.
/// * `layout_cache` - Optional mutable reference to a layout cache.
pub fn layout_caption_cached(
    words: &[String],
    cached_font: &CachedFont,
    style: &ResolvedStyle,
    frame_width: u32,
    frame_height: u32,
    word_spacing: f32,
    layout_cache: Option<&mut LayoutCache>,
) -> Result<CaptionLayout, renderer_core::error::RenderError> {
    // Check cache first
    let cache_key = if layout_cache.is_some() {
        Some(LayoutCacheKey::compute(
            words,
            cached_font.font_size_px(),
            frame_width,
            frame_height,
            style.position,
            style.margin_bottom,
            style.margin_sides,
            word_spacing,
        ))
    } else {
        None
    };

    if let (Some(key), Some(cache)) = (&cache_key, layout_cache.as_ref()) {
        if let Some(cached) = cache.get(key) {
            return Ok(cached.clone());
        }
    }

    let result = layout_caption(
        words,
        cached_font,
        style,
        frame_width,
        frame_height,
        word_spacing,
    )?;

    // Store in cache
    if let (Some(key), Some(cache)) = (cache_key, layout_cache) {
        cache.insert(key, result.clone());
    }

    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    // ------------------------------------------------------------------
    // split_words tests
    // ------------------------------------------------------------------

    #[test]
    fn split_words_basic() {
        let words = split_words("Hello world");
        assert_eq!(words, vec!["Hello", "world"]);
    }

    #[test]
    fn split_words_multiple_spaces() {
        let words = split_words("  foo   bar  ");
        assert_eq!(words, vec!["foo", "bar"]);
    }

    #[test]
    fn split_words_empty() {
        let words = split_words("");
        assert!(words.is_empty());
    }

    #[test]
    fn split_words_whitespace_only() {
        let words = split_words("   ");
        assert!(words.is_empty());
    }

    #[test]
    fn split_words_single_word() {
        let words = split_words("Hello");
        assert_eq!(words, vec!["Hello"]);
    }

    // ------------------------------------------------------------------
    // CaptionStyleDefaults tests
    // ------------------------------------------------------------------

    #[test]
    fn defaults_are_consistent() {
        assert_eq!(CaptionStyleDefaults::DEFAULT_FONT_SIZE, 32);
        assert_eq!(CaptionStyleDefaults::DEFAULT_MARGIN_BOTTOM, 40);
        assert_eq!(CaptionStyleDefaults::DEFAULT_MARGIN_SIDES, 40);
    }

    // ------------------------------------------------------------------
    // CaptionPosition tests
    // ------------------------------------------------------------------

    #[test]
    fn caption_position_default_is_bottom() {
        let pos = CaptionPosition::default();
        assert_eq!(pos, CaptionPosition::Bottom);
    }

    #[test]
    fn caption_position_equality() {
        assert_eq!(CaptionPosition::Bottom, CaptionPosition::Bottom);
        assert_eq!(CaptionPosition::Top, CaptionPosition::Top);
        assert_ne!(CaptionPosition::Bottom, CaptionPosition::Top);
    }

    // ------------------------------------------------------------------
    // default_caption_style tests
    // ------------------------------------------------------------------

    #[test]
    fn default_caption_style_values() {
        let s = default_caption_style();
        assert_eq!(s.font_size, 32);
        assert_eq!(s.color, "#FFFFFF");
        assert_eq!(s.highlight_color, "#FFD700");
        assert_eq!(s.position, "bottom");
        assert_eq!(s.margin_bottom, 40);
        assert_eq!(s.margin_sides, 40);
        assert!(s.font_path.is_none());
        assert!(s.stroke_color.is_none());
        assert!(s.stroke_width.is_none());
    }

    // ------------------------------------------------------------------
    // Architecture compliance tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("layout.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "layout.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("layout.rs");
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
                "layout.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("layout.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "layout.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_tokio_in_source() {
        let source = include_str!("layout.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("tokio"), "layout.rs must not import tokio");
    }

    #[test]
    fn no_anyhow_in_source() {
        let source = include_str!("layout.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("anyhow"), "layout.rs must not import anyhow");
    }

    #[test]
    fn no_measurement_fallback_in_production_code() {
        let source = include_str!("layout.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with('#') {
                continue;
            }
            assert!(
                !trimmed.contains("unwrap_or(0.0)"),
                "layout.rs line {}: measurement fallback unwrap_or(0.0) in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("layout.rs");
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
                "layout.rs line {}: expect() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    // ------------------------------------------------------------------
    // Word spacing consistency tests
    // ------------------------------------------------------------------

    #[test]
    fn no_hardcoded_word_spacing_in_position_lines() {
        // Verify that position_lines does not contain a hardcoded font_size * 0.25
        // spacing calculation. It must use the word_spacing parameter instead.
        let source = include_str!("layout.rs");
        let in_position_lines = source
            .split("fn position_lines(")
            .nth(1)
            .expect("position_lines function exists");
        let position_lines_body: String = in_position_lines
            .lines()
            .take_while(|l| !l.trim().starts_with("fn ") && !l.trim().starts_with("pub fn "))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !position_lines_body.contains("font_size * 0.25"),
            "position_lines must not use hardcoded font_size * 0.25; use word_spacing parameter"
        );
    }

    #[test]
    fn position_lines_uses_word_spacing_parameter() {
        // Verify that position_lines uses the word_spacing parameter, not a local constant.
        let source = include_str!("layout.rs");
        let in_position_lines = source
            .split("fn position_lines(")
            .nth(1)
            .expect("position_lines function exists");
        let first_50_lines: String = in_position_lines
            .lines()
            .take(50)
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            first_50_lines.contains("word_spacing"),
            "position_lines must accept and use the word_spacing parameter"
        );
    }

    #[test]
    fn break_into_lines_uses_word_spacing_parameter() {
        // Verify that break_into_lines accepts and uses the word_spacing parameter.
        let source = include_str!("layout.rs");
        let in_break = source
            .split("fn break_into_lines(")
            .nth(1)
            .expect("break_into_lines function exists");
        let first_30_lines: String = in_break.lines().take(30).collect::<Vec<_>>().join("\n");
        assert!(
            first_30_lines.contains("word_spacing"),
            "break_into_lines must accept and use the word_spacing parameter"
        );
    }

    #[test]
    fn layout_caption_passes_same_spacing_to_both_stages() {
        // Verify that layout_caption passes the same word_spacing to both
        // break_into_lines and position_lines.
        let source = include_str!("layout.rs");
        let in_layout = source
            .split("pub fn layout_caption(")
            .nth(1)
            .expect("layout_caption function exists");
        let body: String = in_layout
            .lines()
            .take_while(|l| !l.trim().starts_with("pub fn ") && !l.trim().starts_with("fn "))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            body.contains("word_spacing,") && body.matches("word_spacing").count() >= 2,
            "layout_caption must pass the same word_spacing to both break_into_lines and position_lines"
        );
    }

    // ------------------------------------------------------------------
    // Font parsing optimization tests
    // ------------------------------------------------------------------

    #[test]
    fn layout_caption_parses_font_once() {
        // Verify that layout_caption parses the font exactly once via as_font_ref().
        // This ensures the parse-once optimization is in place.
        let source = include_str!("layout.rs");
        let in_layout = source
            .split("pub fn layout_caption(")
            .nth(1)
            .expect("layout_caption function exists");
        let body: String = in_layout
            .lines()
            .take_while(|l| !l.trim().starts_with("pub fn ") && !l.trim().starts_with("fn "))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            body.contains("cached_font.as_font_ref()?"),
            "layout_caption must parse font once via cached_font.as_font_ref()?"
        );
    }

    #[test]
    fn break_into_lines_uses_font_ref() {
        // Verify that break_into_lines accepts FontRef instead of font_data bytes.
        let source = include_str!("layout.rs");
        let in_break = source
            .split("fn break_into_lines(")
            .nth(1)
            .expect("break_into_lines function exists");
        let first_5_lines: String = in_break.lines().take(5).collect::<Vec<_>>().join("\n");
        assert!(
            first_5_lines.contains("FontRef"),
            "break_into_lines must accept FontRef instead of font_data bytes"
        );
        assert!(
            !first_5_lines.contains("font_data: &[u8]"),
            "break_into_lines must not accept font_data: &[u8]"
        );
    }

    #[test]
    fn position_lines_uses_font_ref() {
        // Verify that position_lines accepts FontRef instead of CachedFont.
        let source = include_str!("layout.rs");
        let in_position = source
            .split("fn position_lines(")
            .nth(1)
            .expect("position_lines function exists");
        let first_5_lines: String = in_position.lines().take(5).collect::<Vec<_>>().join("\n");
        assert!(
            first_5_lines.contains("FontRef"),
            "position_lines must accept FontRef instead of CachedFont"
        );
        assert!(
            !first_5_lines.contains("cached_font: &CachedFont"),
            "position_lines must not accept cached_font: &CachedFont"
        );
    }

    #[test]
    fn no_font_ref_try_from_slice_in_layout_loop() {
        // Verify that FontRef::try_from_slice is not called inside
        // break_into_lines or position_lines (which would indicate repeated parsing).
        let source = include_str!("layout.rs");

        // Check break_into_lines
        let in_break = source
            .split("fn break_into_lines(")
            .nth(1)
            .expect("break_into_lines function exists");
        let break_body: String = in_break
            .lines()
            .take_while(|l| !l.trim().starts_with("fn ") && !l.trim().starts_with("pub fn "))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !break_body.contains("try_from_slice"),
            "break_into_lines must not call FontRef::try_from_slice (no repeated parsing)"
        );

        // Check position_lines
        let in_position = source
            .split("fn position_lines(")
            .nth(1)
            .expect("position_lines function exists");
        let position_body: String = in_position
            .lines()
            .take_while(|l| !l.trim().starts_with("fn ") && !l.trim().starts_with("pub fn "))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !position_body.contains("try_from_slice"),
            "position_lines must not call FontRef::try_from_slice (no repeated parsing)"
        );
    }

    #[test]
    fn uses_measure_text_width_with_font_in_layout_loop() {
        // Verify that measure_text_width_with_font (not measure_text_width) is used
        // in break_into_lines and position_lines.
        let source = include_str!("layout.rs");

        // Check break_into_lines
        let in_break = source
            .split("fn break_into_lines(")
            .nth(1)
            .expect("break_into_lines function exists");
        let break_body: String = in_break
            .lines()
            .take_while(|l| !l.trim().starts_with("fn ") && !l.trim().starts_with("pub fn "))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            break_body.contains("measure_text_width_with_font"),
            "break_into_lines must use measure_text_width_with_font"
        );
        assert!(
            !break_body.contains("measure_text_width(font_data,"),
            "break_into_lines must not use measure_text_width(font_data, ...) (old API)"
        );

        // Check position_lines
        let in_position = source
            .split("fn position_lines(")
            .nth(1)
            .expect("position_lines function exists");
        let position_body: String = in_position
            .lines()
            .take_while(|l| !l.trim().starts_with("fn ") && !l.trim().starts_with("pub fn "))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            position_body.contains("measure_text_width_with_font"),
            "position_lines must use measure_text_width_with_font"
        );
    }

    // ------------------------------------------------------------------
    // LayoutCache tests
    // ------------------------------------------------------------------

    #[test]
    fn layout_cache_new_is_empty() {
        let cache = LayoutCache::new();
        assert!(cache.is_empty());
        assert_eq!(cache.len(), 0);
    }

    #[test]
    fn layout_cache_with_capacity() {
        let cache = LayoutCache::with_capacity(128);
        assert!(cache.is_empty());
    }

    #[test]
    fn layout_cache_default_is_empty() {
        let cache = LayoutCache::default();
        assert!(cache.is_empty());
    }

    #[test]
    fn layout_cache_clear() {
        let mut cache = LayoutCache::new();
        cache.clear();
        assert!(cache.is_empty());
    }

    #[test]
    fn layout_cache_key_deterministic() {
        let words = vec!["Hello".into(), "world".into()];
        let key1 = LayoutCacheKey::compute(
            &words,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        let key2 = LayoutCacheKey::compute(
            &words,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        assert_eq!(key1, key2);
    }

    #[test]
    fn layout_cache_key_different_words() {
        let words1 = vec!["Hello".into(), "world".into()];
        let words2 = vec!["Hello".into(), "rust".into()];
        let key1 = LayoutCacheKey::compute(
            &words1,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        let key2 = LayoutCacheKey::compute(
            &words2,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        assert_ne!(key1, key2);
    }

    #[test]
    fn layout_cache_key_different_frame_size() {
        let words = vec!["Hello".into()];
        let key1 = LayoutCacheKey::compute(
            &words,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        let key2 = LayoutCacheKey::compute(
            &words,
            32.0,
            1280,
            720,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        assert_ne!(key1, key2);
    }

    #[test]
    fn layout_cache_key_different_position() {
        let words = vec!["Hello".into()];
        let key1 = LayoutCacheKey::compute(
            &words,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        let key2 =
            LayoutCacheKey::compute(&words, 32.0, 1920, 1080, CaptionPosition::Top, 40, 40, 9.6);
        assert_ne!(key1, key2);
    }

    #[test]
    fn layout_cache_key_different_font_size() {
        let words = vec!["Hello".into()];
        let key1 = LayoutCacheKey::compute(
            &words,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        let key2 = LayoutCacheKey::compute(
            &words,
            48.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        assert_ne!(key1, key2);
    }

    #[test]
    fn layout_cache_key_different_margins() {
        let words = vec!["Hello".into()];
        let key1 = LayoutCacheKey::compute(
            &words,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        let key2 = LayoutCacheKey::compute(
            &words,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            60,
            40,
            9.6,
        );
        assert_ne!(key1, key2);
    }

    #[test]
    fn layout_cache_key_different_spacing() {
        let words = vec!["Hello".into()];
        let key1 = LayoutCacheKey::compute(
            &words,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );
        let key2 = LayoutCacheKey::compute(
            &words,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            12.0,
        );
        assert_ne!(key1, key2);
    }

    #[test]
    fn layout_cache_hash_words_deterministic() {
        let words = vec!["Hello".into(), "world".into()];
        let h1 = LayoutCacheKey::hash_words(&words);
        let h2 = LayoutCacheKey::hash_words(&words);
        assert_eq!(h1, h2);
    }

    #[test]
    fn layout_cache_hash_words_different_order() {
        let words1 = vec!["Hello".into(), "world".into()];
        let words2 = vec!["world".into(), "Hello".into()];
        let h1 = LayoutCacheKey::hash_words(&words1);
        let h2 = LayoutCacheKey::hash_words(&words2);
        assert_ne!(h1, h2);
    }

    #[test]
    fn layout_cache_hash_words_empty() {
        let h1 = LayoutCacheKey::hash_words(&[]);
        let h2 = LayoutCacheKey::hash_words(&[]);
        assert_eq!(h1, h2);
    }

    #[test]
    fn layout_cache_insert_and_get() {
        let mut cache = LayoutCache::new();
        let words = vec!["Hello".into()];
        let key = LayoutCacheKey::compute(
            &words,
            32.0,
            1920,
            1080,
            CaptionPosition::Bottom,
            40,
            40,
            9.6,
        );

        let layout = CaptionLayout {
            style: ResolvedStyle {
                font_size_px: 32.0,
                color: [255, 255, 255, 255],
                highlight_color: [255, 215, 0, 255],
                stroke_color: None,
                stroke_width: 0,
                position: CaptionPosition::Bottom,
                margin_bottom: 40,
                margin_sides: 40,
                font_path: None,
            },
            lines: vec![],
            pill: None,
        };

        cache.insert(key.clone(), layout.clone());
        assert_eq!(cache.len(), 1);

        let retrieved = cache.get(&key);
        assert!(retrieved.is_some());
        assert_eq!(retrieved.unwrap().lines.len(), 0);
    }

    #[test]
    fn layout_cache_hit_returns_same_result() {
        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font =
            crate::font::FontCache::load_font_bytes(font_data, 32.0, 72.0).expect("font loads");
        let style = resolve_style(None, 72.0).expect("style resolves");

        let mut cache = LayoutCache::new();
        let words = vec!["Hello".into(), "world".into()];

        let result1 = layout_caption_cached(
            &words,
            &cached_font,
            &style,
            1920,
            1080,
            9.6,
            Some(&mut cache),
        )
        .expect("layout succeeds");
        let result2 = layout_caption_cached(
            &words,
            &cached_font,
            &style,
            1920,
            1080,
            9.6,
            Some(&mut cache),
        )
        .expect("layout succeeds");

        assert_eq!(result1.lines.len(), result2.lines.len());
        assert_eq!(cache.len(), 1);
    }

    #[test]
    fn layout_cache_different_inputs_different_entries() {
        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font =
            crate::font::FontCache::load_font_bytes(font_data, 32.0, 72.0).expect("font loads");
        let style = resolve_style(None, 72.0).expect("style resolves");

        let mut cache = LayoutCache::new();
        let words1 = vec!["Hello".into()];
        let words2 = vec!["Hello".into(), "world".into()];

        layout_caption_cached(
            &words1,
            &cached_font,
            &style,
            1920,
            1080,
            9.6,
            Some(&mut cache),
        )
        .expect("layout succeeds");
        layout_caption_cached(
            &words2,
            &cached_font,
            &style,
            1920,
            1080,
            9.6,
            Some(&mut cache),
        )
        .expect("layout succeeds");

        assert_eq!(cache.len(), 2);
    }

    #[test]
    fn layout_caption_cached_without_cache() {
        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font =
            crate::font::FontCache::load_font_bytes(font_data, 32.0, 72.0).expect("font loads");
        let style = resolve_style(None, 72.0).expect("style resolves");

        let words = vec!["Hello".into(), "world".into()];
        let result = layout_caption_cached(&words, &cached_font, &style, 1920, 1080, 9.6, None)
            .expect("layout succeeds");

        assert!(!result.lines.is_empty());
    }

    #[test]
    fn layout_cache_compute_key_matches_insert_key() {
        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font =
            crate::font::FontCache::load_font_bytes(font_data, 32.0, 72.0).expect("font loads");
        let style = resolve_style(None, 72.0).expect("style resolves");

        let mut cache = LayoutCache::new();
        let words = vec!["Hello".into(), "world".into()];

        layout_caption_cached(
            &words,
            &cached_font,
            &style,
            1920,
            1080,
            9.6,
            Some(&mut cache),
        )
        .expect("layout succeeds");

        let key = LayoutCache::compute_key(&words, &cached_font, &style, 1920, 1080, 9.6);
        assert!(cache.get(&key).is_some());
    }

    #[test]
    fn layout_cache_deterministic_across_calls() {
        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font =
            crate::font::FontCache::load_font_bytes(font_data, 32.0, 72.0).expect("font loads");
        let style = resolve_style(None, 72.0).expect("style resolves");

        let words = vec!["The".into(), "quick".into(), "brown".into()];

        let result1 =
            layout_caption(&words, &cached_font, &style, 1920, 1080, 9.6).expect("layout succeeds");
        let result2 =
            layout_caption(&words, &cached_font, &style, 1920, 1080, 9.6).expect("layout succeeds");

        assert_eq!(result1.lines.len(), result2.lines.len());
        for (l1, l2) in result1.lines.iter().zip(result2.lines.iter()) {
            assert_eq!(l1.words.len(), l2.words.len());
            for (w1, w2) in l1.words.iter().zip(l2.words.iter()) {
                assert_eq!(w1.word, w2.word);
                assert!((w1.x - w2.x).abs() < f32::EPSILON);
                assert!((w1.y - w2.y).abs() < f32::EPSILON);
            }
        }
    }
}
