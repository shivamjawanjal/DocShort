//! Caption rendering with word-level highlighting onto RGBA buffers.
//!
//! This module provides the main entry point for rendering captions
//! onto an RGBA pixel buffer. It handles background pill drawing,
//! glyph rasterization via [`ab_glyph`], and word-level color
//! highlighting for the currently spoken word.

use ab_glyph::{Font, FontRef, PxScale, ScaleFont};
use renderer_core::error::RenderError;
use renderer_core::project::{Caption, WordTiming};

use crate::font::CachedFont;
use crate::layout::{layout_caption, resolve_style, split_words, CaptionLayout, ResolvedStyle};

/// Parameters for rendering a single caption frame.
#[derive(Debug)]
pub struct RenderParams<'a> {
    /// The caption to render.
    pub caption: &'a Caption,
    /// Current time in seconds for word highlighting.
    pub current_time_secs: f64,
    /// Output frame width in pixels.
    pub frame_width: u32,
    /// Output frame height in pixels.
    pub frame_height: u32,
    /// DPI for font sizing.
    pub dpi: f32,
}

/// Renders a caption onto an RGBA pixel buffer.
///
/// This is the main entry point for caption rendering. It:
/// 1. Resolves the caption style with defaults.
/// 2. Lays out words into lines.
/// 3. Draws an optional background pill.
/// 4. Rasterizes glyphs with word-level highlighting.
///
/// # Arguments
///
/// * `params` - Rendering parameters.
/// * `frame_buffer` - Mutable RGBA pixel buffer (width * height * 4 bytes).
/// * `cached_font` - The font to use for rendering.
///
/// # Errors
///
/// Returns [`RenderError`] if font parsing, layout, or rendering fails.
pub fn render_caption(
    params: &RenderParams<'_>,
    frame_buffer: &mut [u8],
    cached_font: &CachedFont,
) -> Result<(), RenderError> {
    validate_frame_buffer(frame_buffer, params.frame_width, params.frame_height)?;

    let style = resolve_style(params.caption.style.as_ref(), params.dpi)?;

    let words = if let Some(word_timings) = &params.caption.words {
        word_timings.iter().map(|wt| wt.word.clone()).collect()
    } else {
        split_words(&params.caption.text)
    };

    if words.is_empty() {
        return Ok(());
    }

    let layout = layout_caption(
        &words,
        cached_font,
        &style,
        params.frame_width,
        params.frame_height,
        params.frame_width as f32 * 0.005,
    )?;

    if let Some((px, py, pw, ph)) = layout.pill {
        draw_pill(
            frame_buffer,
            params.frame_width,
            params.frame_height,
            px,
            py,
            pw,
            ph,
            [0, 0, 0, 160],
        );
    }

    let highlighted_index =
        find_highlighted_word(params.caption.words.as_deref(), params.current_time_secs);

    let font = cached_font.as_font_ref()?;
    render_words(
        frame_buffer,
        params.frame_width,
        params.frame_height,
        &layout,
        font,
        cached_font.font_size_px(),
        &style,
        highlighted_index,
    );

    Ok(())
}

