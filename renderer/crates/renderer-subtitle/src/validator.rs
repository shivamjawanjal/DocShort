//! Pre-flight validation for subtitle rendering inputs.
//!
//! [`SubtitleValidator`] is a stateless struct with methods that verify
//! caption inputs before they enter the layout/rendering pipeline.
//!
//! Every method returns `Ok(())` on success or [`SubtitleError::Validation`]
//! on failure. No methods panic.

use crate::error::SubtitleError;
use crate::font::parse_hex_color;
use renderer_core::project::{Caption, WordTiming};

/// Stateless pre-flight validator for subtitle rendering inputs.
///
/// All methods are pure functions with no side effects.
pub struct SubtitleValidator;

impl SubtitleValidator {
    /// Validates a complete caption for rendering.
    ///
    /// Performs structural checks (dimensions, buffer size) and delegates
    /// to the specific validators for font size, DPI, timestamps, and colors.
    ///
    /// Intentionally allows: empty captions, overlapping words, unknown
    /// positions, long captions, and Unicode content.
    pub fn validate_caption(
        caption: &Caption,
        frame_width: u32,
        frame_height: u32,
        frame_buffer_len: usize,
        font_size_pt: u32,
        dpi: f32,
    ) -> Result<(), SubtitleError> {
        if frame_width == 0 {
            return Err(SubtitleError::Validation {
                message: "frame_width must be greater than 0".into(),
            });
        }
        if frame_height == 0 {
            return Err(SubtitleError::Validation {
                message: "frame_height must be greater than 0".into(),
            });
        }

        Self::validate_frame_buffer(frame_buffer_len, frame_width, frame_height)?;
        Self::validate_font_size(font_size_pt)?;
        Self::validate_dpi(dpi)?;

        if let Some(word_timings) = &caption.words {
            Self::validate_timestamps(word_timings)?;
        }

        Self::validate_color(
            caption
                .style
                .as_ref()
                .map_or("#FFFFFF", |s| s.color.as_str()),
        )?;
        Self::validate_color(
            caption
                .style
                .as_ref()
                .map_or("#FFD700", |s| s.highlight_color.as_str()),
        )?;

        if let Some(style) = &caption.style {
            if let Some(ref stroke_color) = style.stroke_color {
                Self::validate_color(stroke_color)?;
            }
        }

        Ok(())
    }

    /// Validates that font size is within the allowed range.
    ///
    /// Rejected: 0, values > 200.
    pub fn validate_font_size(font_size_pt: u32) -> Result<(), SubtitleError> {
        if font_size_pt == 0 {
            return Err(SubtitleError::Validation {
                message: "font_size must be greater than 0".into(),
            });
        }
        if font_size_pt > 200 {
            return Err(SubtitleError::Validation {
                message: format!("font_size {font_size_pt} exceeds maximum of 200"),
            });
        }
        Ok(())
    }

    /// Validates that DPI is a positive finite number.
    ///
    /// Rejected: 0, negative, NaN, infinite.
    pub fn validate_dpi(dpi: f32) -> Result<(), SubtitleError> {
        if !dpi.is_finite() {
            return Err(SubtitleError::Validation {
                message: "dpi must be a finite number".into(),
            });
        }
        if dpi <= 0.0 {
            return Err(SubtitleError::Validation {
                message: format!("dpi must be greater than 0, got {dpi}"),
            });
        }
        Ok(())
    }

    /// Validates word timing timestamps.
    ///
    /// For each [`WordTiming`], rejects:
    /// - `start >= end` (inverted or zero-duration)
    ///
    /// Overlapping words are allowed.
    pub fn validate_timestamps(word_timings: &[WordTiming]) -> Result<(), SubtitleError> {
        for (i, timing) in word_timings.iter().enumerate() {
            let start_secs = timing.start_time.to_secs();
            let end_secs = timing.end_time.to_secs();

            if start_secs >= end_secs {
                return Err(SubtitleError::Validation {
                    message: format!(
                        "word timing[{i}]: start_time ({start_secs}) must be less than end_time ({end_secs})"
                    ),
                });
            }
        }
        Ok(())
    }

