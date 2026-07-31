//! Criterion benchmarks for glyph rasterization.
//!
//! Measures the cost of rendering individual glyphs with various configurations.
//! Run with: `cargo bench -p renderer-subtitle --bench glyph_rasterize`

use ab_glyph::{Font, FontRef, PxScale, ScaleFont};
use criterion::{criterion_group, criterion_main, Criterion};

// ── Constants ─────────────────────────────────────────────────────────

// ── Embedded Font ─────────────────────────────────────────────────────

static FONT_DATA: &[u8] = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");

// ── Helpers ───────────────────────────────────────────────────────────

fn create_font_ref() -> FontRef<'static> {
    FontRef::try_from_slice(FONT_DATA).expect("valid font data")
}

fn create_frame_buffer(width: u32, height: u32) -> Vec<u8> {
    vec![0u8; (width * height * 4) as usize]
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

fn bench_glyph_rasterize(c: &mut Criterion) {
    let mut group = c.benchmark_group("glyph_rasterize");
    group.sample_size(100);

    let font = create_font_ref();
    let frame_width: u32 = 1920;
    let frame_height: u32 = 1080;
    let mut buffer = create_frame_buffer(frame_width, frame_height);

    // ASCII glyph at normal size
    let scale_normal = PxScale::from(42.0);
    let scaled_normal = font.as_scaled(scale_normal);
    group.bench_function("ascii_glyph_42px", |b| {
        b.iter(|| {
            let glyph_id = scaled_normal.glyph_id('A');
            let glyph =
                glyph_id.with_scale_and_position(scale_normal, ab_glyph::point(100.0, 100.0));
            if let Some(outlined) = font.outline_glyph(glyph) {
                rasterize_glyph(
                    &mut buffer,
                    frame_width,
                    frame_height,
                    &outlined,
                    [255, 255, 255, 255],
                );
            }
        })
    });

    // Unicode glyph (CJK character)
    group.bench_function("unicode_glyph_cjk_42px", |b| {
        b.iter(|| {
            let glyph_id = scaled_normal.glyph_id('中');
            let glyph =
                glyph_id.with_scale_and_position(scale_normal, ab_glyph::point(100.0, 100.0));
            if let Some(outlined) = font.outline_glyph(glyph) {
                rasterize_glyph(
                    &mut buffer,
                    frame_width,
                    frame_height,
                    &outlined,
                    [255, 255, 255, 255],
                );
            }
        })
    });

    // Large font size
    let scale_large = PxScale::from(96.0);
    group.bench_function("ascii_glyph_96px", |b| {
        b.iter(|| {
            let glyph_id = scaled_normal.glyph_id('A');
            let glyph =
                glyph_id.with_scale_and_position(scale_large, ab_glyph::point(100.0, 100.0));
            if let Some(outlined) = font.outline_glyph(glyph) {
                rasterize_glyph(
                    &mut buffer,
                    frame_width,
                    frame_height,
                    &outlined,
                    [255, 255, 255, 255],
                );
            }
        })
    });

    // Small font size
    let scale_small = PxScale::from(12.0);
    group.bench_function("ascii_glyph_12px", |b| {
        b.iter(|| {
            let glyph_id = scaled_normal.glyph_id('A');
            let glyph =
                glyph_id.with_scale_and_position(scale_small, ab_glyph::point(100.0, 100.0));
            if let Some(outlined) = font.outline_glyph(glyph) {
                rasterize_glyph(
                    &mut buffer,
                    frame_width,
                    frame_height,
                    &outlined,
                    [255, 255, 255, 255],
                );
            }
        })
    });

    // With stroke (simulated by rendering at multiple offsets)
    group.bench_function("ascii_glyph_42px_stroke_2", |b| {
        b.iter(|| {
            let glyph_id = scaled_normal.glyph_id('A');
            let stroke_width: i32 = 2;
            for offset_x in -stroke_width..=stroke_width {
                for offset_y in -stroke_width..=stroke_width {
                    if offset_x * offset_x + offset_y * offset_y <= stroke_width * stroke_width {
                        let glyph = glyph_id.with_scale_and_position(
                            scale_normal,
                            ab_glyph::point(100.0 + offset_x as f32, 100.0 + offset_y as f32),
                        );
                        if let Some(outlined) = font.outline_glyph(glyph) {
                            rasterize_glyph(
                                &mut buffer,
                                frame_width,
                                frame_height,
                                &outlined,
                                [0, 0, 0, 255],
                            );
                        }
                    }
                }
            }
            // Main glyph on top
            let glyph =
                glyph_id.with_scale_and_position(scale_normal, ab_glyph::point(100.0, 100.0));
            if let Some(outlined) = font.outline_glyph(glyph) {
                rasterize_glyph(
                    &mut buffer,
                    frame_width,
                    frame_height,
                    &outlined,
                    [255, 255, 255, 255],
                );
            }
        })
    });

    // Without stroke
    group.bench_function("ascii_glyph_42px_no_stroke", |b| {
        b.iter(|| {
            let glyph_id = scaled_normal.glyph_id('A');
            let glyph =
                glyph_id.with_scale_and_position(scale_normal, ab_glyph::point(100.0, 100.0));
            if let Some(outlined) = font.outline_glyph(glyph) {
                rasterize_glyph(
                    &mut buffer,
                    frame_width,
                    frame_height,
                    &outlined,
                    [255, 255, 255, 255],
                );
            }
        })
    });

    group.finish();
}

criterion_group!(benches, bench_glyph_rasterize);
criterion_main!(benches);
