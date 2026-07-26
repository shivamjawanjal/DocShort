//! Word positioning, line breaking, and background pill layout.
//!
//! This module computes the layout of caption words onto lines,
//! positions them within the frame, and determines the background
//! pill rectangle for semi-transparent backgrounds.

use renderer_core::project::CaptionStyle;

use crate::font::{font_size_to_px, line_height, measure_text_width, CachedFont};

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
    let font_data = cached_font.data();
    let font_size = cached_font.font_size_px();
    let lh = line_height(
        cached_font.ascent(),
        cached_font.descent(),
        cached_font.line_gap(),
    );

    let margin = style.margin_sides as f32;
    let max_text_width = frame_width as f32 - 2.0 * margin;

    let lines = break_into_lines(
        words,
        font_data,
        font_size,
        lh,
        max_text_width,
        word_spacing,
    )?;

    let positioned_lines = position_lines(
        &lines,
        cached_font,
        style,
        frame_width,
        frame_height,
        word_spacing,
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
    font_data: &[u8],
    font_size: f32,
    _line_height: f32,
    max_width: f32,
    word_spacing: f32,
) -> Result<Vec<Vec<String>>, renderer_core::error::RenderError> {
    let mut lines: Vec<Vec<String>> = Vec::new();
    let mut current_line: Vec<String> = Vec::new();
    let mut current_width: f32 = 0.0;

    for word in words {
        let word_width = measure_text_width(font_data, word, font_size)?;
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
    cached_font: &CachedFont,
    style: &ResolvedStyle,
    _frame_width: u32,
    frame_height: u32,
    word_spacing: f32,
) -> Result<Vec<LayoutLine>, crate::error::SubtitleError> {
    let font_data = cached_font.data();
    let font_size = cached_font.font_size_px();
    let lh = line_height(
        cached_font.ascent(),
        cached_font.descent(),
        cached_font.line_gap(),
    );

    let margin_bottom = style.margin_bottom as f32;
    let margin_sides = style.margin_sides as f32;

    let total_text_height = lines.len() as f32 * lh;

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
            let word_width = measure_text_width(font_data, word, font_size).map_err(|_| {
                crate::error::SubtitleError::Layout {
                    message: format!("failed to measure word '{word}'"),
                }
            })?;

            positioned_words.push(PositionedWord {
                word: word.clone(),
                x: x_cursor,
                y: y_cursor,
                width: word_width,
                height: lh,
                line_index: result.len(),
            });

            x_cursor += word_width + word_spacing;
        }

        result.push(LayoutLine {
            words: positioned_words,
            y: y_cursor,
            height: lh,
        });

        y_cursor += lh;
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
}
