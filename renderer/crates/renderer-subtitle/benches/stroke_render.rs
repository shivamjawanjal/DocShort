//! Criterion benchmarks for stroke rendering.
//!
//! Measures the cost of rendering glyphs with different stroke widths.
//! Run with: `cargo bench -p renderer-subtitle --bench stroke_render`

use ab_glyph::{Font, FontRef, PxScale, ScaleFont};
use criterion::{criterion_group, criterion_main, Criterion};

// ── Constants ─────────────────────────────────────────────────────────

const FRAME_WIDTH: u32 = 1920;
const FRAME_HEIGHT: u32 = 1080;
const FONT_SIZE_PX: f32 = 42.0;

// ── Embedded Font ─────────────────────────────────────────────────────

static FONT_DATA: &[u8] = include_bytes!("../../../benches/fonts/Roboto-Regular.ttf");

// ── Helpers ───────────────────────────────────────────────────────────

fn create_font_ref() -> FontRef<'static> {
    FontRef::try_from_slice(FONT_DATA).expect("valid font data")
}

fn create_frame_buffer() -> Vec<u8> {
    vec![0u8; (FRAME_WIDTH * FRAME_HEIGHT * 4) as usize]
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

fn render_glyph_with_stroke(
    frame_buffer: &mut [u8],
    font: &FontRef<'_>,
    text: &str,
    stroke_width: u32,
) {
    let scale = PxScale::from(FONT_SIZE_PX);
    let scaled_font = font.as_scaled(scale);

    let mut x_cursor = 100.0f32;
    let baseline_y = 100.0;

    for ch in text.chars() {
        let glyph_id = scaled_font.glyph_id(ch);
        let advance = scaled_font.h_advance(glyph_id);
        let px_scale = scaled_font.scale();

        // Draw stroke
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
                                FRAME_WIDTH,
                                FRAME_HEIGHT,
                                &stroke_outlined,
                                [0, 0, 0, 255],
                            );
                        }
                    }
                }
            }
        }

        // Draw main glyph
        let glyph =
            glyph_id.with_scale_and_position(px_scale, ab_glyph::point(x_cursor, baseline_y));
        if let Some(outlined) = font.outline_glyph(glyph) {
            rasterize_glyph(
                frame_buffer,
                FRAME_WIDTH,
                FRAME_HEIGHT,
                &outlined,
                [255, 255, 255, 255],
            );
        }

        x_cursor += advance;
    }
}

fn bench_stroke_render(c: &mut Criterion) {
    let mut group = c.benchmark_group("stroke_render");
    group.sample_size(50);

    let font = create_font_ref();
    let text = "The quick brown fox";

    // Stroke width 1
    let mut buffer_1 = create_frame_buffer();
    group.bench_function("stroke_width_1", |b| {
        b.iter(|| {
            render_glyph_with_stroke(&mut buffer_1, &font, text, 1);
        })
    });

    // Stroke width 2
    let mut buffer_2 = create_frame_buffer();
    group.bench_function("stroke_width_2", |b| {
        b.iter(|| {
            render_glyph_with_stroke(&mut buffer_2, &font, text, 2);
        })
    });

    // Stroke width 4
    let mut buffer_4 = create_frame_buffer();
    group.bench_function("stroke_width_4", |b| {
        b.iter(|| {
            render_glyph_with_stroke(&mut buffer_4, &font, text, 4);
        })
    });

    group.finish();
}

criterion_group!(benches, bench_stroke_render);
criterion_main!(benches);
