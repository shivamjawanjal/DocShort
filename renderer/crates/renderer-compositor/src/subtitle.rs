//! Subtitle rendering integration — routes subtitle rendering through
//! the compositor pipeline.
//!
//! This module provides [`SubtitleRenderContext`] which owns the font
//! cache, glyph cache, and layout cache required for subtitle rendering.
//! It bridges `renderer-subtitle` into the compositor by rendering
//! captions onto [`Layer`]s that can be composited normally.
//!
//! # Architecture
//!
//! ```text
//! ┌──────────────────────┐
//! │ SubtitleRenderContext │  ← Owns caches + font
//! └──────────┬───────────┘
//!            │
//!   render_subtitle_layer()
//!            │
//! ┌──────────▼───────────┐
//! │       Layer          │  ← Pre-rendered subtitle pixels
//! └──────────┬───────────┘
//!            │
//! ┌──────────▼───────────┐
//! │   FrameComposer      │  ← Composites subtitle layer normally
//! └──────────────────────┘
//! ```
//!
//! # Usage
//!
//! ```rust,no_run
//! use renderer_compositor::subtitle::SubtitleRenderContext;
//! use renderer_compositor::subtitle::SubtitleRenderParams;
//!
//! static FONT: &[u8] = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
//!
//! let mut ctx = SubtitleRenderContext::new(FONT, 32.0, 96.0).unwrap();
//! let params = SubtitleRenderParams::new("Hello world");
//! let layer = ctx.render_subtitle_layer(&params, 1920, 1080).unwrap();
//! assert_eq!(layer.width(), 1920);
//! ```

use renderer_core::project::Caption;
use renderer_subtitle::animation::{ColourAnimation, FadeAnimation};
use renderer_subtitle::font::{CachedFont, FontCache, GlyphCache};
use renderer_subtitle::layout::LayoutCache;
use renderer_subtitle::render::{
    render_caption_with_options, PillStyle, RenderOptions, RenderParams,
};

use crate::error::CompositionError;
use crate::layer::Layer;

/// Parameters for rendering a subtitle caption onto a layer.
///
/// All fields except `caption` are optional. When not provided,
/// defaults are used (matching `render_caption` behaviour).
pub struct SubtitleRenderParams {
    /// The caption to render.
    caption: Caption,
    /// Current time in seconds for word highlighting and animation.
    current_time_secs: f64,
    /// DPI for font sizing. Defaults to 96.0.
    dpi: f32,
}

impl SubtitleRenderParams {
    /// Creates render parameters from a text string with default settings.
    pub fn new(text: &str) -> Self {
        Self {
            caption: Caption {
                text: text.into(),
                words: None,
                style: None,
            },
            current_time_secs: 0.0,
            dpi: 96.0,
        }
    }

    /// Creates render parameters from an existing `Caption`.
    pub fn from_caption(caption: Caption) -> Self {
        Self {
            caption,
            current_time_secs: 0.0,
            dpi: 96.0,
        }
    }

    /// Sets the current time for word highlighting.
    pub fn with_time(mut self, time_secs: f64) -> Self {
        self.current_time_secs = time_secs;
        self
    }

    /// Sets the DPI.
    pub fn with_dpi(mut self, dpi: f32) -> Self {
        self.dpi = dpi;
        self
    }

    /// Returns a reference to the caption.
    pub fn caption(&self) -> &Caption {
        &self.caption
    }

    /// Returns the current time.
    pub fn current_time_secs(&self) -> f64 {
        self.current_time_secs
    }

    /// Returns the DPI.
    pub fn dpi(&self) -> f32 {
        self.dpi
    }
}

/// Advanced rendering options for subtitle composition.
///
/// Wraps `renderer_subtitle::render::RenderOptions` with compositor-level
/// configuration for cache management and animation.
#[derive(Default)]
pub struct SubtitleRenderOptions<'a> {
    /// Custom pill style (overrides default black pill).
    pub pill_style: Option<&'a PillStyle>,
    /// Fade animation for opacity interpolation.
    pub fade_animation: Option<&'a FadeAnimation>,
    /// Colour animation for per-channel lerp.
    pub colour_animation: Option<&'a ColourAnimation>,
}

/// Render context for subtitle rendering within the compositor.
///
/// Owns:
/// - **Font cache** — parsed font data (created once per render session)
/// - **Glyph cache** — pre-rasterized glyphs (cleared between scenes)
/// - **Layout cache** — layout computations (cleared between scenes)
///
/// The context is created once per render session and reused across
/// frames. Caches are cleared between scenes to prevent memory growth.
///
/// # Thread Safety
///
/// `SubtitleRenderContext` is not `Send` or `Sync` due to mutable
/// cache references. It is designed for single-threaded rendering.
///
/// # Examples
///
/// ```rust,no_run
/// use renderer_compositor::subtitle::SubtitleRenderContext;
///
/// static FONT: &[u8] = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");
///
/// let mut ctx = SubtitleRenderContext::new(FONT, 32.0, 96.0).unwrap();
/// // ... render multiple frames ...
/// ctx.clear_caches();
/// // ... render next scene ...
/// ```
pub struct SubtitleRenderContext {
    cached_font: CachedFont,
    glyph_cache: GlyphCache,
    layout_cache: LayoutCache,
}

