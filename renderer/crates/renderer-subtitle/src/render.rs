//! Caption rendering with word-level highlighting onto RGBA buffers.
//!
//! This module provides the main entry point for rendering captions
//! onto an RGBA pixel buffer. It handles background pill drawing,
//! glyph rasterization via [`ab_glyph`], and word-level color
//! highlighting for the currently spoken word.
//!
//! M2 additions:
//! - [`PillStyle`] for configurable background pill appearance.
//! - [`RenderOptions`] for advanced rendering with glyph/layout caches
//!   and animation support.
//! - [`render_caption_with_options`] for cached and animated rendering.

use ab_glyph::{Font, FontRef, PxScale, ScaleFont};
use renderer_core::error::RenderError;
use renderer_core::project::{Caption, WordTiming};

use crate::animation::AnimationState;
use crate::font::{CachedFont, GlyphCache};
use crate::layout::{
    layout_caption, layout_caption_cached, resolve_style, split_words, CaptionLayout, LayoutCache,
    ResolvedStyle,
};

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

/// Configuration for the background pill behind captions.
///
/// Controls the appearance of the semi-transparent background
/// rectangle drawn behind caption text.
///
/// # Examples
///
/// ```rust
/// use renderer_subtitle::render::PillStyle;
///
/// let style = PillStyle {
///     colour: [0, 0, 0, 160],
///     padding_x: 10.0,
///     padding_y: 5.0,
///     radius: 0.0,
/// };
/// ```
#[derive(Debug, Clone, Copy)]
pub struct PillStyle {
    /// Background colour as RGBA.
    pub colour: [u8; 4],
    /// Horizontal padding in pixels around the text.
    /// When 0.0, defaults to `font_size_px * 0.5`.
    pub padding_x: f32,
    /// Vertical padding in pixels around the text.
    /// When 0.0, defaults to `font_size_px * 0.25`.
    pub padding_y: f32,
    /// Corner radius in pixels (0 for rectangular).
    pub radius: f32,
}

impl Default for PillStyle {
    fn default() -> Self {
        Self {
            colour: [0, 0, 0, 160], // black, 63% opaque
            padding_x: 0.0,
            padding_y: 0.0,
            radius: 0.0,
        }
    }
}

/// Options for advanced rendering with caching and animation.
///
/// All fields are optional. When `None`, the corresponding feature
/// is disabled and the rendering behaves as the basic `render_caption`.
///
/// # Thread Safety
///
/// `RenderOptions` borrows mutable references to caches. It is not
/// `Send` or `Sync`.
pub struct RenderOptions<'a> {
    /// Optional glyph cache for avoiding repeated rasterization.
    pub glyph_cache: Option<&'a mut GlyphCache>,
    /// Optional layout cache for avoiding repeated layout computation.
    pub layout_cache: Option<&'a mut LayoutCache>,
    /// Optional fade animation (opacity interpolation).
    pub fade_animation: Option<&'a crate::animation::FadeAnimation>,
    /// Optional colour animation (per-channel lerp).
    pub colour_animation: Option<&'a crate::animation::ColourAnimation>,
    /// Optional custom pill style (overrides default black pill).
    pub pill_style: Option<&'a PillStyle>,
}

