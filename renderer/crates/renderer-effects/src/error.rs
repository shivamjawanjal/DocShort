//! Error types for the effects engine.
//!
//! [`EffectError`] covers all failure modes during effect
//! application — invalid parameters, unsupported effects, missing
//! parameters, and internal errors. Every variant maps to
//! [`renderer_core::error::RenderError`] for transport through the
//! IPC layer.

/// Errors produced during effect application.
///
/// Every variant carries a human-readable `message` describing the
/// failure. The `stage` is always `"effects"`.
///
/// # Examples
///
/// ```rust
/// use renderer_effects::error::EffectError;
///
/// let err = EffectError::InvalidParameter {
///     message: "blur radius must be positive".into(),
///     effect_name: "blur".into(),
///     param_name: "radius".into(),
/// };
/// assert!(err.to_string().contains("blur radius must be positive"));
/// ```
#[derive(Debug, Clone, thiserror::Error)]
pub enum EffectError {
    /// A parameter value is out of the valid range.
    #[error("Invalid parameter: {message}")]
    InvalidParameter {
        message: String,
        effect_name: String,
        param_name: String,
    },

    /// The effect type string does not match any known effect.
    #[error("Unsupported effect: {message}")]
    UnsupportedEffect {
        message: String,
        effect_name: String,
    },

    /// A required parameter is missing from the effect definition.
    #[error("Missing parameter: {message}")]
    MissingParameter {
        message: String,
        effect_name: String,
        param_name: String,
    },

    /// Frame dimensions are invalid for this effect.
    #[error("Invalid dimensions: {message}")]
    InvalidDimensions { message: String },

    /// Internal error — unexpected condition.
    #[error("Internal error: {message}")]
    Internal { message: String },
}

impl EffectError {
    /// Returns the stage identifier for this error.
    pub fn stage(&self) -> &str {
        "effects"
    }
}

impl From<EffectError> for renderer_core::error::RenderError {
    fn from(err: EffectError) -> Self {
        renderer_core::error::RenderError::Validation {
            message: err.to_string(),
            stage: "effects".into(),
            path: None,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::error::Error as StdError;

    // ------------------------------------------------------------------
    // Construction tests
    // ------------------------------------------------------------------

    #[test]
    fn invalid_parameter_construction() {
        let err = EffectError::InvalidParameter {
            message: "out of range".into(),
            effect_name: "blur".into(),
            param_name: "radius".into(),
        };
        assert_eq!(err.stage(), "effects");
        assert!(err.to_string().contains("out of range"));
    }

    #[test]
    fn unsupported_effect_construction() {
        let err = EffectError::UnsupportedEffect {
            message: "unknown".into(),
            effect_name: "NeonGlow".into(),
        };
        assert!(err.to_string().contains("unknown"));
        match &err {
            EffectError::UnsupportedEffect { effect_name, .. } => {
                assert_eq!(effect_name, "NeonGlow");
            }
            _ => panic!("Expected UnsupportedEffect"),
        }
    }

    #[test]
    fn missing_parameter_construction() {
        let err = EffectError::MissingParameter {
            message: "radius is required".into(),
            effect_name: "blur".into(),
            param_name: "radius".into(),
        };
        assert!(err.to_string().contains("radius is required"));
    }

    #[test]
    fn invalid_dimensions_construction() {
        let err = EffectError::InvalidDimensions {
            message: "zero width".into(),
        };
        assert!(err.to_string().contains("zero width"));
    }

    #[test]
    fn internal_construction() {
        let err = EffectError::Internal {
            message: "unexpected state".into(),
        };
        assert!(err.to_string().contains("unexpected state"));
    }

    // ------------------------------------------------------------------
    // Error trait tests
    // ------------------------------------------------------------------

    #[test]
    fn error_trait_display() {
        let err = EffectError::Internal {
            message: "test".into(),
        };
        let display = format!("{}", &err as &dyn StdError);
        assert!(display.contains("test"));
    }

    #[test]
    fn error_trait_debug() {
        let err = EffectError::UnsupportedEffect {
            message: "debug".into(),
            effect_name: "x".into(),
        };
        let debug = format!("{err:?}");
        assert!(debug.contains("UnsupportedEffect"));
        assert!(debug.contains("debug"));
    }

    #[test]
    fn error_is_std_error() {
        let err = EffectError::InvalidDimensions {
            message: "bad".into(),
        };
        let _: &dyn StdError = &err;
    }

    // ------------------------------------------------------------------
    // From conversion tests
    // ------------------------------------------------------------------

    #[test]
    fn effect_error_to_render_error() {
        let err = EffectError::InvalidParameter {
            message: "bad param".into(),
            effect_name: "blur".into(),
            param_name: "radius".into(),
        };
        let render_err: renderer_core::error::RenderError = err.into();
        assert_eq!(render_err.stage(), "effects");
    }

    #[test]
    fn effect_error_to_render_error_preserves_message() {
        let err = EffectError::MissingParameter {
            message: "required".into(),
            effect_name: "shadow".into(),
            param_name: "offset_x".into(),
        };
        let render_err: renderer_core::error::RenderError = err.into();
        let msg = render_err.to_string();
        assert!(msg.contains("required"));
    }

    // ------------------------------------------------------------------
    // Architecture tests
    // ------------------------------------------------------------------

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("error.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "error.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("error.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "error.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_unsafe_in_error_module() {
        let source = include_str!("error.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "error.rs must not contain unsafe in production code"
        );
    }
}