impl SubtitleRenderContext {
    /// Creates a new subtitle render context.
    ///
    /// Loads the font and initializes empty caches.
    ///
    /// # Arguments
    ///
    /// * `font_data` — TrueType/OpenType font bytes
    /// * `font_size_pt` — font size in points
    /// * `dpi` — dots per inch for font sizing
    ///
    /// # Errors
    ///
    /// Returns an error if the font data is invalid or cannot be loaded.
    pub fn new(font_data: &[u8], font_size_pt: f32, dpi: f32) -> Result<Self, CompositionError> {
        let cached_font =
            FontCache::load_font_bytes(font_data, font_size_pt, dpi).map_err(|e| {
                CompositionError::Internal {
                    message: format!("Failed to load subtitle font: {e}"),
                }
            })?;
        Ok(Self {
            cached_font,
            glyph_cache: GlyphCache::new(),
            layout_cache: LayoutCache::new(),
        })
    }

    /// Returns a reference to the cached font.
    pub fn cached_font(&self) -> &CachedFont {
        &self.cached_font
    }

    /// Returns a reference to the glyph cache.
    pub fn glyph_cache(&self) -> &GlyphCache {
        &self.glyph_cache
    }

    /// Returns a reference to the layout cache.
    pub fn layout_cache(&self) -> &LayoutCache {
        &self.layout_cache
    }

    /// Clears both glyph and layout caches.
    ///
    /// Call this between scenes to prevent memory growth in
    /// long-running render sessions.
    pub fn clear_caches(&mut self) {
        self.glyph_cache.clear();
        self.layout_cache.clear();
    }

    /// Returns the number of cached glyphs.
    pub fn glyph_cache_len(&self) -> usize {
        self.glyph_cache.len()
    }

    /// Returns the number of cached layouts.
    pub fn layout_cache_len(&self) -> usize {
        self.layout_cache.len()
    }

    /// Renders a subtitle caption onto a new [`Layer`].
    ///
    /// This is the primary integration point. It:
    /// 1. Creates an RGBA pixel buffer at the specified dimensions
    /// 2. Renders the caption through `render_caption_with_options()`
    /// 3. Returns the result as a [`Layer`] ready for compositing
    ///
    /// # Arguments
    ///
    /// * `params` — render parameters (caption, time, DPI)
    /// * `width` — output width in pixels
    /// * `height` — output height in pixels
    ///
    /// # Errors
    ///
    /// Returns a composition error if rendering fails.
    pub fn render_subtitle_layer(
        &mut self,
        params: &SubtitleRenderParams,
        width: u32,
        height: u32,
    ) -> Result<Layer, CompositionError> {
        self.render_subtitle_layer_with_options(
            params,
            width,
            height,
            &SubtitleRenderOptions::default(),
        )
    }

    /// Renders a subtitle caption onto a new [`Layer`] with advanced options.
    ///
    /// Supports custom pill style, fade animation, and colour animation.
    /// Routes through `render_caption_with_options()` to leverage
    /// glyph and layout caches.
    pub fn render_subtitle_layer_with_options(
        &mut self,
        params: &SubtitleRenderParams,
        width: u32,
        height: u32,
        options: &SubtitleRenderOptions<'_>,
    ) -> Result<Layer, CompositionError> {
        let mut pixel_buffer = vec![0u8; (width as usize * height as usize * 4).max(4)];

        let render_params = RenderParams {
            caption: params.caption(),
            current_time_secs: params.current_time_secs(),
            frame_width: width,
            frame_height: height,
            dpi: params.dpi(),
        };

        let mut render_options = RenderOptions {
            glyph_cache: Some(&mut self.glyph_cache),
            layout_cache: Some(&mut self.layout_cache),
            fade_animation: options.fade_animation,
            colour_animation: options.colour_animation,
            pill_style: options.pill_style,
        };

        render_caption_with_options(
            &render_params,
            &mut pixel_buffer,
            &self.cached_font,
            &mut render_options,
        )
        .map_err(|e| CompositionError::Internal {
            message: format!("Subtitle rendering failed: {e}"),
        })?;

        Ok(Layer::from_pixels("subtitle", width, height, pixel_buffer))
    }

    /// Renders a subtitle caption onto an existing [`Layer`].
    ///
    /// This composites the subtitle text onto the layer's existing
    /// pixel data rather than replacing it. Useful for rendering
    /// subtitles over an already-rendered background.
    pub fn render_subtitle_onto_layer(
        &mut self,
        layer: &mut Layer,
        params: &SubtitleRenderParams,
    ) -> Result<(), CompositionError> {
        self.render_subtitle_onto_layer_with_options(
            layer,
            params,
            &SubtitleRenderOptions::default(),
        )
    }

    /// Renders a subtitle caption onto an existing [`Layer`] with options.
    pub fn render_subtitle_onto_layer_with_options(
        &mut self,
        layer: &mut Layer,
        params: &SubtitleRenderParams,
        options: &SubtitleRenderOptions<'_>,
    ) -> Result<(), CompositionError> {
        let width = layer.width();
        let height = layer.height();

        let render_params = RenderParams {
            caption: params.caption(),
            current_time_secs: params.current_time_secs(),
            frame_width: width,
            frame_height: height,
            dpi: params.dpi(),
        };

        let mut render_options = RenderOptions {
            glyph_cache: Some(&mut self.glyph_cache),
            layout_cache: Some(&mut self.layout_cache),
            fade_animation: options.fade_animation,
            colour_animation: options.colour_animation,
            pill_style: options.pill_style,
        };

        render_caption_with_options(
            &render_params,
            layer.pixels_mut(),
            &self.cached_font,
            &mut render_options,
        )
        .map_err(|e| CompositionError::Internal {
            message: format!("Subtitle rendering failed: {e}"),
        })?;

        Ok(())
    }
}

