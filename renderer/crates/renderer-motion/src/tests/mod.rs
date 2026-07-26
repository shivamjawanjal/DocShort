//! Production hardening tests for `renderer-motion`.
//!
//! This module contains architecture compliance, determinism verification,
//! stress testing, boundary/edge case, and golden snapshot regression tests.
//!
//! These tests verify that the crate is production-ready:
//!
//! - **Architecture compliance** — no forbidden patterns, correct deps
//! - **Determinism** — identical input always produces identical output
//! - **Stress** — correct behaviour under high load
//! - **Boundary** — edge cases at limits and extremes
//! - **Golden snapshots** — known-good regression values

mod architecture;
mod boundary;
mod determinism;
mod regression;
mod stress;

use crate::animation::{Animation, AnimationType};
use crate::composition::{CompositionOrder, TransformComposer};
use crate::easing::{evaluate_easing, BezierControlPoints, EasingFunction};
use crate::error::MotionError;
use crate::interpolator::Interpolator;
use crate::keyframe::{Keyframe, KeyframeProperty, PropertyType};
use crate::motion::MotionEngine;
use crate::transform::{CropRect, Transform, TransformMatrix};
use crate::validator::{
    MotionValidator, MAX_ANIMATIONS, MAX_KEYFRAMES, MAX_ROTATION_DEGREES, MAX_SCALE, MIN_SCALE,
};

// ═══════════════════════════════════════════════════════════════════════
// Helper utilities
// ═══════════════════════════════════════════════════════════════════════

/// Extract the production code section (before `#[cfg(test)]`) from source.
fn production_code(source: &str) -> String {
    source
        .lines()
        .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
        .collect::<Vec<_>>()
        .join("\n")
}

/// Create a two-keyframe linear opacity animation.
fn opacity_anim(start: f64, start_val: f64, end: f64, end_val: f64) -> Animation {
    Animation::new(
        AnimationType::Linear,
        vec![
            Keyframe::new(start, KeyframeProperty::Opacity(start_val)),
            Keyframe::new(end, KeyframeProperty::Opacity(end_val)),
        ],
    )
}

/// Create a two-keyframe linear scale animation.
fn scale_anim(start: f64, sx: f64, sy: f64, end: f64, ex: f64, ey: f64) -> Animation {
    Animation::new(
        AnimationType::Linear,
        vec![
            Keyframe::new(
                start,
                KeyframeProperty::Scale {
                    scale_x: sx,
                    scale_y: sy,
                },
            ),
            Keyframe::new(
                end,
                KeyframeProperty::Scale {
                    scale_x: ex,
                    scale_y: ey,
                },
            ),
        ],
    )
}

/// Create a two-keyframe linear position animation.
fn position_anim(start: f64, sx: f64, sy: f64, end: f64, ex: f64, ey: f64) -> Animation {
    Animation::new(
        AnimationType::Linear,
        vec![
            Keyframe::new(start, KeyframeProperty::Position { x: sx, y: sy }),
            Keyframe::new(end, KeyframeProperty::Position { x: ex, y: ey }),
        ],
    )
}

/// Create a two-keyframe linear rotation animation.
fn rotation_anim(start: f64, start_val: f64, end: f64, end_val: f64) -> Animation {
    Animation::new(
        AnimationType::Linear,
        vec![
            Keyframe::new(start, KeyframeProperty::Rotation(start_val)),
            Keyframe::new(end, KeyframeProperty::Rotation(end_val)),
        ],
    )
}

/// All source modules that ship production code.
const ALL_MODULES: &[(&str, &str)] = &[
    ("error.rs", include_str!("../error.rs")),
    ("easing.rs", include_str!("../easing.rs")),
    ("transform.rs", include_str!("../transform.rs")),
    ("keyframe.rs", include_str!("../keyframe.rs")),
    ("animation.rs", include_str!("../animation.rs")),
    ("interpolator.rs", include_str!("../interpolator.rs")),
    ("validator.rs", include_str!("../validator.rs")),
    ("motion.rs", include_str!("../motion.rs")),
    ("presets.rs", include_str!("../presets.rs")),
    ("compute.rs", include_str!("../compute.rs")),
    ("composition.rs", include_str!("../composition.rs")),
];