/// Renders words onto the frame buffer with optional highlighting.
pub(crate) fn render_words(
    frame_buffer: &mut [u8],
    frame_width: u32,
    frame_height: u32,
    layout: &CaptionLayout,
    font: FontRef<'_>,
    font_size_px: f32,
    style: &ResolvedStyle,
    highlighted_index: Option<usize>,
) {
    let scale = PxScale::from(font_size_px);
    let scaled_font = font.as_scaled(scale);

    let mut global_word_idx = 0;
    for line in &layout.lines {
        for word in &line.words {
            let is_highlighted = highlighted_index == Some(global_word_idx);
            let color = if is_highlighted {
                style.highlight_color
            } else {
                style.color
            };

            render_word_text(
                frame_buffer,
                frame_width,
                frame_height,
                &scaled_font,
                &font,
                &word.word,
                word.x,
                word.y,
                color,
                style.stroke_color,
                style.stroke_width,
            );

            global_word_idx += 1;
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn render_word_text(
    frame_buffer: &mut [u8],
    frame_width: u32,
    frame_height: u32,
    scaled_font: &ab_glyph::PxScaleFont<&FontRef<'_>>,
    font: &FontRef<'_>,
    text: &str,
    start_x: f32,
    y: f32,
    color: [u8; 4],
    stroke_color: Option<[u8; 4]>,
    stroke_width: u32,
) {
    let mut x_cursor = start_x;
    let baseline_y = y + scaled_font.ascent();

    for ch in text.chars() {
        let glyph_id = scaled_font.glyph_id(ch);
        let advance = scaled_font.h_advance(glyph_id);
        let px_scale = scaled_font.scale();

        if let Some(sc) = stroke_color {
            if stroke_width > 0 {
                let sw = stroke_width as i32;
                for offset_x in -sw..=sw {
                    for offset_y in -sw..=sw {
                        if offset_x * offset_x + offset_y * offset_y
                            <= (stroke_width * stroke_width) as i32
                        {
                            let stroke_glyph = glyph_id.with_scale_and_position(
                                px_scale,
                                ab_glyph::point(
                                    x_cursor + offset_x as f32,
                                    baseline_y + offset_y as f32,
                                ),
                            );
                            if let Some(stroke_outlined) = font.outline_glyph(stroke_glyph) {
                                rasterize_glyph(
                                    frame_buffer,
                                    frame_width,
                                    frame_height,
                                    &stroke_outlined,
                                    sc,
                                );
                            }
                        }
                    }
                }
            }
        }

        let glyph =
            glyph_id.with_scale_and_position(px_scale, ab_glyph::point(x_cursor, baseline_y));

        if let Some(outlined) = font.outline_glyph(glyph) {
            rasterize_glyph(frame_buffer, frame_width, frame_height, &outlined, color);
        }

        x_cursor += advance;
    }
}

fn rasterize_glyph(
    frame_buffer: &mut [u8],
    frame_width: u32,
    frame_height: u32,
    outlined: &ab_glyph::OutlinedGlyph,
    color: [u8; 4],
) {
    let bounds = outlined.px_bounds();

    outlined.draw(|px, py, coverage| {
        let abs_x = bounds.min.x as i32 + px as i32;
        let abs_y = bounds.min.y as i32 + py as i32;

        if abs_x >= 0 && abs_y >= 0 && (abs_x as u32) < frame_width && (abs_y as u32) < frame_height
        {
            let idx = ((abs_y as u32 * frame_width + abs_x as u32) * 4) as usize;
            let alpha = coverage;
            let inv_alpha = 1.0 - alpha;

            frame_buffer[idx] =
                (frame_buffer[idx] as f32 * inv_alpha + color[0] as f32 * alpha) as u8;
            frame_buffer[idx + 1] =
                (frame_buffer[idx + 1] as f32 * inv_alpha + color[1] as f32 * alpha) as u8;
            frame_buffer[idx + 2] =
                (frame_buffer[idx + 2] as f32 * inv_alpha + color[2] as f32 * alpha) as u8;
            frame_buffer[idx + 3] = (frame_buffer[idx + 3] as f32 * inv_alpha
                + color[3] as f32 * alpha)
                .min(255.0) as u8;
        }
    });
}

fn draw_pill(
    frame_buffer: &mut [u8],
    frame_width: u32,
    frame_height: u32,
    x: f32,
    y: f32,
    w: f32,
    h: f32,
    color: [u8; 4],
) {
    let x0 = (x.max(0.0) as u32).min(frame_width);
    let y0 = (y.max(0.0) as u32).min(frame_height);
    let x1 = ((x + w).min(frame_width as f32) as u32).min(frame_width);
    let y1 = ((y + h).min(frame_height as f32) as u32).min(frame_height);

    for py in y0..y1 {
        for px in x0..x1 {
            let idx = ((py * frame_width + px) * 4) as usize;
            let alpha = color[3] as f32 / 255.0;
            let inv_alpha = 1.0 - alpha;

            frame_buffer[idx] =
                (frame_buffer[idx] as f32 * inv_alpha + color[0] as f32 * alpha) as u8;
            frame_buffer[idx + 1] =
                (frame_buffer[idx + 1] as f32 * inv_alpha + color[1] as f32 * alpha) as u8;
            frame_buffer[idx + 2] =
                (frame_buffer[idx + 2] as f32 * inv_alpha + color[2] as f32 * alpha) as u8;
            frame_buffer[idx + 3] = (frame_buffer[idx + 3] as f32 * inv_alpha
                + color[3] as f32 * alpha)
                .min(255.0) as u8;
        }
    }
}

/// Finds the index of the currently highlighted word based on time.
///
/// Returns `None` if no word matches the current time.
pub fn find_highlighted_word(
    word_timings: Option<&[WordTiming]>,
    current_time_secs: f64,
) -> Option<usize> {
    let timings = word_timings?;
    for (i, timing) in timings.iter().enumerate() {
        let start = timing.start_time.to_secs();
        let end = timing.end_time.to_secs();
        if current_time_secs >= start && current_time_secs < end {
            return Some(i);
        }
    }
    None
}

fn validate_frame_buffer(
    frame_buffer: &[u8],
    frame_width: u32,
    frame_height: u32,
) -> Result<(), RenderError> {
    let expected = frame_width as usize * frame_height as usize * 4;
    if frame_buffer.len() < expected {
        return Err(RenderError::Validation {
            message: format!(
                "Frame buffer too small: expected at least {} bytes, got {}",
                expected,
                frame_buffer.len()
            ),
            stage: "subtitle_render".into(),
            path: None,
        });
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use renderer_core::project::RationalTime;

    // ------------------------------------------------------------------
    // find_highlighted_word tests
    // ------------------------------------------------------------------

    #[test]
    fn find_highlighted_first_word() {
        let timings = vec![
            WordTiming {
                word: "Hello".into(),
                start_time: RationalTime {
                    value: 0.0,
                    rate: 1.0,
                },
                end_time: RationalTime {
                    value: 1.0,
                    rate: 1.0,
                },
            },
            WordTiming {
                word: "world".into(),
                start_time: RationalTime {
                    value: 1.0,
                    rate: 1.0,
                },
                end_time: RationalTime {
                    value: 2.0,
                    rate: 1.0,
                },
            },
        ];
        assert_eq!(find_highlighted_word(Some(&timings), 0.5), Some(0));
    }

    #[test]
    fn find_highlighted_second_word() {
        let timings = vec![
            WordTiming {
                word: "Hello".into(),
                start_time: RationalTime {
                    value: 0.0,
                    rate: 1.0,
                },
                end_time: RationalTime {
                    value: 1.0,
                    rate: 1.0,
                },
            },
            WordTiming {
                word: "world".into(),
                start_time: RationalTime {
                    value: 1.0,
                    rate: 1.0,
                },
                end_time: RationalTime {
                    value: 2.0,
                    rate: 1.0,
                },
            },
        ];
        assert_eq!(find_highlighted_word(Some(&timings), 1.5), Some(1));
    }

    #[test]
    fn find_highlighted_no_match() {
        let timings = vec![WordTiming {
            word: "Hello".into(),
            start_time: RationalTime {
                value: 0.0,
                rate: 1.0,
            },
            end_time: RationalTime {
                value: 1.0,
                rate: 1.0,
            },
        }];
        assert_eq!(find_highlighted_word(Some(&timings), 5.0), None);
    }

    #[test]
    fn find_highlighted_no_timings() {
        assert_eq!(find_highlighted_word(None, 0.5), None);
    }

    #[test]
    fn find_highlighted_empty_timings() {
        assert_eq!(find_highlighted_word(Some(&[]), 0.5), None);
    }

    // ------------------------------------------------------------------
    // validate_frame_buffer tests
    // ------------------------------------------------------------------

    #[test]
    fn validate_buffer_sufficient() {
        let buf = vec![0u8; 100 * 50 * 4];
        assert!(validate_frame_buffer(&buf, 100, 50).is_ok());
    }

    #[test]
    fn validate_buffer_too_small() {
        let buf = vec![0u8; 10];
        assert!(validate_frame_buffer(&buf, 100, 50).is_err());
    }

    // ------------------------------------------------------------------
    // Architecture compliance tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("render.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "render.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("render.rs");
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
                "render.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("render.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "render.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_tokio_in_source() {
        let source = include_str!("render.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("tokio"), "render.rs must not import tokio");
    }

    #[test]
    fn no_anyhow_in_source() {
        let source = include_str!("render.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("anyhow"), "render.rs must not import anyhow");
    }

    #[test]
    fn no_fixme_in_source() {
        let source = include_str!("render.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("FIXME"), "render.rs must not contain FIXME");
    }
}