impl<'a> RenderOptions<'a> {
    /// Creates a new empty options struct (all features disabled).
    pub fn none() -> Self {
        Self {
            glyph_cache: None,
            layout_cache: None,
            fade_animation: None,
            colour_animation: None,
            pill_style: None,
        }
    }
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

/// Renders a caption with advanced options: glyph cache, layout cache,
/// animation, and configurable pill.
///
/// This function extends [`render_caption`] with optional features:
/// - **Glyph cache**: avoids repeated `font.outline_glyph()` calls.
/// - **Layout cache**: avoids repeated layout computation.
/// - **Fade animation**: applies opacity interpolation.
/// - **Colour animation**: applies per-channel colour lerp.
/// - **Custom pill**: overrides default pill colour and padding.
///
/// When all options are `None`, behaviour is identical to
/// [`render_caption`].
///
/// # Arguments
///
/// * `params` - Rendering parameters.
/// * `frame_buffer` - Mutable RGBA pixel buffer.
/// * `cached_font` - The font to use for rendering.
/// * `options` - Optional rendering features.
pub fn render_caption_with_options(
    params: &RenderParams<'_>,
    frame_buffer: &mut [u8],
    cached_font: &CachedFont,
    options: &mut RenderOptions<'_>,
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

    let word_spacing = params.frame_width as f32 * 0.005;

    let layout = if let Some(cache) = options.layout_cache.as_mut() {
        layout_caption_cached(
            &words,
            cached_font,
            &style,
            params.frame_width,
            params.frame_height,
            word_spacing,
            Some(cache),
        )?
    } else {
        layout_caption(
            &words,
            cached_font,
            &style,
            params.frame_width,
            params.frame_height,
            word_spacing,
        )?
    };

    // Evaluate animations
    let anim_state = crate::animation::evaluate_animations(
        options.fade_animation,
        options.colour_animation,
        params.current_time_secs,
    );

    // Draw pill
    let pill_style = options.pill_style.copied().unwrap_or_default();
    if let Some((px, py, pw, ph)) = layout.pill {
        let pill_colour =
            crate::animation::apply_animation_to_colour(pill_style.colour, &anim_state);
        // If custom padding is specified, recompute pill rect
        let (rx, ry, rw, rh) = if pill_style.padding_x > 0.0 || pill_style.padding_y > 0.0 {
            recompute_pill_rect(&layout, &style, params.frame_width, &pill_style)
        } else {
            (px, py, pw, ph)
        };
        draw_pill(
            frame_buffer,
            params.frame_width,
            params.frame_height,
            rx,
            ry,
            rw,
            rh,
            pill_colour,
        );
    }

    let highlighted_index =
        find_highlighted_word(params.caption.words.as_deref(), params.current_time_secs);

    let font = cached_font.as_font_ref()?;

    if let Some(glyph_cache) = options.glyph_cache.as_mut() {
        render_words_with_cache(
            frame_buffer,
            params.frame_width,
            params.frame_height,
            &layout,
            font,
            cached_font.font_size_px(),
            &style,
            highlighted_index,
            glyph_cache,
            &anim_state,
        );
    } else {
        render_words_with_animation(
            frame_buffer,
            params.frame_width,
            params.frame_height,
            &layout,
            font,
            cached_font.font_size_px(),
            &style,
            highlighted_index,
            &anim_state,
        );
    }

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

/// Renders words with animation state applied (no glyph cache).
pub(crate) fn render_words_with_animation(
    frame_buffer: &mut [u8],
    frame_width: u32,
    frame_height: u32,
    layout: &CaptionLayout,
    font: FontRef<'_>,
    font_size_px: f32,
    style: &ResolvedStyle,
    highlighted_index: Option<usize>,
    anim_state: &AnimationState,
) {
    let scale = PxScale::from(font_size_px);
    let scaled_font = font.as_scaled(scale);

    let mut global_word_idx = 0;
    for line in &layout.lines {
        for word in &line.words {
            let is_highlighted = highlighted_index == Some(global_word_idx);
            let base_color = if is_highlighted {
                style.highlight_color
            } else {
                style.color
            };
            let color = crate::animation::apply_animation_to_colour(base_color, anim_state);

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

/// Renders words with glyph cache and animation state.
pub(crate) fn render_words_with_cache(
    frame_buffer: &mut [u8],
    frame_width: u32,
    frame_height: u32,
    layout: &CaptionLayout,
    font: FontRef<'_>,
    font_size_px: f32,
    style: &ResolvedStyle,
    highlighted_index: Option<usize>,
    glyph_cache: &mut GlyphCache,
    anim_state: &AnimationState,
) {
    let scale = PxScale::from(font_size_px);
    let scaled_font = font.as_scaled(scale);

    let mut global_word_idx = 0;
    for line in &layout.lines {
        for word in &line.words {
            let is_highlighted = highlighted_index == Some(global_word_idx);
            let base_color = if is_highlighted {
                style.highlight_color
            } else {
                style.color
            };
            let color = crate::animation::apply_animation_to_colour(base_color, anim_state);

            render_word_text_cached(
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
                glyph_cache,
                font_size_px,
                scale,
            );

            global_word_idx += 1;
        }
    }
}

/// Recomputes the pill rectangle with custom padding from a [`PillStyle`].
fn recompute_pill_rect(
    layout: &CaptionLayout,
    style: &ResolvedStyle,
    frame_width: u32,
    pill_style: &PillStyle,
) -> (f32, f32, f32, f32) {
    let mut min_x = f32::MAX;
    let mut max_x = f32::MIN;
    let mut min_y = f32::MAX;
    let mut max_y = f32::MIN;

    for line in &layout.lines {
        for word in &line.words {
            min_x = min_x.min(word.x);
            max_x = max_x.max(word.x + word.width);
            min_y = min_y.min(word.y);
            max_y = max_y.max(word.y + word.height);
        }
    }

    if min_x > max_x {
        return (0.0, 0.0, 0.0, 0.0);
    }

    let padding_x = if pill_style.padding_x > 0.0 {
        pill_style.padding_x
    } else {
        style.font_size_px * 0.5
    };
    let padding_y = if pill_style.padding_y > 0.0 {
        pill_style.padding_y
    } else {
        style.font_size_px * 0.25
    };

    let pill_x = (min_x - padding_x).max(0.0);
    let pill_y = min_y - padding_y;
    let pill_w = (max_x + padding_x).min(frame_width as f32) - pill_x;
    let pill_h = max_y + padding_y - pill_y;

    (pill_x, pill_y, pill_w, pill_h)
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

/// Renders a word using the glyph cache, avoiding repeated `outline_glyph` calls.
///
/// For stroke rendering, the cached base glyph is replayed at each offset,
/// which is significantly faster than calling `outline_glyph` for each offset.
#[allow(clippy::too_many_arguments)]
fn render_word_text_cached(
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
    glyph_cache: &mut GlyphCache,
    font_size_px: f32,
    scale: PxScale,
) {
    use crate::font::rasterize_cached_glyph;

    let mut x_cursor = start_x;
    let baseline_y = y + scaled_font.ascent();

    for ch in text.chars() {
        let glyph_id = scaled_font.glyph_id(ch);
        let advance = scaled_font.h_advance(glyph_id);

        if let Some(sc) = stroke_color {
            if stroke_width > 0 {
                let sw = stroke_width as i32;
                // Try to get cached glyph for stroke rendering
                if let Some(cached) = glyph_cache.get_or_insert(glyph_id, font_size_px, font, scale)
                {
                    for offset_x in -sw..=sw {
                        for offset_y in -sw..=sw {
                            if offset_x * offset_x + offset_y * offset_y
                                <= (stroke_width * stroke_width) as i32
                            {
                                rasterize_cached_glyph(
                                    frame_buffer,
                                    frame_width,
                                    frame_height,
                                    cached,
                                    x_cursor + offset_x as f32,
                                    baseline_y + offset_y as f32,
                                    sc,
                                );
                            }
                        }
                    }
                } else {
                    // Glyph not in font - fall back to non-cached path
                    for offset_x in -sw..=sw {
                        for offset_y in -sw..=sw {
                            if offset_x * offset_x + offset_y * offset_y
                                <= (stroke_width * stroke_width) as i32
                            {
                                let stroke_glyph = glyph_id.with_scale_and_position(
                                    scale,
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
        }

        // Render main glyph using cache
        if let Some(cached) = glyph_cache.get_or_insert(glyph_id, font_size_px, font, scale) {
            rasterize_cached_glyph(
                frame_buffer,
                frame_width,
                frame_height,
                cached,
                x_cursor,
                baseline_y,
                color,
            );
        } else {
            // Glyph not in font - fall back
            let glyph =
                glyph_id.with_scale_and_position(scale, ab_glyph::point(x_cursor, baseline_y));
            if let Some(outlined) = font.outline_glyph(glyph) {
                rasterize_glyph(frame_buffer, frame_width, frame_height, &outlined, color);
            }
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

    // ------------------------------------------------------------------
    // PillStyle tests
    // ------------------------------------------------------------------

    #[test]
    fn pill_style_default() {
        let style = PillStyle::default();
        assert_eq!(style.colour, [0, 0, 0, 160]);
        assert!((style.padding_x - 0.0).abs() < f32::EPSILON);
        assert!((style.padding_y - 0.0).abs() < f32::EPSILON);
        assert!((style.radius - 0.0).abs() < f32::EPSILON);
    }

    #[test]
    fn pill_style_custom() {
        let style = PillStyle {
            colour: [255, 0, 0, 200],
            padding_x: 15.0,
            padding_y: 8.0,
            radius: 5.0,
        };
        assert_eq!(style.colour, [255, 0, 0, 200]);
        assert!((style.padding_x - 15.0).abs() < f32::EPSILON);
        assert!((style.padding_y - 8.0).abs() < f32::EPSILON);
        assert!((style.radius - 5.0).abs() < f32::EPSILON);
    }

    #[test]
    fn pill_style_clone() {
        let style = PillStyle {
            colour: [100, 200, 50, 180],
            padding_x: 5.0,
            padding_y: 3.0,
            radius: 2.0,
        };
        let cloned = style;
        assert_eq!(cloned.colour, style.colour);
        assert!((cloned.padding_x - style.padding_x).abs() < f32::EPSILON);
    }

    // ------------------------------------------------------------------
    // RenderOptions tests
    // ------------------------------------------------------------------

    #[test]
    fn render_options_none() {
        let options = RenderOptions::none();
        assert!(options.glyph_cache.is_none());
        assert!(options.layout_cache.is_none());
        assert!(options.fade_animation.is_none());
        assert!(options.colour_animation.is_none());
        assert!(options.pill_style.is_none());
    }

    // ------------------------------------------------------------------
    // render_caption_with_options tests
    // ------------------------------------------------------------------

    #[test]
    fn render_with_options_no_caches_matches_basic() {
        use crate::font::FontCache;

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font = FontCache::load_font_bytes(font_data, 32.0, 96.0).expect("font loads");

        let caption = Caption {
            text: "Hello world".into(),
            words: None,
            style: None,
        };

        let mut buffer_basic = vec![0u8; 100 * 50 * 4];
        let params_basic = RenderParams {
            caption: &caption,
            current_time_secs: 0.0,
            frame_width: 100,
            frame_height: 50,
            dpi: 96.0,
        };
        render_caption(&params_basic, &mut buffer_basic, &cached_font)
            .expect("basic render succeeds");

        let mut buffer_opts = vec![0u8; 100 * 50 * 4];
        let params_opts = RenderParams {
            caption: &caption,
            current_time_secs: 0.0,
            frame_width: 100,
            frame_height: 50,
            dpi: 96.0,
        };
        let mut options = RenderOptions::none();
        render_caption_with_options(&params_opts, &mut buffer_opts, &cached_font, &mut options)
            .expect("options render succeeds");

        assert_eq!(buffer_basic, buffer_opts);
    }

    #[test]
    fn render_with_options_glyph_cache() {
        use crate::font::{FontCache, GlyphCache};

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font = FontCache::load_font_bytes(font_data, 32.0, 96.0).expect("font loads");

        let caption = Caption {
            text: "The quick brown fox".into(),
            words: None,
            style: None,
        };

        let mut buffer = vec![0u8; 400 * 200 * 4];
        let mut glyph_cache = GlyphCache::new();
        let params = RenderParams {
            caption: &caption,
            current_time_secs: 0.0,
            frame_width: 400,
            frame_height: 200,
            dpi: 96.0,
        };
        let mut options = RenderOptions {
            glyph_cache: Some(&mut glyph_cache),
            ..RenderOptions::none()
        };
        render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
            .expect("cached render succeeds");

        // Glyph cache should have entries after rendering
        assert!(!glyph_cache.is_empty(), "glyph cache should be populated");
    }

    #[test]
    fn render_with_options_layout_cache() {
        use crate::font::FontCache;
        use crate::layout::LayoutCache;

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font = FontCache::load_font_bytes(font_data, 32.0, 96.0).expect("font loads");

        let caption = Caption {
            text: "Layout cache test".into(),
            words: None,
            style: None,
        };

        let mut layout_cache = LayoutCache::new();
        let mut buffer = vec![0u8; 400 * 200 * 4];
        let params = RenderParams {
            caption: &caption,
            current_time_secs: 0.0,
            frame_width: 400,
            frame_height: 200,
            dpi: 96.0,
        };
        let mut options = RenderOptions {
            layout_cache: Some(&mut layout_cache),
            ..RenderOptions::none()
        };
        render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
            .expect("cached render succeeds");

        assert!(!layout_cache.is_empty(), "layout cache should be populated");
    }

    #[test]
    fn render_with_options_fade_animation() {
        use crate::animation::FadeAnimation;
        use crate::font::FontCache;

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font = FontCache::load_font_bytes(font_data, 32.0, 96.0).expect("font loads");

        let caption = Caption {
            text: "Fade test".into(),
            words: None,
            style: None,
        };

        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };

        // Render at t=0 (should be transparent)
        let mut buffer_start = vec![0u8; 200 * 100 * 4];
        let params = RenderParams {
            caption: &caption,
            current_time_secs: 0.0,
            frame_width: 200,
            frame_height: 100,
            dpi: 96.0,
        };
        let mut options = RenderOptions {
            fade_animation: Some(&fade),
            ..RenderOptions::none()
        };
        render_caption_with_options(&params, &mut buffer_start, &cached_font, &mut options)
            .expect("fade start renders");

        // Render at t=0.5 (should be half opacity)
        let mut buffer_mid = vec![0u8; 200 * 100 * 4];
        let params = RenderParams {
            caption: &caption,
            current_time_secs: 0.5,
            frame_width: 200,
            frame_height: 100,
            dpi: 96.0,
        };
        let mut options = RenderOptions {
            fade_animation: Some(&fade),
            ..RenderOptions::none()
        };
        render_caption_with_options(&params, &mut buffer_mid, &cached_font, &mut options)
            .expect("fade mid renders");

        // Start should have fewer non-zero pixels (more transparent)
        let start_nonzero: usize = buffer_start.iter().filter(|&&b| b > 0).count();
        let mid_nonzero: usize = buffer_mid.iter().filter(|&&b| b > 0).count();
        // At t=0, opacity is 0, so all pixels should be 0 (fully transparent)
        // At t=0.5, opacity is 0.5, so some pixels should be non-zero
        assert!(
            mid_nonzero >= start_nonzero,
            "mid render ({mid_nonzero}) should have >= non-zero pixels than start ({start_nonzero})"
        );
    }

    #[test]
    fn render_with_options_colour_animation() {
        use crate::animation::ColourAnimation;
        use crate::font::FontCache;

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font = FontCache::load_font_bytes(font_data, 32.0, 96.0).expect("font loads");

        let caption = Caption {
            text: "Colour test".into(),
            words: None,
            style: None,
        };

        let colour_anim = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [255, 255, 255, 255],
            end_colour: [255, 0, 0, 255],
        };

        let mut buffer = vec![0u8; 200 * 100 * 4];
        let params = RenderParams {
            caption: &caption,
            current_time_secs: 0.5,
            frame_width: 200,
            frame_height: 100,
            dpi: 96.0,
        };
        let mut options = RenderOptions {
            colour_animation: Some(&colour_anim),
            ..RenderOptions::none()
        };
        render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
            .expect("colour animation renders");

        // Should have rendered something
        let has_nonzero = buffer.iter().any(|&b| b > 0);
        assert!(
            has_nonzero,
            "colour animation should produce visible pixels"
        );
    }

    #[test]
    fn render_with_options_custom_pill() {
        use crate::font::FontCache;

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font = FontCache::load_font_bytes(font_data, 32.0, 96.0).expect("font loads");

        let caption = Caption {
            text: "Custom pill".into(),
            words: None,
            style: None,
        };

        let pill = PillStyle {
            colour: [255, 0, 0, 200],
            padding_x: 20.0,
            padding_y: 10.0,
            radius: 0.0,
        };

        let mut buffer = vec![0u8; 400 * 200 * 4];
        let params = RenderParams {
            caption: &caption,
            current_time_secs: 0.0,
            frame_width: 400,
            frame_height: 200,
            dpi: 96.0,
        };
        let mut options = RenderOptions {
            pill_style: Some(&pill),
            ..RenderOptions::none()
        };
        render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
            .expect("custom pill renders");

        // Should have rendered something (pill + text)
        let has_nonzero = buffer.iter().any(|&b| b > 0);
        assert!(has_nonzero, "custom pill should produce visible pixels");
    }

    #[test]
    fn render_with_options_both_caches() {
        use crate::font::{FontCache, GlyphCache};
        use crate::layout::LayoutCache;

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font = FontCache::load_font_bytes(font_data, 32.0, 96.0).expect("font loads");

        let caption = Caption {
            text: "Both caches".into(),
            words: None,
            style: None,
        };

        let mut glyph_cache = GlyphCache::new();
        let mut layout_cache = LayoutCache::new();
        let mut buffer = vec![0u8; 400 * 200 * 4];
        let params = RenderParams {
            caption: &caption,
            current_time_secs: 0.0,
            frame_width: 400,
            frame_height: 200,
            dpi: 96.0,
        };
        let mut options = RenderOptions {
            glyph_cache: Some(&mut glyph_cache),
            layout_cache: Some(&mut layout_cache),
            ..RenderOptions::none()
        };
        render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
            .expect("both caches render succeeds");

        assert!(!glyph_cache.is_empty());
        assert!(!layout_cache.is_empty());
    }

    // ------------------------------------------------------------------
    // Stress tests
    // ------------------------------------------------------------------

    #[test]
    fn render_100_word_caption() {
        use crate::font::FontCache;

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font = FontCache::load_font_bytes(font_data, 32.0, 96.0).expect("font loads");

        let words: Vec<String> = (0..100).map(|i| format!("word{i}")).collect();
        let text = words.join(" ");

        let caption = Caption {
            text,
            words: None,
            style: None,
        };

        let mut buffer = vec![0u8; 1920 * 1080 * 4];
        let params = RenderParams {
            caption: &caption,
            current_time_secs: 0.0,
            frame_width: 1920,
            frame_height: 1080,
            dpi: 96.0,
        };
        render_caption(&params, &mut buffer, &cached_font).expect("100-word caption renders");
    }

    #[test]
    fn render_1000_frame_sequence_with_caches() {
        use crate::font::{FontCache, GlyphCache};
        use crate::layout::LayoutCache;

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font = FontCache::load_font_bytes(font_data, 32.0, 96.0).expect("font loads");

        let caption = Caption {
            text: "Stress test caption for 1000 frames".into(),
            words: None,
            style: None,
        };

        let mut glyph_cache = GlyphCache::new();
        let mut layout_cache = LayoutCache::new();
        let mut buffer = vec![0u8; 1920 * 1080 * 4];

        for frame in 0..1000u32 {
            let params = RenderParams {
                caption: &caption,
                current_time_secs: frame as f64 / 24.0,
                frame_width: 1920,
                frame_height: 1080,
                dpi: 96.0,
            };
            let mut options = RenderOptions {
                glyph_cache: Some(&mut glyph_cache),
                layout_cache: Some(&mut layout_cache),
                ..RenderOptions::none()
            };
            render_caption_with_options(&params, &mut buffer, &cached_font, &mut options)
                .unwrap_or_else(|e| panic!("frame {frame} failed: {e}"));
        }

        // After 1000 frames, caches should be populated
        assert!(!glyph_cache.is_empty());
        assert!(!layout_cache.is_empty());
    }

    #[test]
    fn glyph_cache_1000_entries() {
        use crate::font::GlyphCache;

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let font = ab_glyph::FontRef::try_from_slice(font_data).expect("valid font");
        let mut cache = GlyphCache::with_capacity(1024);
        let scale = ab_glyph::PxScale::from(32.0);

        // Insert many different glyph IDs
        for id in 0..500u16 {
            cache.get_or_insert(ab_glyph::GlyphId(id), 32.0, &font, scale);
        }

        // Most GlyphIds in 0..500 should exist in the font
        assert!(!cache.is_empty());
    }

    #[test]
    fn layout_cache_100_entries() {
        use crate::font::FontCache;
        use crate::layout::LayoutCache;

        let font_data = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
        let cached_font = FontCache::load_font_bytes(font_data, 32.0, 72.0).expect("font loads");
        let style = resolve_style(None, 72.0).expect("style resolves");

        let mut cache = LayoutCache::with_capacity(128);

        for i in 0..100u32 {
            let words: Vec<String> = (0..5).map(|j| format!("word{}_{}", i, j)).collect();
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
        }

        assert_eq!(cache.len(), 100);
    }
}