/// Composes a subtitle layer as part of a frame composition.
///
/// This is a convenience function that creates a subtitle layer and
/// appends it to the layer list for composition. The subtitle layer
/// is placed at the specified z-order (default: highest).
///
/// # Arguments
///
/// * `ctx` — the subtitle render context (caches are updated)
/// * `params` — render parameters
/// * `width` — output width
/// * `height` — output height
/// * `z_order` — z-order for the subtitle layer
///
/// # Returns
///
/// The subtitle [`Layer`] ready for composition.
pub fn create_subtitle_layer(
    ctx: &mut SubtitleRenderContext,
    params: &SubtitleRenderParams,
    width: u32,
    height: u32,
    z_order: u32,
) -> Result<Layer, CompositionError> {
    let mut layer = ctx.render_subtitle_layer(params, width, height)?;
    layer.set_z_order(z_order);
    Ok(layer)
}

#[cfg(test)]
mod tests {
    use super::*;

    static FONT_DATA: &[u8] = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");

    fn make_context() -> SubtitleRenderContext {
        SubtitleRenderContext::new(FONT_DATA, 32.0, 96.0).expect("font loads")
    }

    fn make_caption(text: &str) -> Caption {
        Caption {
            text: text.into(),
            words: None,
            style: None,
        }
    }

    // ------------------------------------------------------------------
    // Construction tests
    // ------------------------------------------------------------------

    #[test]
    fn context_new() {
        let ctx = make_context();
        assert_eq!(ctx.glyph_cache_len(), 0);
        assert_eq!(ctx.layout_cache_len(), 0);
    }

    #[test]
    fn context_clear_caches() {
        let mut ctx = make_context();
        // Render something to populate caches
        let params = SubtitleRenderParams::new("Hello");
        ctx.render_subtitle_layer(&params, 100, 50).unwrap();
        assert!(ctx.glyph_cache_len() > 0);
        assert!(ctx.layout_cache_len() > 0);

        ctx.clear_caches();
        assert_eq!(ctx.glyph_cache_len(), 0);
        assert_eq!(ctx.layout_cache_len(), 0);
    }

    #[test]
    fn context_new_invalid_font() {
        let result = SubtitleRenderContext::new(b"not a font", 32.0, 96.0);
        assert!(result.is_err());
    }

    #[test]
    fn context_new_different_font_sizes() {
        let ctx_small = SubtitleRenderContext::new(FONT_DATA, 12.0, 96.0);
        let ctx_large = SubtitleRenderContext::new(FONT_DATA, 72.0, 96.0);
        assert!(ctx_small.is_ok());
        assert!(ctx_large.is_ok());
    }

    #[test]
    fn context_new_different_dpi() {
        let ctx_72 = SubtitleRenderContext::new(FONT_DATA, 32.0, 72.0);
        let ctx_144 = SubtitleRenderContext::new(FONT_DATA, 32.0, 144.0);
        assert!(ctx_72.is_ok());
        assert!(ctx_144.is_ok());
    }

    #[test]
    fn context_cached_font_accessor() {
        let ctx = make_context();
        // Access cached font to ensure it is available
        let font = ctx.cached_font();
        assert!(font.font_size_px() > 0.0);
    }

    #[test]
    fn context_glyph_cache_accessor() {
        let ctx = make_context();
        let cache = ctx.glyph_cache();
        assert!(cache.is_empty());
    }

    #[test]
    fn context_layout_cache_accessor() {
        let ctx = make_context();
        let cache = ctx.layout_cache();
        assert!(cache.is_empty());
    }

    #[test]
    fn context_clear_caches_idempotent() {
        let mut ctx = make_context();
        ctx.clear_caches();
        ctx.clear_caches();
        assert_eq!(ctx.glyph_cache_len(), 0);
        assert_eq!(ctx.layout_cache_len(), 0);
    }

    #[test]
    fn context_new_zero_font_size() {
        let result = SubtitleRenderContext::new(FONT_DATA, 0.0, 96.0);
        // Should either succeed or fail gracefully (no panic)
        let _ = result;
    }

    #[test]
    fn context_new_zero_dpi() {
        let result = SubtitleRenderContext::new(FONT_DATA, 32.0, 0.0);
        // Should either succeed or fail gracefully (no panic)
        let _ = result;
    }

    // ------------------------------------------------------------------
    // Basic rendering tests
    // ------------------------------------------------------------------