    /// Validates that the frame buffer has the correct size.
    ///
    /// Verifies `buffer_len == width × height × 4`. Rejects overflow safely.
    pub fn validate_frame_buffer(
        buffer_len: usize,
        width: u32,
        height: u32,
    ) -> Result<(), SubtitleError> {
        let expected = (width as usize)
            .checked_mul(height as usize)
            .and_then(|v| v.checked_mul(4));

        let expected = match expected {
            Some(v) => v,
            None => {
                return Err(SubtitleError::Validation {
                    message: "frame buffer size overflow".into(),
                });
            }
        };

        if buffer_len < expected {
            return Err(SubtitleError::Validation {
                message: format!(
                    "frame buffer too small: expected {expected} bytes, got {buffer_len}"
                ),
            });
        }
        Ok(())
    }

    /// Validates a hex color string.
    ///
    /// Delegates to the existing [`parse_hex_color`] function. Returns
    /// [`SubtitleError::Validation`] on failure.
    pub fn validate_color(hex: &str) -> Result<(), SubtitleError> {
        parse_hex_color(hex).map_err(|_| SubtitleError::Validation {
            message: format!("invalid hex color: '{hex}'"),
        })?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use renderer_core::project::RationalTime;

    // ------------------------------------------------------------------
    // validate_font_size tests
    // ------------------------------------------------------------------

    #[test]
    fn font_size_zero_rejected() {
        assert!(SubtitleValidator::validate_font_size(0).is_err());
    }

    #[test]
    fn font_size_one_accepted() {
        assert!(SubtitleValidator::validate_font_size(1).is_ok());
    }

    #[test]
    fn font_size_200_accepted() {
        assert!(SubtitleValidator::validate_font_size(200).is_ok());
    }

    #[test]
    fn font_size_201_rejected() {
        assert!(SubtitleValidator::validate_font_size(201).is_err());
    }

    #[test]
    fn font_size_32_accepted() {
        assert!(SubtitleValidator::validate_font_size(32).is_ok());
    }

    #[test]
    fn font_size_error_message_contains_value() {
        let err = SubtitleValidator::validate_font_size(250).unwrap_err();
        assert!(err.to_string().contains("250"));
    }

    // ------------------------------------------------------------------
    // validate_dpi tests
    // ------------------------------------------------------------------

    #[test]
    fn dpi_zero_rejected() {
        assert!(SubtitleValidator::validate_dpi(0.0).is_err());
    }

    #[test]
    fn dpi_negative_rejected() {
        assert!(SubtitleValidator::validate_dpi(-72.0).is_err());
    }

    #[test]
    fn dpi_nan_rejected() {
        assert!(SubtitleValidator::validate_dpi(f32::NAN).is_err());
    }

    #[test]
    fn dpi_infinity_rejected() {
        assert!(SubtitleValidator::validate_dpi(f32::INFINITY).is_err());
    }

    #[test]
    fn dpi_negative_infinity_rejected() {
        assert!(SubtitleValidator::validate_dpi(f32::NEG_INFINITY).is_err());
    }

    #[test]
    fn dpi_normal_accepted() {
        assert!(SubtitleValidator::validate_dpi(72.0).is_ok());
        assert!(SubtitleValidator::validate_dpi(96.0).is_ok());
        assert!(SubtitleValidator::validate_dpi(144.0).is_ok());
    }

    #[test]
    fn dpi_very_small_positive_accepted() {
        assert!(SubtitleValidator::validate_dpi(0.001).is_ok());
    }

    // ------------------------------------------------------------------
    // validate_frame_buffer tests
    // ------------------------------------------------------------------

    #[test]
    fn frame_buffer_correct_size() {
        assert!(SubtitleValidator::validate_frame_buffer(1920 * 1080 * 4, 1920, 1080).is_ok());
    }

    #[test]
    fn frame_buffer_too_small() {
        assert!(SubtitleValidator::validate_frame_buffer(100, 1920, 1080).is_err());
    }

    #[test]
    fn frame_buffer_too_large_accepted() {
        // Oversized buffer is fine — only minimum is checked.
        assert!(
            SubtitleValidator::validate_frame_buffer(1920 * 1080 * 4 + 100, 1920, 1080).is_ok()
        );
    }

    #[test]
    fn frame_buffer_zero_dimensions() {
        assert!(SubtitleValidator::validate_frame_buffer(0, 0, 0).is_ok());
    }

    #[test]
    fn frame_buffer_overflow_rejected() {
        let result = SubtitleValidator::validate_frame_buffer(0, u32::MAX, u32::MAX);
        assert!(result.is_err());
        assert!(result.unwrap_err().to_string().contains("overflow"));
    }

    #[test]
    fn frame_buffer_1x1() {
        assert!(SubtitleValidator::validate_frame_buffer(4, 1, 1).is_ok());
    }

    // ------------------------------------------------------------------
    // validate_timestamps tests
    // ------------------------------------------------------------------

    #[test]
    fn timestamps_valid() {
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
        assert!(SubtitleValidator::validate_timestamps(&timings).is_ok());
    }

    #[test]
    fn timestamps_start_equals_end_rejected() {
        let timings = vec![WordTiming {
            word: "Hello".into(),
            start_time: RationalTime {
                value: 1.0,
                rate: 1.0,
            },
            end_time: RationalTime {
                value: 1.0,
                rate: 1.0,
            },
        }];
        assert!(SubtitleValidator::validate_timestamps(&timings).is_err());
    }

    #[test]
    fn timestamps_start_greater_than_end_rejected() {
        let timings = vec![WordTiming {
            word: "Hello".into(),
            start_time: RationalTime {
                value: 2.0,
                rate: 1.0,
            },
            end_time: RationalTime {
                value: 1.0,
                rate: 1.0,
            },
        }];
        assert!(SubtitleValidator::validate_timestamps(&timings).is_err());
    }

    #[test]
    fn timestamps_overlapping_allowed() {
        let timings = vec![
            WordTiming {
                word: "Hello".into(),
                start_time: RationalTime {
                    value: 0.0,
                    rate: 1.0,
                },
                end_time: RationalTime {
                    value: 2.0,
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
                    value: 3.0,
                    rate: 1.0,
                },
            },
        ];
        assert!(SubtitleValidator::validate_timestamps(&timings).is_ok());
    }

    #[test]
    fn timestamps_empty_list_accepted() {
        assert!(SubtitleValidator::validate_timestamps(&[]).is_ok());
    }

    #[test]
    fn timestamps_error_message_contains_index() {
        let timings = vec![
            WordTiming {
                word: "ok".into(),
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
                word: "bad".into(),
                start_time: RationalTime {
                    value: 5.0,
                    rate: 1.0,
                },
                end_time: RationalTime {
                    value: 2.0,
                    rate: 1.0,
                },
            },
        ];
        let err = SubtitleValidator::validate_timestamps(&timings).unwrap_err();
        assert!(err.to_string().contains("[1]"));
    }

    // ------------------------------------------------------------------
    // validate_color tests
    // ------------------------------------------------------------------

    #[test]
    fn color_valid_hex_6() {
        assert!(SubtitleValidator::validate_color("#FFFFFF").is_ok());
    }

    #[test]
    fn color_valid_hex_3() {
        assert!(SubtitleValidator::validate_color("#FFF").is_ok());
    }

    #[test]
    fn color_valid_hex_8() {
        assert!(SubtitleValidator::validate_color("#FFFFFF80").is_ok());
    }

    #[test]
    fn color_valid_without_hash() {
        assert!(SubtitleValidator::validate_color("FF0000").is_ok());
    }

    #[test]
    fn color_invalid_hex() {
        assert!(SubtitleValidator::validate_color("#GGGGGG").is_err());
    }

    #[test]
    fn color_invalid_length() {
        assert!(SubtitleValidator::validate_color("#FFF0").is_err());
    }

    #[test]
    fn color_empty_string() {
        assert!(SubtitleValidator::validate_color("").is_err());
    }

    #[test]
    fn color_error_message_contains_value() {
        let err = SubtitleValidator::validate_color("#ZZZ").unwrap_err();
        assert!(err.to_string().contains("#ZZZ"));
    }

    // ------------------------------------------------------------------
    // validate_caption integration tests
    // ------------------------------------------------------------------

    #[test]
    fn caption_valid() {
        let caption = Caption {
            text: "Hello world".into(),
            words: None,
            style: None,
        };
        let buf = vec![0u8; 100 * 50 * 4];
        assert!(
            SubtitleValidator::validate_caption(&caption, 100, 50, buf.len(), 32, 72.0).is_ok()
        );
    }

    #[test]
    fn caption_zero_width_rejected() {
        let caption = Caption {
            text: "Hello".into(),
            words: None,
            style: None,
        };
        let buf = vec![0u8; 0];
        assert!(SubtitleValidator::validate_caption(&caption, 0, 50, buf.len(), 32, 72.0).is_err());
    }

    #[test]
    fn caption_zero_height_rejected() {
        let caption = Caption {
            text: "Hello".into(),
            words: None,
            style: None,
        };
        let buf = vec![0u8; 0];
        assert!(
            SubtitleValidator::validate_caption(&caption, 100, 0, buf.len(), 32, 72.0).is_err()
        );
    }

    #[test]
    fn caption_bad_font_size_rejected() {
        let caption = Caption {
            text: "Hello".into(),
            words: None,
            style: None,
        };
        let buf = vec![0u8; 100 * 50 * 4];
        assert!(
            SubtitleValidator::validate_caption(&caption, 100, 50, buf.len(), 0, 72.0).is_err()
        );
    }

    #[test]
    fn caption_bad_dpi_rejected() {
        let caption = Caption {
            text: "Hello".into(),
            words: None,
            style: None,
        };
        let buf = vec![0u8; 100 * 50 * 4];
        assert!(
            SubtitleValidator::validate_caption(&caption, 100, 50, buf.len(), 32, f32::NAN)
                .is_err()
        );
    }

    #[test]
    fn caption_bad_timestamps_rejected() {
        let caption = Caption {
            text: "Hello".into(),
            words: Some(vec![WordTiming {
                word: "Hello".into(),
                start_time: RationalTime {
                    value: 2.0,
                    rate: 1.0,
                },
                end_time: RationalTime {
                    value: 1.0,
                    rate: 1.0,
                },
            }]),
            style: None,
        };
        let buf = vec![0u8; 100 * 50 * 4];
        assert!(
            SubtitleValidator::validate_caption(&caption, 100, 50, buf.len(), 32, 72.0).is_err()
        );
    }

    #[test]
    fn caption_bad_color_rejected() {
        use renderer_core::project::CaptionStyle;

        let caption = Caption {
            text: "Hello".into(),
            words: None,
            style: Some(CaptionStyle {
                font_path: None,
                font_size: 32,
                color: "#GGGGGG".into(),
                highlight_color: "#FFD700".into(),
                stroke_color: None,
                stroke_width: None,
                position: "bottom".into(),
                margin_bottom: 40,
                margin_sides: 40,
            }),
        };
        let buf = vec![0u8; 100 * 50 * 4];
        assert!(
            SubtitleValidator::validate_caption(&caption, 100, 50, buf.len(), 32, 72.0).is_err()
        );
    }

    #[test]
    fn caption_empty_text_accepted() {
        let caption = Caption {
            text: String::new(),
            words: None,
            style: None,
        };
        let buf = vec![0u8; 100 * 50 * 4];
        assert!(
            SubtitleValidator::validate_caption(&caption, 100, 50, buf.len(), 32, 72.0).is_ok()
        );
    }

    #[test]
    fn caption_overlap_timestamps_accepted() {
        let caption = Caption {
            text: "Hello world".into(),
            words: Some(vec![
                WordTiming {
                    word: "Hello".into(),
                    start_time: RationalTime {
                        value: 0.0,
                        rate: 1.0,
                    },
                    end_time: RationalTime {
                        value: 2.0,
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
                        value: 3.0,
                        rate: 1.0,
                    },
                },
            ]),
            style: None,
        };
        let buf = vec![0u8; 100 * 50 * 4];
        assert!(
            SubtitleValidator::validate_caption(&caption, 100, 50, buf.len(), 32, 72.0).is_ok()
        );
    }

    // ------------------------------------------------------------------
    // Architecture compliance tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("validator.rs");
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
                "validator.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("validator.rs");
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
                "validator.rs line {}: expect() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }
}