    #[test]
    fn render_subtitle_layer_basic() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Hello world");
        let layer = ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        assert_eq!(layer.width(), 400);
        assert_eq!(layer.height(), 200);
        assert_eq!(layer.asset_id(), "subtitle");
    }

    #[test]
    fn render_subtitle_layer_produces_pixels() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Test caption");
        let layer = ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        let has_nonzero = layer.pixels().iter().any(|&b| b > 0);
        assert!(has_nonzero, "rendered layer should have non-zero pixels");
    }

    #[test]
    fn render_subtitle_layer_empty_text() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("");
        let layer = ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        assert_eq!(layer.width(), 400);
    }

    #[test]
    fn render_subtitle_layer_correct_pixel_count() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Count");
        let layer = ctx.render_subtitle_layer(&params, 100, 50).unwrap();
        let pixels = layer.pixels();
        assert_eq!(pixels.len(), 100 * 50 * 4);
    }

    #[test]
    fn render_subtitle_layer_small_dimensions() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Small");
        let layer = ctx.render_subtitle_layer(&params, 10, 10).unwrap();
        assert_eq!(layer.width(), 10);
        assert_eq!(layer.height(), 10);
    }

    #[test]
    fn render_subtitle_layer_single_word() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Word");
        let layer = ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        let has_nonzero = layer.pixels().iter().any(|&b| b > 0);
        assert!(has_nonzero);
    }

    #[test]
    fn render_subtitle_layer_long_text() {
        let mut ctx = make_context();
        let long_text = "This is a very long caption text that should still render without errors ";
        let params = SubtitleRenderParams::new(long_text);
        let layer = ctx.render_subtitle_layer(&params, 800, 200).unwrap();
        assert_eq!(layer.width(), 800);
    }

    #[test]
    fn render_subtitle_layer_special_characters() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Hello, World! 123 @#$%");
        let layer = ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        assert_eq!(layer.width(), 400);
    }

    #[test]
    fn render_subtitle_layer_different_sizes() {
        let mut ctx = make_context();
        let sizes = [(200, 100), (400, 200), (800, 600), (1920, 1080)];
        for (w, h) in sizes {
            let params = SubtitleRenderParams::new("Size test");
            let layer = ctx.render_subtitle_layer(&params, w, h).unwrap();
            assert_eq!(layer.width(), w);
            assert_eq!(layer.height(), h);
        }
    }

    #[test]
    fn render_with_high_dpi() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("HiDPI").with_dpi(192.0);
        let layer = ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        let has_nonzero = layer.pixels().iter().any(|&b| b > 0);
        assert!(has_nonzero);
    }

    #[test]
    fn render_with_low_dpi() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("LoDPI").with_dpi(48.0);
        let layer = ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        assert_eq!(layer.width(), 400);
    }

    // ------------------------------------------------------------------
    // Parameter builder tests
    // ------------------------------------------------------------------

    #[test]
    fn params_new() {
        let params = SubtitleRenderParams::new("Hello");
        assert_eq!(params.caption().text, "Hello");
        assert!((params.current_time_secs() - 0.0).abs() < f64::EPSILON);
        assert!((params.dpi() - 96.0).abs() < f32::EPSILON);
    }

    #[test]
    fn params_from_caption() {
        let caption = make_caption("Test");
        let params = SubtitleRenderParams::from_caption(caption);
        assert_eq!(params.caption().text, "Test");
    }

    #[test]
    fn params_with_time() {
        let params = SubtitleRenderParams::new("Hello").with_time(1.5);
        assert!((params.current_time_secs() - 1.5).abs() < f64::EPSILON);
    }

    #[test]
    fn params_with_dpi() {
        let params = SubtitleRenderParams::new("Hello").with_dpi(144.0);
        assert!((params.dpi() - 144.0).abs() < f32::EPSILON);
    }

    #[test]
    fn params_builder_chained() {
        let params = SubtitleRenderParams::new("Chain")
            .with_time(2.0)
            .with_dpi(144.0);
        assert_eq!(params.caption().text, "Chain");
        assert!((params.current_time_secs() - 2.0).abs() < f64::EPSILON);
        assert!((params.dpi() - 144.0).abs() < f32::EPSILON);
    }

    #[test]
    fn params_with_time_overwrites() {
        let params = SubtitleRenderParams::new("Overwrite")
            .with_time(1.0)
            .with_time(5.0);
        assert!((params.current_time_secs() - 5.0).abs() < f64::EPSILON);
    }

    #[test]
    fn params_with_dpi_overwrites() {
        let params = SubtitleRenderParams::new("DPI overwrite")
            .with_dpi(72.0)
            .with_dpi(144.0);
        assert!((params.dpi() - 144.0).abs() < f32::EPSILON);
    }

    #[test]
    fn params_from_caption_preserves_text() {
        let caption = make_caption("Preserved");
        let params = SubtitleRenderParams::from_caption(caption);
        assert_eq!(params.caption().text, "Preserved");
    }

    #[test]
    fn params_from_caption_default_time_is_zero() {
        let params = SubtitleRenderParams::from_caption(make_caption("X"));
        assert!((params.current_time_secs() - 0.0).abs() < f64::EPSILON);
    }

    #[test]
    fn params_from_caption_default_dpi() {
        let params = SubtitleRenderParams::from_caption(make_caption("X"));
        assert!((params.dpi() - 96.0).abs() < f32::EPSILON);
    }

    #[test]
    fn params_from_caption_with_builder() {
        let params = SubtitleRenderParams::from_caption(make_caption("Built")).with_time(3.0);
        assert_eq!(params.caption().text, "Built");
        assert!((params.current_time_secs() - 3.0).abs() < f64::EPSILON);
    }

    #[test]
    fn params_new_empty_string() {
        let params = SubtitleRenderParams::new("");
        assert_eq!(params.caption().text, "");
    }

    #[test]
    fn params_new_long_string() {
        let long = "a".repeat(10_000);
        let params = SubtitleRenderParams::new(&long);
        assert_eq!(params.caption().text.len(), 10_000);
    }

    // ------------------------------------------------------------------
    // Cache integration tests
    // ------------------------------------------------------------------

    #[test]
    fn caches_populated_after_render() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Cache test");
        ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        assert!(ctx.glyph_cache_len() > 0);
        assert!(ctx.layout_cache_len() > 0);
    }

    #[test]
    fn caches_reused_across_renders() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Cache reuse");

        // First render — populates caches
        ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        let glyph_count = ctx.glyph_cache_len();
        let layout_count = ctx.layout_cache_len();

        // Second render — should reuse caches
        ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        assert_eq!(ctx.glyph_cache_len(), glyph_count);
        assert_eq!(ctx.layout_cache_len(), layout_count);
    }

    #[test]
    fn glyph_cache_grows_with_different_text() {
        let mut ctx = make_context();
        let p1 = SubtitleRenderParams::new("Alpha");
        ctx.render_subtitle_layer(&p1, 400, 200).unwrap();
        let count1 = ctx.glyph_cache_len();

        let p2 = SubtitleRenderParams::new("Bravo Charlie");
        ctx.render_subtitle_layer(&p2, 400, 200).unwrap();
        let count2 = ctx.glyph_cache_len();

        // More unique characters should increase cache size
        assert!(
            count2 >= count1,
            "glyph cache should grow with new characters"
        );
    }

    #[test]
    fn layout_cache_grows_with_different_dimensions() {
        let mut ctx = make_context();
        let p = SubtitleRenderParams::new("Layout test");
        ctx.render_subtitle_layer(&p, 200, 100).unwrap();
        let count1 = ctx.layout_cache_len();

        ctx.render_subtitle_layer(&p, 800, 400).unwrap();
        let count2 = ctx.layout_cache_len();

        // Different dimensions should produce new layout cache entries
        assert!(
            count2 >= count1,
            "layout cache should grow with different dimensions"
        );
    }

    #[test]
    fn caches_clear_and_repopulate() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Repopulate");

        ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        assert!(ctx.glyph_cache_len() > 0);

        ctx.clear_caches();
        assert_eq!(ctx.glyph_cache_len(), 0);

        ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        assert!(ctx.glyph_cache_len() > 0);
    }

    #[test]
    fn caches_independent_across_contexts() {
        let mut ctx1 = make_context();
        let ctx2 = make_context();

        let p1 = SubtitleRenderParams::new("Context 1");
        ctx1.render_subtitle_layer(&p1, 400, 200).unwrap();

        // ctx2 should have empty caches despite ctx1 being rendered
        assert_eq!(ctx2.glyph_cache_len(), 0);
        assert_eq!(ctx2.layout_cache_len(), 0);
    }

    // ------------------------------------------------------------------
    // Layer compositing integration tests
    // ------------------------------------------------------------------

    #[test]
    fn create_subtitle_layer_z_order() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Z-order test");
        let layer = create_subtitle_layer(&mut ctx, &params, 400, 200, 10).unwrap();
        assert_eq!(layer.z_order(), 10);
    }

    #[test]
    fn create_subtitle_layer_zero_z_order() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Z zero");
        let layer = create_subtitle_layer(&mut ctx, &params, 400, 200, 0).unwrap();
        assert_eq!(layer.z_order(), 0);
    }

    #[test]
    fn create_subtitle_layer_high_z_order() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Z high");
        let layer = create_subtitle_layer(&mut ctx, &params, 400, 200, u32::MAX).unwrap();
        assert_eq!(layer.z_order(), u32::MAX);
    }

    #[test]
    fn create_subtitle_layer_asset_id() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Asset ID");
        let layer = create_subtitle_layer(&mut ctx, &params, 400, 200, 1).unwrap();
        assert_eq!(layer.asset_id(), "subtitle");
    }

    #[test]
    fn compose_with_subtitle_layer() {
        use crate::compositor::FrameComposer;

        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Composited subtitle");
        let subtitle_layer = create_subtitle_layer(&mut ctx, &params, 100, 50, 1).unwrap();

        let mut bg = Layer::new("bg", 100, 50);
        bg.fill([0, 0, 0, 255]);
        bg.set_z_order(0);

        let frame = FrameComposer::compose(0, 100, 50, &[bg, subtitle_layer]).unwrap();
        // Subtitle layer should have rendered something on top
        let has_nonzero = frame.pixels().iter().any(|&b| b > 0);
        assert!(has_nonzero);
    }

    #[test]
    fn compose_multiple_subtitle_layers() {
        use crate::compositor::FrameComposer;

        let mut ctx = make_context();
        let p1 = SubtitleRenderParams::new("Line 1");
        let p2 = SubtitleRenderParams::new("Line 2");
        let layer1 = create_subtitle_layer(&mut ctx, &p1, 200, 100, 1).unwrap();
        let layer2 = create_subtitle_layer(&mut ctx, &p2, 200, 100, 2).unwrap();

        let mut bg = Layer::new("bg", 200, 100);
        bg.fill([0, 0, 0, 255]);
        bg.set_z_order(0);

        let frame = FrameComposer::compose(0, 200, 100, &[bg, layer1, layer2]).unwrap();
        assert_eq!(frame.width(), 200);
        assert_eq!(frame.height(), 100);
    }

    #[test]
    fn compose_subtitle_over_existing() {
        use crate::compositor::FrameComposer;

        let mut ctx = make_context();
        let mut bg = Layer::new("existing", 200, 100);
        bg.fill([50, 50, 50, 255]);
        bg.set_z_order(0);

        let params = SubtitleRenderParams::new("Over existing");
        let sub = create_subtitle_layer(&mut ctx, &params, 200, 100, 1).unwrap();

        let frame = FrameComposer::compose(0, 200, 100, &[bg, sub]).unwrap();
        let has_nonzero = frame.pixels().iter().any(|&b| b > 0);
        assert!(has_nonzero);
    }

    // ------------------------------------------------------------------
    // render_onto_layer tests
    // ------------------------------------------------------------------

    #[test]
    fn render_onto_existing_layer() {
        let mut ctx = make_context();
        let mut layer = Layer::new("bg", 200, 100);
        layer.fill([0, 0, 0, 255]);
        let params = SubtitleRenderParams::new("Onto layer");
        ctx.render_subtitle_onto_layer(&mut layer, &params).unwrap();
        // Layer should still have pixels (subtitle rendered on top)
        assert_eq!(layer.width(), 200);
        assert_eq!(layer.height(), 100);
    }

    #[test]
    fn render_onto_transparent_layer() {
        let mut ctx = make_context();
        let mut layer = Layer::new("transparent", 200, 100);
        let params = SubtitleRenderParams::new("Onto transparent");
        ctx.render_subtitle_onto_layer(&mut layer, &params).unwrap();
        let has_nonzero = layer.pixels().iter().any(|&b| b > 0);
        assert!(has_nonzero);
    }

    #[test]
    fn render_onto_preserves_dimensions() {
        let mut ctx = make_context();
        let mut layer = Layer::new("dim", 300, 150);
        layer.fill([128, 128, 128, 255]);
        let params = SubtitleRenderParams::new("Dimensions");
        ctx.render_subtitle_onto_layer(&mut layer, &params).unwrap();
        assert_eq!(layer.width(), 300);
        assert_eq!(layer.height(), 150);
    }

    #[test]
    fn render_onto_with_options() {
        let mut ctx = make_context();
        let mut layer = Layer::new("opt", 200, 100);
        layer.fill([0, 0, 0, 255]);
        let params = SubtitleRenderParams::new("With options");
        let options = SubtitleRenderOptions::default();
        ctx.render_subtitle_onto_layer_with_options(&mut layer, &params, &options)
            .unwrap();
        assert_eq!(layer.width(), 200);
    }

    #[test]
    fn render_onto_multiple_times() {
        let mut ctx = make_context();
        let mut layer = Layer::new("multi", 200, 100);
        layer.fill([0, 0, 0, 255]);

        for i in 0..5 {
            let params = SubtitleRenderParams::new("Overlay").with_time(i as f64);
            ctx.render_subtitle_onto_layer(&mut layer, &params).unwrap();
        }
        assert_eq!(layer.width(), 200);
    }

    // ------------------------------------------------------------------
    // Animation integration tests
    // ------------------------------------------------------------------

    #[test]
    fn render_with_fade_animation() {
        let mut ctx = make_context();
        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        let options = SubtitleRenderOptions {
            fade_animation: Some(&fade),
            ..Default::default()
        };
        let params = SubtitleRenderParams::new("Fade").with_time(0.5);
        let layer = ctx
            .render_subtitle_layer_with_options(&params, 200, 100, &options)
            .unwrap();
        assert_eq!(layer.width(), 200);
    }

    #[test]
    fn render_with_colour_animation() {
        let mut ctx = make_context();
        let colour = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [255, 255, 255, 255],
            end_colour: [255, 0, 0, 255],
        };
        let options = SubtitleRenderOptions {
            colour_animation: Some(&colour),
            ..Default::default()
        };
        let params = SubtitleRenderParams::new("Colour").with_time(0.5);
        let layer = ctx
            .render_subtitle_layer_with_options(&params, 200, 100, &options)
            .unwrap();
        assert_eq!(layer.width(), 200);
    }

    #[test]
    fn render_with_both_animations() {
        let mut ctx = make_context();
        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        let colour = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [255, 255, 255, 255],
            end_colour: [255, 0, 0, 255],
        };
        let options = SubtitleRenderOptions {
            fade_animation: Some(&fade),
            colour_animation: Some(&colour),
            ..Default::default()
        };
        let params = SubtitleRenderParams::new("Both anims").with_time(0.5);
        let layer = ctx
            .render_subtitle_layer_with_options(&params, 200, 100, &options)
            .unwrap();
        assert_eq!(layer.width(), 200);
    }

    #[test]
    fn render_with_custom_pill() {
        let mut ctx = make_context();
        let pill = PillStyle {
            colour: [255, 0, 0, 200],
            padding_x: 15.0,
            padding_y: 8.0,
            radius: 0.0,
        };
        let options = SubtitleRenderOptions {
            pill_style: Some(&pill),
            ..Default::default()
        };
        let params = SubtitleRenderParams::new("Custom pill");
        let layer = ctx
            .render_subtitle_layer_with_options(&params, 200, 100, &options)
            .unwrap();
        assert_eq!(layer.width(), 200);
    }

    #[test]
    fn fade_animation_before_start_time() {
        let mut ctx = make_context();
        let fade = FadeAnimation {
            start_time_secs: 1.0,
            end_time_secs: 2.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        let options = SubtitleRenderOptions {
            fade_animation: Some(&fade),
            ..Default::default()
        };
        let params = SubtitleRenderParams::new("Fade before").with_time(0.0);
        let layer = ctx
            .render_subtitle_layer_with_options(&params, 200, 100, &options)
            .unwrap();
        assert_eq!(layer.width(), 200);
    }

    #[test]
    fn fade_animation_after_end_time() {
        let mut ctx = make_context();
        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        let options = SubtitleRenderOptions {
            fade_animation: Some(&fade),
            ..Default::default()
        };
        let params = SubtitleRenderParams::new("Fade after").with_time(5.0);
        let layer = ctx
            .render_subtitle_layer_with_options(&params, 200, 100, &options)
            .unwrap();
        assert_eq!(layer.width(), 200);
    }

    #[test]
    fn colour_animation_at_boundary() {
        let mut ctx = make_context();
        let colour = ColourAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_colour: [255, 255, 255, 255],
            end_colour: [0, 0, 0, 255],
        };
        let options = SubtitleRenderOptions {
            colour_animation: Some(&colour),
            ..Default::default()
        };
        // At start boundary
        let params = SubtitleRenderParams::new("Boundary").with_time(0.0);
        let layer = ctx
            .render_subtitle_layer_with_options(&params, 200, 100, &options)
            .unwrap();
        assert_eq!(layer.width(), 200);
    }

    #[test]
    fn render_with_pill_and_fade() {
        let mut ctx = make_context();
        let pill = PillStyle {
            colour: [0, 0, 0, 160],
            padding_x: 10.0,
            padding_y: 5.0,
            radius: 0.0,
        };
        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        let options = SubtitleRenderOptions {
            pill_style: Some(&pill),
            fade_animation: Some(&fade),
            ..Default::default()
        };
        let params = SubtitleRenderParams::new("Pill+Fade").with_time(0.5);
        let layer = ctx
            .render_subtitle_layer_with_options(&params, 200, 100, &options)
            .unwrap();
        assert_eq!(layer.width(), 200);
    }

    #[test]
    fn fade_full_opacity_matches_no_animation() {
        let mut ctx = make_context();
        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 1.0,
            end_opacity: 1.0,
        };
        let options_with_fade = SubtitleRenderOptions {
            fade_animation: Some(&fade),
            ..Default::default()
        };
        let options_none = SubtitleRenderOptions::default();

        let p1 = SubtitleRenderParams::new("Same output");
        let p2 = SubtitleRenderParams::new("Same output");

        let layer1 = ctx
            .render_subtitle_layer_with_options(&p1, 200, 100, &options_with_fade)
            .unwrap();
        let layer2 = ctx
            .render_subtitle_layer_with_options(&p2, 200, 100, &options_none)
            .unwrap();

        assert_eq!(layer1.pixels(), layer2.pixels());
    }

    // ------------------------------------------------------------------
    // Determinism tests
    // ------------------------------------------------------------------

    #[test]
    fn render_deterministic_same_input_same_output() {
        let render = |ctx: &mut SubtitleRenderContext| -> Vec<u8> {
            let params = SubtitleRenderParams::new("Deterministic test");
            let layer = ctx.render_subtitle_layer(&params, 200, 100).unwrap();
            layer.into_pixels()
        };

        let mut ctx1 = make_context();
        let mut ctx2 = make_context();
        let out1 = render(&mut ctx1);
        let out2 = render(&mut ctx2);
        assert_eq!(out1, out2);
    }

    #[test]
    fn render_deterministic_10_runs() {
        let mut results = Vec::new();

        for _ in 0..10 {
            let mut ctx = make_context();
            let params = SubtitleRenderParams::new("Determinism 10");
            let layer = ctx.render_subtitle_layer(&params, 200, 100).unwrap();
            results.push(layer.into_pixels());
        }

        for i in 1..results.len() {
            assert_eq!(results[0], results[i], "Run {i} differs");
        }
    }

    #[test]
    fn deterministic_with_animation() {
        let mut results = Vec::new();
        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 1.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };

        for _ in 0..5 {
            let mut ctx = make_context();
            let options = SubtitleRenderOptions {
                fade_animation: Some(&fade),
                ..Default::default()
            };
            let params = SubtitleRenderParams::new("Deterministic anim").with_time(0.5);
            let layer = ctx
                .render_subtitle_layer_with_options(&params, 200, 100, &options)
                .unwrap();
            results.push(layer.into_pixels());
        }

        for i in 1..results.len() {
            assert_eq!(results[0], results[i], "Anim run {i} differs");
        }
    }

    #[test]
    fn deterministic_with_options() {
        let mut results = Vec::new();
        let pill = PillStyle {
            colour: [255, 0, 0, 200],
            padding_x: 10.0,
            padding_y: 5.0,
            radius: 0.0,
        };

        for _ in 0..5 {
            let mut ctx = make_context();
            let options = SubtitleRenderOptions {
                pill_style: Some(&pill),
                ..Default::default()
            };
            let params = SubtitleRenderParams::new("Deterministic options");
            let layer = ctx
                .render_subtitle_layer_with_options(&params, 200, 100, &options)
                .unwrap();
            results.push(layer.into_pixels());
        }

        for i in 1..results.len() {
            assert_eq!(results[0], results[i], "Options run {i} differs");
        }
    }

    // ------------------------------------------------------------------
    // Scene boundary tests
    // ------------------------------------------------------------------

    #[test]
    fn clear_caches_between_scenes() {
        let mut ctx = make_context();

        // Scene 1
        let params1 = SubtitleRenderParams::new("Scene 1");
        let layer1 = ctx.render_subtitle_layer(&params1, 200, 100).unwrap();
        let pixels1 = layer1.into_pixels();

        // Clear caches (scene boundary)
        ctx.clear_caches();

        // Scene 2
        let params2 = SubtitleRenderParams::new("Scene 2");
        let layer2 = ctx.render_subtitle_layer(&params2, 200, 100).unwrap();
        let pixels2 = layer2.into_pixels();

        // Different captions should produce different output
        assert_ne!(pixels1, pixels2);
    }

    #[test]
    fn same_scene_same_output_after_clear() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Same scene");

        let layer1 = ctx.render_subtitle_layer(&params, 200, 100).unwrap();
        let pixels1 = layer1.into_pixels();

        ctx.clear_caches();

        // Re-render same caption — should produce identical output
        let layer2 = ctx.render_subtitle_layer(&params, 200, 100).unwrap();
        let pixels2 = layer2.into_pixels();

        assert_eq!(pixels1, pixels2);
    }

    #[test]
    fn multiple_scene_transitions() {
        let mut ctx = make_context();
        let mut prev_pixels = Vec::new();

        for scene in 0..10 {
            if scene > 0 {
                ctx.clear_caches();
            }
            let params =
                SubtitleRenderParams::new(&format!("Scene {scene}")).with_time(scene as f64);
            let layer = ctx.render_subtitle_layer(&params, 200, 100).unwrap();
            let pixels = layer.into_pixels();

            if !prev_pixels.is_empty() {
                assert_ne!(
                    prev_pixels, pixels,
                    "Different scenes should produce different output"
                );
            }
            prev_pixels = pixels;
        }
    }

    // ------------------------------------------------------------------
    // Stress tests
    // ------------------------------------------------------------------

    #[test]
    fn render_100_frames_same_caption() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Stress test caption");

        for _ in 0..100 {
            let layer = ctx.render_subtitle_layer(&params, 200, 100).unwrap();
            assert_eq!(layer.width(), 200);
        }
    }

    #[test]
    fn render_1000_frames_with_caches() {
        let mut ctx = make_context();

        for frame in 0..1000u32 {
            let params =
                SubtitleRenderParams::new("1000 frame stress").with_time(frame as f64 / 24.0);
            let layer = ctx.render_subtitle_layer(&params, 200, 100).unwrap();
            assert_eq!(layer.width(), 200);
        }
    }

    #[test]
    fn render_10_different_captions() {
        let mut ctx = make_context();
        let texts: Vec<String> = (0..10).map(|i| format!("Caption number {i}")).collect();

        for text in &texts {
            let params = SubtitleRenderParams::new(text);
            let layer = ctx.render_subtitle_layer(&params, 400, 200).unwrap();
            assert_eq!(layer.width(), 400);
        }
    }

    #[test]
    fn render_100_different_frame_sizes() {
        let mut ctx = make_context();
        let params = SubtitleRenderParams::new("Size stress");

        for i in 1..=100u32 {
            let w = 10 * i;
            let h = 5 * i;
            let layer = ctx.render_subtitle_layer(&params, w, h).unwrap();
            assert_eq!(layer.width(), w);
            assert_eq!(layer.height(), h);
        }
    }

    #[test]
    fn render_50_animation_frames() {
        let mut ctx = make_context();
        let fade = FadeAnimation {
            start_time_secs: 0.0,
            end_time_secs: 2.0,
            start_opacity: 0.0,
            end_opacity: 1.0,
        };
        let options = SubtitleRenderOptions {
            fade_animation: Some(&fade),
            ..Default::default()
        };

        for frame in 0..50 {
            let params =
                SubtitleRenderParams::new("Animation stress").with_time(frame as f64 / 24.0);
            let layer = ctx
                .render_subtitle_layer_with_options(&params, 200, 100, &options)
                .unwrap();
            assert_eq!(layer.width(), 200);
        }
    }

    #[test]
    fn render_onto_stress_50_frames() {
        let mut ctx = make_context();
        let mut layer = Layer::new("stress", 200, 100);
        layer.fill([0, 0, 0, 255]);

        for i in 0..50 {
            let params = SubtitleRenderParams::new("Onto stress").with_time(i as f64 / 24.0);
            ctx.render_subtitle_onto_layer(&mut layer, &params).unwrap();
        }
        assert_eq!(layer.width(), 200);
    }
    // ------------------------------------------------------------------
    // Regression tests
    // ------------------------------------------------------------------

    /// Verifies that the compositor integration produces the same output as
    /// calling `render_caption_with_options` directly with identical caches.
    ///
    /// This is the true regression test: the compositor should be a thin
    /// pass-through that does not modify the underlying renderer's output.
    #[test]
    fn compositor_matches_direct_with_options() {
        use renderer_subtitle::font::GlyphCache;
        use renderer_subtitle::layout::LayoutCache;
        use renderer_subtitle::render::{render_caption_with_options, RenderOptions, RenderParams};

        let caption = make_caption("Regression test");

        // Render via compositor integration (creates its own caches internally)
        let mut ctx = make_context();
        let params = SubtitleRenderParams::from_caption(make_caption("Regression test"));
        let layer = ctx.render_subtitle_layer(&params, 400, 200).unwrap();
        let compositor_pixels = layer.into_pixels();

        // Render directly via renderer-subtitle with the same caches + font
        let cached_font = ctx.cached_font().clone();
        let mut glyph_cache = GlyphCache::new();
        let mut layout_cache = LayoutCache::new();
        let mut direct_buffer = vec![0u8; 400 * 200 * 4];
        let direct_params = RenderParams {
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
        render_caption_with_options(
            &direct_params,
            &mut direct_buffer,
            &cached_font,
            &mut options,
        )
        .expect("direct render");

        assert_eq!(
            compositor_pixels, direct_buffer,
            "compositor integration must produce identical output to direct render_caption_with_options"
        );
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("subtitle.rs");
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
                "subtitle.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("subtitle.rs");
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
                "subtitle.rs line {}: expect() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("subtitle.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "subtitle.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_production_code() {
        let source = include_str!("subtitle.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "subtitle.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_tokio_in_source() {
        let source = include_str!("subtitle.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("tokio"), "subtitle.rs must not import tokio");
    }

    #[test]
    fn no_anyhow_in_source() {
        let source = include_str!("subtitle.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("anyhow"),
            "subtitle.rs must not import anyhow"
        );
    }
}
